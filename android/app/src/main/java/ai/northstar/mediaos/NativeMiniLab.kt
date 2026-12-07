package ai.northstar.mediaos

/**
 * JNI boundary for the dependency-light Rust MiniLab engine.
 * Checkpoints are written only to the app-private files directory supplied by the caller.
 */
internal object NativeMiniLab {
    init {
        System.loadLibrary("northstar_minilab")
    }

    @JvmStatic external fun engineInfo(): String
    @JvmStatic external fun trainCpuDemo(checkpointPath: String): String
    @JvmStatic external fun trainCsvDataset(csvPath: String, checkpointPath: String): String
}
