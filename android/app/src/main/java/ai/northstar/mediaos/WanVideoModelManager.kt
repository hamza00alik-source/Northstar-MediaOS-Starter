package ai.northstar.mediaos

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import java.io.File
import java.io.FileOutputStream
import java.io.InterruptedIOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicBoolean

data class WanPackFile(
    val fileName: String,
    val url: String,
    val bytes: Long,
    val sha256: String,
)

class WanVideoModelManager(context: Context) {
    private val app = context.applicationContext
    private val root = File(app.filesDir, "models/wan2.1-t2v-1.3b-q4")
    private val staging = File(app.filesDir, "models/.wan2.1-t2v-1.3b-q4-staging")
    private val cancelled = AtomicBoolean(false)

    val files = listOf(
        WanPackFile(
            "Wan2.1-T2V-1.3B-Q4_K_S.gguf",
            "https://huggingface.co/off-grid-ai/Wan2.1-T2V-1.3B-GGUF/resolve/main/Wan2.1-T2V-1.3B-Q4_K_S.gguf",
            816_061_024L,
            "65181afff758fba25cf311399ccb0638a746f8e0e6533e07a84a5a23e0c12318"
        ),
        WanPackFile(
            "umt5-xxl-encoder-Q4_K_M.gguf",
            "https://huggingface.co/off-grid-ai/Video-Companions-GGUF/resolve/main/umt5-xxl-encoder-Q4_K_M.gguf",
            3_655_145_312L,
            "17cf97a5bbbc60a646d6105b832b6f657ce904a8a1ad970e4b59df0c67584a40"
        ),
        WanPackFile(
            "wan_2.1_vae.safetensors",
            "https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/vae/wan_2.1_vae.safetensors",
            253_815_318L,
            "2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b"
        )
    )

    val totalBytes: Long = files.sumOf { it.bytes }

    fun installed(): Boolean {
        val marker = File(root, ".verified-pack")
        if (!marker.isFile || marker.readText().trim() != "wan2.1-t2v-1.3b-q4-v1") return false
        return files.all { file -> File(root, file.fileName).let { it.isFile && it.length() == file.bytes } }
    }

    fun installedDirectory(): File {
        require(installed()) { "Wan2.1 model pack is not installed or is incomplete" }
        return root
    }

    fun cancelDownload() {
        cancelled.set(true)
    }

    fun download(onProgress: (String, Long, Long) -> Unit): File {
        cancelled.set(false)
        if (installed()) return root
        val connectivity = app.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val network = connectivity.activeNetwork
        val capabilities = network?.let(connectivity::getNetworkCapabilities)
        require(capabilities?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) == true) {
            "Wan2.1 is a 4.73 GB download. Connect to Wi-Fi before downloading."
        }
        staging.mkdirs()
        val verifiedFiles = files.filter { item ->
            val target = File(staging, item.fileName)
            if (!target.isFile || target.length() != item.bytes) return@filter false
            if (sha256(target) == item.sha256) true else {
                target.delete()
                false
            }
        }.map { it.fileName }.toSet()
        val remainingBytes = files.filterNot { it.fileName in verifiedFiles }.sumOf { item ->
            val partial = File(staging, item.fileName).length().coerceIn(0L, item.bytes)
            item.bytes - partial
        }
        val available = app.filesDir.usableSpace
        require(available >= remainingBytes + 512L * 1024L * 1024L) {
            "Wan2.1 needs about ${(remainingBytes + 512L * 1024L * 1024L) / (1024 * 1024)} MB more free storage to resume; only ${available / (1024 * 1024)} MB is available"
        }
        try {
            var completedBytes = 0L
            files.forEach { item ->
                checkCancelled()
                val target = File(staging, item.fileName)
                if (item.fileName in verifiedFiles) {
                    completedBytes += item.bytes
                    onProgress(item.fileName, completedBytes, totalBytes)
                    return@forEach
                }
                downloadResumable(item, target) { downloaded ->
                    onProgress(item.fileName, completedBytes + downloaded, totalBytes)
                }
                require(target.length() == item.bytes) { "Wrong file size for ${item.fileName}" }
                require(sha256(target) == item.sha256) { "SHA-256 verification failed for ${item.fileName}" }
                completedBytes += item.bytes
            }
            checkCancelled()
            File(staging, ".verified-pack").writeText("wan2.1-t2v-1.3b-q4-v1")
            val backup = File(root.parentFile, ".wan2.1-t2v-1.3b-q4-backup")
            backup.deleteRecursively()
            if (root.exists() && !root.renameTo(backup)) error("Could not safely replace the previous Wan model pack")
            if (!staging.renameTo(root)) {
                if (backup.exists()) backup.renameTo(root)
                error("Could not install the verified Wan model pack")
            }
            backup.deleteRecursively()
            return root
        } catch (failure: Throwable) {
            // Keep verified partial files so a later retry can resume without restarting.
            throw failure
        }
    }

    private fun downloadResumable(
        item: WanPackFile,
        target: File,
        progress: (Long) -> Unit,
    ) {
        var offset = if (target.isFile) target.length() else 0L
        if (offset > item.bytes) {
            target.delete()
            offset = 0L
        }
        var connection: HttpURLConnection? = null
        try {
            checkCancelled()
            connection = URL(item.url).openConnection() as HttpURLConnection
            connection.connectTimeout = 30_000
            connection.readTimeout = 60_000
            connection.instanceFollowRedirects = true
            connection.setRequestProperty("User-Agent", "Northstar-MediaOS/0.2")
            if (offset > 0L) connection.setRequestProperty("Range", "bytes=$offset-")
            val code = connection.responseCode
            val append = offset > 0L && code == HttpURLConnection.HTTP_PARTIAL
            if (offset > 0L && !append) {
                target.delete()
                offset = 0L
            }
            require(code in 200..299) { "Model server returned HTTP $code for ${item.fileName}" }
            val expectedRemaining = item.bytes - offset
            val responseLength = connection.contentLengthLong
            if (responseLength > 0L) {
                require(responseLength == expectedRemaining || (!append && responseLength == item.bytes)) {
                    "Unexpected content length for ${item.fileName}"
                }
            }
            FileOutputStream(target, append).use { output ->
                connection.inputStream.use { input ->
                    val buffer = ByteArray(1024 * 1024)
                    var count = offset
                    while (true) {
                        checkCancelled()
                        val read = input.read(buffer)
                        if (read < 0) break
                        output.write(buffer, 0, read)
                        count += read
                        progress(count)
                        require(count <= item.bytes) { "Downloaded file exceeded expected size: ${item.fileName}" }
                    }
                    output.fd.sync()
                }
            }
            require(target.length() == item.bytes) { "Download ended early for ${item.fileName}" }
        } finally {
            connection?.disconnect()
        }
    }

    private fun checkCancelled() {
        if (cancelled.get() || Thread.currentThread().isInterrupted) {
            throw InterruptedIOException("Wan2.1 model download cancelled")
        }
    }

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().buffered().use { input ->
            val buffer = ByteArray(1024 * 1024)
            while (true) {
                val read = input.read(buffer)
                if (read < 0) break
                digest.update(buffer, 0, read)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }
}
