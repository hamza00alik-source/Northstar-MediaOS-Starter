package ai.northstar.mediaos

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import org.json.JSONObject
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
    private val allowed = setOf("gguf", "tflite", "litertlm", "pte", "onnx")

    fun importModel(uri: Uri): LocalModel {
        val name = queryName(uri) ?: "model-${System.currentTimeMillis()}.bin"
        val ext = name.substringAfterLast('.', "").lowercase()
        require(ext in allowed) { "Unsupported model format .$ext. Supported: ${allowed.joinToString()}" }

        val target = File(root, "${System.currentTimeMillis()}-$name")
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
        val model = LocalModel(
            id = sha.take(16), fileName = name, format = ext, bytes = count,
            sha256 = sha, importedAt = System.currentTimeMillis(), path = target.absolutePath
        )
        File(root, "${model.id}.json").writeText(JSONObject().apply {
            put("id", model.id); put("fileName", model.fileName); put("format", model.format)
            put("bytes", model.bytes); put("sha256", model.sha256); put("importedAt", model.importedAt)
            put("path", model.path)
        }.toString())
        return model
    }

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

    private fun queryName(uri: Uri): String? =
        context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
            ?.use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
}
