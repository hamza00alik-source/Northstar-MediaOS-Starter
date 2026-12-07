//! Rust-native domain primitives for Northstar MediaOS.
//! External effects are explicit: this crate does not call providers or publish media.

use std::fmt;

pub mod queue;
pub mod production;
pub mod generation;
pub mod generation_adapter;
pub mod process_worker;
pub mod media_probe;
pub mod cpu_media;
pub mod cpu_worker;
pub mod minilab;
pub mod story;
pub mod longform;
pub mod longform_assembly;
pub mod learning;
pub mod dataset;
pub mod mobile;
#[cfg(target_os = "android")]
pub mod android_ffi;
pub mod engine_registry;
pub mod shot_pipeline;
pub mod shot_store;
pub mod shot_worker;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum JobState { Queued, Running, Succeeded, Failed, Cancelled }

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum JobEvent { Claim, Complete, Fail, Retry, Cancel }

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct InvalidTransition { pub from: JobState, pub event: JobEvent }

impl fmt::Display for InvalidTransition {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "event {:?} is invalid from state {:?}", self.event, self.from)
    }
}
impl std::error::Error for InvalidTransition {}

impl JobState {
    /// Explicit, fail-closed lifecycle transition. Retry is never implicit.
    pub fn transition(self, event: JobEvent) -> Result<Self, InvalidTransition> {
        use JobEvent::*;
        use JobState::*;
        match (self, event) {
            (Queued, Claim) => Ok(Running),
            (Queued, Cancel) | (Running, Cancel) => Ok(Cancelled),
            (Running, Complete) => Ok(Succeeded),
            (Running, Fail) => Ok(Failed),
            (Failed, Retry) => Ok(Queued),
            _ => Err(InvalidTransition { from: self, event }),
        }
    }
    pub fn is_terminal(self) -> bool { matches!(self, Self::Succeeded | Self::Cancelled) }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct JobId(String);
impl JobId {
    pub fn new(value: impl Into<String>) -> Result<Self, &'static str> {
        let value = value.into();
        if value.trim().is_empty() { return Err("job id must not be empty"); }
        if value.len() > 128 { return Err("job id must be at most 128 bytes"); }
        Ok(Self(value))
    }
    pub fn as_str(&self) -> &str { &self.0 }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum RightsStatus { Unreviewed, Approved, Restricted, Rejected }

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RightsDecision {
    pub status: RightsStatus,
    pub publication_allowed: bool,
    pub training_allowed: bool,
}
impl RightsDecision {
    pub fn may_publish(&self) -> bool {
        self.status == RightsStatus::Approved && self.publication_allowed
    }
    pub fn may_train(&self) -> bool {
        self.status == RightsStatus::Approved && self.training_allowed
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn valid_job_lifecycle() {
        assert_eq!(JobState::Queued.transition(JobEvent::Claim), Ok(JobState::Running));
        assert_eq!(JobState::Running.transition(JobEvent::Complete), Ok(JobState::Succeeded));
    }
    #[test] fn retry_is_explicit() {
        assert_eq!(JobState::Failed.transition(JobEvent::Retry), Ok(JobState::Queued));
        assert!(JobState::Succeeded.transition(JobEvent::Retry).is_err());
    }
    #[test] fn invalid_transitions_fail_closed() {
        assert!(JobState::Queued.transition(JobEvent::Complete).is_err());
        assert!(JobState::Cancelled.transition(JobEvent::Claim).is_err());
    }
    #[test] fn terminal_states_are_detected() {
        assert!(JobState::Succeeded.is_terminal());
        assert!(JobState::Cancelled.is_terminal());
        assert!(!JobState::Failed.is_terminal());
    }
    #[test] fn job_id_is_validated() {
        assert!(JobId::new("run-123").is_ok());
        assert!(JobId::new("  ").is_err());
        assert!(JobId::new("x".repeat(129)).is_err());
    }
    #[test] fn rights_are_separate_and_fail_closed() {
        let unreviewed = RightsDecision { status: RightsStatus::Unreviewed, publication_allowed: true, training_allowed: true };
        assert!(!unreviewed.may_publish());
        assert!(!unreviewed.may_train());
        let approved = RightsDecision { status: RightsStatus::Approved, publication_allowed: true, training_allowed: false };
        assert!(approved.may_publish());
        assert!(!approved.may_train());
    }
}
