//! Deterministic CPU-only visual generation and video assembly.
//! Procedural motion graphics, not a neural text-to-video model. No GPU probing or use.
use serde::{Deserialize, Serialize};
use std::{fs, io::Write, path::{Path, PathBuf}, process::Command};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum CpuMediaError {
    #[error("invalid render request: {0}")] Invalid(String),
    #[error("filesystem error: {0}")] Io(#[from] std::io::Error),
    #[error("FFmpeg failed: {0}")] Ffmpeg(String),
}
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CpuScene {
    pub title: String,
    pub eyebrow: String,
    pub duration_seconds: u32,
    pub start_rgb: [u8; 3],
    pub end_rgb: [u8; 3],
    pub seed: u64,
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CpuVideoRequest {
    pub width: u32, pub height: u32, pub fps: u32,
    pub output: PathBuf, pub scenes: Vec<CpuScene>,
}
impl CpuVideoRequest {
    pub fn validate(&self) -> Result<(), CpuMediaError> {
        if self.width < 320 || self.height < 320 || self.width > 1920 || self.height > 1920 || self.width % 2 != 0 || self.height % 2 != 0 {
            return Err(CpuMediaError::Invalid("dimensions must be even and between 320 and 1920".into()));
        }
        if !(12..=30).contains(&self.fps) { return Err(CpuMediaError::Invalid("fps must be between 12 and 30".into())); }
        if self.scenes.is_empty() || self.scenes.len() > 20 { return Err(CpuMediaError::Invalid("provide 1 to 20 scenes".into())); }
        if self.scenes.iter().any(|s| s.duration_seconds == 0 || s.duration_seconds > 30 || s.title.trim().is_empty()) {
            return Err(CpuMediaError::Invalid("each scene needs a title and duration 1..30 seconds".into()));
        }
        if self.output.as_os_str().is_empty() { return Err(CpuMediaError::Invalid("output path is required".into())); }
        Ok(())
    }
}
fn inside_polygon(x: f32, y: f32, points: &[(f32, f32)]) -> bool {
    let mut inside=false;
    let mut j=points.len()-1;
    for i in 0..points.len() {
        let (xi,yi)=points[i]; let (xj,yj)=points[j];
        let crosses=(yi>y)!=(yj>y) && x < (xj-xi)*(y-yi)/(yj-yi+f32::EPSILON)+xi;
        if crosses { inside=!inside; }
        j=i;
    }
    inside
}
/// Create an original deterministic abstract mineral artwork plate using CPU raster operations.
pub fn render_scene_ppm(scene: &CpuScene, width: u32, height: u32, path: &Path) -> Result<(), CpuMediaError> {
    if width == 0 || height == 0 || width > 1920 || height > 1920 { return Err(CpuMediaError::Invalid("invalid PPM dimensions".into())); }
    let mut file = fs::File::create(path)?;
    writeln!(file, "P6\n{} {}\n255", width, height)?;
    let mut rng = scene.seed.max(1);
    let mut row = vec![0u8; width as usize * 3];
    let crystals: [[(f32,f32);5];4] = [
        [(0.04,0.86),(0.10,0.66),(0.17,0.58),(0.26,0.86),(0.04,0.86)],
        [(0.19,0.87),(0.28,0.59),(0.38,0.46),(0.49,0.87),(0.19,0.87)],
        [(0.43,0.87),(0.52,0.67),(0.62,0.57),(0.74,0.87),(0.43,0.87)],
        [(0.68,0.87),(0.78,0.70),(0.86,0.64),(0.98,0.87),(0.68,0.87)]
    ];
    let crystal_palette=[[232u8,204,204],[248,228,222],[202,151,160],[238,211,207]];
    for y in 0..height {
        let t = y as f32 / height.saturating_sub(1).max(1) as f32;
        for x in 0..width {
            rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17;
            let grain = ((rng & 7) as i16) - 3;
            let nx = x as f32 / width as f32;
            let ny = y as f32 / height as f32;
            let glow = (1.0 - (((nx-0.52).powi(2) + (ny-0.43).powi(2))*2.2).min(1.0)) * 20.0;
            for c in 0..3 {
                let base = scene.start_rgb[c] as f32 * (1.0-t) + scene.end_rgb[c] as f32 * t;
                row[x as usize*3+c] = (base as i16 + grain + glow as i16).clamp(0,255) as u8;
            }
            for (index,poly) in crystals.iter().enumerate() {
                if inside_polygon(nx,ny,poly) {
                    let center=(poly[0].0+poly[2].0+poly[3].0)/3.0;
                    let side=if nx<center {1.0} else {0.70};
                    let vertical=(1.0-((ny-0.45)/0.5).clamp(0.0,1.0)*0.22).max(0.65);
                    for c in 0..3 {
                        let crystal=crystal_palette[index][c] as f32*side*vertical;
                        let old=row[x as usize*3+c] as f32;
                        row[x as usize*3+c]=(old*0.16+crystal*0.84).clamp(0.0,255.0) as u8;
                    }
                }
            }
            if ny>0.865 && ny<0.875 {
                for c in 0..3 { row[x as usize*3+c]=row[x as usize*3+c].saturating_add(18); }
            }
        }
        file.write_all(&row)?;
    }
    Ok(())
}
fn escape_drawtext(s: &str) -> String {
    s.replace('\\', "\\\\").replace(':', "\\:").replace('\'', "\\'").replace('%', "\\%")
}
/// Render with FFmpeg software libx264. No CUDA/NVENC or hardware acceleration flags.
pub fn render_cpu_video(request: &CpuVideoRequest, work_dir: &Path) -> Result<PathBuf, CpuMediaError> {
    request.validate()?;
    fs::create_dir_all(work_dir)?;
    if let Some(parent) = request.output.parent() { fs::create_dir_all(parent)?; }
    let mut clips = Vec::new();
    for (i, scene) in request.scenes.iter().enumerate() {
        let plate = work_dir.join(format!("scene_{i:02}.ppm"));
        let clip = work_dir.join(format!("scene_{i:02}.mp4"));
        render_scene_ppm(scene, request.width, request.height, &plate)?;
        let frames = scene.duration_seconds * request.fps;
        let zoom = format!("zoompan=z='min(zoom+0.0007,1.08)':d={frames}:s={}x{}:fps={}", request.width, request.height, request.fps);
        let eyebrow = format!("drawtext=text='{}':fontcolor=white@0.82:fontsize={}:x=(w-text_w)/2:y=h*0.835", escape_drawtext(&scene.eyebrow), (request.width/42).max(12));
        let draw = format!("{eyebrow},drawtext=text='{}':fontcolor=white:fontsize={}:x=(w-text_w)/2:y=h*0.88:box=1:boxcolor=black@0.28:boxborderw=18", escape_drawtext(&scene.title), (request.width/24).max(18));
        let status = Command::new("ffmpeg")
            .args(["-hide_banner","-loglevel","error","-y","-loop","1","-framerate","1"]).arg("-i").arg(&plate).args(["-vf"]).arg(format!("{zoom},{draw}"))
            .args(["-t"]).arg(scene.duration_seconds.to_string())
            .args(["-an","-c:v","libx264","-preset","veryfast","-crf","20","-pix_fmt","yuv420p"])
            .arg(&clip).status()?;
        if !status.success() { return Err(CpuMediaError::Ffmpeg(format!("scene {i} exited with {status}"))); }
        clips.push(clip);
    }
    let concat = work_dir.join("concat.txt");
    let mut list = fs::File::create(&concat)?;
    for clip in &clips {
        let p = clip.to_string_lossy().replace('\'', "'\\''");
        writeln!(list, "file '{p}'")?;
    }
    let status = Command::new("ffmpeg").args(["-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i"])
        .arg(&concat).args(["-c","copy"]).arg(&request.output).status()?;
    if !status.success() { return Err(CpuMediaError::Ffmpeg(format!("final concat exited with {status}"))); }
    Ok(request.output.clone())
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn validates_cpu_video_request() {
        let r=CpuVideoRequest{width:640,height:960,fps:24,output:"out.mp4".into(),scenes:vec![CpuScene{title:"Salt".into(),eyebrow:"ORIGIN".into(),duration_seconds:5,start_rgb:[35,20,25],end_rgb:[180,110,120],seed:7}]};
        assert!(r.validate().is_ok());
        let mut bad=r.clone(); bad.width=641; assert!(bad.validate().is_err());
        let mut bad=r.clone(); bad.scenes.clear(); assert!(bad.validate().is_err());
    }
    #[test] fn creates_deterministic_original_ppm() {
        let d=tempfile::tempdir().unwrap();
        let s=CpuScene{title:"Crystal".into(),eyebrow:"".into(),duration_seconds:2,start_rgb:[10,20,30],end_rgb:[80,90,100],seed:42};
        let a=d.path().join("a.ppm"); let b=d.path().join("b.ppm");
        render_scene_ppm(&s,64,64,&a).unwrap(); render_scene_ppm(&s,64,64,&b).unwrap();
        assert_eq!(fs::read(a).unwrap(),fs::read(b).unwrap());
    }
    #[test] fn escapes_drawtext() { assert_eq!(escape_drawtext("A:B%"),"A\\:B\\%"); }
    #[test] fn renders_a_real_cpu_mp4_when_ffmpeg_is_available() {
        if Command::new("ffmpeg").arg("-version").output().is_err() { return; }
        let d=tempfile::tempdir().unwrap();
        let output=d.path().join("sample.mp4");
        let work=d.path().join("work");
        let request=CpuVideoRequest{width:320,height:320,fps:12,output:output.clone(),scenes:vec![CpuScene{title:"Northstar CPU proof".into(),eyebrow:"".into(),duration_seconds:1,start_rgb:[35,20,25],end_rgb:[180,110,120],seed:19}]};
        render_cpu_video(&request,&work).unwrap();
        assert!(output.metadata().unwrap().len()>1000);
        let probe=Command::new("ffprobe").args(["-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1"]).arg(&output).output().unwrap();
        assert!(probe.status.success());
        let duration=String::from_utf8(probe.stdout).unwrap().trim().parse::<f32>().unwrap();
        assert!((0.8..=1.3).contains(&duration), "unexpected duration: {duration}");
    }
}
