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
 * verified signed manifest supplies exact URL, size, SHA-256, runtime and licence data.
 */
object ModelCatalog {
    val families = listOf(
        ModelFamilyInfo("language-planner", "Language & planning", "Local briefs, scripts, captions and workflow reasoning", "Qwen3 0.6B / 1.7B; Gemma 4 E2B", "A / B / C", "Candidate · runtime not integrated"),
        ModelFamilyInfo("vision-language", "Vision understanding", "Image inspection, visual reference analysis and scene descriptions", "Gemma 4 E2B / E4B; PaliGemma 2 3B", "B / C", "Research candidate"),
        ModelFamilyInfo("document-ocr", "OCR & documents", "Read text in product photos, posters, documents and screenshots", "PaddleOCR mobile detection/recognition; compact OCR models", "A / B / C", "Research candidate"),
        ModelFamilyInfo("image-generation", "Image generation", "Create campaign artwork and visual assets", "Stable Diffusion 1.5; SD-Turbo / LCM variants", "B / C", "Research required · runtime not integrated"),
        ModelFamilyInfo("image-tools", "Image tools", "Segmentation, matting, background removal, restoration and upscaling", "MobileSAM; compact Real-ESRGAN variants", "A / B / C", "Candidate · runtime not integrated"),
        ModelFamilyInfo("video-generation", "Video generation", "Generate short clips from text or reference images", "Wan 2.2 TI2V-5B; smaller distilled video-diffusion research", "C only · hardware gated", "Research only · not a universal phone model"),
        ModelFamilyInfo("video-understanding", "Video understanding", "Shot detection, keyframes, scene summaries and continuity checks", "MobileNetV3 frame models; compact temporal classifiers", "A / B / C", "Partial Rust foundation"),
        ModelFamilyInfo("speech-recognition", "Speech recognition", "Transcribe dialogue, voiceovers and source audio", "Whisper Tiny / Base; sherpa-onnx Zipformer", "A / B / C", "Candidate · runtime not integrated"),
        ModelFamilyInfo("speech-generation", "Speech generation", "Create spoken narration and voiceovers", "Piper voice packs; Kokoro-82M", "A / B / C", "Candidate · runtime and voice licences pending"),
        ModelFamilyInfo("audio-intelligence", "Audio intelligence", "Detect silence, clipping, speech/music and sound events", "YAMNet; compact audio tagging specialists", "A / B / C", "Research required"),
        ModelFamilyInfo("music-sound-generation", "Music & sound generation", "Create background music, ambience and sound effects", "Small text-to-audio research candidates", "C / hardware gated", "Research required · not integrated"),
        ModelFamilyInfo("motion-quality", "Motion & creative quality", "Rank shots, pacing, motion stability and creative quality", "Northstar MiniLab CPU classifier; compact quality specialists", "A / B / C", "Partial Rust foundation"),
        ModelFamilyInfo("embeddings-search", "Semantic search & memory", "Search local briefs, assets, captions and knowledge by meaning", "all-MiniLM-L6-v2; multilingual-e5-small", "A / B / C", "Research candidate"),
        ModelFamilyInfo("translation", "Translation & localization", "Translate captions, scripts and subtitles for target markets", "NLLB distilled variants; multilingual Qwen small models", "A / B / C", "Research candidate"),
        ModelFamilyInfo("content-safety", "Content safety & rights checks", "Flag unsafe or potentially rights-sensitive outputs for review", "Compact text/image classifiers; deterministic policy checks", "A / B / C", "Research candidate · human review required"),
        ModelFamilyInfo("subtitle-alignment", "Subtitle timing & alignment", "Align transcripts to audio and prepare timed subtitle tracks", "Whisper timestamps; forced-alignment specialists", "A / B / C", "Research candidate"),
        ModelFamilyInfo("code-automation", "Workflow & code assistance", "Help generate and validate structured production workflows", "Qwen2.5-Coder 0.5B; small code models", "B / C", "Research candidate"),
        ModelFamilyInfo("creative-qa-analytics", "Creative QA & analytics", "Validate exports, rank variants and summarize campaign performance", "Northstar MiniLab classifiers; small language model", "A / B / C", "Partial Rust foundation")
    )
}
