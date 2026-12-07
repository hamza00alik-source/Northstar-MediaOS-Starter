package ai.northstar.mediaos

data class ModelFamilyInfo(
    val id: String,
    val name: String,
    val purpose: String,
    val candidates: String,
    val tier: String,
    val state: String,
    val firstInstall: Boolean = false
)

/**
 * Research catalogue only. A family is not downloadable until an independently
 * verified signed manifest supplies exact URL, size, SHA-256 and licence data.
 */
object ModelCatalog {
    val families = listOf(
        ModelFamilyInfo("language-planner", "Language & planning", "Local briefs, scripts, captions and workflow reasoning", "Qwen small quantized checkpoints", "A / B / C", "Candidate · runtime not integrated", true),
        ModelFamilyInfo("vision-language", "Vision understanding", "Image inspection, OCR and visual reference analysis", "Small Qwen-VL-compatible checkpoint", "B / C", "Research candidate"),
        ModelFamilyInfo("image-generation", "Image generation", "Create and edit campaign artwork", "Mobile-optimized SD 1.5 / compact DiT", "Device dependent", "Research required"),
        ModelFamilyInfo("image-tools", "Image tools", "Segmentation, matting, restoration and upscaling", "Small task-specific models", "A / B / C", "Candidate · runtime not integrated"),
        ModelFamilyInfo("video-generation", "Video generation", "Generate short video clips locally", "Qualcomm MobileWan research; Wan2.2 TI2V-5B baseline", "C only · hardware gated", "Research only · not a universal phone model"),
        ModelFamilyInfo("video-understanding", "Video understanding", "Shot detection, keyframes, scene and continuity checks", "Northstar Rust specialists + compact models", "A / B / C", "Partial Rust foundation"),
        ModelFamilyInfo("speech-recognition", "Speech recognition", "Transcribe voiceovers and source audio", "Whisper tiny / sherpa-onnx compatible ASR", "A / B / C", "Candidate · runtime not integrated"),
        ModelFamilyInfo("speech-generation", "Speech generation", "Create voiceovers", "Piper voice packs / compact TTS", "A / B / C", "Candidate · runtime not integrated"),
        ModelFamilyInfo("audio-intelligence", "Audio intelligence", "Detect silence, clipping, speech/music and sound events", "Compact audio tagging specialists", "A / B / C", "Research required"),
        ModelFamilyInfo("motion-quality", "Motion & creative quality", "Rank shots, pacing, motion and creative quality", "Northstar MiniLab CPU classifier + compact specialists", "A / B / C", "Partial Rust foundation", true)
    )
}
