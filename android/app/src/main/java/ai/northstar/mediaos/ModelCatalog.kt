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
 * Department discovery catalogue. Candidate families describe the roadmap; actual
 * downloadable packs are listed separately by the trusted built-in or signed catalogue.
 */
object ModelCatalog {
    val families = listOf(
        ModelFamilyInfo("language-planner", "Language & planning", "Local briefs, scripts, captions and production reasoning", "Qwen3 0.6B Q3_K_M GGUF starter; more small Apache-licensed models after verification", "A / B / C", "Qwen3 starter pack downloadable; llama.cpp CPU runtime integrated"),
        ModelFamilyInfo("vision-language", "Vision understanding", "Analyse reference images, products, frames and scenes", "SmolVLM2 256M/500M; FastVLM 0.5B (Qualcomm NPU path)", "B / C", "Candidate only; vision-language preprocessing and runtime adapters pending"),
        ModelFamilyInfo("document-ocr", "OCR & documents", "Read labels, posters, invoices, scripts and screenshots", "PaddleOCR mobile PP-OCR detector + recognizers; LiteRT OCR exports", "A / B / C", "Candidate only; complete OCR detector/recognizer/postprocessing pipeline pending"),
        ModelFamilyInfo("image-generation", "Image generation", "Generate campaign artwork, thumbnails and visual assets", "Q-Dream MNN INT8 LCM bundles (6GB+ arm64 CPU / selected Snapdragon NPU); SD-Turbo/LCM research", "B / C", "Q-Dream mobile pipeline not integrated; custom model licence requires review"),
        ModelFamilyInfo("image-tools", "Image tools", "Background removal, segmentation, restoration and upscaling", "NanoDet-m 1.8MB; YOLO11n-seg; MobileSAM; EfficientNet-Lite", "A / B / C", "NanoDet requires ncnn/validated ONNX adapter; other task adapters pending"),
        ModelFamilyInfo("video-generation", "Video generation", "Generate actual short clips from prompts or reference images", "Qualcomm Neodragon (~3.5GB peak RAM research pipeline); MobileWan (Snapdragon 8 Gen 6 target); MOVD", "C only · strict hardware gate", "Research candidates; full mobile video pipeline not integrated; no entry-level support"),
        ModelFamilyInfo("video-understanding", "Video understanding", "Keyframes, scene labels, shot summaries and continuity", "MobileNetV3 frame encoder; compact temporal classifiers", "A / B / C", "ONNX runtime + native video decode path planned"),
        ModelFamilyInfo("speech-recognition", "Speech recognition", "Transcribe dialogue, voiceovers and source audio", "Parakeet-EOU 120M INT8 (~153MB); Whisper Tiny/Base; Moonshine small; sherpa-onnx", "A / B / C", "Speech model adapters pending; Soniqo Android SDK evaluated as integration reference"),
        ModelFamilyInfo("speech-generation", "Speech generation", "Create spoken narration and voiceovers", "Kokoro-82M; PocketTTS; Piper voices; Supertonic LiteRT", "A / B / C", "Voice runtime and per-voice licence verification pending"),
        ModelFamilyInfo("audio-intelligence", "Audio intelligence", "Detect speech/music, silence, clipping and sound events", "Silero VAD; YAMNet; Parakeet speech/audio front ends", "A / B / C", "Audio preprocessing and task adapters pending"),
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
