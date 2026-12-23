package ai.northstar.mediaos

/**
 * Device-aware inventory of compact model families for Northstar.
 *
 * A catalogue entry is not considered runnable merely because weights exist:
 * each modality needs a tested Android adapter and verified model package.
 */
data class LightweightModelFamily(
    val id: String,
    val name: String,
    val modality: String,
    val approximatePackage: String,
    val minimumRamMb: Long,
    val runtime: String,
    val status: String,
    val deviceNote: String,
)

object LightweightModelRegistry {
    val families = listOf(
        LightweightModelFamily(
            "qwen3-06b", "Qwen3 0.6B", "Text / script planning",
            "~614 MB", 3072, "LiteRT-LM", "Available",
            "Current starter language model; local inference after verified download."
        ),
        LightweightModelFamily(
            "whisper-tiny", "Whisper tiny", "Speech-to-text / captions",
            "32.2 MB Q5_1", 1024, "whisper.cpp ARM64", "CPU adapter implemented · native build and device QA pending",
            "Uses the local whisper.cpp ARM64 CPU JNI adapter. Accepts PCM16 mono 16 kHz WAV; broader audio decoding and device QA remain next steps."
        ),
        LightweightModelFamily(
            "kokoro-82m", "Kokoro 82M", "Text-to-speech / voiceover",
            "~140 MiB download · ~200 MiB installed", 3072, "sherpa-onnx 2.0.3", "Kotlin CPU adapter implemented · model integration build and device QA pending",
            "Verified INT8 multilingual archive is ~140 MiB compressed and includes model, voices, tokens and phonemizer data; requires at least 600 MB free storage and 3 GB RAM."
        ),
        LightweightModelFamily(
            "pose-landmarker-lite", "Pose Landmarker Lite", "Motion / pose tracking",
            "~6 MB", 2048, "MediaPipe Tasks", "Adapter pending",
            "Lightweight body landmark tracking for motion references and shot analysis."
        ),
        LightweightModelFamily(
            "mobilenet-vision", "MobileNet image classifier", "Vision / image tagging",
            "~10–25 MB", 2048, "LiteRT", "Adapter pending",
            "Compact image tagging and scene classification; not an image generator."
        ),
        LightweightModelFamily(
            "dreamlite-039b", "DreamLite 0.39B", "Image generation / editing",
            "Model-specific; multi-component", 8192, "LiteRT / Diffusers export", "Research only",
            "Promising small diffusion architecture, but no verified Northstar Android package yet."
        ),
        LightweightModelFamily(
            "wan21-13b-q4", "Wan2.1 T2V 1.3B Q4", "Neural video generation",
            "~4.73 GB", 12288, "Vulkan diffusion runtime", "High-end experimental",
            "Not a low-end-phone model; requires compatible ARM64 Vulkan hardware and substantial RAM."
        ),
    )
}
