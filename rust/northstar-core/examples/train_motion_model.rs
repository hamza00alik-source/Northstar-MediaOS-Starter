use northstar_core::minilab::{Example, LinearClassifier, TrainingConfig};
use serde::Serialize;
use std::{env, fs, path::PathBuf};

#[derive(Serialize)]
struct Report {
    model: &'static str,
    training_examples: usize,
    held_out_examples: usize,
    classes: [&'static str; 3],
    held_out_accuracy: f32,
    majority_baseline_accuracy: f32,
    training_device: &'static str,
    training_data: &'static str,
}

fn next_noise(state: &mut u64) -> f32 {
    *state ^= *state << 13;
    *state ^= *state >> 7;
    *state ^= *state << 17;
    let unit = (*state as u32) as f32 / u32::MAX as f32;
    (unit - 0.5) * 0.30
}

fn make_split(per_class: usize, seed: u64) -> Vec<Example> {
    // Feature contract: mean dx, mean dy, radial expansion, horizontal energy,
    // vertical energy, and normalized motion magnitude. This is synthetic,
    // labelled feature data, not footage or externally sourced data.
    let centers: [[f32; 6]; 3] = [
        [0.82, 0.08, 0.06, 0.86, 0.12, 0.82], // pan
        [0.08, 0.82, 0.06, 0.12, 0.86, 0.82], // tilt
        [0.04, 0.04, 0.88, 0.18, 0.18, 0.90], // zoom
    ];
    let mut state = seed.max(1);
    let mut data = Vec::with_capacity(per_class * 3);
    for (label, center) in centers.iter().enumerate() {
        for _ in 0..per_class {
            let features = center.iter().map(|v| (v + next_noise(&mut state)).clamp(0.0, 1.0)).collect();
            data.push(Example { features, label });
        }
    }
    data
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let output = env::args().nth(1).map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("artifacts/northstar_motion_v0_1.json"));
    let train = make_split(200, 0x4e4f525448535441);
    let test = make_split(100, 0x5253544152544553);
    let mut model = LinearClassifier::new(6, 3)?;
    model.train(&train, &TrainingConfig { epochs: 600, learning_rate: 0.12, l2: 0.0001 })?;
    let accuracy = model.accuracy(&test)?;
    let baseline = 1.0 / 3.0;

    if accuracy < 0.95 {
        return Err(format!("held-out accuracy {accuracy:.4} did not meet 0.95 acceptance threshold").into());
    }
    if let Some(parent) = output.parent() { fs::create_dir_all(parent)?; }
    fs::write(&output, model.to_json()?)?;

    let report = Report {
        model: "Northstar Motion Classifier v0.1",
        training_examples: train.len(),
        held_out_examples: test.len(),
        classes: ["pan", "tilt", "zoom"],
        held_out_accuracy: accuracy,
        majority_baseline_accuracy: baseline,
        training_device: "CPU",
        training_data: "deterministically generated synthetic motion-feature vectors; no external dataset",
    };
    let report_path = output.with_extension("report.json");
    fs::write(&report_path, serde_json::to_vec_pretty(&report)?)?;
    println!("{}", serde_json::to_string_pretty(&report)?);
    println!("checkpoint={}", output.display());
    println!("report={}", report_path.display());
    Ok(())
}
