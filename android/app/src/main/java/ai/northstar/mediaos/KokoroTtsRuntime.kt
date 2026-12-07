package ai.northstar.mediaos

import android.content.Context
import com.k2fsa.sherpa.onnx.OfflineTts
import com.k2fsa.sherpa.onnx.getOfflineTtsConfig
import java.io.File
import java.util.concurrent.CompletableFuture
import java.util.concurrent.Executors

/**
 * CPU-only, on-device Kokoro voice generation.
 * The model archive is installed and checksum-verified by LocalModelStore.
 */
class KokoroTtsRuntime(context: Context) : AutoCloseable {
    private val packageRoot = File(context.filesDir, "models/packages")
    private val executor = Executors.newSingleThreadExecutor()

    fun generate(
        model: LocalModel,
        text: String,
        speakerId: Int,
        output: File,
    ): CompletableFuture<File> = CompletableFuture.supplyAsync({
        require(model.format == "tar.bz2") { "Selected model is not a Kokoro package" }
        require(text.isNotBlank()) { "Enter text for the voiceover" }
        require(text.length <= 5000) { "Voiceover text is limited to 5,000 characters" }

        val packageDir = File(packageRoot, model.id)
        require(packageDir.isDirectory) { "Kokoro package is not extracted; reinstall the model" }
        val files = packageDir.walkTopDown().filter { it.isFile }.toList()
        val modelFile = files.firstOrNull { it.name == "model.int8.onnx" }
            ?: files.firstOrNull { it.name == "model.onnx" }
            ?: error("Kokoro ONNX model file is missing")
        val voices = files.firstOrNull { it.name == "voices.bin" }
            ?: error("Kokoro voices.bin is missing")
        val lexicon = files.firstOrNull { it.name == "lexicon-us-en.txt" }
            ?: error("Kokoro English lexicon is missing")

        val config = getOfflineTtsConfig(
            modelDir = modelFile.parentFile!!.absolutePath,
            modelName = modelFile.name,
            voices = voices.name,
            lexicon = lexicon.name,
            numThreads = 2,
        )
        val tts = OfflineTts(config = config)
        try {
            output.parentFile?.mkdirs()
            val audio = tts.generate(text.trim(), sid = speakerId, speed = 1.0f)
            check(audio.save(output.absolutePath)) { "Kokoro could not save generated WAV audio" }
            check(output.isFile && output.length() > 44L) { "Generated voiceover file is empty" }
            output
        } finally {
            tts.release()
        }
    }, executor)

    override fun close() {
        executor.shutdownNow()
    }
}
