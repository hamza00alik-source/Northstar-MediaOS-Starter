use northstar_core::cpu_media::{render_cpu_video, CpuScene, CpuVideoRequest};
use std::{env, path::PathBuf};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let output = env::args().nth(1).map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("northstar-pink-salt-cpu.mp4"));
    let work = output.parent().unwrap_or_else(|| std::path::Path::new(".")).join("northstar-cpu-work");
    let request = CpuVideoRequest {
        width: 640, height: 960, fps: 24, output: output.clone(),
        scenes: vec![
            CpuScene { title: "Beneath Pakistan's Salt Range".into(), eyebrow: "NORTHSTAR STUDIOS".into(), duration_seconds: 4, start_rgb: [18, 12, 22], end_rgb: [94, 48, 61], seed: 101 },
            CpuScene { title: "A spectrum in the stone".into(), eyebrow: "NATURAL MINERAL COLOURS".into(), duration_seconds: 4, start_rgb: [42, 25, 32], end_rgb: [190, 116, 130], seed: 202 },
            CpuScene { title: "A story in every crystal".into(), eyebrow: "PINK ROCK SALT".into(), duration_seconds: 4, start_rgb: [35, 18, 24], end_rgb: [226, 176, 181], seed: 303 },
        ],
    };
    render_cpu_video(&request, &work)?;
    println!("CPU-only MP4 written to {}", output.display());
    Ok(())
}
