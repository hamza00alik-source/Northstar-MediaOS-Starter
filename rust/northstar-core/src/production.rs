//! Explicit production lifecycle state machine.
//! This is a Rust domain contract only; it does not execute providers or media work.
use crate::RightsDecision;
use serde::{Deserialize, Serialize};
use std::fmt;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ProductionStage {
    StoryApprovalRequired,
    VisualAssetsRequired,
    ReadyToRender,
    RenderQueued,
    VideoGenerationPartial,
    VideoGenerationSubmitted,
    VideoGenerationFailed,
    VideoAssemblyFailed,
    VideoReadyForRightsReview,
    VideoReadyForReview,
    Cancelled,
}

impl ProductionStage {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::StoryApprovalRequired => "story_approval_required",
            Self::VisualAssetsRequired => "visual_assets_required",
            Self::ReadyToRender => "ready_to_render",
            Self::RenderQueued => "render_queued",
            Self::VideoGenerationPartial => "video_generation_partial",
            Self::VideoGenerationSubmitted => "video_generation_submitted",
            Self::VideoGenerationFailed => "video_generation_failed",
            Self::VideoAssemblyFailed => "video_assembly_failed",
            Self::VideoReadyForRightsReview => "video_ready_for_rights_review",
            Self::VideoReadyForReview => "video_ready_for_review",
            Self::Cancelled => "cancelled",
        }
    }

    pub fn is_cancelled(self) -> bool {
        self == Self::Cancelled
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ProductionEvent {
    ApproveStory,
    RejectStory,
    ApproveVisualAssets,
    QueueLocalRender,
    CompleteLocalRender,
    SubmitExternalVideo { explicit_confirmation: bool },
    SubmitRemainingExternalVideo { explicit_confirmation: bool, preserves_existing_task_ids: bool },
    PartialExternalSubmission,
    CompleteExternalVideo,
    FailExternalVideo,
    FailAssembly,
    RetryAssembly,
    ApproveOutputRights(RightsDecision),
    Cancel,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ProductionTransitionError {
    Invalid { from: ProductionStage, event: &'static str },
    ExternalConfirmationRequired,
    ExistingProviderTasksMustBePreserved,
    PublicationRightsRequired,
}

impl fmt::Display for ProductionTransitionError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Invalid { from, event } =>
                write!(f, "event {event} is invalid from production stage {}", from.as_str()),
            Self::ExternalConfirmationRequired =>
                write!(f, "explicit external-generation confirmation is required"),
            Self::ExistingProviderTasksMustBePreserved =>
                write!(f, "resuming partial external work must preserve all existing provider task IDs"),
            Self::PublicationRightsRequired =>
                write!(f, "video publication rights must be explicitly approved before review-ready transition"),
        }
    }
}
impl std::error::Error for ProductionTransitionError {}

impl ProductionStage {
    /// Pure transition function. A successful transition does not execute the requested work.
    pub fn transition(self, event: ProductionEvent) -> Result<Self, ProductionTransitionError> {
        use ProductionEvent::*;
        use ProductionStage::*;
        let next = match (self, event) {
            (StoryApprovalRequired, ApproveStory) => VisualAssetsRequired,
            (StoryApprovalRequired, RejectStory) => Cancelled,
            (VisualAssetsRequired, ApproveVisualAssets) => ReadyToRender,
            (ReadyToRender, QueueLocalRender) => RenderQueued,
            (RenderQueued, CompleteLocalRender) => VideoReadyForRightsReview,
            (VisualAssetsRequired, SubmitExternalVideo { explicit_confirmation: true }) => VideoGenerationSubmitted,
            (VisualAssetsRequired, SubmitExternalVideo { explicit_confirmation: false }) =>
                return Err(ProductionTransitionError::ExternalConfirmationRequired),
            (VideoGenerationPartial, SubmitRemainingExternalVideo {
                explicit_confirmation: true, preserves_existing_task_ids: true
            }) => VideoGenerationSubmitted,
            (VideoGenerationPartial, SubmitRemainingExternalVideo {
                explicit_confirmation: false, ..
            }) => return Err(ProductionTransitionError::ExternalConfirmationRequired),
            (VideoGenerationPartial, SubmitRemainingExternalVideo {
                explicit_confirmation: true, preserves_existing_task_ids: false
            }) => return Err(ProductionTransitionError::ExistingProviderTasksMustBePreserved),
            (VideoGenerationSubmitted, PartialExternalSubmission) => VideoGenerationPartial,
            (VideoGenerationSubmitted | VideoGenerationPartial, CompleteExternalVideo) =>
                VideoReadyForRightsReview,
            (VideoGenerationSubmitted | VideoGenerationPartial, FailExternalVideo) =>
                VideoGenerationFailed,
            (VideoGenerationSubmitted | VideoGenerationPartial, FailAssembly) =>
                VideoAssemblyFailed,
            (VideoAssemblyFailed, RetryAssembly) => VideoGenerationPartial,
            (VideoReadyForRightsReview, ApproveOutputRights(decision)) if decision.may_publish() =>
                VideoReadyForReview,
            (VideoReadyForRightsReview, ApproveOutputRights(_)) =>
                return Err(ProductionTransitionError::PublicationRightsRequired),
            (stage, Cancel) if !matches!(stage, VideoReadyForReview | Cancelled) => Cancelled,
            (from, event) => {
                let name = match event {
                    ApproveStory => "approve_story",
                    RejectStory => "reject_story",
                    ApproveVisualAssets => "approve_visual_assets",
                    QueueLocalRender => "queue_local_render",
                    CompleteLocalRender => "complete_local_render",
                    SubmitExternalVideo { .. } => "submit_external_video",
                    SubmitRemainingExternalVideo { .. } => "submit_remaining_external_video",
                    PartialExternalSubmission => "partial_external_submission",
                    CompleteExternalVideo => "complete_external_video",
                    FailExternalVideo => "fail_external_video",
                    FailAssembly => "fail_assembly",
                    RetryAssembly => "retry_assembly",
                    ApproveOutputRights(_) => "approve_output_rights",
                    Cancel => "cancel",
                };
                return Err(ProductionTransitionError::Invalid { from, event: name });
            }
        };
        Ok(next)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::RightsStatus;

    #[test]
    fn local_production_path_requires_ordered_approvals() {
        let stage = ProductionStage::StoryApprovalRequired
            .transition(ProductionEvent::ApproveStory).unwrap()
            .transition(ProductionEvent::ApproveVisualAssets).unwrap()
            .transition(ProductionEvent::QueueLocalRender).unwrap()
            .transition(ProductionEvent::CompleteLocalRender).unwrap();
        assert_eq!(stage, ProductionStage::VideoReadyForRightsReview);
    }

    #[test]
    fn external_submission_requires_explicit_confirmation() {
        let err = ProductionStage::VisualAssetsRequired
            .transition(ProductionEvent::SubmitExternalVideo { explicit_confirmation: false })
            .unwrap_err();
        assert_eq!(err, ProductionTransitionError::ExternalConfirmationRequired);
        assert_eq!(
            ProductionStage::VisualAssetsRequired
                .transition(ProductionEvent::SubmitExternalVideo { explicit_confirmation: true }).unwrap(),
            ProductionStage::VideoGenerationSubmitted
        );
    }

    #[test]
    fn partial_external_work_resumes_without_resubmitting_completed_work() {
        let stage = ProductionStage::VideoGenerationSubmitted
            .transition(ProductionEvent::PartialExternalSubmission).unwrap();
        assert_eq!(stage, ProductionStage::VideoGenerationPartial);
        assert_eq!(
            stage.transition(ProductionEvent::SubmitRemainingExternalVideo {
                explicit_confirmation: true, preserves_existing_task_ids: false
            }),
            Err(ProductionTransitionError::ExistingProviderTasksMustBePreserved)
        );
        let resumed = stage.transition(ProductionEvent::SubmitRemainingExternalVideo {
            explicit_confirmation: true, preserves_existing_task_ids: true
        }).unwrap();
        assert_eq!(resumed, ProductionStage::VideoGenerationSubmitted);
        assert_eq!(resumed.transition(ProductionEvent::CompleteExternalVideo).unwrap(),
                   ProductionStage::VideoReadyForRightsReview);
    }

    #[test]
    fn publication_and_training_rights_remain_separate() {
        let stage = ProductionStage::VideoReadyForRightsReview;
        let training_only = RightsDecision {
            status: RightsStatus::Approved,
            publication_allowed: false,
            training_allowed: true,
        };
        assert_eq!(stage.transition(ProductionEvent::ApproveOutputRights(training_only)),
                   Err(ProductionTransitionError::PublicationRightsRequired));
        let publication_only = RightsDecision {
            status: RightsStatus::Approved,
            publication_allowed: true,
            training_allowed: false,
        };
        assert_eq!(stage.transition(ProductionEvent::ApproveOutputRights(publication_only)).unwrap(),
                   ProductionStage::VideoReadyForReview);
    }

    #[test]
    fn failures_and_cancellation_are_explicit() {
        assert_eq!(
            ProductionStage::VideoGenerationSubmitted
                .transition(ProductionEvent::FailExternalVideo).unwrap(),
            ProductionStage::VideoGenerationFailed
        );
        assert_eq!(
            ProductionStage::VideoAssemblyFailed
                .transition(ProductionEvent::RetryAssembly).unwrap(),
            ProductionStage::VideoGenerationPartial
        );
        assert_eq!(
            ProductionStage::StoryApprovalRequired
                .transition(ProductionEvent::Cancel).unwrap(),
            ProductionStage::Cancelled
        );
        assert!(ProductionStage::Cancelled
            .transition(ProductionEvent::ApproveStory).is_err());
    }

    #[test]
    fn python_stage_names_round_trip_as_snake_case() {
        let json = serde_json::to_string(&ProductionStage::VideoReadyForRightsReview).unwrap();
        assert_eq!(json, "\"video_ready_for_rights_review\"");
        assert_eq!(serde_json::from_str::<ProductionStage>(&json).unwrap(),
                   ProductionStage::VideoReadyForRightsReview);
        assert_eq!(ProductionStage::VideoReadyForRightsReview.as_str(),
                   "video_ready_for_rights_review");
    }
}
