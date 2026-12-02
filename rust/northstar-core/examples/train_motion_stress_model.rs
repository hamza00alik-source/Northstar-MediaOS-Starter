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
    confusion_matrix_rows_actual_cols_predicted: [[usize; 3]; 3],
    training_device: &'static str,
    training_data: &'static str,
    evaluation_note: &'static str,
}

fn rand_unit(state: &mut u64) -> f32 {
    *state ^= *state << 13;
    *state ^= *state >> 7;
    *state ^= *state << 17;
    ((*state as u32) as f32) / (u32::MAX as f32)
}

fn make_split(per_class: usize, seed: u64) -> Vec<Example> {
    // Six normalized motion descriptors: mean dx/dy, radial expansion,
    // horizontal/vertical energy, and total magnitude. Variance deliberately
    // overlaps class distributions; this is still synthetic feature data.
    let centers: [[f32; 6]; 3] = [
        [0.72, 0.18, 0.20, 0.78, 0.30, 0.68],
        [0.18, 0.72, 0.20, 0.30, 0.78, 0.68],
        [0.18, 0.18, 0.74, 0.35, 0.35, 0.72],
    ];
    let mut state = seed.max(1);
    let mut data = Vec::with_capacity(per_class * 3);
    for (label, center) in centers.iter().enumerate() {
        for _ in 0..per_class {
            let scale = 0.78 + rand_unit(&mut state) * 0.44;
            let features = center.iter().map(|v| {
                let noise = (rand_unit(&mut state) - 0.5) * 0.52;
                (v * scale + noise + 0.11).clamp(0.0, 1.0)
            }).collect();
            data.push(Example { features, label });
        }
    }
    data
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let output = env::args().nth(1).map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("artifacts/northstar_motion_v0_2.json"));
    let train = make_split(600, 0x4e4f525448535441);
    let test = make_split(300, 0x5253544152544553);
    let mut model = LinearClassifier::new(6, 3)?;
    model.train(&train, &TrainingConfig { epochs: 900, learning_rate: 0.07, l2: 0.001 })?;

    let mut confusion = [[0usize; 3]; 3];
    for item in &test {
        let predicted = model.predict(&item.features)?;
        confusion[item.label][predicted] += 1;
    }
    let correct: usize = (0..3).map(|i| confusion[i][i]).sum();
    let accuracy = correct as f32 / test.len() as f32;
    let baseline = 1.0 / 3.0;
    if accuracy < 0.72 {
        return Err(format!("noisy held-out accuracy {accuracy:.4} did not meet 0.72 acceptance threshold").into());
    }

    if let Some(parent) = output.parent() { fs::create_dir_all(parent)?; }
    fs::write(&output, model.to_json()?)?;
    let report = Report {
        model: "Northstar Motion Classifier v0.2 (noise stress test)",
        training_examples: train.len(),
        held_out_examples: test.len(),
        classes: ["pan", "tilt", "zoom"],
        held_out_accuracy: accuracy,
        majority_baseline_accuracy: baseline,
        confusion_matrix_rows_actual_cols_predicted: confusion,
        training_device: "CPU",
        training_data: "deterministically generated synthetic motion-feature vectors with feature noise and amplitude variation",
        evaluation_note: "synthetic robustness benchmark only; not trained or evaluated on real video",
    };
    let report_path = output.with_extension("report.json");
    fs::write(&report_path, serde_json::to_vec_pretty(&report)?)?;
    println!("{}", serde_json::to_string_pretty(&report)?);
    println!("checkpoint={}", output.display());
    println!("report={}", report_path.display());
    Ok(())
}
