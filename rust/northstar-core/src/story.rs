//! Portable story, character-bible, and continuity contracts.
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};
use thiserror::Error;

pub const STORY_SCHEMA_VERSION: u16 = 1;

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ReferenceView { Front, ThreeQuarter, Profile, FullBody, Expression, Costume, VoiceSample }

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CharacterReference {
    pub asset_id: String,
    pub asset_sha256: String,
    pub view: ReferenceView,
    pub approved: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CharacterBible {
    pub character_id: String,
    pub canonical_name: String,
    pub immutable_identity: String,
    pub age_description: String,
    pub physical_traits: BTreeMap<String, String>,
    pub personality_traits: Vec<String>,
    pub voice_profile: Option<String>,
    pub default_costume_id: String,
    pub references: Vec<CharacterReference>,
    pub version: u32,
}

impl CharacterBible {
    pub fn validate(&self) -> Result<(), StoryError> {
        required(&self.character_id, "character_id")?;
        required(&self.canonical_name, "canonical_name")?;
        required(&self.immutable_identity, "immutable_identity")?;
        required(&self.default_costume_id, "default_costume_id")?;
        if self.version == 0 { return Err(StoryError::InvalidVersion); }
        if self.references.is_empty() { return Err(StoryError::MissingCharacterReferences(self.character_id.clone())); }
        let mut ids = BTreeSet::new();
        for r in &self.references {
            required(&r.asset_id, "reference.asset_id")?;
            if !is_sha256(&r.asset_sha256) { return Err(StoryError::InvalidDigest(r.asset_id.clone())); }
            if !ids.insert(r.asset_id.as_str()) { return Err(StoryError::DuplicateReference(r.asset_id.clone())); }
        }
        Ok(())
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Costume { pub costume_id: String, pub label: String, pub description: String, pub reference_asset_ids: Vec<String> }

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct LocationBible { pub location_id: String, pub name: String, pub visual_description: String, pub continuity_notes: Vec<String>, pub reference_asset_ids: Vec<String> }

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ShotPlan {
    pub shot_id: String,
    pub scene_id: String,
    pub order: u32,
    pub duration_seconds: u16,
    pub prompt: String,
    pub character_ids: Vec<String>,
    pub costume_by_character: BTreeMap<String, String>,
    pub location_id: String,
    pub previous_shot_id: Option<String>,
    pub required_reference_asset_ids: Vec<String>,
    pub continuity_notes: Vec<String>,
    pub target_aspect_ratio: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ScenePlan { pub scene_id: String, pub title: String, pub order: u32, pub time_and_place: String, pub story_purpose: String, pub shot_ids: Vec<String> }

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct StoryProject {
    pub schema_version: u16,
    pub project_id: String,
    pub title: String,
    pub language: String,
    pub target_duration_seconds: u32,
    pub characters: Vec<CharacterBible>,
    pub costumes: Vec<Costume>,
    pub locations: Vec<LocationBible>,
    pub scenes: Vec<ScenePlan>,
    pub shots: Vec<ShotPlan>,
    pub continuity_rules: Vec<String>,
}

impl StoryProject {
    pub fn validate(&self) -> Result<(), StoryError> {
        if self.schema_version != STORY_SCHEMA_VERSION { return Err(StoryError::UnsupportedSchema(self.schema_version)); }
        required(&self.project_id, "project_id")?;
        required(&self.title, "title")?;
        if self.target_duration_seconds == 0 { return Err(StoryError::ZeroTargetDuration); }
        ensure_unique(self.characters.iter().map(|x| x.character_id.as_str()), "character")?;
        ensure_unique(self.costumes.iter().map(|x| x.costume_id.as_str()), "costume")?;
        ensure_unique(self.locations.iter().map(|x| x.location_id.as_str()), "location")?;
        ensure_unique(self.scenes.iter().map(|x| x.scene_id.as_str()), "scene")?;
        ensure_unique(self.shots.iter().map(|x| x.shot_id.as_str()), "shot")?;
        let chars: BTreeSet<&str> = self.characters.iter().map(|x| x.character_id.as_str()).collect();
        let costumes: BTreeSet<&str> = self.costumes.iter().map(|x| x.costume_id.as_str()).collect();
        let locations: BTreeSet<&str> = self.locations.iter().map(|x| x.location_id.as_str()).collect();
        let scenes: BTreeSet<&str> = self.scenes.iter().map(|x| x.scene_id.as_str()).collect();
        let shots: BTreeSet<&str> = self.shots.iter().map(|x| x.shot_id.as_str()).collect();
        for c in &self.characters { c.validate()?; }
        for scene in &self.scenes {
            if scene.shot_ids.is_empty() { return Err(StoryError::EmptyScene(scene.scene_id.clone())); }
            for id in &scene.shot_ids { if !shots.contains(id.as_str()) { return Err(StoryError::UnknownShot(id.clone())); } }
        }
        for shot in &self.shots {
            required(&shot.prompt, "shot.prompt")?;
            if shot.duration_seconds == 0 { return Err(StoryError::ZeroShotDuration(shot.shot_id.clone())); }
            if !scenes.contains(shot.scene_id.as_str()) { return Err(StoryError::UnknownScene(shot.scene_id.clone())); }
            if !locations.contains(shot.location_id.as_str()) { return Err(StoryError::UnknownLocation(shot.location_id.clone())); }
            for id in &shot.character_ids {
                if !chars.contains(id.as_str()) { return Err(StoryError::UnknownCharacter(id.clone())); }
                let costume = shot.costume_by_character.get(id).ok_or_else(|| StoryError::MissingCostumeAssignment(id.clone()))?;
                if !costumes.contains(costume.as_str()) { return Err(StoryError::UnknownCostume(costume.clone())); }
            }
            for id in shot.costume_by_character.keys() {
                if !shot.character_ids.contains(id) { return Err(StoryError::CostumeForAbsentCharacter(id.clone())); }
            }
            if let Some(previous) = shot.previous_shot_id.as_deref() {
                if !shots.contains(previous) { return Err(StoryError::UnknownPreviousShot(previous.to_string())); }
                if previous == shot.shot_id { return Err(StoryError::SelfReferencingShot(shot.shot_id.clone())); }
            }
        }
        for scene in &self.scenes {
            let mut listed = scene.shot_ids.clone(); listed.sort();
            let mut actual: Vec<String> = self.shots.iter().filter(|s| s.scene_id == scene.scene_id).map(|s| s.shot_id.clone()).collect(); actual.sort();
            if listed != actual { return Err(StoryError::SceneShotMismatch(scene.scene_id.clone())); }
        }
        Ok(())
    }
    pub fn planned_duration_seconds(&self) -> u32 { self.shots.iter().map(|s| u32::from(s.duration_seconds)).sum() }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ContinuityObservation {
    pub shot_id: String, pub character_id: String,
    pub identity_score: u8, pub costume_score: u8, pub location_score: u8, pub motion_score: u8,
    pub evaluator_id: String, pub notes: Vec<String>,
}
impl ContinuityObservation {
    pub fn passes(&self, threshold: u8) -> bool {
        [self.identity_score, self.costume_score, self.location_score, self.motion_score].iter().all(|s| *s >= threshold)
    }
}

#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum StoryError {
    #[error("{0} must not be empty")] EmptyField(&'static str),
    #[error("unsupported story schema version {0}")] UnsupportedSchema(u16),
    #[error("target duration must be greater than zero")] ZeroTargetDuration,
    #[error("shot {0} has zero duration")] ZeroShotDuration(String),
    #[error("character {0} has no reference assets")] MissingCharacterReferences(String),
    #[error("asset {0} has invalid SHA-256")] InvalidDigest(String),
    #[error("duplicate reference {0}")] DuplicateReference(String),
    #[error("duplicate {0} identifier")] DuplicateIdentifier(&'static str),
    #[error("character version must be greater than zero")] InvalidVersion,
    #[error("scene {0} has no shots")] EmptyScene(String),
    #[error("unknown shot {0}")] UnknownShot(String),
    #[error("unknown scene {0}")] UnknownScene(String),
    #[error("unknown location {0}")] UnknownLocation(String),
    #[error("unknown character {0}")] UnknownCharacter(String),
    #[error("unknown costume {0}")] UnknownCostume(String),
    #[error("character {0} lacks a costume assignment")] MissingCostumeAssignment(String),
    #[error("costume assigned to absent character {0}")] CostumeForAbsentCharacter(String),
    #[error("unknown previous shot {0}")] UnknownPreviousShot(String),
    #[error("shot {0} references itself")] SelfReferencingShot(String),
    #[error("scene {0} shot list does not match shot records")] SceneShotMismatch(String),
}
fn required(v: &str, field: &'static str) -> Result<(), StoryError> { if v.trim().is_empty() { Err(StoryError::EmptyField(field)) } else { Ok(()) } }
fn is_sha256(v: &str) -> bool { v.len() == 64 && v.bytes().all(|b| b.is_ascii_hexdigit()) }
fn ensure_unique<'a>(values: impl Iterator<Item=&'a str>, kind: &'static str) -> Result<(), StoryError> {
    let mut seen = BTreeSet::new(); for v in values { if !seen.insert(v) { return Err(StoryError::DuplicateIdentifier(kind)); } } Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn fixture() -> StoryProject {
        let c = CharacterBible { character_id:"c1".into(), canonical_name:"Mira".into(), immutable_identity:"fixed face and body".into(), age_description:"adult".into(), physical_traits:BTreeMap::new(), personality_traits:vec!["curious".into()], voice_profile:None, default_costume_id:"outfit1".into(), references:vec![CharacterReference{asset_id:"ref1".into(),asset_sha256:"a".repeat(64),view:ReferenceView::Front,approved:true}], version:1 };
        let mk = |id:&str, order:u32, prev:Option<&str>| ShotPlan { shot_id:id.into(),scene_id:"scene1".into(),order,duration_seconds:8,prompt:"Mira enters".into(),character_ids:vec!["c1".into()],costume_by_character:BTreeMap::from([("c1".into(),"outfit1".into())]),location_id:"loc1".into(),previous_shot_id:prev.map(str::to_string),required_reference_asset_ids:vec!["ref1".into()],continuity_notes:vec![],target_aspect_ratio:"16:9".into() };
        StoryProject { schema_version:1,project_id:"p1".into(),title:"Pilot".into(),language:"en".into(),target_duration_seconds:16,characters:vec![c],costumes:vec![Costume{costume_id:"outfit1".into(),label:"Default".into(),description:"Blue coat".into(),reference_asset_ids:vec![]}],locations:vec![LocationBible{location_id:"loc1".into(),name:"Cafe".into(),visual_description:"Warm cafe".into(),continuity_notes:vec![],reference_asset_ids:vec![]}],scenes:vec![ScenePlan{scene_id:"scene1".into(),title:"Arrival".into(),order:1,time_and_place:"Evening".into(),story_purpose:"Introduction".into(),shot_ids:vec!["s1".into(),"s2".into()]}],shots:vec![mk("s1",1,None),mk("s2",2,Some("s1"))],continuity_rules:vec!["Face remains stable".into()] }
    }
    #[test] fn valid_project_and_duration() { let p=fixture(); assert!(p.validate().is_ok()); assert_eq!(p.planned_duration_seconds(),16); }
    #[test] fn project_round_trips_portable_json() { let p=fixture(); assert_eq!(serde_json::from_str::<StoryProject>(&serde_json::to_string(&p).unwrap()).unwrap(),p); }
    #[test] fn missing_character_reference_fails() { let mut p=fixture(); p.characters[0].references.clear(); assert_eq!(p.validate(),Err(StoryError::MissingCharacterReferences("c1".into()))); }
    #[test] fn unknown_character_fails() { let mut p=fixture(); p.shots[0].character_ids=vec!["missing".into()]; assert_eq!(p.validate(),Err(StoryError::UnknownCharacter("missing".into()))); }
    #[test] fn unknown_previous_shot_fails() { let mut p=fixture(); p.shots[1].previous_shot_id=Some("missing".into()); assert_eq!(p.validate(),Err(StoryError::UnknownPreviousShot("missing".into()))); }
    #[test] fn scene_must_list_all_its_shots() { let mut p=fixture(); p.scenes[0].shot_ids.pop(); assert_eq!(p.validate(),Err(StoryError::SceneShotMismatch("scene1".into()))); }
    #[test] fn continuity_checks_all_dimensions() { let o=ContinuityObservation{shot_id:"s1".into(),character_id:"c1".into(),identity_score:99,costume_score:95,location_score:95,motion_score:40,evaluator_id:"manual-v1".into(),notes:vec![]}; assert!(!o.passes(80)); }
}
