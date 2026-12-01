# Architecture

## System boundary
MediaOS is the production control plane. Research is a separate model-development plane. They exchange versioned model/provider metadata and approved assets; research workloads must not block production.

## MediaOS pipeline
Brief -> product knowledge -> story idea -> script -> storyboard -> provider selection -> generation -> voice/subtitles -> render -> QA -> human approval -> publishing.

## Provider policy
All generation providers implement a common interface. A provider must declare whether it is free, paid, or unknown; its licence/terms review status; and whether its output can be used commercially. Unknown or paid providers are blocked by default.

## Fallback
If video generation is unavailable, the system may use original AI-generated still images plus locally rendered motion graphics/animation, but must label this accurately. It must not represent image animation as genuine AI video generation.

## Reliability
Jobs have explicit states, timestamps and error messages. Retries are bounded. Checkpoints allow resumption. Paid fallback is never automatic.


## Production preparation and approval gate
Story drafts have explicit draft/approved/rejected states. Production jobs move through a finite state machine (draft, queued, preparing, review, approved, completed, failed, cancelled). Every transition is stored as a job event. Assets carry provenance and separate publication/training permissions; assets must be approved before a job can enter review. Approval does not publish or trigger a paid provider.


## Local visual rendering
Approved storyboards can be rendered from locally supplied still images using FFmpeg. The renderer produces a vertical or landscape MP4 plus an SRT subtitle sidecar, and can include a supplied voiceover file. The API checks that all image/audio assets are registered, rights-reviewed, publication-approved, and attached to a job in the preparing state. This is a motion-graphics fallback, not generated AI video. No remote provider is called.


## Automated finishing (v0.8.0)
The local renderer supports optional Ken Burns camera movement on still images, a static mode, narration duration normalization with short fades, and automatic SRT sidecar export. These steps run locally through FFmpeg and do not call a remote service. They do not create genuine AI video or synthesize speech. Output checks confirm file creation and non-zero size only; visual, audio, and codec quality still require review.
