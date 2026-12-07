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
 * Department discovery catalogue. These are candidate families, not downloadable
 * packs. A model becomes installable only after a signed manifest supplies exact
 * source, version, byte count, SHA-256, licence, runtime and hardware requirements.
 */
object ModelCatalog {
    val families = listOf(
        ModelFamilyInfo("language-planner", "Language & planning", "Local briefs, scripts, captions and production reasoning", "Qwen3 0.6B/1.7B GGUF; other small Apache-licensed text models after verification", "A / B / C", "llama.cpp CPU runtime integrated; weights not provisioned"),
        ModelFamilyInfo("vision-language", "Vision understanding", "Analyse reference images, products, frames and scenes", "SmolVLM2 256M/500M; compact Qwen-VL variants", "B / C", "ONNX runtime available for exported graphs; VLM runtime adapters pending"),
        ModelFamilyInfo("document-ocr", "OCR & documents", "Read labels, posters, invoices, scripts and screenshots", "PaddleOCR PP-OCR mobile detector + language-specific recognizers", "A / B / C", "ONNX runtime integrated; OCR preprocessing/postprocessing adapter pending"),
        ModelFamilyInfo("image-generation", "Image generation", "Generate campaign artwork, thumbnails and visual assets", "Stable Diffusion 1.5; SD-Turbo/LCM; compact mobile diffusion research", "B / C", "Research · diffusion runtime and model packs not integrated"),
        ModelFamilyInfo("image-tools", "Image tools", "Background removal, segmentation, restoration and upscaling", "MediaPipe EfficientNet-Lite; MobileSAM; compact RMBG and Real-ESRGAN variants", "A / B / C", "ONNX runtime integrated; task-specific adapters pending"),
        ModelFamilyInfo("video-generation", "Video generation", "Generate actual short clips from prompts or reference images", "MobileWan research; Wan2.2 TI2V-5B high-end research baseline", "C only · strict hardware gate", "Research only; no universal entry-level Android video generator"),
        ModelFamilyInfo("video-understanding", "Video understanding", "Keyframes, scene labels, shot summaries and continuity", "MobileNetV3 frame encoder; compact temporal classifiers", "A / B / C", "ONNX runtime + native video decode path planned"),
        ModelFamilyInfo("speech-recognition", "Speech recognition", "Transcribe dialogue, voiceovers and source audio", "Whisper Tiny/Base; sherpa-onnx Zipformer multilingual", "A / B / C", "Separate speech runtime adapter pending"),
        ModelFamilyInfo("speech-generation", "Speech generation", "Create spoken narration and voiceovers", "Piper voices; Kokoro-82M/sherpa-onnx TTS", "A / B / C", "Voice runtime and per-voice licence verification pending"),
        ModelFamilyInfo("audio-intelligence", "Audio intelligence", "Detect speech/music, silence, clipping and sound events", "YAMNet; compact audio tagging and VAD models", "A / B / C", "ONNX runtime can host compatible graphs; audio adapters pending"),
        ModelFamilyInfo("music-sound-generation", "Music & sound generation", "Generate original music beds, ambience and effects", "Compact text-to-audio and audio diffusion research models", "C · hardware gated", "Research only; no lightweight universal mobile generator"),
        ModelFamilyInfo("motion-quality", "Motion & creative quality", "Score pacing, shot stability, transitions and visual quality", "Northstar MiniLab classifiers; compact motion/quality specialists", "A / B / C", "Partial Rust CPU foundation"),
        ModelFamilyInfo("embeddings-search", "Semantic search & memory", "Find briefs, media assets and knowledge by meaning", "all-MiniLM-L6-v2; multilingual-e5-small", "A / B / C", "ONNX runtime available; tokenizer/vector index adapter pending"),
        ModelFamilyInfo("translation", "Translation & localization", "Translate captions, scripts and subtitles", "NLLB distilled variants; small multilingual encoder-decoder models", "B / C", "Research; tokenizer/seq2seq runtime adapter pending"),
        ModelFamilyInfo("content-safety", "Content safety & rights checks", "Flag unsafe and rights-sensitive material for human review", "Compact text/image classifiers plus deterministic policy rules", "A / B / C", "ONNX runtime available; human review remains mandatory"),
        ModelFamilyInfo("subtitle-alignment", "Subtitle timing & alignment", "Align transcripts to audio and prepare timed subtitles", "Whisper timestamps; sherpa-onnx aligner candidates", "A / B / C", "Speech runtime adapter pending"),
        ModelFamilyInfo("code-automation", "Workflow & code assistance", "Create and validate structured production workflows", "Qwen2.5-Coder 0.5B; compact code models", "B / C", "llama.cpp can host compatible GGUF text models; prompt templates pending"),
        ModelFamilyInfo("creative-qa-analytics", "Creative QA & analytics", "Validate exports, rank variants and summarize performance", "Northstar MiniLab classifiers; small language and vision specialists", "A / B / C", "Partial Rust CPU foundation")
    )
}
