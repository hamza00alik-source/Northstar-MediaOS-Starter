package ai.northstar.mediaos

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import org.json.JSONObject
import org.apache.commons.compress.compressors.bzip2.BZip2CompressorInputStream
import org.apache.commons.compress.archivers.tar.TarArchiveInputStream
import java.io.BufferedInputStream
import java.io.File
import java.security.MessageDigest

data class LocalModel(
    val id: String,
    val fileName: String,
    val format: String,
    val bytes: Long,
    val sha256: String,
    val importedAt: Long,
    val path: String,
)

class LocalModelStore(private val context: Context) {
    private val root = File(context.filesDir, "models").apply { mkdirs() }
    private val allowed = setOf("gguf", "tflite", "litertlm", "pte", "onnx", "bin", "tar.bz2")

    fun importModel(uri: Uri): LocalModel {
        val name = queryName(uri) ?: "model-" + System.currentTimeMillis() + ".bin"
        val ext = fileFormat(name)
        require(ext in allowed) { "Unsupported model format .$ext. Supported: " + allowed.joinToString() }

        val target = File(root, System.currentTimeMillis().toString() + "-" + name)
        val digest = MessageDigest.getInstance("SHA-256")
        var count = 0L
        context.contentResolver.openInputStream(uri).use { input ->
            requireNotNull(input) { "Cannot open selected model file" }
            target.outputStream().buffered().use { output ->
                val buffer = ByteArray(1024 * 1024)
                while (true) {
                    val read = input.read(buffer)
                    if (read < 0) break
                    count += read
                    digest.update(buffer, 0, read)
                    output.write(buffer, 0, read)
                }
            }
        }
        require(count > 0) { "Selected model file is empty" }
        val sha = digest.digest().joinToString("") { "%02x".format(it) }
        val model = LocalModel(sha.take(16), name, ext, count, sha, System.currentTimeMillis(), target.absolutePath)
        writeManifest(model)
        return model
    }

    fun importDownloadedModel(source: File, fileName: String, expectedSha256: String): LocalModel {
        require(source.isFile && source.length() > 0) { "Downloaded model file is missing or empty" }
        val digest = MessageDigest.getInstance("SHA-256")
        val target = File(root, System.currentTimeMillis().toString() + "-" + fileName)
        var count = 0L
        source.inputStream().buffered().use { input ->
            target.outputStream().buffered().use { output ->
                val buffer = ByteArray(1024 * 1024)
                while (true) {
                    val read = input.read(buffer)
                    if (read < 0) break
                    digest.update(buffer, 0, read)
                    output.write(buffer, 0, read)
                    count += read
                }
            }
        }
        val sha = digest.digest().joinToString("") { "%02x".format(it) }
        if (!sha.equals(expectedSha256, ignoreCase = true)) {
            target.delete()
            error("Installed model SHA-256 mismatch")
        }
        val format = fileFormat(fileName)
        require(format in allowed) { "Unsupported model format .$format" }
        if (format == "tar.bz2") {
            try {
                extractTarBz2(target, File(root, "packages/" + sha.take(16)))
            } catch (error: Throwable) {
                target.delete()
                File(root, "packages/" + sha.take(16)).deleteRecursively()
                throw IllegalStateException("Model package extraction failed: " + error.message, error)
            }
        }
        val model = LocalModel(sha.take(16), fileName, format, count, sha, System.currentTimeMillis(), target.absolutePath)
        writeManifest(model)
        return model
    }

    fun packageDirectory(model: LocalModel): File =
        File(root, "packages/" + model.id)

    fun list(): List<LocalModel> = root.listFiles { file -> file.extension == "json" }
        ?.mapNotNull { file ->
            runCatching {
                val json = JSONObject(file.readText())
                val path = json.getString("path")
                if (!File(path).isFile) return@runCatching null
                LocalModel(json.getString("id"), json.getString("fileName"), json.getString("format"),
                    json.getLong("bytes"), json.getString("sha256"), json.getLong("importedAt"), path)
            }.getOrNull()
        }?.sortedByDescending { it.importedAt } ?: emptyList()

    private fun writeManifest(model: LocalModel) {
        File(root, model.id + ".json").writeText(JSONObject().apply {
            put("id", model.id); put("fileName", model.fileName); put("format", model.format)
            put("bytes", model.bytes); put("sha256", model.sha256); put("importedAt", model.importedAt)
            put("path", model.path)
        }.toString())
    }

    private fun fileFormat(name: String): String =
        if (name.lowercase().endsWith(".tar.bz2")) "tar.bz2" else name.substringAfterLast('.', "").lowercase()

    /** Extracts only regular files/directories and rejects traversal, absolute paths and links. */
    private fun extractTarBz2(archive: File, destination: File) {
        destination.deleteRecursively()
        require(destination.mkdirs() || destination.isDirectory) { "Cannot create model package directory" }
        val canonicalRoot = destination.canonicalFile
        TarArchiveInputStream(BZip2CompressorInputStream(BufferedInputStream(archive.inputStream()))).use { tar ->
            while (true) {
                val entry = tar.nextTarEntry ?: break
                require(!entry.isSymbolicLink && !entry.isLink) { "Links are not allowed in model archives" }
                val output = File(canonicalRoot, entry.name).canonicalFile
                require(output.path == canonicalRoot.path ||
                    output.path.startsWith(canonicalRoot.path + File.separator)) {
                    "Unsafe path in model archive"
                }
                if (entry.isDirectory) {
                    require(output.mkdirs() || output.isDirectory) { "Cannot create package folder" }
                } else if (entry.isFile) {
                    output.parentFile?.mkdirs()
                    output.outputStream().buffered().use { sink ->
                        var remaining = entry.size
                        val buffer = ByteArray(64 * 1024)
                        while (remaining > 0) {
                            val read = tar.read(buffer, 0, minOf(buffer.size.toLong(), remaining).toInt())
                            if (read < 0) error("Truncated model archive entry")
                            sink.write(buffer, 0, read)
                            remaining -= read
                        }
                    }
                }
            }
        }
        val files = destination.walkTopDown().filter { it.isFile }.toList()
        val requiredFiles = setOf(
            "voices.bin", "tokens.txt", "lexicon-us-en.txt", "lexicon-zh.txt",
            "phone-zh.fst", "date-zh.fst", "number-zh.fst"
        )
        require(files.any { it.name == "model.onnx" || it.name == "model.int8.onnx" } &&
            requiredFiles.all { required -> files.any { it.name == required } }) {
            "Kokoro package is missing its model, voice, token, lexicon or text-normalization files"
        }
        require(destination.walkTopDown().any { it.isDirectory && it.name == "espeak-ng-data" }) {
            "Kokoro package is missing eSpeak phonemizer data"
        }
    }

    private fun queryName(uri: Uri): String? =
        context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
            ?.use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
}
