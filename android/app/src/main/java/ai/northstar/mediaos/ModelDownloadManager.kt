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

    fun catalogue(): List<CatalogModel> {
        val json = context.assets.open("model-catalog.json").bufferedReader().use { it.readText() }
        val root = JSONObject(json)
        val array = root.getJSONArray("models")
        return (0 until array.length()).map { index ->
            val item = array.getJSONObject(index)
            CatalogModel(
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
        }
    }

    fun compatibility(model: CatalogModel, device: DeviceProfile): String? {
        if (device.androidVersion.substringAfter("API ", "0").substringBefore(")").toIntOrNull() ?: 0 < model.minimumAndroidApi) {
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

        val request = DownloadManager.Request(Uri.parse(model.downloadUrl))
            .setTitle("Northstar · ${model.name}")
            .setDescription(model.id)
            .setMimeType("application/octet-stream")
            .setAllowedOverMetered(false)
            .setAllowedOverRoaming(false)
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            .setDestinationInExternalFilesDir(context, Environment.DIRECTORY_DOWNLOADS, model.fileName)
        return downloads.enqueue(request)
    }

    /** Called only after ACTION_DOWNLOAD_COMPLETE. Verifies the exact catalogue hash before installation. */
    fun finishDownload(downloadId: Long): LocalModel {
        val query = DownloadManager.Query().setFilterById(downloadId)
        val cursor: Cursor = downloads.query(query) ?: error("Download record not found")
        cursor.use {
            require(it.moveToFirst()) { "Download record not found" }
            val status = it.getInt(it.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
            val reason = it.getInt(it.getColumnIndexOrThrow(DownloadManager.COLUMN_REASON))
            require(status == DownloadManager.STATUS_SUCCESSFUL) { "Model download failed (reason $reason)" }
            val description = it.getString(it.getColumnIndexOrThrow(DownloadManager.COLUMN_DESCRIPTION))
            val model = catalogue().firstOrNull { item -> item.id == description }
                ?: error("Downloaded model is no longer in the catalogue")
            val localUri = Uri.parse(it.getString(it.getColumnIndexOrThrow(DownloadManager.COLUMN_LOCAL_URI)))
            val file = File(requireNotNull(localUri.path) { "Download location is unavailable" })
            require(file.isFile && file.length() == model.sizeBytes) {
                "Downloaded model size mismatch; expected ${model.sizeBytes} bytes"
            }
            val actualHash = sha256(file)
            require(actualHash.equals(model.sha256, ignoreCase = true)) {
                "Model SHA-256 verification failed; file rejected"
            }
            val installed = modelStore.importDownloadedModel(file, model.fileName, model.sha256)
            downloads.remove(downloadId)
            file.delete()
            return installed
        }
    }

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
