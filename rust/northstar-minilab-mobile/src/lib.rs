//! Dependency-light Rust CPU MiniLab for Android.
//! This tiny classifier demonstrates native training, checkpoint persistence and reload evaluation.
//! It is not a production language, image, audio or video model.

mod dataset;

use jni::objects::{JClass, JString};
use jni::sys::jstring;
use jni::JNIEnv;
use std::fs;
use std::path::{Path, PathBuf};

#[derive(Clone, Copy)]
struct Sample { x: [f32; 2], y: usize }

const SAMPLES: [Sample; 6] = [
    Sample { x: [-2.0, -1.0], y: 0 },
    Sample { x: [-1.5, -2.0], y: 0 },
    Sample { x: [-1.0, -1.0], y: 0 },
    Sample { x: [ 2.0,  1.0], y: 1 },
    Sample { x: [ 1.5,  2.0], y: 1 },
    Sample { x: [ 1.0,  1.0], y: 1 },
];

#[derive(Clone, Copy, Debug)]
struct Model { w: [[f32; 2]; 2], b: [f32; 2] }

impl Model {
    fn predict(&self, x: [f32; 2]) -> usize {
        let s0 = self.b[0] + self.w[0][0] * x[0] + self.w[0][1] * x[1];
        let s1 = self.b[1] + self.w[1][0] * x[0] + self.w[1][1] * x[1];
        if s1 > s0 { 1 } else { 0 }
    }

    fn encode(&self) -> String {
        format!("NORTHSTAR_MINILAB_V1\n{:.9}\n{:.9}\n{:.9}\n{:.9}\n{:.9}\n{:.9}\n",
            self.w[0][0], self.w[0][1], self.w[1][0], self.w[1][1], self.b[0], self.b[1])
    }

    fn decode(raw: &str) -> Result<Self, String> {
        let mut lines = raw.lines();
        if lines.next() != Some("NORTHSTAR_MINILAB_V1") {
            return Err("Checkpoint format or version is invalid".into());
        }
        let mut values = Vec::with_capacity(6);
        for line in lines {
            let value: f32 = line.parse().map_err(|_| "Checkpoint contains an invalid number")?;
            if !value.is_finite() { return Err("Checkpoint contains a non-finite value".into()); }
            values.push(value);
        }
        if values.len() != 6 { return Err("Checkpoint is incomplete".into()); }
        Ok(Self {
            w: [[values[0], values[1]], [values[2], values[3]]],
            b: [values[4], values[5]],
        })
    }
}

fn train_from_scratch() -> Model {
    let mut model = Model { w: [[0.0; 2]; 2], b: [0.0; 2] };
    let epochs = 400;
    let lr = 0.08_f32;
    for _ in 0..epochs {
        let mut gw = [[0.0_f32; 2]; 2];
        let mut gb = [0.0_f32; 2];
        for sample in SAMPLES {
            let logits = [
                model.b[0] + model.w[0][0] * sample.x[0] + model.w[0][1] * sample.x[1],
                model.b[1] + model.w[1][0] * sample.x[0] + model.w[1][1] * sample.x[1],
            ];
            let max = logits[0].max(logits[1]);
            let e0 = (logits[0] - max).exp();
            let e1 = (logits[1] - max).exp();
            let sum = e0 + e1;
            let errors = [
                e0 / sum - if sample.y == 0 { 1.0 } else { 0.0 },
                e1 / sum - if sample.y == 1 { 1.0 } else { 0.0 },
            ];
            for class in 0..2 {
                gb[class] += errors[class];
                for feature in 0..2 { gw[class][feature] += errors[class] * sample.x[feature]; }
            }
        }
        for class in 0..2 {
            model.b[class] -= lr * gb[class] / SAMPLES.len() as f32;
            for feature in 0..2 {
                model.w[class][feature] -= lr * gw[class][feature] / SAMPLES.len() as f32;
            }
        }
    }
    model
}

fn persist_checkpoint(path: &Path, model: &Model) -> Result<(), String> {
    let parent = path.parent().ok_or("Checkpoint path has no parent directory")?;
    fs::create_dir_all(parent).map_err(|e| format!("Cannot create checkpoint directory: {e}"))?;
    let mut temporary = PathBuf::from(path);
    temporary.set_extension("chk.tmp");
    fs::write(&temporary, model.encode()).map_err(|e| format!("Cannot write checkpoint: {e}"))?;
    fs::rename(&temporary, path).map_err(|e| format!("Cannot finalize checkpoint: {e}"))?;
    Ok(())
}

fn train_save_reload(path: &Path) -> Result<String, String> {
    let trained = train_from_scratch();
    persist_checkpoint(path, &trained)?;
    let checkpoint = fs::read_to_string(path).map_err(|e| format!("Cannot reload checkpoint: {e}"))?;
    let restored = Model::decode(&checkpoint)?;
    let correct = SAMPLES.iter().filter(|sample| restored.predict(sample.x) == sample.y).count();
    Ok(format!(
        "Training complete · 400 epochs · 6 synthetic samples · reloaded checkpoint accuracy {}/6 ({}%) · saved locally at {}. CPU-only; no network or model download.",
        correct, correct * 100 / SAMPLES.len(), path.display()
    ))
}

fn train_demo_for_test(path: &Path) -> Result<String, String> { train_save_reload(path) }

#[no_mangle]
pub extern "system" fn Java_ai_northstar_mediaos_NativeMiniLab_engineInfo(
    env: JNIEnv, _class: JClass,
) -> jstring {
    let message = "Northstar Rust MiniLab · native CPU engine loaded · checkpoint persistence enabled";
    env.new_string(message).map(JString::into_raw).unwrap_or(std::ptr::null_mut())
}

#[no_mangle]
pub extern "system" fn Java_ai_northstar_mediaos_NativeMiniLab_trainCpuDemo(
    mut env: JNIEnv, _class: JClass, checkpoint_path: JString,
) -> jstring {
    let message = match env.get_string(&checkpoint_path) {
        Ok(path) => {
            let path: String = path.into();
            train_save_reload(Path::new(&path)).unwrap_or_else(|e| format!("Training/checkpoint failed: {e}"))
        }
        Err(e) => format!("Could not read checkpoint path from Android: {e}"),
    };
    env.new_string(message).map(JString::into_raw).unwrap_or(std::ptr::null_mut())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn trains_saves_and_reloads_checkpoint() {
        let path = std::env::temp_dir().join(format!("northstar-minilab-{}.chk", std::process::id()));
        let result = train_demo_for_test(&path).expect("training and checkpoint reload should work");
        assert!(result.contains("6/6"));
        assert!(result.contains("400 epochs"));
        assert!(path.exists());
        let restored = Model::decode(&fs::read_to_string(&path).unwrap()).unwrap();
        assert_eq!(SAMPLES.iter().filter(|s| restored.predict(s.x) == s.y).count(), 6);
        let _ = fs::remove_file(path);
    }

    #[test]
    fn rejects_corrupt_checkpoint() {
        assert!(Model::decode("not-a-northstar-checkpoint").is_err());
    }
}

#[no_mangle]
pub extern "system" fn Java_ai_northstar_mediaos_NativeMiniLab_trainCsvDataset(
    mut env: JNIEnv, _class: JClass, csv_path: JString, checkpoint_path: JString,
) -> jstring {
    let result = (|| {
        let csv: String = env.get_string(&csv_path).map_err(|e| format!("CSV path error: {e}"))?.into();
        let checkpoint: String = env.get_string(&checkpoint_path).map_err(|e| format!("Checkpoint path error: {e}"))?.into();
        dataset::train_csv(std::path::Path::new(&csv), std::path::Path::new(&checkpoint))
    })().unwrap_or_else(|e| format!("Dataset training failed: {e}"));
    env.new_string(result).map(JString::into_raw).unwrap_or(std::ptr::null_mut())
}
