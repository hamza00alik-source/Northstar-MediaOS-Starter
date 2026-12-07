package ai.northstar.mediaos

/**
 * CPU-only local GGUF inference bridge for ChatML-compatible GGUF checkpoints.
 * The model must already be downloaded, licence-checked and SHA-256 verified.
 */
object NorthstarLlamaRuntime {
    val isAvailable: Boolean by lazy {
        runCatching { System.loadLibrary("northstar_llama"); true }.getOrDefault(false)
    }

    fun engineInfo(): String = if (isAvailable) nativeEngineInfo() else
        "llama.cpp runtime is unavailable for this device ABI."

    fun loadModel(modelPath: String, contextSize: Int = 1024, threads: Int = 4): Long {
        check(isAvailable) { "The local llama.cpp runtime is not available on this device." }
        require(modelPath.isNotBlank())
        return nativeLoadModel(modelPath, contextSize, threads).also {
            check(it != 0L) { "Native model loader returned an empty session." }
        }
    }

    fun generateChatMl(handle: Long, prompt: String, maxTokens: Int = 160): String {
        require(handle != 0L)
        require(prompt.isNotBlank())
        return nativeGenerateChatMl(handle, prompt, maxTokens)
    }

    fun closeModel(handle: Long) {
        if (handle != 0L && isAvailable) nativeCloseModel(handle)
    }

    @JvmStatic private external fun nativeEngineInfo(): String
    @JvmStatic private external fun nativeLoadModel(path: String, contextSize: Int, threads: Int): Long
    @JvmStatic private external fun nativeGenerateChatMl(handle: Long, prompt: String, maxTokens: Int): String
    @JvmStatic private external fun nativeCloseModel(handle: Long)
}
