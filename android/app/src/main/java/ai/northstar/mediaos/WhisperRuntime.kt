package ai.northstar.mediaos

import android.content.Context
import android.app.ActivityManager
import android.net.Uri
import java.io.File
import java.util.concurrent.CompletableFuture
import java.util.concurrent.Executors

/** Offline CPU transcription using the separately downloaded Whisper ggml model. */
object WhisperNative {
    init { System.loadLibrary("northstar_whisper") }
    external fun transcribeNative(modelPath: String, wavPath: String, threads: Int): String
}

class WhisperRuntime(context: Context) : AutoCloseable {
    private val app = context.applicationContext
    private val executor = Executors.newSingleThreadExecutor()

    override fun close() { executor.shutdownNow() }

    fun transcribe(modelPath: String, audioUri: Uri): CompletableFuture<String> =
        CompletableFuture.supplyAsync({
            val model = File(modelPath)
            require(model.isFile && model.length() > 0L) { "Whisper model file is missing" }
            val manager = app.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
            val memory = ActivityManager.MemoryInfo().also(manager::getMemoryInfo)
            require(memory.availMem >= 384L * 1024L * 1024L) {
                "Whisper needs about 384 MB free RAM. Close other apps and try again."
            }
            val audio = File(app.cacheDir, "northstar-whisper-${System.currentTimeMillis()}.wav")
            try {
                app.contentResolver.openInputStream(audioUri).use { input ->
                    requireNotNull(input) { "Cannot open selected audio" }
                    audio.outputStream().buffered().use { output -> input.copyTo(output) }
                }
                require(audio.length() > 44L) { "Selected WAV file is empty or invalid" }
                require(audio.length() <= 20L * 1024L * 1024L) {
                    "Audio exceeds the 10-minute WAV limit. Shorten the clip and try again."
                }
                val processors = Runtime.getRuntime().availableProcessors().coerceIn(1, 4)
                val result = WhisperNative.transcribeNative(modelPath, audio.absolutePath, processors)
                if (result.startsWith("ERROR:")) error(result.removePrefix("ERROR:").trim())
                result
            } finally {
                audio.delete()
            }
        }, executor)
}
