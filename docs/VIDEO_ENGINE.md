# Northstar Video Engine — mobile-first offline direction

Northstar is a video-first media studio. The native Android app is the product;
all model inference, project state, training data and rendering must remain on
the device. No hosted video provider, cloud API or remote fallback is part of
the production path.

## Existing foundations

- Rust core contains production domain types, queue primitives, story/shot
  planning, long-form timeline compilation, continuity checks, asset metadata,
  CPU rendering research and the multimodal dataset store.
- The legacy Python control plane includes local FFmpeg assembly and FFprobe
  validation. It is retained during migration, not a cloud dependency.
- The Android app now supports local projects, local image/video/audio asset
  import, local Qwen-compatible text inference through LiteRT-LM, and capture
  of real AI outputs for reviewed learning.
- The Rust core has an Android ARM64 JNI packaging path. The APK build must
  pass CI and be installed on the owner's phone before we claim device support.

## Actual production pipeline target

1. Create a local project and store the creative brief and verified product facts.
2. Import source footage, reference images, audio and brand assets locally.
3. Use the local language model for script, storyboard, shot list and production
   planning.
4. Use a compact local vision model for reference understanding and frame QA.
5. Generate keyframes/product images with a compact local image model.
6. Generate short motion/video clips with a small device-adaptive model.
7. Generate narration and subtitles with offline speech models.
8. Assemble clips, transitions, audio and captions with the local timeline engine.
9. Run technical and visual QA, preserve provenance and export locally.
10. Capture every result, feedback signal and rights state for the learning loop.

## Honest current status

- Local project and asset management: implemented in the APK source.
- Local text inference: LiteRT-LM integration is in the APK source; model and
  target-device performance still require CI and handset verification.
- Learning capture, rights review, preference data and a small text preference
  ranker: implemented in the APK source.
- Rust timeline and production foundations: present in the repository; Android
  JNI calls beyond the initial bridge are still being integrated.
- Local image generation, neural video generation, speech generation,
  transcription, full editor UI and final APK/device validation: not complete.

A procedural renderer or FFmpeg slideshow is not described as neural video
generation. A real video model must be identified in its generation receipt,
run locally, and be inspected for temporal quality.

## Video model strategy

Do not start by trying to run a large 5B–30B model on a phone. Build the Northstar
video family around compact temporal students, with short, low-resolution
image-to-video and motion-conditioned clips first. Use a pretrained teacher
only when its exact license permits the intended distillation/training use.
Target sizes in the architecture document are research targets, not a promise
of production quality or speed.

## Required quality gates

- Frame dimensions, frame rate, duration, codec and audio stream validation.
- Scene-to-scene character, wardrobe, product and location consistency.
- Motion smoothness, temporal flicker and image integrity.
- Narration/subtitle synchronization and audio loudness.
- Product facts and on-screen text verified against the approved brief.
- Separate creative, publication and training-rights review.

## Next integration sequence

1. Complete Android ARM64 Rust library build and verify JNI loading.
2. Connect Rust project, asset, shot and timeline stores to the APK.
3. Integrate compact vision and image-generation runtimes.
4. Integrate offline ASR and TTS.
5. Build the first small video student and a measured local inference path.
6. Complete timeline editor, audio mixer, render/export and quality-control UI.
7. Test on the owner's phone and add a device-specific model profile.
