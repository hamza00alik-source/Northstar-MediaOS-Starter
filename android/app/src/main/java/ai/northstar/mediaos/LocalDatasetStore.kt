package ai.northstar.mediaos

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import android.provider.OpenableColumns
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import java.util.UUID

data class LocalDatasetSource(
    val id: Long,
    val fileName: String,
    val modality: String,
    val sourceName: String,
    val licenseId: String,
    val path: String,
    val sha256: String,
    val bytes: Long,
    val trainingRightsGranted: Boolean,
    val importedAt: Long,
)

/** Local-only dataset intake. Imported sources are never trainable by default. */
class LocalDatasetStore(private val context: Context) :
    SQLiteOpenHelper(context, "northstar-datasets.db", null, 1) {

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """CREATE TABLE sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_name TEXT NOT NULL,
                modality TEXT NOT NULL,
                source_name TEXT NOT NULL,
                license_id TEXT NOT NULL,
                file_path TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                bytes INTEGER NOT NULL,
                training_rights INTEGER NOT NULL DEFAULT 0,
                imported_at INTEGER NOT NULL
            )""".trimIndent()
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) = Unit

    fun importSource(uri: Uri, modality: String, sourceName: String, licenseId: String): LocalDatasetSource {
        require(modality in setOf("text", "image", "video", "audio", "motion")) { "Unsupported dataset modality" }
        require(sourceName.isNotBlank()) { "Dataset source name is required" }
        require(licenseId.isNotBlank()) { "License identifier is required" }
        val name = context.contentResolver.query(
            uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null
        )?.use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
            ?: "dataset-${System.currentTimeMillis()}"
        val folder = File(context.filesDir, "datasets/$modality").apply { mkdirs() }
        val target = File(folder, "${UUID.randomUUID()}-${File(name).name}")
        val digest = MessageDigest.getInstance("SHA-256")
        var size = 0L
        context.contentResolver.openInputStream(uri).use { input ->
            val source = requireNotNull(input) { "Cannot open dataset file" }
            target.outputStream().buffered().use { output ->
                val buffer = ByteArray(1024 * 1024)
                while (true) {
                    val count = source.read(buffer)
                    if (count < 0) break
                    output.write(buffer, 0, count)
                    digest.update(buffer, 0, count)
                    size += count
                }
            }
        }
        require(size > 0) { "Dataset file is empty" }
        val hash = digest.digest().joinToString("") { "%02x".format(it) }
        val now = System.currentTimeMillis()
        val values = ContentValues().apply {
            put("file_name", name); put("modality", modality); put("source_name", sourceName.trim())
            put("license_id", licenseId.trim()); put("file_path", target.absolutePath)
            put("sha256", hash); put("bytes", size); put("training_rights", 0); put("imported_at", now)
        }
        val id = writableDatabase.insertOrThrow("sources", null, values)
        return LocalDatasetSource(id, name, modality, sourceName.trim(), licenseId.trim(),
            target.absolutePath, hash, size, false, now)
    }

    fun setTrainingRights(id: Long, granted: Boolean) {
        val values = ContentValues().apply { put("training_rights", if (granted) 1 else 0) }
        check(writableDatabase.update("sources", values, "id=?", arrayOf(id.toString())) == 1) {
            "Dataset source not found"
        }
    }

    fun list(): List<LocalDatasetSource> {
        val items = mutableListOf<LocalDatasetSource>()
        readableDatabase.rawQuery(
            "SELECT id,file_name,modality,source_name,license_id,file_path,sha256,bytes,training_rights,imported_at " +
                "FROM sources ORDER BY imported_at DESC",
            null
        ).use {
            while (it.moveToNext()) {
                val path = it.getString(5)
                if (!File(path).isFile) continue
                items += LocalDatasetSource(it.getLong(0), it.getString(1), it.getString(2),
                    it.getString(3), it.getString(4), path, it.getString(6), it.getLong(7),
                    it.getInt(8) == 1, it.getLong(9))
            }
        }
        return items
    }

    fun exportManifest(): String {
        val array = org.json.JSONArray()
        list().forEach { item ->
            array.put(JSONObject().apply {
                put("id", item.id); put("file_name", item.fileName); put("modality", item.modality)
                put("source_name", item.sourceName); put("license_id", item.licenseId)
                put("file_path", item.path); put("sha256", item.sha256); put("bytes", item.bytes)
                put("training_rights_granted", item.trainingRightsGranted); put("imported_at", item.importedAt)
            })
        }
        return JSONObject().put("schema_version", 1).put("datasets", array).toString(2)
    }
}
