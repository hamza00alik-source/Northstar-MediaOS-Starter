//! Independent ffprobe validation for generated video files.
use serde::Deserialize;
use std::{fs, io::Read, path::Path, process::{Command,Stdio}, thread, time::{Duration,Instant}};
use thiserror::Error;
const MAX_OUTPUT:u64=128*1024;

#[derive(Debug,Error)]
pub enum MediaProbeError {
    #[error("invalid ffprobe configuration: {0}")] Configuration(String),
    #[error("ffprobe could not start: {0}")] Launch(String),
    #[error("ffprobe timed out")] Timeout,
    #[error("ffprobe failed: {0}")] Failed(String),
    #[error("ffprobe output exceeded the size limit")] OutputTooLarge,
    #[error("ffprobe returned invalid JSON: {0}")] InvalidJson(String),
    #[error("file is not a valid MP4-family video")] NotVideo,
    #[error("video stream metadata is invalid")] InvalidStream,
    #[error("video metadata does not match the generation receipt")] ReceiptMismatch,
    #[error("file inspection failed: {0}")] Io(String),
}
#[derive(Debug,Clone,PartialEq)]
pub struct VideoProbe {
    pub container:String, pub codec:String, pub width:u32, pub height:u32,
    pub fps_num:u32, pub fps_den:u32, pub duration_seconds:f64,
    pub audio_streams:usize, pub subtitle_streams:usize,
}
#[derive(Deserialize)]
struct Document { format:Option<Format>, streams:Option<Vec<Stream>> }
#[derive(Deserialize)]
struct Format { format_name:Option<String>, duration:Option<String> }
#[derive(Deserialize)]
struct Stream { codec_type:Option<String>, codec_name:Option<String>, width:Option<u32>, height:Option<u32>, r_frame_rate:Option<String> }

fn parse_rate(value:&str)->Option<(u32,u32)> {
    let (n,d)=value.split_once('/')?;
    let n=n.parse::<u32>().ok()?; let d=d.parse::<u32>().ok()?;
    if n==0||d==0 {None} else {Some((n,d))}
}
pub fn parse_video_probe_json(bytes:&[u8])->Result<VideoProbe,MediaProbeError> {
    let doc:Document=serde_json::from_slice(bytes).map_err(|e|MediaProbeError::InvalidJson(e.to_string()))?;
    let fmt=doc.format.ok_or(MediaProbeError::NotVideo)?;
    let container=fmt.format_name.ok_or(MediaProbeError::NotVideo)?;
    if !container.split(',').any(|v|matches!(v,"mp4"|"mov"|"3gp"|"3g2"|"mj2")) {return Err(MediaProbeError::NotVideo);}
    let duration_seconds=fmt.duration.and_then(|v|v.parse::<f64>().ok()).filter(|v|v.is_finite()&&*v>0.0).ok_or(MediaProbeError::InvalidStream)?;
    let streams=doc.streams.ok_or(MediaProbeError::NotVideo)?;
    let video=streams.iter().find(|s|s.codec_type.as_deref()==Some("video")).ok_or(MediaProbeError::NotVideo)?;
    let codec=video.codec_name.clone().filter(|v|!v.trim().is_empty()).ok_or(MediaProbeError::InvalidStream)?;
    let width=video.width.filter(|v|*v>0).ok_or(MediaProbeError::InvalidStream)?;
    let height=video.height.filter(|v|*v>0).ok_or(MediaProbeError::InvalidStream)?;
    let (fps_num,fps_den)=parse_rate(video.r_frame_rate.as_deref().unwrap_or("")).ok_or(MediaProbeError::InvalidStream)?;
    Ok(VideoProbe{container,codec,width,height,fps_num,fps_den,duration_seconds,
        audio_streams:streams.iter().filter(|s|s.codec_type.as_deref()==Some("audio")).count(),
        subtitle_streams:streams.iter().filter(|s|s.codec_type.as_deref()==Some("subtitle")).count()})
}
fn read_capped<R:Read>(reader:R,limit:u64)->std::io::Result<(Vec<u8>,bool)> {
    let mut reader=reader; let mut kept=Vec::new(); let mut overflow=false; let mut total=0u64; let mut buf=[0u8;4096];
    loop {let n=reader.read(&mut buf)?;if n==0{break;}let keep=limit.saturating_sub(total).min(n as u64) as usize;
        kept.extend_from_slice(&buf[..keep]);total=total.saturating_add(n as u64);if keep<n{overflow=true;}}
    Ok((kept,overflow))
}
pub fn probe_video(executable:&Path,video:&Path,timeout:Duration)->Result<VideoProbe,MediaProbeError> {
    if !executable.is_absolute()||timeout.is_zero()||timeout>Duration::from_secs(600) {
        return Err(MediaProbeError::Configuration("absolute ffprobe path and timeout <= 10 minutes required".into()));
    }
    let exe=executable.canonicalize().map_err(|e|MediaProbeError::Configuration(e.to_string()))?;
    if !fs::metadata(&exe).map_err(|e|MediaProbeError::Configuration(e.to_string()))?.is_file(){return Err(MediaProbeError::Configuration("ffprobe must be a regular file".into()));}
    let path=video.canonicalize().map_err(|e|MediaProbeError::Io(e.to_string()))?;
    if !fs::metadata(&path).map_err(|e|MediaProbeError::Io(e.to_string()))?.is_file(){return Err(MediaProbeError::NotVideo);}
    let mut child=Command::new(exe).args(["-v","error","-show_entries","format=format_name,duration:stream=codec_type,codec_name,width,height,r_frame_rate","-of","json"])
        .arg(path).env_clear().stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn().map_err(|e|MediaProbeError::Launch(e.to_string()))?;
    let out=child.stdout.take().ok_or_else(||MediaProbeError::Launch("stdout pipe unavailable".into()))?;
    let err=child.stderr.take().ok_or_else(||MediaProbeError::Launch("stderr pipe unavailable".into()))?;
    let ot=thread::spawn(move||read_capped(out,MAX_OUTPUT));let et=thread::spawn(move||read_capped(err,16*1024));
    let start=Instant::now();
    let status=loop {match child.try_wait(){Ok(Some(s))=>break s,Ok(None) if start.elapsed()<timeout=>thread::sleep(Duration::from_millis(20)),
        Ok(None)=>{let _=child.kill();let _=child.wait();let _=ot.join();let _=et.join();return Err(MediaProbeError::Timeout);},
        Err(e)=>{let _=child.kill();let _=child.wait();let _=ot.join();let _=et.join();return Err(MediaProbeError::Launch(e.to_string()));}}};
    let (stdout,oo)=ot.join().map_err(|_|MediaProbeError::Failed("stdout reader panicked".into()))?.map_err(|e|MediaProbeError::Failed(e.to_string()))?;
    let (stderr,eo)=et.join().map_err(|_|MediaProbeError::Failed("stderr reader panicked".into()))?.map_err(|e|MediaProbeError::Failed(e.to_string()))?;
    if oo||eo{return Err(MediaProbeError::OutputTooLarge);}
    if !status.success(){return Err(MediaProbeError::Failed(String::from_utf8_lossy(&stderr).chars().take(1000).collect()));}
    parse_video_probe_json(&stdout)
}
pub fn validate_probe_against_receipt(p:&VideoProbe,r:&crate::generation::GenerationReceipt)->Result<(),MediaProbeError>{
    if p.width!=u32::from(r.width)||p.height!=u32::from(r.height)
        ||(p.fps_num as f64/p.fps_den as f64-f64::from(r.fps)).abs()>0.1
        ||(p.duration_seconds-f64::from(r.duration_seconds)).abs()>0.5 {return Err(MediaProbeError::ReceiptMismatch);}
    Ok(())
}
#[cfg(test)]
mod tests {
 use super::*;
 const GOOD:&str=r#"{"format":{"format_name":"mov,mp4,m4a,3gp,3g2,mj2","duration":"6.0"},"streams":[{"codec_type":"video","codec_name":"h264","width":640,"height":360,"r_frame_rate":"24/1"},{"codec_type":"audio","codec_name":"aac"}]}"#;
 #[test] fn parses_mp4_video(){let p=parse_video_probe_json(GOOD.as_bytes()).unwrap();assert_eq!(p.codec,"h264");assert_eq!((p.width,p.height),(640,360));assert_eq!(p.audio_streams,1);}
 #[test] fn rejects_non_mp4(){let bad=GOOD.replace("mov,mp4,m4a,3gp,3g2,mj2","matroska,webm");assert!(matches!(parse_video_probe_json(bad.as_bytes()),Err(MediaProbeError::NotVideo)));}
 #[test] fn rejects_audio_only(){let bad=GOOD.replace(r#"{"codec_type":"video","codec_name":"h264","width":640,"height":360,"r_frame_rate":"24/1"},"#,"");assert!(matches!(parse_video_probe_json(bad.as_bytes()),Err(MediaProbeError::NotVideo)));}
 #[test] fn receipt_must_match_probe(){let p=parse_video_probe_json(GOOD.as_bytes()).unwrap();let r=crate::generation::GenerationReceipt{schema_version:1,request_id:"r".into(),model_id:"m".into(),model_revision:"rev".into(),output_sha256:"a".repeat(64),output_bytes:1,duration_seconds:6.0,width:640,height:360,fps:24,runtime:crate::generation::RuntimeKind::Local,publication_allowed:false,training_allowed:false};assert!(validate_probe_against_receipt(&p,&r).is_ok());}
}
