package ai.northstar.mediaos

import android.app.DownloadManager
import android.content.Context
import android.database.Cursor
import android.net.Uri
import android.os.Environment
import java.io.File
import java.io.FileInputStream
import java.security.MessageDigest

/**
 * Local model-pack download and integrity manager.
 *
 * ModelPack values must only be created by the app's trusted catalogue layer
 * after signature, license, host and checksum metadata have been validated.
 * This class deliberately refuses non-HTTPS URLs and does not accept model
 * weights embedded in the APK. DownloadManager handles network retries and
 * resumable transfers where the source server supports HTTP range requests.
 */
data class ModelPack internal constructor(
    val id: String,
    val version: String,
    val fileName: String,
    val downloadUrl: String,
    val expectedSha256: String,
    val expectedBytes: Long,
    val minimumFreeBytes: Long = expectedBytes
)

enum class ModelDownloadState {
    QUEUED, RUNNING, PAUSED, VERIFYING, INSTALLED, FAILED, MISSING
}

data class ModelDownloadStatus(
    val modelId: String,
    val downloadId: Long?,
    val state: ModelDownloadState,
    val bytesDownloaded: Long = 0,
    val totalBytes: Long = 0,
    val message: String = ""
) {
    val progressPercent: Int
        get() = if (totalBytes <= 0) 0 else ((bytesDownloaded * 100) / totalBytes).toInt().coerceIn(0, 100)
}

class ModelPackManager(context: Context) {
    private val appContext = context.applicationContext
    private val downloadManager =
        appContext.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
    private val preferences =
        appContext.getSharedPreferences("northstar_model_downloads", Context.MODE_PRIVATE)

    private fun modelDirectory(): File {
        val downloadsRoot = appContext.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS)
            ?: throw IllegalStateException("App-specific external storage is unavailable.")
        return File(downloadsRoot, "northstar-models").apply {
            if (!exists() && !mkdirs()) throw IllegalStateException("Cannot create model directory.")
        }
    }

    @Synchronized
    fun enqueue(pack: ModelPack): Long {
        validate(pack)
        val target = targetFile(pack)
        if (target.exists() && sha256(target).equals(pack.expectedSha256, ignoreCase = true)) {
            return preferences.getLong(key(pack.id), -1L)
        }
        if (target.exists()) target.delete()

        val usable = modelDirectory().usableSpace
        val required = maxOf(pack.minimumFreeBytes, pack.expectedBytes.coerceAtLeast(0L))
        require(usable >= required) {
            "Not enough free storage. Need at least $required bytes; available $usable bytes."
        }

        val request = DownloadManager.Request(Uri.parse(pack.downloadUrl))
            .setTitle("Northstar · ${pack.id}")
            .setDescription("Downloading model pack ${pack.version}")
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE)
            .setAllowedOverMetered(true)
            .setAllowedOverRoaming(false)
            .setDestinationInExternalFilesDir(appContext, Environment.DIRECTORY_DOWNLOADS, "northstar-models/${pack.fileName}")

        val id = downloadManager.enqueue(request)
        preferences.edit().putLong(key(pack.id), id).apply()
        return id
    }

    fun status(pack: ModelPack): ModelDownloadStatus {
        val target = targetFile(pack)
        if (target.exists() && (pack.expectedBytes <= 0L || target.length() == pack.expectedBytes) &&
            sha256(target).equals(pack.expectedSha256, ignoreCase = true)
        ) {
            return ModelDownloadStatus(pack.id, preferences.getLong(key(pack.id), -1L),
                ModelDownloadState.INSTALLED, target.length(), if (pack.expectedBytes > 0L) pack.expectedBytes else target.length(), "SHA-256 verified")
        }

        val id = preferences.getLong(key(pack.id), -1L)
        if (id < 0L) return ModelDownloadStatus(pack.id, null, ModelDownloadState.MISSING)

        val query = DownloadManager.Query().setFilterById(id)
        val cursor = downloadManager.query(query) ?: return ModelDownloadStatus(
            pack.id, id, ModelDownloadState.FAILED, message = "Download record unavailable"
        )
        cursor.use {
            if (!it.moveToFirst()) return ModelDownloadStatus(
                pack.id, id, ModelDownloadState.MISSING, message = "Download record not found"
            )
            val downloadStatus = it.getIntColumn(DownloadManager.COLUMN_STATUS)
            val downloaded = it.getLongColumn(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR)
            val total = it.getLongColumn(DownloadManager.COLUMN_TOTAL_SIZE_BYTES)
            val state = when (downloadStatus) {
                DownloadManager.STATUS_PENDING -> ModelDownloadState.QUEUED
                DownloadManager.STATUS_RUNNING -> ModelDownloadState.RUNNING
                DownloadManager.STATUS_PAUSED -> ModelDownloadState.PAUSED
                DownloadManager.STATUS_SUCCESSFUL -> ModelDownloadState.VERIFYING
                else -> ModelDownloadState.FAILED
            }
            return ModelDownloadStatus(pack.id, id, state, downloaded, total,
                when (state) {
                    ModelDownloadState.VERIFYING -> "Download complete; SHA-256 verification is required"
                    ModelDownloadState.FAILED -> "Download failed; inspect Android download status"
                    else -> ""
                })
        }
    }

    @Synchronized
    fun verifyAndInstall(pack: ModelPack): File {
        validate(pack)
        val target = targetFile(pack)
        require(target.isFile) { "Model file has not been downloaded." }
        if (pack.expectedBytes > 0L) {
            require(target.length() == pack.expectedBytes) {
                "Model file size mismatch: expected ${pack.expectedBytes}, got ${target.length()}."
            }
        }
        val actual = sha256(target)
        require(actual.equals(pack.expectedSha256, ignoreCase = true)) {
            target.delete()
            "Model SHA-256 mismatch. The incomplete or modified file was deleted."
        }
        return target
    }

    fun installedFile(pack: ModelPack): File? {
        val file = targetFile(pack)
        return if (file.isFile && (pack.expectedBytes <= 0L || file.length() == pack.expectedBytes) &&
            sha256(file).equals(pack.expectedSha256, ignoreCase = true)
        ) file else null
    }

    fun remove(pack: ModelPack) {
        val id = preferences.getLong(key(pack.id), -1L)
        if (id >= 0L) {
            runCatching { downloadManager.remove(id) }
        }
        targetFile(pack).delete()
        preferences.edit().remove(key(pack.id)).apply()
    }

    private fun validate(pack: ModelPack) {
        require(pack.id.matches(Regex("[a-zA-Z0-9._-]{1,80}"))) { "Invalid model ID." }
        require(pack.version.isNotBlank()) { "Model version is required." }
        require(pack.fileName.matches(Regex("[a-zA-Z0-9._-]{1,160}"))) { "Unsafe model filename." }
        val uri = Uri.parse(pack.downloadUrl)
        require(uri.scheme == "https" && !uri.host.isNullOrBlank()) {
            "Model downloads must use HTTPS."
        }
        require(pack.expectedBytes == -1L || pack.expectedBytes > 0L) { "Expected model size must be positive or -1 when the source does not publish an exact byte count." }
        require(pack.expectedSha256.matches(Regex("[a-fA-F0-9]{64}"))) {
            "A valid SHA-256 digest is required."
        }
    }

    private fun targetFile(pack: ModelPack): File {
        val file = File(modelDirectory(), pack.fileName)
        require(file.canonicalFile.parentFile == modelDirectory().canonicalFile) {
            "Model path escapes the private model directory."
        }
        return file
    }

    private fun key(id: String) = "download_id_$id"

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        FileInputStream(file).use { input ->
            val buffer = ByteArray(1024 * 1024)
            while (true) {
                val read = input.read(buffer)
                if (read < 0) break
                digest.update(buffer, 0, read)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }

    private fun Cursor.getIntColumn(name: String): Int = getInt(getColumnIndexOrThrow(name))
    private fun Cursor.getLongColumn(name: String): Long = getLong(getColumnIndexOrThrow(name))
}
