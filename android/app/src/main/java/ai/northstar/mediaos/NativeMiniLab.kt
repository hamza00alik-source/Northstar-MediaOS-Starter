package ai.northstar.mediaos

/**
 * JNI boundary for the dependency-light Rust MiniLab engine.
 * Loading is intentionally lazy at the screen level so the rest of the app
 * remains usable on devices where a native ABI library is unavailable.
 */
internal object NativeMiniLab {
    init {
        System.loadLibrary("northstar_minilab")
    }

    @JvmStatic external fun engineInfo(): String
    @JvmStatic external fun trainCpuDemo(): String
}
