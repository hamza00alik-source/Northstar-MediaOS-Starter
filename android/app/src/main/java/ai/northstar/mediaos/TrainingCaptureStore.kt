package ai.northstar.mediaos

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

/**
 * Local-first feedback and training-candidate journal.
 *
 * Production results are captured as metadata from day one. They are NOT
 * training data by default. A candidate becomes exportable only after an
 * explicit eligibility decision and human review with provenance recorded.
 * Raw customer media is intentionally not copied into this database.
 */
data class ProductionFeedback(
    val jobId: String,
    val taskType: String,
    val modelId: String,
    val modelVersion: String,
    val inputSha256: String?,
    val outputSha256: String?,
    val technicalQa: String,
    val humanRating: Int?,
    val humanFeedback: String?,
    val sourceType: String,
    val createdAtEpochMs: Long = System.currentTimeMillis()
)

data class TrainingCandidate(
    val jobId: String,
    val taskType: String,
    val modelId: String,
    val modelVersion: String,
    val inputSha256: String?,
    val outputSha256: String?,
    val humanRating: Int?,
    val sourceType: String,
    val rightsReference: String,
    val approvedAtEpochMs: Long
)

class TrainingCaptureStore(context: Context) :
    SQLiteOpenHelper(context.applicationContext, DATABASE_NAME, null, DATABASE_VERSION) {

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE production_feedback (
                job_id TEXT PRIMARY KEY NOT NULL,
                task_type TEXT NOT NULL,
                model_id TEXT NOT NULL,
                model_version TEXT NOT NULL,
                input_sha256 TEXT,
                output_sha256 TEXT,
                technical_qa TEXT NOT NULL,
                human_rating INTEGER,
                human_feedback TEXT,
                source_type TEXT NOT NULL,
                training_eligible INTEGER NOT NULL DEFAULT 0,
                rights_reference TEXT,
                review_status TEXT NOT NULL DEFAULT 'unreviewed',
                created_at_ms INTEGER NOT NULL,
                approved_at_ms INTEGER
            )
            """.trimIndent()
        )
        db.execSQL("CREATE INDEX idx_feedback_task ON production_feedback(task_type)")
        db.execSQL("CREATE INDEX idx_feedback_training ON production_feedback(training_eligible, review_status)")
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        // Additive migrations only. Never drop user production history.
        if (oldVersion < 2) {
            db.execSQL("ALTER TABLE production_feedback ADD COLUMN rights_reference TEXT")
        }
    }

    @Synchronized
    fun record(result: ProductionFeedback) {
        require(result.jobId.isNotBlank() && result.jobId.length <= 160)
        require(result.taskType.isNotBlank() && result.taskType.length <= 80)
        require(result.modelId.isNotBlank() && result.modelId.length <= 120)
        require(result.modelVersion.isNotBlank() && result.modelVersion.length <= 120)
        require(result.humanRating == null || result.humanRating in 1..5)
        require(result.inputSha256 == null || result.inputSha256.matches(SHA256))
        require(result.outputSha256 == null || result.outputSha256.matches(SHA256))

        val values = ContentValues().apply {
            put("job_id", result.jobId)
            put("task_type", result.taskType)
            put("model_id", result.modelId)
            put("model_version", result.modelVersion)
            put("input_sha256", result.inputSha256)
            put("output_sha256", result.outputSha256)
            put("technical_qa", result.technicalQa)
            if (result.humanRating != null) put("human_rating", result.humanRating)
            put("human_feedback", result.humanFeedback)
            put("source_type", result.sourceType)
            put("training_eligible", 0)
            put("review_status", "unreviewed")
            put("created_at_ms", result.createdAtEpochMs)
        }
        writableDatabase.insertWithOnConflict(
            "production_feedback", null, values, SQLiteDatabase.CONFLICT_REPLACE
        )
    }

    /**
     * Explicitly approve one result for training. The caller must supply a
     * verifiable rights/provenance reference; an empty reference is rejected.
     */
    @Synchronized
    fun approveForTraining(jobId: String, rightsReference: String) {
        require(jobId.isNotBlank())
        require(rightsReference.isNotBlank() && rightsReference.length <= 2048) {
            "Training approval requires a rights/provenance reference."
        }
        val values = ContentValues().apply {
            put("training_eligible", 1)
            put("rights_reference", rightsReference)
            put("review_status", "human_approved")
            put("approved_at_ms", System.currentTimeMillis())
        }
        val updated = writableDatabase.update(
            "production_feedback", values, "job_id = ?", arrayOf(jobId)
        )
        check(updated == 1) { "Production result not found." }
    }

    @Synchronized
    fun revokeTrainingApproval(jobId: String) {
        val values = ContentValues().apply {
            put("training_eligible", 0)
            put("review_status", "approval_revoked")
            putNull("approved_at_ms")
        }
        writableDatabase.update("production_feedback", values, "job_id = ?", arrayOf(jobId))
    }

    @Synchronized
    fun approvedCandidates(limit: Int = 500): List<TrainingCandidate> {
        require(limit in 1..5000)
        val result = mutableListOf<TrainingCandidate>()
        readableDatabase.query(
            "production_feedback",
            arrayOf(
                "job_id", "task_type", "model_id", "model_version",
                "input_sha256", "output_sha256", "human_rating",
                "source_type", "rights_reference", "approved_at_ms"
            ),
            "training_eligible = 1 AND review_status = 'human_approved' AND rights_reference IS NOT NULL",
            null, null, null, "approved_at_ms ASC", limit.toString()
        ).use { cursor ->
            while (cursor.moveToNext()) {
                result += TrainingCandidate(
                    jobId = cursor.getString(0),
                    taskType = cursor.getString(1),
                    modelId = cursor.getString(2),
                    modelVersion = cursor.getString(3),
                    inputSha256 = cursor.getString(4),
                    outputSha256 = cursor.getString(5),
                    humanRating = if (cursor.isNull(6)) null else cursor.getInt(6),
                    sourceType = cursor.getString(7),
                    rightsReference = cursor.getString(8),
                    approvedAtEpochMs = cursor.getLong(9)
                )
            }
        }
        return result
    }

    companion object {
        private const val DATABASE_NAME = "northstar_training_capture.db"
        private const val DATABASE_VERSION = 2
        private val SHA256 = Regex("[a-fA-F0-9]{64}")
    }
}
