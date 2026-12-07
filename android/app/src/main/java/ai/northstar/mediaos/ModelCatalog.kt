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
        ModelFamilyInfo("language-planner", "Language & planning", "Local briefs, scripts, captions and workflow reasoning", "Qwen 0.8B–1.5B quantized checkpoints; evaluate newer small open-weight releases", "A / B / C", "Candidate · runtime not integrated"),
        ModelFamilyInfo("vision-language", "Vision understanding", "Image inspection, visual reference analysis and scene descriptions", "Small Qwen-VL checkpoints; device-gated by RAM and runtime", "B / C", "Research candidate"),
        ModelFamilyInfo("document-ocr", "OCR & documents", "Read text in product photos, posters, documents and screenshots", "PaddleOCR mobile models / compact OCR recognizers", "A / B / C", "Research candidate"),
        ModelFamilyInfo("image-generation", "Image generation", "Create campaign artwork and visual assets", "Stable Diffusion 1.5 / SD-Turbo or compact mobile DiT variants", "Device dependent", "Research required · runtime not integrated"),
        ModelFamilyInfo("image-tools", "Image tools", "Segmentation, matting, background removal, restoration and upscaling", "RMBG / lightweight segmentation / compact super-resolution specialists", "A / B / C", "Candidate · runtime not integrated"),
        ModelFamilyInfo("video-generation", "Video generation", "Generate short clips from text or reference images", "Qualcomm MobileWan derived from Wan2.2 TI2V-5B; Wan2.2 baseline for research", "C only · hardware gated", "Research only · not a universal phone model"),
        ModelFamilyInfo("video-understanding", "Video understanding", "Shot detection, keyframes, scene summaries and continuity checks", "Lightweight frame encoders + Northstar Rust temporal tools", "A / B / C", "Partial Rust foundation"),
        ModelFamilyInfo("speech-recognition", "Speech recognition", "Transcribe dialogue, voiceovers and source audio", "Whisper Tiny / sherpa-onnx compatible ASR", "A / B / C", "Candidate · runtime not integrated"),
        ModelFamilyInfo("speech-generation", "Speech generation", "Create spoken narration and voiceovers", "Piper / sherpa-onnx TTS voice packs", "A / B / C", "Candidate · runtime not integrated"),
        ModelFamilyInfo("audio-intelligence", "Audio intelligence", "Detect silence, clipping, speech/music and sound events", "Compact audio tagging and event-classification specialists", "A / B / C", "Research required"),
        ModelFamilyInfo("music-sound-generation", "Music & sound generation", "Create background music, ambience and sound effects", "Small text-to-audio research candidates; strict device and licence gates", "C / hardware gated", "Research required · not integrated"),
        ModelFamilyInfo("motion-quality", "Motion & creative quality", "Rank shots, pacing, motion stability and creative quality", "Northstar MiniLab CPU classifier + compact specialists", "A / B / C", "Partial Rust foundation"),
        ModelFamilyInfo("embeddings-search", "Semantic search & memory", "Search local briefs, assets, captions and knowledge by meaning", "Small multilingual sentence-embedding models", "A / B / C", "Research candidate"),
        ModelFamilyInfo("translation", "Translation & localization", "Translate captions, scripts and subtitles for target markets", "Small multilingual translation checkpoints or Qwen language model", "A / B / C", "Research candidate"),
        ModelFamilyInfo("content-safety", "Content safety & rights checks", "Flag unsafe, restricted or potentially rights-sensitive outputs for review", "Compact image/text moderation classifiers + deterministic policy checks", "A / B / C", "Research candidate · human review required"),
        ModelFamilyInfo("subtitle-alignment", "Subtitle timing & alignment", "Align transcripts to audio and prepare timed subtitle tracks", "Whisper word timestamps / forced-alignment specialists", "A / B / C", "Research candidate")
    )
}
