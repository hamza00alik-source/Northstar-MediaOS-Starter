package ai.northstar.mediaos

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

data class TrainingTextExample(
    val prompt: String,
    val outputPath: String,
    val sourceGroupId: String,
    val rating: Int,
)

data class CapturedResult(
    val id: Long,
    val task: String,
    val modelId: String,
    val rating: Int?,
    val trainingRightsGranted: Boolean,
    val trainingEligible: Boolean,
)

class LocalLearningStore(context: Context) :
    SQLiteOpenHelper(context, "northstar-learning.db", null, 1) {

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """CREATE TABLE results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task TEXT NOT NULL,
                model_id TEXT NOT NULL,
                model_revision TEXT NOT NULL,
                prompt TEXT NOT NULL,
                input_sha256 TEXT NOT NULL,
                output_sha256 TEXT NOT NULL,
                output_path TEXT NOT NULL,
                source_group_id TEXT NOT NULL,
                license_id TEXT NOT NULL,
                training_rights INTEGER NOT NULL DEFAULT 0,
                human_reviewed INTEGER NOT NULL DEFAULT 0,
                rating INTEGER,
                created_at INTEGER NOT NULL
            )""".trimIndent()
        )
        db.execSQL("CREATE INDEX results_task_time ON results(task, created_at)")
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        // Schema migrations are explicit. Never discard a user's learning history.
    }

    /** Called by every local model adapter after it has written a real output file. */
    fun captureGeneratedResult(
        task: String,
        modelId: String,
        modelRevision: String,
        prompt: String,
        inputSha256: String,
        outputPath: String,
        sourceGroupId: String,
        licenseId: String,
    ): Long {
        val output = File(outputPath)
        require(output.isFile) { "Output file does not exist" }
        val values = ContentValues().apply {
            put("task", task); put("model_id", modelId); put("model_revision", modelRevision)
            put("prompt", prompt); put("input_sha256", inputSha256)
            put("output_sha256", sha256(output)); put("output_path", output.absolutePath)
            put("source_group_id", sourceGroupId); put("license_id", licenseId)
            put("created_at", System.currentTimeMillis())
        }
        return writableDatabase.insertOrThrow("results", null, values)
    }

    fun setTrainingRights(id: Long, granted: Boolean) {
        val values = ContentValues().apply { put("training_rights", if (granted) 1 else 0) }
        check(writableDatabase.update("results", values, "id=?", arrayOf(id.toString())) == 1) {
            "Result not found"
        }
    }

    /** A sample is trainable only after positive human review AND explicit rights. */
    fun reviewResult(id: Long, rating: Int, trainingRightsGranted: Boolean) {
        require(rating in 1..5) { "Rating must be 1..5" }
        val values = ContentValues().apply {
            put("human_reviewed", 1); put("rating", rating)
            put("training_rights", if (trainingRightsGranted) 1 else 0)
        }
        check(writableDatabase.update("results", values, "id=?", arrayOf(id.toString())) == 1) {
            "Result not found"
        }
    }

    fun eligibleCount(task: String? = null): Int {
        val where = if (task == null) "human_reviewed=1 AND training_rights=1 AND rating>=4"
                    else "task=? AND human_reviewed=1 AND training_rights=1 AND rating>=4"
        val args = if (task == null) null else arrayOf(task)
        readableDatabase.rawQuery("SELECT COUNT(*) FROM results WHERE $where", args).use {
            return if (it.moveToFirst()) it.getInt(0) else 0
        }
    }

    data class TrainingExportReport(
        val train: Int, val validation: Int, val test: Int,
        val preference: Int, val ready: Boolean, val directory: String
    )

    /**
     * Builds source-disjoint positive training splits and a preference file.
     * Positive examples (rating >= 4) are supervised targets; lower-rated
     * reviewed examples are retained as rejected preferences, never discarded.
     */
    fun exportTrainingSnapshot(directory: File): TrainingExportReport {
        directory.mkdirs()
        val files = mapOf(
            "train" to File(directory, "train.jsonl"),
            "validation" to File(directory, "validation.jsonl"),
            "test" to File(directory, "test.jsonl"),
        )
        val counts = mutableMapOf("train" to 0, "validation" to 0, "test" to 0)
        val writers = files.mapValues { it.value.bufferedWriter() }
        val preferenceFile = File(directory, "preference.jsonl")
        val preferenceWriter = preferenceFile.bufferedWriter()
        var preferenceCount = 0
        val rows = readableDatabase.rawQuery(
            "SELECT id,task,model_id,model_revision,prompt,input_sha256,output_sha256,output_path,source_group_id,license_id,rating " +
                "FROM results WHERE human_reviewed=1 AND training_rights=1 AND rating IS NOT NULL ORDER BY task,created_at,id",
            null
        )
        try {
            rows.use {
                while (it.moveToNext()) {
                    val group = it.getString(8)
                    val rating = it.getInt(10)
                    val preferred = rating >= 4
                    val base = JSONObject().apply {
                        put("id", it.getLong(0)); put("task", it.getString(1)); put("model_id", it.getString(2))
                        put("model_revision", it.getString(3)); put("prompt", it.getString(4))
                        put("input_sha256", it.getString(5)); put("output_sha256", it.getString(6))
                        put("output_path", it.getString(7)); put("source_group_id", group)
                        put("license_id", it.getString(9)); put("rating", rating)
                        put("preferred", preferred)
                    }
                    preferenceWriter.append(base.toString()).append('\\n')
                    preferenceCount++
                    if (!preferred) continue

                    // Stable assignment keeps every output from the same
                    // project/source group in one split.
                    val bucket = (group.hashCode() and 0x7fffffff) % 100
                    val split = when {
                        bucket < 80 -> "train"
                        bucket < 90 -> "validation"
                        else -> "test"
                    }
                    base.put("split", split)
                    writers.getValue(split).append(base.toString()).append('\\n')
                    counts[split] = counts.getValue(split) + 1
                }
            }
        } finally {
            writers.values.forEach { it.close() }
            preferenceWriter.close()
        }
        val train = counts.getValue("train")
        val validation = counts.getValue("validation")
        val test = counts.getValue("test")
        return TrainingExportReport(train, validation, test, preferenceCount,
            train >= 20 && validation >= 5 && test >= 5, directory.absolutePath)
    }

    fun trainingExamples(): List<TrainingTextExample> {
        val examples = mutableListOf<TrainingTextExample>()
        readableDatabase.rawQuery(
            "SELECT prompt,output_path,source_group_id,rating FROM results " +
                "WHERE human_reviewed=1 AND training_rights=1 AND rating IS NOT NULL ORDER BY created_at",
            null
        ).use {
            while (it.moveToNext()) {
                examples += TrainingTextExample(it.getString(0), it.getString(1), it.getString(2), it.getInt(3))
            }
        }
        return examples
    }

    fun recent(limit: Int = 20): List<CapturedResult> {
        val result = mutableListOf<CapturedResult>()
        readableDatabase.rawQuery(
            "SELECT id,task,model_id,rating,training_rights FROM results ORDER BY created_at DESC LIMIT ?",
            arrayOf(limit.coerceIn(1, 100).toString())
        ).use {
            while (it.moveToNext()) {
                val rating = if (it.isNull(3)) null else it.getInt(3)
                val rights = it.getInt(4) == 1
                result += CapturedResult(it.getLong(0), it.getString(1), it.getString(2),
                    rating, rights, rating != null && rating >= 4 && rights)
            }
        }
        return result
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
