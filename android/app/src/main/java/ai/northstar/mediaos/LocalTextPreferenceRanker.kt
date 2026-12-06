package ai.northstar.mediaos

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.ln1p

data class RankerTrainingReport(
    val samples: Int,
    val trainSamples: Int,
    val validationSamples: Int,
    val validationAccuracy: Double,
    val majorityBaseline: Double,
    val promoted: Boolean,
    val message: String,
)

/**
 * First small Northstar model trained from actual, rights-cleared text results.
 * It learns a preference/quality score; it does NOT update Qwen's generative
 * weights. A candidate is promoted only when held-out accuracy beats baseline.
 */
class LocalTextPreferenceRanker(context: Context) {
    private val root = File(context.filesDir, "models").apply { mkdirs() }
    private val activeFile = File(root, "northstar-text-preference-ranker.json")
    private val candidateFile = File(root, "northstar-text-preference-ranker-candidate.json")

    fun train(examples: List<TrainingTextExample>): RankerTrainingReport {
        val usable = examples.mapNotNull { item ->
            if (item.rating == 3 || item.rating !in 1..5) return@mapNotNull null
            val output = runCatching { File(item.outputPath).takeIf { it.isFile }?.readText() }.getOrNull()
                ?: return@mapNotNull null
            val label = if (item.rating >= 4) 1.0 else 0.0
            Sample(item.sourceGroupId, features(item.prompt, output), label)
        }
        val groups = usable.groupBy { it.groupId }
        if (usable.size < 10 || usable.map { it.label }.distinct().size < 2 || groups.size < 5) {
            return RankerTrainingReport(usable.size, 0, 0, 0.0, 0.0, false,
                "Need at least 10 reviewed, rights-cleared results from 5 source groups, including both accepted and rejected ratings.")
        }

        val training = mutableListOf<Sample>()
        val validation = mutableListOf<Sample>()
        usable.forEach { sample ->
            val bucket = (sample.groupId.hashCode() and 0x7fffffff) % 5
            if (bucket == 0) validation += sample else training += sample
        }
        if (training.map { it.label }.distinct().size < 2 ||
            validation.map { it.label }.distinct().size < 2 || validation.size < 4) {
            return RankerTrainingReport(usable.size, training.size, validation.size, 0.0, 0.0, false,
                "Collect more balanced examples across different projects/prompts for a source-disjoint validation set.")
        }

        val weights = DoubleArray(FEATURE_COUNT + 1)
        val learningRate = 0.08
        repeat(500) {
            val gradient = DoubleArray(weights.size)
            training.forEach { sample ->
                val prediction = sigmoid(dot(weights, sample.features))
                val error = prediction - sample.label
                gradient[0] += error
                for (i in sample.features.indices) gradient[i + 1] += error * sample.features[i]
            }
            for (i in weights.indices) {
                val regularization = if (i == 0) 0.0 else 0.001 * weights[i]
                weights[i] -= learningRate * (gradient[i] / training.size + regularization)
            }
        }

        val correct = validation.count { (sigmoid(dot(weights, it.features)) >= 0.5) == (it.label >= 0.5) }
        val accuracy = correct.toDouble() / validation.size
        val positives = validation.count { it.label >= 0.5 }
        val baseline = maxOf(positives, validation.size - positives).toDouble() / validation.size
        val promoted = accuracy > baseline
        val json = JSONObject().apply {
            put("model_id", "northstar-text-preference-ranker")
            put("version", 1)
            put("feature_schema", "text-output-quality-v1")
            put("weights", JSONArray(weights.toList()))
            put("samples", usable.size)
            put("train_samples", training.size)
            put("validation_samples", validation.size)
            put("validation_accuracy", accuracy)
            put("majority_baseline", baseline)
            put("promoted", promoted)
            put("trained_at", System.currentTimeMillis())
        }
        candidateFile.writeText(json.toString())
        if (promoted) activeFile.writeText(json.toString())
        return RankerTrainingReport(usable.size, training.size, validation.size, accuracy, baseline,
            promoted, if (promoted) "Small preference model trained and promoted." else
                "Candidate retained; it did not beat the held-out majority baseline.")
    }

    fun score(prompt: String, output: String): Double? = runCatching {
        val json = JSONObject(activeFile.readText())
        val array = json.getJSONArray("weights")
        val weights = DoubleArray(array.length()) { array.getDouble(it) }
        sigmoid(dot(weights, features(prompt, output)))
    }.getOrNull()

    private data class Sample(val groupId: String, val features: DoubleArray, val label: Double)

    private fun features(prompt: String, output: String): DoubleArray {
        val words = WORD_REGEX.findAll(output.lowercase()).map { it.value }.toList()
        val promptWords = WORD_REGEX.findAll(prompt.lowercase()).map { it.value }.toSet()
        val uniqueRatio = if (words.isEmpty()) 0.0 else words.toSet().size.toDouble() / words.size
        val trigrams = words.windowed(3).map { it.joinToString(" ") }
        val repetition = if (trigrams.isEmpty()) 0.0 else
            1.0 - trigrams.toSet().size.toDouble() / trigrams.size
        val coverage = if (promptWords.isEmpty()) 0.0 else
            promptWords.count { it in words.toSet() }.toDouble() / promptWords.size
        val punctuation = output.count { it in ".,!?;:" }.toDouble() / output.length.coerceAtLeast(1)
        val sentenceCount = output.count { it in ".!?" }.toDouble()
        val lineCount = output.lines().size.toDouble()
        return doubleArrayOf(
            (ln1p(output.length.toDouble()) / ln1p(8000.0)).coerceIn(0.0, 1.0),
            (words.size / 1200.0).coerceIn(0.0, 1.0),
            uniqueRatio.coerceIn(0.0, 1.0),
            repetition.coerceIn(0.0, 1.0),
            (sentenceCount / 80.0).coerceIn(0.0, 1.0),
            coverage.coerceIn(0.0, 1.0),
            (lineCount / 100.0).coerceIn(0.0, 1.0),
            (punctuation / 0.2).coerceIn(0.0, 1.0),
        )
    }

    private fun dot(weights: DoubleArray, features: DoubleArray): Double {
        var value = weights[0]
        features.forEachIndexed { index, feature -> value += weights[index + 1] * feature }
        return value
    }

    private fun sigmoid(value: Double): Double = 1.0 / (1.0 + exp(-value.coerceIn(-30.0, 30.0)))

    companion object {
        private const val FEATURE_COUNT = 8
        private val WORD_REGEX = Regex("[\\p{L}\\p{N}']+")
    }
}
