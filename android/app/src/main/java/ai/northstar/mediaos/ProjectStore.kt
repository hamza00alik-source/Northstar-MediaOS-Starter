package ai.northstar.mediaos

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import android.provider.OpenableColumns
import java.io.File
import java.security.MessageDigest
import java.util.UUID

data class MediaProject(
    val id: String,
    val title: String,
    val brand: String,
    val brief: String,
    val aspectRatio: String,
    val createdAt: Long,
)

data class LocalTextDeliverable(
    val id: String,
    val projectId: String,
    val title: String,
    val path: String,
    val sha256: String,
    val bytes: Long,
    val createdAt: Long,
)

data class LocalMediaAsset(
    val id: String,
    val projectId: String,
    val fileName: String,
    val mimeType: String,
    val mediaType: String,
    val path: String,
    val sha256: String,
    val bytes: Long,
    val importedAt: Long,
)

class ProjectStore(private val context: Context) :
    SQLiteOpenHelper(context, "northstar-projects.db", null, 3) {

    override fun onConfigure(db: SQLiteDatabase) {
        super.onConfigure(db)
        db.setForeignKeyConstraintsEnabled(true)
    }

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """CREATE TABLE projects (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                brand TEXT NOT NULL,
                brief TEXT NOT NULL,
                aspect_ratio TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )""".trimIndent()
        )
        createAssetsTable(db)
        createDeliverablesTable(db)
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        if (oldVersion < 2) createAssetsTable(db)
        if (oldVersion < 3) createDeliverablesTable(db)
    }

    private fun createAssetsTable(db: SQLiteDatabase) {
        db.execSQL(
            """CREATE TABLE IF NOT EXISTS assets (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                file_name TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                media_type TEXT NOT NULL,
                file_path TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                bytes INTEGER NOT NULL,
                imported_at INTEGER NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
            )""".trimIndent()
        )
        db.execSQL("CREATE INDEX IF NOT EXISTS assets_project_time ON assets(project_id, imported_at)")
    }

    private fun createDeliverablesTable(db: SQLiteDatabase) {
        db.execSQL(
            """CREATE TABLE IF NOT EXISTS deliverables (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                title TEXT NOT NULL,
                file_path TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                bytes INTEGER NOT NULL,
                created_at INTEGER NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
            )""".trimIndent()
        )
        db.execSQL("CREATE INDEX IF NOT EXISTS deliverables_project_time ON deliverables(project_id, created_at)")
    }

    fun saveTextDeliverable(projectId: String, title: String, text: String): LocalTextDeliverable {
        require(list().any { it.id == projectId }) { "Project not found" }
        require(text.isNotBlank()) { "Cannot save an empty deliverable" }
        val id = UUID.randomUUID().toString()
        val bytes = text.toByteArray(Charsets.UTF_8)
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
        val sha = digest.joinToString("") { "%02x".format(it) }
        val folder = File(context.filesDir, "projects/$projectId/deliverables").apply { mkdirs() }
        val target = File(folder, "$id.txt")
        target.writeBytes(bytes)
        val created = System.currentTimeMillis()
        val item = LocalTextDeliverable(id, projectId, title, target.absolutePath, sha, bytes.size.toLong(), created)
        val values = ContentValues().apply {
            put("id", item.id); put("project_id", item.projectId); put("title", item.title)
            put("file_path", item.path); put("sha256", item.sha256); put("bytes", item.bytes)
            put("created_at", item.createdAt)
        }
        writableDatabase.insertOrThrow("deliverables", null, values)
        return item
    }

    fun listDeliverables(projectId: String): List<LocalTextDeliverable> {
        val items = mutableListOf<LocalTextDeliverable>()
        readableDatabase.rawQuery(
            "SELECT id,project_id,title,file_path,sha256,bytes,created_at FROM deliverables " +
                "WHERE project_id=? ORDER BY created_at DESC",
            arrayOf(projectId)
        ).use {
            while (it.moveToNext()) {
                val path = it.getString(3)
                if (!File(path).isFile) continue
                items += LocalTextDeliverable(it.getString(0), it.getString(1), it.getString(2),
                    path, it.getString(4), it.getLong(5), it.getLong(6))
            }
        }
        return items
    }

    fun create(title: String, brand: String, brief: String, aspectRatio: String): MediaProject {
        require(title.isNotBlank()) { "Project title is required" }
        require(aspectRatio in setOf("16:9", "9:16", "1:1", "4:3", "3:4")) { "Unsupported aspect ratio" }
        val project = MediaProject(
            UUID.randomUUID().toString(), title.trim(), brand.trim(), brief.trim(),
            aspectRatio, System.currentTimeMillis()
        )
        val values = ContentValues().apply {
            put("id", project.id); put("title", project.title); put("brand", project.brand)
            put("brief", project.brief); put("aspect_ratio", project.aspectRatio)
            put("created_at", project.createdAt)
        }
        writableDatabase.insertOrThrow("projects", null, values)
        return project
    }

    fun updateProject(
        projectId: String,
        title: String,
        brand: String,
        brief: String,
        aspectRatio: String,
    ) {
        require(title.isNotBlank()) { "Project title is required" }
        require(aspectRatio in setOf("16:9", "9:16", "1:1", "4:3", "3:4")) { "Unsupported aspect ratio" }
        val values = ContentValues().apply {
            put("title", title.trim())
            put("brand", brand.trim())
            put("brief", brief.trim())
            put("aspect_ratio", aspectRatio)
        }
        check(writableDatabase.update("projects", values, "id=?", arrayOf(projectId)) == 1) {
            "Project not found"
        }
    }

    fun deleteProject(projectId: String) {
        val exists = list().any { it.id == projectId }
        require(exists) { "Project not found" }
        val assets = File(context.filesDir, "assets/$projectId")
        val deliverables = File(context.filesDir, "projects/$projectId")
        writableDatabase.delete("projects", "id=?", arrayOf(projectId))
        assets.deleteRecursively()
        deliverables.deleteRecursively()
    }

    fun list(): List<MediaProject> {
        val projects = mutableListOf<MediaProject>()
        readableDatabase.rawQuery(
            "SELECT id,title,brand,brief,aspect_ratio,created_at FROM projects ORDER BY created_at DESC",
            null
        ).use {
            while (it.moveToNext()) {
                projects += MediaProject(it.getString(0), it.getString(1), it.getString(2),
                    it.getString(3), it.getString(4), it.getLong(5))
            }
        }
        return projects
    }

    fun importAsset(projectId: String, uri: Uri): LocalMediaAsset {
        require(list().any { it.id == projectId }) { "Project not found" }
        val name = context.contentResolver.query(
            uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null
        )?.use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
            ?: "asset-${System.currentTimeMillis()}"
        val mime = context.contentResolver.getType(uri) ?: "application/octet-stream"
        val mediaType = when {
            mime.startsWith("image/") -> "image"
            mime.startsWith("video/") -> "video"
            mime.startsWith("audio/") -> "audio"
            else -> "other"
        }
        val folder = File(context.filesDir, "assets/$projectId").apply { mkdirs() }
        val target = File(folder, "${UUID.randomUUID()}-${File(name).name}")
        val digest = MessageDigest.getInstance("SHA-256")
        var byteCount = 0L
        context.contentResolver.openInputStream(uri).use { input ->
            val source = requireNotNull(input) { "Cannot open selected asset" }
            target.outputStream().buffered().use { output ->
                val buffer = ByteArray(1024 * 1024)
                while (true) {
                    val read = source.read(buffer)
                    if (read < 0) break
                    output.write(buffer, 0, read)
                    digest.update(buffer, 0, read)
                    byteCount += read
                }
            }
        }
        require(byteCount > 0) { "Selected asset is empty" }
        val id = UUID.randomUUID().toString()
        val sha = digest.digest().joinToString("") { "%02x".format(it) }
        val asset = LocalMediaAsset(id, projectId, name, mime, mediaType,
            target.absolutePath, sha, byteCount, System.currentTimeMillis())
        val values = ContentValues().apply {
            put("id", asset.id); put("project_id", asset.projectId); put("file_name", asset.fileName)
            put("mime_type", asset.mimeType); put("media_type", asset.mediaType)
            put("file_path", asset.path); put("sha256", asset.sha256); put("bytes", asset.bytes)
            put("imported_at", asset.importedAt)
        }
        writableDatabase.insertOrThrow("assets", null, values)
        return asset
    }

    fun listAssets(projectId: String): List<LocalMediaAsset> {
        val assets = mutableListOf<LocalMediaAsset>()
        readableDatabase.rawQuery(
            "SELECT id,project_id,file_name,mime_type,media_type,file_path,sha256,bytes,imported_at " +
                "FROM assets WHERE project_id=? ORDER BY imported_at DESC",
            arrayOf(projectId)
        ).use {
            while (it.moveToNext()) {
                val path = it.getString(5)
                if (!File(path).isFile) continue
                assets += LocalMediaAsset(it.getString(0), it.getString(1), it.getString(2),
                    it.getString(3), it.getString(4), path, it.getString(6), it.getLong(7), it.getLong(8))
            }
        }
        return assets
    }

    fun importGeneratedAsset(projectId: String, source: File, mediaType: String, mimeType: String): LocalMediaAsset {
        require(list().any { it.id == projectId }) { "Project not found" }
        require(source.isFile && source.length() > 0L) { "Generated media file is missing or empty" }
        require(mediaType in setOf("video", "image", "audio")) { "Unsupported generated media type" }
        val folder = File(context.filesDir, "assets/$projectId").apply { mkdirs() }
        val target = File(folder, "${UUID.randomUUID()}-${source.name}")
        val digest = MessageDigest.getInstance("SHA-256")
        var byteCount = 0L
        source.inputStream().buffered().use { input ->
            target.outputStream().buffered().use { output ->
                val buffer = ByteArray(1024 * 1024)
                while (true) {
                    val read = input.read(buffer)
                    if (read < 0) break
                    output.write(buffer, 0, read)
                    digest.update(buffer, 0, read)
                    byteCount += read
                }
            }
        }
        val sha = digest.digest().joinToString("") { "%02x".format(it) }
        val asset = LocalMediaAsset(
            UUID.randomUUID().toString(), projectId, source.name, mimeType, mediaType,
            target.absolutePath, sha, byteCount, System.currentTimeMillis()
        )
        val values = ContentValues().apply {
            put("id", asset.id); put("project_id", asset.projectId); put("file_name", asset.fileName)
            put("mime_type", asset.mimeType); put("media_type", asset.mediaType)
            put("file_path", asset.path); put("sha256", asset.sha256); put("bytes", asset.bytes)
            put("imported_at", asset.importedAt)
        }
        writableDatabase.insertOrThrow("assets", null, values)
        return asset
    }
}
