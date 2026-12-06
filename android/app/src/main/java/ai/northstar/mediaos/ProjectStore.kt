package ai.northstar.mediaos

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import java.util.UUID

data class MediaProject(
    val id: String,
    val title: String,
    val brand: String,
    val brief: String,
    val aspectRatio: String,
    val createdAt: Long,
)

class ProjectStore(context: Context) : SQLiteOpenHelper(context, "northstar-projects.db", null, 1) {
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
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        // Preserve project data. Future schema changes use explicit migrations.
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
}
