package ai.northstar.mediaos

/** Thin JNI surface. All production and learning logic stays in northstar-core. */
object NativeBridge {
    init {
        System.loadLibrary("northstar_core")
    }

    external fun coreVersion(): String
    external fun mobileRoutingAvailable(): String
    external fun trainMotionModel(): String
}
