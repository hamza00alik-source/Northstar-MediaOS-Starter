package ai.northstar.mediaos

import android.app.DownloadManager
import android.content.Context
import android.database.Cursor
import android.net.Uri
import android.os.Environment
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

data class CatalogModel(
    val id: String,
    val name: String,
    val description: String,
    val modality: List<String>,
    val format: String,
    val downloadUrl: String,
    val fileName: String,
    val sizeBytes: Long,
    val sha256: String,
    val license: String,
    val licenseUrl: String,
    val minimumAndroidApi: Int,
    val minimumRamMb: Long,
    val minimumFreeStorageMb: Long,
    val runtime: String,
    val tier: String,
    val recommended: Boolean,
)

class ModelDownloadManager(
    private val context: Context,
    private val modelStore: LocalModelStore,
) {
    private val downloads = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager

    private fun bundledCatalogue(): List<CatalogModel> =
        context.assets.open("model-catalog.json").bufferedReader().use { parseCatalogue(it.readText()) }

    private fun mergeCatalogue(primary: List<CatalogModel>, fallback: List<CatalogModel>): List<CatalogModel> {
        val merged = LinkedHashMap<String, CatalogModel>()
        primary.forEach { merged[it.id] = it }
        fallback.forEach { merged.putIfAbsent(it.id, it) }
        return merged.values.toList()
    }

    fun catalogue(): List<CatalogModel> {
        val bundled = bundledCatalogue()
        val cached = context.getSharedPreferences("northstar-model-catalogue", Context.MODE_PRIVATE)
            .getString("catalogue", null) ?: return bundled
        val online = runCatching { parseCatalogue(cached) }.getOrDefault(emptyList())
        return mergeCatalogue(online, bundled)
    }

    /** Refreshes the signed-by-checksum catalogue over HTTPS; bundled catalogue remains the offline fallback. */
    fun refreshCatalogue(): List<CatalogModel> {
        val connection = java.net.URL(
            "https://raw.githubusercontent.com/hamza00alik-source/Northstar-MediaOS-Starter/main/catalog/android-models.json"
        ).openConnection() as java.net.HttpURLConnection
        try {
            connection.connectTimeout = 12000
            connection.readTimeout = 15000
            connection.requestMethod = "GET"
            connection.setRequestProperty("User-Agent", "Northstar-MediaOS/0.1")
            require(connection.responseCode in 200..299) { "Catalogue server returned HTTP " + connection.responseCode }
            val body = connection.inputStream.bufferedReader().use { it.readText() }
            val parsed = parseCatalogue(body)
            context.getSharedPreferences("northstar-model-catalogue", Context.MODE_PRIVATE)
                .edit().putString("catalogue", body).apply()
            return mergeCatalogue(parsed, bundledCatalogue())
        } finally {
            connection.disconnect()
        }
    }

    private fun parseCatalogue(json: String): List<CatalogModel> {
        val root = JSONObject(json)
        require(root.getInt("schema_version") == 1) { "Unsupported model catalogue schema" }
        val array = root.getJSONArray("models")
        val models = (0 until array.length()).map { index ->
            val item = array.getJSONObject(index)
            val model = CatalogModel(
                id = item.getString("id"),
                name = item.getString("name"),
                description = item.getString("description"),
                modality = item.getJSONArray("modality").let { values ->
                    (0 until values.length()).map(values::getString)
                },
                format = item.getString("format"),
                downloadUrl = item.getString("download_url"),
                fileName = item.getString("file_name"),
                sizeBytes = item.getLong("size_bytes"),
                sha256 = item.getString("sha256"),
                license = item.getString("license"),
                licenseUrl = item.getString("license_url"),
                minimumAndroidApi = item.getInt("minimum_android_api"),
                minimumRamMb = item.getLong("minimum_ram_mb"),
                minimumFreeStorageMb = item.getLong("minimum_free_storage_mb"),
                runtime = item.getString("runtime"),
                tier = item.getString("tier"),
                recommended = item.optBoolean("recommended", false),
            )
            require(model.downloadUrl.startsWith("https://") && model.licenseUrl.startsWith("https://"))
            require(model.sha256.matches(Regex("^[a-fA-F0-9]{64}$")))
            require(model.sizeBytes > 0 && model.fileName.endsWith("." + model.format))
            model
        }
        require(models.map { it.id }.distinct().size == models.size) { "Duplicate model catalogue IDs" }
        return models
    }

    fun compatibility(model: CatalogModel, device: DeviceProfile): String? {
        if ((device.androidVersion.substringAfter("API ", "0").substringBefore(")").toIntOrNull() ?: 0) < model.minimumAndroidApi) {
            return "Requires Android API ${model.minimumAndroidApi} or newer"
        }
        if (device.totalRamMb < model.minimumRamMb) {
            return "Not recommended: requires at least ${model.minimumRamMb} MB RAM"
        }
        val freeMb = File(context.filesDir.absolutePath).usableSpace / (1024 * 1024)
        if (freeMb < model.minimumFreeStorageMb) {
            return "Not enough free storage; needs ${model.minimumFreeStorageMb} MB"
        }
        if (device.supportedAbis.none { it == "arm64-v8a" }) {
            return "This package currently requires ARM64"
        }
        return null
    }

    fun startDownload(model: CatalogModel, device: DeviceProfile): Long {
        val incompatibility = compatibility(model, device)
        require(incompatibility == null) { incompatibility ?: "Device is not compatible" }
        require(model.downloadUrl.startsWith("https://")) { "Model download must use HTTPS" }
        require(model.sha256.matches(Regex("^[a-fA-F0-9]{64}$"))) { "Catalogue SHA-256 is invalid" }
        require(model.sizeBytes > 0) { "Catalogue model size is invalid" }

        val destinationName = model.id + "-" + System.currentTimeMillis() + "-" + model.fileName
        val request = DownloadManager.Request(Uri.parse(model.downloadUrl))
            .setTitle("Northstar · ${model.name}")
            .setDescription(model.id)
            .setMimeType("application/octet-stream")
            .setAllowedOverMetered(true) // Allow downloads over mobile data as well as Wi-Fi.
            .setAllowedOverRoaming(false)
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            .setDestinationInExternalFilesDir(context, Environment.DIRECTORY_DOWNLOADS, destinationName)
        val downloadId = downloads.enqueue(request)
        // Persist a deterministic recovery path. Android may discard a DownloadManager row
        // after app restore/OS cleanup; the completed file can still be verified securely.
        downloadPreferences().edit()
            .putString(modelKey(downloadId), model.id)
            .putString(fileKey(downloadId), destinationName)
            .commit()
        return downloadId
    }

    /**
     * Called after ACTION_DOWNLOAD_COMPLETE. Prefer the DownloadManager row, but recover
     * from our app-specific destination when Android no longer exposes that row.
     * Recovery still requires the catalogue size and SHA-256 to match exactly.
     */
    fun finishDownload(downloadId: Long): LocalModel {
        val preferences = downloadPreferences()
        val savedModelId = preferences.getString(modelKey(downloadId), null)
        val savedFileName = preferences.getString(fileKey(downloadId), null)
        var modelId = savedModelId
        var downloadedFile: File? = null
        var hasDownloadRecord = false

        val cursor: Cursor? = runCatching {
            downloads.query(DownloadManager.Query().setFilterById(downloadId))
        }.getOrNull()
        cursor?.use {
            if (it.moveToFirst()) {
                hasDownloadRecord = true
                val status = it.getInt(it.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
                val reason = it.getInt(it.getColumnIndexOrThrow(DownloadManager.COLUMN_REASON))
                require(status == DownloadManager.STATUS_SUCCESSFUL) {
                    "Model download is not complete or failed (status $status, reason $reason)"
                }
                modelId = it.getString(it.getColumnIndexOrThrow(DownloadManager.COLUMN_DESCRIPTION))
                val uriValue = it.getString(it.getColumnIndexOrThrow(DownloadManager.COLUMN_LOCAL_URI))
                if (!uriValue.isNullOrBlank()) {
                    val uri = Uri.parse(uriValue)
                    downloadedFile = uri.path?.let(::File)?.takeIf { file -> file.isFile }
                }
            }
        }

        val downloadDirectory = File(
            context.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS)
                ?: error("App download folder is unavailable")
        )
        if (downloadedFile == null && !savedFileName.isNullOrBlank()) {
            downloadedFile = File(downloadDirectory, savedFileName).takeIf { it.isFile }
        }

        var model = catalogue().firstOrNull { item -> item.id == modelId }
        // Also recover completed files left by older app builds, which did not persist
        // the DownloadManager ID-to-filename mapping.
        if (downloadedFile == null) {
            val files = downloadDirectory.listFiles().orEmpty()
            val recoveryCandidates = catalogue().filter { modelId == null || it.id == modelId }
            val recovered = recoveryCandidates.firstNotNullOfOrNull { candidate ->
                val candidateFile = files.firstOrNull { file ->
                    file.isFile && file.name.startsWith(candidate.id + "-") &&
                        file.name.endsWith("-" + candidate.fileName) &&
                        file.length() in (candidate.sizeBytes * 0.95).toLong()..(candidate.sizeBytes * 1.05).toLong()
                }
                if (candidateFile != null &&
                    runCatching { sha256(candidateFile).equals(candidate.sha256, ignoreCase = true) }.getOrDefault(false)
                ) candidate to candidateFile else null
            }
            if (recovered != null) {
                model = recovered.first
                downloadedFile = recovered.second
            }
        }
        val selectedModel = model
            ?: error("Download record not found and no verified model file could be recovered. Please retry the download.")
        val file = downloadedFile
            ?: error("Download record not found and the completed model file is missing. Please retry the download.")

        require(file.length() in (selectedModel.sizeBytes * 0.95).toLong()..(selectedModel.sizeBytes * 1.05).toLong()) {
            "Downloaded model size is outside the catalogue tolerance"
        }
        val actualHash = sha256(file)
        require(actualHash.equals(selectedModel.sha256, ignoreCase = true)) {
            "Model SHA-256 verification failed; file rejected"
        }

        val installed = modelStore.importDownloadedModel(file, selectedModel.fileName, selectedModel.sha256)
        if (hasDownloadRecord) downloads.remove(downloadId)
        file.delete()
        preferences.edit().remove(modelKey(downloadId)).remove(fileKey(downloadId)).commit()
        return installed
    }

    private fun downloadPreferences() =
        context.getSharedPreferences("northstar-model-downloads", Context.MODE_PRIVATE)

    private fun modelKey(id: Long) = "model_$id"
    private fun fileKey(id: Long) = "file_$id"

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().buffered().use { input ->
            val buffer = ByteArray(1024 * 1024)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                digest.update(buffer, 0, count)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }
}
