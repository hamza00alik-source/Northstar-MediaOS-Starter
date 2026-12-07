package ai.northstar.mediaos

import android.app.ActivityManager
import android.content.Context
import java.io.File
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.ConversationConfig
import com.google.ai.edge.litertlm.Contents
import com.google.ai.edge.litertlm.Engine
import com.google.ai.edge.litertlm.EngineConfig
import java.io.Closeable
import java.util.concurrent.CompletableFuture
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

enum class LocalAccelerator { CPU, GPU, NPU }

/**
 * Owns LiteRT-LM engine lifecycle on one background thread. Model files must
 * already be present in app-private storage; this class never downloads them.
 */
class LocalTextRuntime(context: Context) : Closeable {
    private val appContext = context.applicationContext
    private val executor: ExecutorService = Executors.newSingleThreadExecutor()
    private var engine: Engine? = null

    fun load(modelPath: String, accelerator: LocalAccelerator): CompletableFuture<String> =
        CompletableFuture.supplyAsync({ loadNow(modelPath, accelerator) }, executor)

    /** Prefer the fastest supported local accelerator, falling back safely. */
    fun loadBestAvailable(modelPath: String): CompletableFuture<String> =
        CompletableFuture.supplyAsync({
            val failures = mutableListOf<String>()
            for (accelerator in listOf(LocalAccelerator.NPU, LocalAccelerator.GPU, LocalAccelerator.CPU)) {
                try {
                    return@supplyAsync loadNow(modelPath, accelerator)
                } catch (failure: Throwable) {
                    failures += "$accelerator: ${failure.cause?.message ?: failure.message}"
                }
            }
            error("No local accelerator could load this model. " + failures.joinToString(" | "))
        }, executor)

    private fun loadNow(modelPath: String, accelerator: LocalAccelerator): String {
        require(modelPath.endsWith(".litertlm", ignoreCase = true)) {
            "This runtime accepts .litertlm text-model packages only"
        }
        val modelFile = File(modelPath)
        require(modelFile.isFile && modelFile.length() > 0L) { "Local model file is missing or empty" }
        val manager = appContext.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        val memory = ActivityManager.MemoryInfo().also(manager::getMemoryInfo)
        val estimatedRequired = (modelFile.length() * 1.5).toLong() + 384L * 1024L * 1024L
        require(memory.availMem >= estimatedRequired) {
            "Not enough free RAM for a safe load. Model file: ${modelFile.length() / (1024 * 1024)} MB; " +
                "free RAM: ${memory.availMem / (1024 * 1024)} MB. Close other apps or import a smaller quantized model."
        }
        releaseCurrent()
        val backend = when (accelerator) {
            LocalAccelerator.CPU -> Backend.CPU()
            LocalAccelerator.GPU -> Backend.GPU()
            LocalAccelerator.NPU -> Backend.NPU(
                nativeLibraryDir = appContext.applicationInfo.nativeLibraryDir
            )
        }
        val candidate = Engine(EngineConfig(
            modelPath = modelPath,
            backend = backend,
            cacheDir = appContext.cacheDir.absolutePath,
        ))
        try {
            candidate.initialize()
            engine = candidate
            return "Loaded local model using $accelerator"
        } catch (failure: Throwable) {
            runCatching { candidate.close() }
            throw failure
        }
    }

    fun generate(prompt: String): CompletableFuture<String> =
        CompletableFuture.supplyAsync({
            require(prompt.isNotBlank()) { "Prompt is empty" }
            val active = engine ?: error("Load a .litertlm model first")
            active.createConversation(conversationConfig()).use { session ->
                session.sendMessage(prompt).toString()
            }
        }, executor)

    private fun conversationConfig() = ConversationConfig(
        systemInstruction = Contents.of(
            "You are Northstar MediaOS, an offline creative-production assistant. " +
                "Help create accurate scripts, storyboards, shot lists, campaign concepts and production plans. " +
                "Never invent factual claims about a product, company, certification, origin or specification. " +
                "Separate verified facts from assumptions, preserve the user's brief, and ask for missing critical facts. " +
                "Write original material and do not claim to have generated images, audio or video unless a local model actually did so."
        )
    )

    private fun releaseCurrent() {
        engine?.close()
        engine = null
    }

    override fun close() {
        executor.execute {
            runCatching { releaseCurrent() }
            executor.shutdown()
        }
    }
}
