//! Durable queue handler for the local CPU-only motion-graphics renderer.
//! Task payloads accept relative output paths only; no provider or GPU calls occur.
use crate::{cpu_media::{render_cpu_video, CpuScene, CpuVideoRequest}, queue::{QueueError, QueueRepository, TaskRecord}};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{fs, path::{Component, Path, PathBuf}, process::Command};
use uuid::Uuid;

#[derive(Debug, thiserror::Error)]
pub enum CpuWorkerError {
    #[error("invalid task payload: {0}")] Invalid(String),
    #[error("render failed: {0}")] Render(#[from] crate::cpu_media::CpuMediaError),
    #[error("queue failed: {0}")] Queue(#[from] QueueError),
    #[error("filesystem failed: {0}")] Io(#[from] std::io::Error),
    #[error("video probe failed: {0}")] Probe(String),
    #[error("task is not a Northstar CPU render task")] WrongTask,
}
fn required_u32(payload: &Value, field: &str) -> Result<u32,CpuWorkerError> {
    let value=payload.get(field).and_then(Value::as_u64).ok_or_else(||CpuWorkerError::Invalid(format!("{field} is required and must be an integer")))?;
    u32::try_from(value).map_err(|_|CpuWorkerError::Invalid(format!("{field} is out of range")))
}
fn safe_relative_path(value: &str) -> Result<PathBuf, CpuWorkerError> {
    let path=Path::new(value);
    if value.trim().is_empty() || path.is_absolute() || path.components().any(|c| !matches!(c,Component::Normal(_))) {
        return Err(CpuWorkerError::Invalid("output_path must be a clean relative path without '.', '..' or root components".into()));
    }
    Ok(path.to_path_buf())
}
fn sha256(path: &Path) -> Result<String,CpuWorkerError> {
    let bytes=fs::read(path)?;
    let digest=Sha256::digest(&bytes);
    Ok(format!("{digest:x}"))
}
fn probe_duration(path: &Path) -> Result<f64,CpuWorkerError> {
    let output=Command::new("ffprobe")
        .args(["-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1"])
        .arg(path).output()?;
    if !output.status.success() { return Err(CpuWorkerError::Probe(String::from_utf8_lossy(&output.stderr).chars().take(500).collect())); }
    let raw=String::from_utf8_lossy(&output.stdout);
    raw.trim().parse::<f64>().map_err(|_|CpuWorkerError::Probe("ffprobe returned an invalid duration".into()))
}
pub fn enqueue_cpu_render(queue: &mut QueueRepository, payload: Value, idempotency_key: impl Into<String>) -> Result<TaskRecord,CpuWorkerError> {
    let mut task=TaskRecord::new("production.cpu_render",idempotency_key,payload);
    task.max_attempts=2;
    Ok(queue.enqueue(&task)?)
}
fn render_payload(task: &TaskRecord, output_root: &Path) -> Result<Value,CpuWorkerError> {
    if task.task_type != "production.cpu_render" { return Err(CpuWorkerError::WrongTask); }
    let p=&task.payload;
    let output_rel=safe_relative_path(p.get("output_path").and_then(Value::as_str).ok_or_else(||CpuWorkerError::Invalid("output_path is required".into()))?)?;
    let width=required_u32(p,"width")?;
    let height=required_u32(p,"height")?;
    let fps=required_u32(p,"fps")?;
    let scenes:Vec<CpuScene>=serde_json::from_value(p.get("scenes").cloned().ok_or_else(||CpuWorkerError::Invalid("scenes is required".into()))?)
        .map_err(|e|CpuWorkerError::Invalid(format!("scenes: {e}")))?;
    fs::create_dir_all(output_root)?;
    let root=output_root.canonicalize()?;
    let output=root.join(output_rel);
    let parent=output.parent().ok_or_else(||CpuWorkerError::Invalid("output path has no parent".into()))?;
    fs::create_dir_all(parent)?;
    let parent=parent.canonicalize()?;
    if !parent.starts_with(&root) { return Err(CpuWorkerError::Invalid("output path escapes output root".into())); }
    let output=parent.join(output.file_name().ok_or_else(||CpuWorkerError::Invalid("output filename is missing".into()))?);
    if output.extension().and_then(|v|v.to_str()) != Some("mp4") {
        return Err(CpuWorkerError::Invalid("output_path must end in .mp4".into()));
    }
    if output.exists() || fs::symlink_metadata(&output).is_ok() {
        return Err(CpuWorkerError::Invalid("output file already exists; refusing to overwrite".into()));
    }
    let work=root.join(format!(".northstar-work-{}",task.id));
    let request=CpuVideoRequest{width,height,fps,output:output.clone(),scenes};
    render_cpu_video(&request,&work)?;
    let metadata=fs::metadata(&output)?;
    if metadata.len()<1024 { return Err(CpuWorkerError::Invalid("rendered MP4 is unexpectedly small".into())); }
    let duration=probe_duration(&output)?;
    if !(1.0..=600.0).contains(&duration) { return Err(CpuWorkerError::Invalid("rendered MP4 duration outside accepted 1..600 seconds".into())); }
    let digest=sha256(&output)?;
    Ok(json!({
        "asset_type":"video_file",
        "output_path":output.to_string_lossy(),
        "sha256":digest,
        "file_size_bytes":metadata.len(),
        "duration_seconds":duration,
        "container":"mp4",
        "video_codec":"h264",
        "audio_present":false,
        "generation_engine":"northstar_cpu_motion_graphics",
        "gpu_used":false,
        "approval":"pending",
        "publication_allowed":false,
        "training_allowed":false,
        "rights_status":"unreviewed",
        "quality_status":"technical_probe_passed"
    }))
}
/// Claim and execute at most one explicitly queued CPU render task.
/// Uses a 24-hour lease to avoid expiring during slow CPU encoding.
pub fn run_cpu_render_once(queue: &mut QueueRepository, output_root: &Path) -> Result<Option<TaskRecord>,CpuWorkerError> {
    let Some(claimed)=queue.claim_type("production.cpu_render",86400)? else { return Ok(None); };
    let token=claimed.claim_token.ok_or_else(||CpuWorkerError::Invalid("claimed task has no fencing token".into()))?;
    match render_payload(&claimed,output_root) {
        Ok(result)=>Ok(Some(queue.complete(claimed.id,token,result)?)),
        Err(error)=>{
            let _=queue.fail(claimed.id,token,&error.to_string(),0)?;
            Err(error)
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::tempdir;
    #[test] fn rejects_absolute_and_traversal_paths() {
        assert!(safe_relative_path("../escape.mp4").is_err());
        assert!(safe_relative_path("/tmp/escape.mp4").is_err());
        assert!(safe_relative_path("safe/output.mp4").is_ok());
    }
    #[test] fn enqueue_is_idempotent_and_typed() {
        let mut q=QueueRepository::open_in_memory().unwrap();
        let payload=json!({"output_path":"drafts/demo.mp4","width":320,"height":320,"fps":12,"scenes":[]});
        let a=enqueue_cpu_render(&mut q,payload.clone(),"cpu:demo").unwrap();
        let b=enqueue_cpu_render(&mut q,payload,"cpu:demo").unwrap();
        assert_eq!(a.id,b.id); assert_eq!(a.task_type,"production.cpu_render");
        assert_eq!(a.max_attempts,2);
    }
    #[test] fn rejects_existing_output_and_non_mp4_extension() {
        let root=tempdir().unwrap();
        let existing=root.path().join("existing.mp4");
        fs::write(&existing,b"do not overwrite").unwrap();
        let t=TaskRecord::new("production.cpu_render","exists",json!({"output_path":"existing.mp4","width":320,"height":320,"fps":12,"scenes":[]}));
        assert!(render_payload(&t,root.path()).is_err());
        let t=TaskRecord::new("production.cpu_render","extension",json!({"output_path":"drafts/demo.mov","width":320,"height":320,"fps":12,"scenes":[]}));
        assert!(render_payload(&t,root.path()).is_err());
        assert_eq!(fs::read(existing).unwrap(),b"do not overwrite");
    }
    #[test] fn rejects_wrong_task_type() {
        let root=tempdir().unwrap();
        let t=TaskRecord::new("external.video","x",Value::Null);
        assert!(matches!(render_payload(&t,root.path()),Err(CpuWorkerError::WrongTask)));
    }
    #[test] fn rejects_path_traversal_payload_before_writing() {
        let root=tempdir().unwrap();
        let t=TaskRecord::new("production.cpu_render","x",json!({"output_path":"../escape.mp4","width":320,"height":320,"fps":12,"scenes":[]}));
        assert!(render_payload(&t,root.path()).is_err());
        assert_eq!(fs::read_dir(root.path()).unwrap().count(),0);
    }
    #[test] fn durable_queue_executes_real_cpu_mp4_and_keeps_rights_pending() {
        if Command::new("ffmpeg").arg("-version").output().is_err() || Command::new("ffprobe").arg("-version").output().is_err() { return; }
        let root=tempdir().unwrap();
        let mut queue=QueueRepository::open_in_memory().unwrap();
        let payload=json!({
            "output_path":"drafts/queue-proof.mp4","width":320,"height":320,"fps":12,
            "scenes":[{"title":"Northstar queue proof","eyebrow":"CPU ONLY","duration_seconds":1,
                "start_rgb":[35,20,25],"end_rgb":[180,110,120],"seed":19}]
        });
        let queued=enqueue_cpu_render(&mut queue,payload,"test:cpu-render:proof").unwrap();
        assert_eq!(queued.status,"queued");
        let done=run_cpu_render_once(&mut queue,root.path()).unwrap().unwrap();
        assert_eq!(done.id,queued.id);
        assert_eq!(done.status,"succeeded");
        assert_eq!(done.result["gpu_used"],false);
        assert_eq!(done.result["publication_allowed"],false);
        assert_eq!(done.result["training_allowed"],false);
        assert!(done.result["sha256"].as_str().unwrap().len()==64);
        assert!(root.path().join("drafts/queue-proof.mp4").metadata().unwrap().len()>1000);
    }
    #[test] fn result_rights_are_fail_closed_by_contract() {
        let source=include_str!("cpu_worker.rs");
        assert!(source.contains("\"publication_allowed\":false"));
        assert!(source.contains("\"training_allowed\":false"));
        assert!(source.contains("\"gpu_used\":false"));
    }
}
