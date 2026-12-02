//! Durable queue handler for the local CPU-only motion-graphics renderer.
//! Task payloads accept relative output paths only; no provider or GPU calls occur.
use crate::{cpu_media::{render_cpu_video, CpuScene, CpuVideoRequest}, queue::{QueueError, QueueRepository, TaskRecord}};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{fs, io::Write, path::{Component, Path, PathBuf}, process::Command};

#[derive(Debug, thiserror::Error)]
pub enum CpuWorkerError {
    #[error("invalid task payload: {0}")] Invalid(String),
    #[error("render failed: {0}")] Render(#[from] crate::cpu_media::CpuMediaError),
    #[error("queue failed: {0}")] Queue(#[from] QueueError),
    #[error("filesystem failed: {0}")] Io(#[from] std::io::Error),
    #[error("JSON failed: {0}")] Json(#[from] serde_json::Error),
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
fn payload_sha256(payload: &Value) -> Result<String,CpuWorkerError> {
    let bytes=serde_json::to_vec(payload)?;
    Ok(format!("{:x}",Sha256::digest(bytes)))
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
fn has_stream(path: &Path, selector: &str) -> Result<bool,CpuWorkerError> {
    let output=Command::new("ffprobe").args(["-v","error","-select_streams",selector,"-show_entries","stream=index","-of","csv=p=0"]).arg(path).output()?;
    if !output.status.success() { return Err(CpuWorkerError::Probe(String::from_utf8_lossy(&output.stderr).chars().take(500).collect())); }
    Ok(!String::from_utf8_lossy(&output.stdout).trim().is_empty())
}
fn srt_time(milliseconds: u64) -> String {
    let hours=milliseconds/3_600_000;
    let minutes=(milliseconds/60_000)%60;
    let seconds=(milliseconds/1_000)%60;
    let millis=milliseconds%1_000;
    format!("{hours:02}:{minutes:02}:{seconds:02},{millis:03}")
}
fn write_scene_srt(scenes: &[CpuScene], captions: &[String], path: &Path) -> Result<(),CpuWorkerError> {
    if captions.len()!=scenes.len() { return Err(CpuWorkerError::Invalid("caption_lines must contain exactly one line per scene".into())); }
    let mut file=fs::File::create(path)?;
    let mut cursor=0u64;
    for (index,scene) in scenes.iter().enumerate() {
        let end=cursor+u64::from(scene.duration_seconds)*1000;
        writeln!(file,"{}\n{} --> {}\n{}\n",index+1,srt_time(cursor),srt_time(end),captions[index])?;
        cursor=end;
    }
    Ok(())
}
fn generate_offline_narration(payload: &Value, work: &Path) -> Result<Option<PathBuf>,CpuWorkerError> {
    let Some(text)=payload.get("narration_text").and_then(Value::as_str) else { return Ok(None); };
    if text.trim().is_empty() { return Ok(None); }
    if text.chars().count()>5000 { return Err(CpuWorkerError::Invalid("narration_text exceeds 5000 characters".into())); }
    let voice=payload.get("narration_voice").and_then(Value::as_str).unwrap_or("en-us");
    if voice.is_empty() || voice.len()>32 || !voice.chars().all(|c|c.is_ascii_alphanumeric()||c=='-'||c=='_') {
        return Err(CpuWorkerError::Invalid("narration_voice contains unsupported characters".into()));
    }
    let speed=payload.get("narration_speed").and_then(Value::as_u64).unwrap_or(165);
    if !(80..=260).contains(&speed) { return Err(CpuWorkerError::Invalid("narration_speed must be 80..260 words per minute".into())); }
    let wav=work.join("narration.wav");
    let status=Command::new("espeak-ng").args(["-v",voice,"-s",&speed.to_string(),"-w"]).arg(&wav).arg(text).status()
        .map_err(|e|CpuWorkerError::Invalid(format!("offline narration requires espeak-ng: {e}")))?;
    if !status.success() { return Err(CpuWorkerError::Invalid("espeak-ng narration generation failed".into())); }
    if fs::metadata(&wav)?.len()<1024 { return Err(CpuWorkerError::Invalid("offline narration output is unexpectedly small".into())); }
    Ok(Some(wav))
}
fn mux_audio_and_captions(video: &Path, audio: Option<&Path>, srt: &Path, duration: f64, work: &Path) -> Result<(),CpuWorkerError> {
    let muxed=work.join("final-with-audio-captions.mp4");
    let mut command=Command::new("ffmpeg");
    command.args(["-hide_banner","-loglevel","error","-y","-i"]).arg(video);
    if let Some(audio)=audio { command.arg("-i").arg(audio); }
    command.args(["-f","srt","-i"]).arg(srt).args(["-map","0:v:0"]);
    if audio.is_some() { command.args(["-map","1:a:0"]); } else { command.arg("-an"); }
    let subtitle_input=if audio.is_some() { "2:0" } else { "1:0" };
    command.args(["-map",subtitle_input,"-c:v","copy"]);
    if audio.is_some() { command.args(["-c:a","aac","-b:a","128k","-af","apad"]); }
    command.args(["-c:s","mov_text","-t"]).arg(format!("{duration:.3}")).arg(&muxed);
    let status=command.status()?;
    if !status.success() { return Err(CpuWorkerError::Probe(format!("FFmpeg audio/caption mux exited with {status}"))); }
    fs::rename(muxed,video)?;
    Ok(())
}
pub fn enqueue_cpu_render(queue: &mut QueueRepository, payload: Value, idempotency_key: impl Into<String>) -> Result<TaskRecord,CpuWorkerError> {
    let mut task=TaskRecord::new("production.cpu_render",idempotency_key,payload);
    task.max_attempts=2;
    Ok(queue.enqueue(&task)?)
}
fn existing_render_receipt(task: &TaskRecord, output: &Path, receipt_path: &Path, payload_digest: &str) -> Result<Value,CpuWorkerError> {
    if !output.exists() { return Err(CpuWorkerError::Invalid("render output missing during receipt recovery".into())); }
    if !receipt_path.exists() { return Err(CpuWorkerError::Invalid("existing output has no Northstar receipt; refusing to assume it is valid".into())); }
    let receipt:Value=serde_json::from_slice(&fs::read(receipt_path)?)?;
    if receipt["task_id"].as_str()!=Some(&task.id.to_string()) || receipt["payload_sha256"].as_str()!=Some(payload_digest) {
        return Err(CpuWorkerError::Invalid("existing output receipt does not match this task and payload".into()));
    }
    let digest=sha256(output)?;
    if receipt["output_sha256"].as_str()!=Some(&digest) {
        return Err(CpuWorkerError::Invalid("existing output digest does not match its receipt".into()));
    }
    let metadata=fs::metadata(output)?;
    let duration=probe_duration(output)?;
    if !(1.0..=600.0).contains(&duration) || (receipt["duration_seconds"].as_f64().unwrap_or(-1.0)-duration).abs()>0.05 {
        return Err(CpuWorkerError::Invalid("existing output duration does not match its receipt".into()));
    }
    let audio_present=has_stream(output,"a:0")?;
    let subtitles_present=has_stream(output,"s:0")?;
    Ok(json!({
        "asset_type":"video_file","output_path":output.to_string_lossy(),"sha256":digest,
        "file_size_bytes":metadata.len(),"duration_seconds":duration,"container":"mp4","video_codec":"h264",
        "audio_present":audio_present,"subtitles_present":subtitles_present,
        "generation_engine":"northstar_cpu_motion_graphics","gpu_used":false,"approval":"pending",
        "publication_allowed":false,"training_allowed":false,"rights_status":"unreviewed",
        "quality_status":"technical_probe_passed","recovered_from_receipt":true
    }))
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
    if fs::symlink_metadata(&output).map(|m|m.file_type().is_symlink()).unwrap_or(false) {
        return Err(CpuWorkerError::Invalid("output path must not be a symbolic link".into()));
    }
    let receipt_path=output.with_file_name(format!("{}.northstar.json",output.file_name().unwrap().to_string_lossy()));
    let request_payload_digest=payload_sha256(p)?;
    if output.exists() {
        return existing_render_receipt(task,&output,&receipt_path,&request_payload_digest);
    }
    let work=root.join(format!(".northstar-work-{}",task.id));
    fs::create_dir_all(&work)?;
    let request=CpuVideoRequest{width,height,fps,output:output.clone(),scenes};
    render_cpu_video(&request,&work)?;
    let silent_duration=probe_duration(&output)?;
    let srt=work.join("captions.srt");
    let captions:Vec<String>=if let Some(values)=p.get("caption_lines").and_then(Value::as_array) {
        values.iter().map(|v|v.as_str().map(str::to_owned).ok_or_else(||CpuWorkerError::Invalid("caption_lines entries must be strings".into()))).collect::<Result<_,_>>()?
    } else { request.scenes.iter().map(|scene|scene.title.clone()).collect() };
    if captions.iter().any(|line|line.trim().is_empty()||line.chars().count()>500) {
        return Err(CpuWorkerError::Invalid("caption lines must be non-empty and at most 500 characters".into()));
    }
    write_scene_srt(&request.scenes,&captions,&srt)?;
    let narration=generate_offline_narration(p,&work)?;
    if let Some(audio)=narration.as_deref() {
        let audio_duration=probe_duration(audio)?;
        if audio_duration>silent_duration+0.5 {
            return Err(CpuWorkerError::Invalid(format!("narration is too long ({audio_duration:.2}s) for the video ({silent_duration:.2}s); shorten the script or increase scene durations")));
        }
    }
    mux_audio_and_captions(&output,narration.as_deref(),&srt,silent_duration,&work)?;
    let audio_present=has_stream(&output,"a:0")?;
    let subtitles_present=has_stream(&output,"s:0")?;
    let metadata=fs::metadata(&output)?;
    if metadata.len()<1024 { return Err(CpuWorkerError::Invalid("rendered MP4 is unexpectedly small".into())); }
    let duration=probe_duration(&output)?;
    if !(1.0..=600.0).contains(&duration) { return Err(CpuWorkerError::Invalid("rendered MP4 duration outside accepted 1..600 seconds".into())); }
    let digest=sha256(&output)?;
    let result=json!({
        "asset_type":"video_file",
        "output_path":output.to_string_lossy(),
        "sha256":digest,
        "file_size_bytes":metadata.len(),
        "duration_seconds":duration,
        "container":"mp4",
        "video_codec":"h264",
        "audio_present":audio_present,
        "subtitles_present":subtitles_present,
        "generation_engine":"northstar_cpu_motion_graphics",
        "gpu_used":false,
        "approval":"pending",
        "publication_allowed":false,
        "training_allowed":false,
        "rights_status":"unreviewed",
        "quality_status":"technical_probe_passed",
        "recovered_from_receipt":false
    });
    let receipt=json!({
        "task_id":task.id.to_string(),
        "payload_sha256":request_payload_digest,
        "output_sha256":digest,
        "duration_seconds":duration,
        "file_size_bytes":metadata.len()
    });
    let receipt_tmp=receipt_path.with_extension("northstar.json.tmp");
    let mut receipt_file=fs::File::create(&receipt_tmp)?;
    receipt_file.write_all(&serde_json::to_vec_pretty(&receipt)?)?;
    receipt_file.sync_all()?;
    fs::rename(receipt_tmp,&receipt_path)?;
    Ok(result)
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
        assert_eq!(done.result["audio_present"],false);
        assert_eq!(done.result["subtitles_present"],true);
        assert_eq!(done.result["recovered_from_receipt"],false);
        assert!(root.path().join("drafts/queue-proof.mp4").metadata().unwrap().len()>1000);
        let recovered=render_payload(&queued,root.path()).unwrap();
        assert_eq!(recovered["recovered_from_receipt"],true);
        assert_eq!(recovered["sha256"],done.result["sha256"]);
    }
    #[test] fn result_rights_are_fail_closed_by_contract() {
        let source=include_str!("cpu_worker.rs");
        assert!(source.contains("\"publication_allowed\":false"));
        assert!(source.contains("\"training_allowed\":false"));
        assert!(source.contains("\"gpu_used\":false"));
    }
}
