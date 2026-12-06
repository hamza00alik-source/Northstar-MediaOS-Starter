package ai.northstar.mediaos

import android.content.Context
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.Conversation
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
    private var conversation: Conversation? = null

    fun load(modelPath: String, accelerator: LocalAccelerator): CompletableFuture<String> =
        CompletableFuture.supplyAsync({
            require(modelPath.endsWith(".litertlm", ignoreCase = true)) {
                "This runtime accepts .litertlm text-model packages only"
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
            // If initialize fails, do not publish a half-initialized engine.
            candidate.initialize()
            try {
                val session = candidate.createConversation(
                    ConversationConfig(
                        systemInstruction = Contents.of(
                            "You are Northstar MediaOS, an offline creative-production assistant. " +
                                "Help create accurate scripts, storyboards, shot lists, campaign concepts and production plans. " +
                                "Never invent factual claims about a product, company, certification, origin or specification. " +
                                "Separate verified facts from assumptions, preserve the user's brief, and ask for missing critical facts. " +
                                "Write original material and do not claim to have generated images, audio or video unless a local model actually did so."
                        )
                    )
                )
                engine = candidate
                conversation = session
            } catch (failure: Throwable) {
                candidate.close()
                throw failure
            }
            "Loaded local model using $accelerator"
        }, executor)

    fun generate(prompt: String): CompletableFuture<String> =
        CompletableFuture.supplyAsync({
            require(prompt.isNotBlank()) { "Prompt is empty" }
            val active = conversation ?: error("Load a .litertlm model first")
            active.sendMessage(prompt).toString()
        }, executor)

    private fun releaseCurrent() {
        conversation?.close()
        conversation = null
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
