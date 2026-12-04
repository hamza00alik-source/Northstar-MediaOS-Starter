//! Independent media-container validation for generated video artifacts.
use serde::Deserialize;
use std::{
    fs,
    io::{Read},
    path::{Path, PathBuf},
    process::{Command, Stdio},
    thread,
    time::{Duration, Instant},
};
use thiserror::Error;

const MAX_PROBE_BYTES: u64 = 128 * 1024;

#[derive(Debug, Error)]
pub enum MediaProbeError {
    #[error("invalid ffprobe configuration: {0}")]
    Configuration(String),
    #[error("ffprobe could not start: {0}")]
    Launch(String),
    #[error("ffprobe timed out")]
    Timeout,
    #[error("ffprobe failed: {0}")]
    Failed(String),
    #[error("ffprobe output exceeded the size limit")]
    OutputTooLarge,
    #[error("ffprobe returned invalid JSON: {0}")]
    InvalidJson(String),
    #[error("file is not a valid video container")]
    NotVideo,
    #[error("video stream metadata is invalid")]
    InvalidStream,
    #[error("video metadata does not match the generation receipt")]
    ReceiptMismatch,
    #[error("file inspection failed: {0}")]
    Io(String),
}

#[derive(Debug, Clone, PartialEq)]
pub struct VideoProbe {
    pub container: String,
    pub codec: String,
    pub width: u32,
    pub height: u32,
    pub fps_num: u32,
    pub fps_den: u32,
    pub duration_seconds: f64,
    pub audio_streams: usize,
    pub subtitle_streams: usize,
}

#[derive(Deserialize)]
struct ProbeDocument {
    format: Option<ProbeFormat>,
    streams: Option<Vec<ProbeStream>>,
}
#[derive(Deserialize)]
struct ProbeFormat {
    format_name: Option<String>,
    duration: Option<String>,
}
#[derive(Deserialize)]
struct ProbeStream {
    codec_type: Option<String>,
    codec_name: Option<String>,
    width: Option<u32>,
    height: Option<u32>,
    r_frame_rate: Option<String>,
}

fn parse_rate(value: &str) -> Option<(u32, u32)> {
    let (n, d) = value.split_once('/')?;
    let n = n.parse::<u32>().ok()?;
    let d = d.parse::<u32>().ok()?;
    if n == 0 || d == 0 { return None; }
    Some((n, d))
}

/// Parse the bounded JSON returned by ffprobe. Requires a recognized MP4-family container.
pub fn parse_video_probe_json(bytes: &[u8]) -> Result<VideoProbe, MediaProbeError> {
    let document: ProbeDocument = serde_json::from_slice(bytes)
        .map_err(|e| MediaProbeError::InvalidJson(e.to_string()))?;
    let format = document.format.ok_or(MediaProbeError::NotVideo)?;
    let container = format.format_name.ok_or(MediaProbeError::NotVideo)?;
    let is_mp4_family = container.split(',').any(|name| {
        matches!(name, "mp4" | "mov" | "3gp" | "3g2" | "mj2")
    });
    if !is_mp4_family { return Err(MediaProbeError::NotVideo); }
    let duration_seconds = format.duration
        .and_then(|v| v.parse::<f64>().ok())
        .filter(|v| v.is_finite() && *v > 0.0)
        .ok_or(MediaProbeError::InvalidStream)?;
    let streams = document.streams.ok_or(MediaProbeError::NotVideo)?;
    let video = streams.iter().find(|s| s.codec_type.as_deref() == Some("video"))
        .ok_or(MediaProbeError::NotVideo)?;
    let codec = video.codec_name.clone().filter(|s| !s.trim().is_empty())
        .ok_or(MediaProbeError::InvalidStream)?;
    let width = video.width.filter(|v| *v > 0).ok_or(MediaProbeError::InvalidStream)?;
    let height = video.height.filter(|v| *v > 0).ok_or(MediaProbeError::InvalidStream)?;
    let (fps_num, fps_den) = parse_rate(video.r_frame_rate.as_deref().unwrap_or(""))
        .ok_or(MediaProbeError::InvalidStream)?;
    Ok(VideoProbe {
        container,
        codec,
        width,
        height,
        fps_num,
        fps_den,
        duration_seconds,
        audio_streams: streams.iter().filter(|s| s.codec_type.as_deref() == Some("audio")).count(),
        subtitle_streams: streams.iter().filter(|s| s.codec_type.as_deref() == Some("subtitle")).count(),
    })
}

fn read_capped<R: Read>(reader: R, limit: u64) -> std::io::Result<Vec<u8>> {
    let mut bytes = Vec::new();
    reader.take(limit + 1).read_to_end(&mut bytes)?;
    Ok(bytes)
}

/// Run ffprobe with a fixed argument set, absolute executable and wall-clock timeout.
pub fn probe_video(
    ffprobe_executable: &Path,
    video_path: &Path,
    timeout: Duration,
) -> Result<VideoProbe, MediaProbeError> {
    if !ffprobe_executable.is_absolute() {
        return Err(MediaProbeError::Configuration("ffprobe path must be absolute".into()));
    }
    if timeout.is_zero() || timeout > Duration::from_secs(600) {
        return Err(MediaProbeError::Configuration("timeout must be between 1 millisecond and 10 minutes".into()));
    }
    let ffprobe = ffprobe_executable.canonicalize()
        .map_err(|e| MediaProbeError::Configuration(e.to_string()))?;
    if !fs::metadata(&ffprobe).map_err(|e| MediaProbeError::Configuration(e.to_string()))?.is_file() {
        return Err(MediaProbeError::Configuration("ffprobe must be a regular file".into()));
    }
    let video = video_path.canonicalize().map_err(|e| MediaProbeError::Io(e.to_string()))?;
    if !fs::metadata(&video).map_err(|e| MediaProbeError::Io(e.to_string()))?.is_file() {
        return Err(MediaProbeError::NotVideo);
    }
    let mut child = Command::new(ffprobe)
        .args(["-v", "error", "-show_entries", "format=format_name,duration:stream=codec_type,codec_name,width,height,r_frame_rate", "-of", "json"])
        .arg(&video)
        .env_clear()
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| MediaProbeError::Launch(e.to_string()))?;
    let stdout = child.stdout.take().ok_or_else(|| MediaProbeError::Launch("stdout pipe unavailable".into()))?;
    let stderr = child.stderr.take().ok_or_else(|| MediaProbeError::Launch("stderr pipe unavailable".into()))?;
    let out_thread = thread::spawn(move || read_capped(stdout, MAX_PROBE_BYTES));
    let err_thread = thread::spawn(move || read_capped(stderr, 16 * 1024));
    let start = Instant::now();
    let status = loop {
        match child.try_wait() {
            Ok(Some(status)) => break status,
            Ok(None) if start.elapsed() < timeout => thread::sleep(Duration::from_millis(20)),
            Ok(None) => {
                let _ = child.kill(); let _ = child.wait();
                let _ = out_thread.join(); let _ = err_thread.join();
                return Err(MediaProbeError::Timeout);
            }
            Err(e) => {
                let _ = child.kill(); let _ = child.wait();
                let _ = out_thread.join(); let _ = err_thread.join();
                return Err(MediaProbeError::Launch(e.to_string()));
            }
        }
    };
    let stdout = out_thread.join().map_err(|_| MediaProbeError::Failed("stdout reader panicked".into()))?
        .map_err(|e| MediaProbeError::Failed(e.to_string()))?;
    let stderr = err_thread.join().map_err(|_| MediaProbeError::Failed("stderr reader panicked".into()))?
        .map_err(|e| MediaProbeError::Failed(e.to_string()))?;
    if stdout.len() as u64 > MAX_PROBE_BYTES || stderr.len() > 16 * 1024 {
        return Err(MediaProbeError::OutputTooLarge);
    }
    if !status.success() {
        return Err(MediaProbeError::Failed(String::from_utf8_lossy(&stderr).chars().take(1000).collect()));
    }
    parse_video_probe_json(&stdout)
}

/// Ensure probed media metadata agrees with the generation receipt.
pub fn validate_probe_against_receipt(
    probe: &VideoProbe,
    receipt: &crate::generation::GenerationReceipt,
) -> Result<(), MediaProbeError> {
    if probe.width != u32::from(receipt.width)
        || probe.height != u32::from(receipt.height)
        || (probe.fps_num as f64 / probe.fps_den as f64 - f64::from(receipt.fps)).abs() > 0.1
        || (probe.duration_seconds - f64::from(receipt.duration_seconds)).abs() > 0.5
    {
        return Err(MediaProbeError::ReceiptMismatch);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    const GOOD: &str = r#"{
      "format":{"format_name":"mov,mp4,m4a,3gp,3g2,mj2","duration":"6.000"},
      "streams":[
        {"codec_type":"video","codec_name":"h264","width":640,"height":360,"r_frame_rate":"24/1"},
        {"codec_type":"audio","codec_name":"aac"}
      ]
    }"#;

    #[test]
    fn parses_valid_mp4_video_and_streams() {
        let p = parse_video_probe_json(GOOD.as_bytes()).unwrap();
        assert_eq!(p.codec, "h264");
        assert_eq!((p.width, p.height), (640, 360));
        assert_eq!((p.fps_num, p.fps_den), (24, 1));
        assert_eq!(p.audio_streams, 1);
        assert_eq!(p.subtitle_streams, 0);
    }

    #[test]
    fn rejects_non_mp4_and_audio_only_files() {
        let webm = GOOD.replace("mov,mp4,m4a,3gp,3g2,mj2", "matroska,webm");
        assert!(matches!(parse_video_probe_json(webm.as_bytes()), Err(MediaProbeError::NotVideo)));
        let audio = GOOD.replace(r#"{"codec_type":"video","codec_name":"h264","width":640,"height":360,"r_frame_rate":"24/1"},"#, "");
        assert!(matches!(parse_video_probe_json(audio.as_bytes()), Err(MediaProbeError::NotVideo)));
    }

    #[test]
    fn rejects_malformed_frame_rate() {
        let bad = GOOD.replace("24/1", "0/0");
        assert!(matches!(parse_video_probe_json(bad.as_bytes()), Err(MediaProbeError::InvalidStream)));
    }

    #[test]
    fn receipt_metadata_must_match() {
        let probe = parse_video_probe_json(GOOD.as_bytes()).unwrap();
        let receipt = crate::generation::GenerationReceipt {
            schema_version: 1, request_id: "r".into(), model_id: "m".into(), model_revision: "rev".into(),
            output_sha256: "a".repeat(64), output_bytes: 100, duration_seconds: 6.0,
            width: 640, height: 360, fps: 24, runtime: crate::generation::RuntimeKind::Local,
            publication_allowed: false, training_allowed: false,
        };
        assert!(validate_probe_against_receipt(&probe, &receipt).is_ok());
        let mut bad = receipt.clone(); bad.width = 320;
        assert!(matches!(validate_probe_against_receipt(&probe, &bad), Err(MediaProbeError::ReceiptMismatch)));
    }
}
