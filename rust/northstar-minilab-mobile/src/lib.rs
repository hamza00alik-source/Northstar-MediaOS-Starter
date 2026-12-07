//! Small, dependency-light native CPU training proof for Android.
//! This is a real from-scratch classifier demo, not an image/video generator.

use jni::objects::{JClass, JString};
use jni::sys::jstring;
use jni::JNIEnv;

#[derive(Clone, Copy)]
struct Sample { x: [f32; 2], y: usize }

fn train_demo() -> String {
    let samples = [
        Sample { x: [-2.0, -1.0], y: 0 },
        Sample { x: [-1.5, -2.0], y: 0 },
        Sample { x: [-1.0, -1.0], y: 0 },
        Sample { x: [ 2.0,  1.0], y: 1 },
        Sample { x: [ 1.5,  2.0], y: 1 },
        Sample { x: [ 1.0,  1.0], y: 1 },
    ];
    let mut w = [[0.0_f32; 2]; 2];
    let mut b = [0.0_f32; 2];
    let epochs = 400;
    let lr = 0.08_f32;

    for _ in 0..epochs {
        let mut gw = [[0.0_f32; 2]; 2];
        let mut gb = [0.0_f32; 2];
        for sample in samples {
            let logits = [
                b[0] + w[0][0] * sample.x[0] + w[0][1] * sample.x[1],
                b[1] + w[1][0] * sample.x[0] + w[1][1] * sample.x[1],
            ];
            let max = logits[0].max(logits[1]);
            let e0 = (logits[0] - max).exp();
            let e1 = (logits[1] - max).exp();
            let sum = e0 + e1;
            let errors = [e0 / sum - if sample.y == 0 { 1.0 } else { 0.0 },
                          e1 / sum - if sample.y == 1 { 1.0 } else { 0.0 }];
            for class in 0..2 {
                gb[class] += errors[class];
                for feature in 0..2 { gw[class][feature] += errors[class] * sample.x[feature]; }
            }
        }
        for class in 0..2 {
            b[class] -= lr * gb[class] / samples.len() as f32;
            for feature in 0..2 { w[class][feature] -= lr * gw[class][feature] / samples.len() as f32; }
        }
    }

    let correct = samples.iter().filter(|sample| {
        let score0 = b[0] + w[0][0] * sample.x[0] + w[0][1] * sample.x[1];
        let score1 = b[1] + w[1][0] * sample.x[0] + w[1][1] * sample.x[1];
        (if score1 > score0 { 1 } else { 0 }) == sample.y
    }).count();
    format!("Training complete · {epochs} epochs · 6 synthetic samples · training accuracy {}/6 ({}%). CPU-only; no network or model download used.", correct, correct * 100 / samples.len())
}

#[no_mangle]
pub extern "system" fn Java_ai_northstar_mediaos_NativeMiniLab_engineInfo(
    mut env: JNIEnv,
    _class: JClass,
) -> jstring {
    let message = "Northstar Rust MiniLab · native CPU engine loaded · Android JNI";
    env.new_string(message).map(JString::into_raw).unwrap_or(std::ptr::null_mut())
}

#[no_mangle]
pub extern "system" fn Java_ai_northstar_mediaos_NativeMiniLab_trainCpuDemo(
    mut env: JNIEnv,
    _class: JClass,
) -> jstring {
    let message = train_demo();
    env.new_string(message).map(JString::into_raw).unwrap_or(std::ptr::null_mut())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn trains_synthetic_binary_classifier_from_scratch() {
        let result = train_demo();
        assert!(result.contains("6/6"));
        assert!(result.contains("400 epochs"));
    }
}
