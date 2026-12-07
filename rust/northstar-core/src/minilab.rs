//! Northstar MiniLab: tiny CPU-first models trained from scratch.
//! This module deliberately starts with tabular/feature models that can run on
//! low-memory devices. It is a foundation, not a claim of image/video generation.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Example {
    pub features: Vec<f32>,
    pub label: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct TrainingConfig {
    pub epochs: usize,
    pub learning_rate: f32,
    pub l2: f32,
}

impl Default for TrainingConfig {
    fn default() -> Self {
        Self { epochs: 400, learning_rate: 0.08, l2: 0.0001 }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct LinearClassifier {
    pub input_size: usize,
    pub class_count: usize,
    /// Row-major class weights, followed by one bias per class.
    pub weights: Vec<f32>,
    pub biases: Vec<f32>,
}

#[derive(Debug, Clone, PartialEq)]
pub enum MiniLabError {
    EmptyDataset,
    InvalidConfig,
    InvalidFeatureCount,
    InvalidLabel,
    NonFiniteFeature,
}

impl std::fmt::Display for MiniLabError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        let message = match self {
            Self::EmptyDataset => "training or evaluation dataset is empty",
            Self::InvalidConfig => "invalid model or training configuration",
            Self::InvalidFeatureCount => "feature vector has the wrong number of values",
            Self::InvalidLabel => "example label is outside the configured class range",
            Self::NonFiniteFeature => "feature vector contains a non-finite value",
        };
        f.write_str(message)
    }
}

impl std::error::Error for MiniLabError {}

impl LinearClassifier {
    pub fn new(input_size: usize, class_count: usize) -> Result<Self, MiniLabError> {
        if input_size == 0 || class_count < 2 { return Err(MiniLabError::InvalidConfig); }
        Ok(Self {
            input_size,
            class_count,
            weights: vec![0.0; input_size * class_count],
            biases: vec![0.0; class_count],
        })
    }

    fn validate(&self, examples: &[Example]) -> Result<(), MiniLabError> {
        if examples.is_empty() { return Err(MiniLabError::EmptyDataset); }
        for item in examples {
            if item.features.len() != self.input_size { return Err(MiniLabError::InvalidFeatureCount); }
            if item.label >= self.class_count { return Err(MiniLabError::InvalidLabel); }
            if item.features.iter().any(|x| !x.is_finite()) { return Err(MiniLabError::NonFiniteFeature); }
        }
        Ok(())
    }

    fn probabilities(&self, features: &[f32]) -> Result<Vec<f32>, MiniLabError> {
        if features.len() != self.input_size { return Err(MiniLabError::InvalidFeatureCount); }
        if features.iter().any(|x| !x.is_finite()) { return Err(MiniLabError::NonFiniteFeature); }
        let mut logits = vec![0.0_f32; self.class_count];
        for class in 0..self.class_count {
            let start = class * self.input_size;
            logits[class] = self.biases[class]
                + self.weights[start..start + self.input_size].iter().zip(features).map(|(w, x)| w * x).sum::<f32>();
        }
        let max_logit = logits.iter().copied().fold(f32::NEG_INFINITY, f32::max);
        let mut total = 0.0;
        for value in &mut logits { *value = (*value - max_logit).exp(); total += *value; }
        for value in &mut logits { *value /= total; }
        Ok(logits)
    }

    pub fn predict(&self, features: &[f32]) -> Result<usize, MiniLabError> {
        let p = self.probabilities(features)?;
        Ok(p.iter().enumerate().max_by(|a, b| a.1.total_cmp(b.1)).map(|(i, _)| i).unwrap_or(0))
    }

    pub fn accuracy(&self, examples: &[Example]) -> Result<f32, MiniLabError> {
        self.validate(examples)?;
        let correct = examples.iter().filter(|e| self.predict(&e.features).ok() == Some(e.label)).count();
        Ok(correct as f32 / examples.len() as f32)
    }

    /// Full-batch softmax regression with deterministic CPU gradient descent.
    pub fn train(&mut self, examples: &[Example], config: &TrainingConfig) -> Result<(), MiniLabError> {
        self.validate(examples)?;
        if config.epochs == 0 || !config.learning_rate.is_finite() || config.learning_rate <= 0.0
            || !config.l2.is_finite() || config.l2 < 0.0 { return Err(MiniLabError::InvalidConfig); }

        let n = examples.len() as f32;
        for _ in 0..config.epochs {
            let mut grad_w = vec![0.0_f32; self.weights.len()];
            let mut grad_b = vec![0.0_f32; self.class_count];
            for example in examples {
                let p = self.probabilities(&example.features)?;
                for class in 0..self.class_count {
                    let error = p[class] - if class == example.label { 1.0 } else { 0.0 };
                    grad_b[class] += error;
                    let start = class * self.input_size;
                    for j in 0..self.input_size { grad_w[start + j] += error * example.features[j]; }
                }
            }
            for (w, g) in self.weights.iter_mut().zip(grad_w) {
                *w -= config.learning_rate * (g / n + config.l2 * *w);
            }
            for (b, g) in self.biases.iter_mut().zip(grad_b) {
                *b -= config.learning_rate * g / n;
            }
        }
        Ok(())
    }

    pub fn to_json(&self) -> Result<String, serde_json::Error> { serde_json::to_string_pretty(self) }
    pub fn from_json(json: &str) -> Result<Self, serde_json::Error> { serde_json::from_str(json) }
}

/// Train a tiny three-class motion bootstrap model on deterministic synthetic
/// feature vectors. Replace/augment this seed corpus with reviewed video-derived
/// motion features before claiming real-world motion accuracy.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct MotionBootstrapReport {
    pub model_id: String,
    pub feature_names: Vec<String>,
    pub training_examples: usize,
    pub validation_examples: usize,
    pub validation_accuracy: f32,
    pub parameter_count: usize,
    pub checkpoint: LinearClassifier,
}

fn synthetic_motion_example(label: usize, index: usize, offset: usize) -> Example {
    let base: [f32; 6] = match label {
        0 => [0.02, 0.01, 0.02, 0.01, 0.01, 0.02], // still
        1 => [0.35, 0.12, 0.20, 0.55, 0.18, 0.72], // walk
        _ => [0.78, 0.26, 0.61, 0.88, 0.42, 0.91], // run
    };
    let features = base.iter().enumerate().map(|(feature, value)| {
        let noise_seed = (index * 17 + offset * 13 + feature * 7) % 11;
        let noise = (noise_seed as f32 - 5.0) * 0.004;
        (value + noise).max(0.0)
    }).collect();
    Example { features, label }
}

/// Deterministic CPU training entry point used by the Android APK.
pub fn train_motion_bootstrap_json() -> Result<String, String> {
    let training: Vec<Example> = (0..3).flat_map(|label| {
        (0..40).map(move |index| synthetic_motion_example(label, index, 0))
    }).collect();
    let validation: Vec<Example> = (0..3).flat_map(|label| {
        (0..12).map(move |index| synthetic_motion_example(label, index, 1000))
    }).collect();
    let mut model = LinearClassifier::new(6, 3).map_err(|error| error.to_string())?;
    model.train(&training, &TrainingConfig::default()).map_err(|error| error.to_string())?;
    let accuracy = model.accuracy(&validation).map_err(|error| error.to_string())?;
    let report = MotionBootstrapReport {
        model_id: "northstar-motion-bootstrap-v1".into(),
        feature_names: vec![
            "mean_speed".into(), "speed_variance".into(), "acceleration".into(),
            "cadence".into(), "vertical_oscillation".into(), "periodicity".into(),
        ],
        training_examples: training.len(),
        validation_examples: validation.len(),
        validation_accuracy: accuracy,
        parameter_count: model.weights.len() + model.biases.len(),
        checkpoint: model,
    };
    serde_json::to_string_pretty(&report).map_err(|error| error.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn toy_data() -> Vec<Example> {
        vec![
            Example { features: vec![-2.0, -1.0], label: 0 },
            Example { features: vec![-1.5, -2.0], label: 0 },
            Example { features: vec![-1.0, -1.0], label: 0 },
            Example { features: vec![2.0, 1.0], label: 1 },
            Example { features: vec![1.5, 2.0], label: 1 },
            Example { features: vec![1.0, 1.0], label: 1 },
        ]
    }

    #[test]
    fn trains_a_small_model_on_cpu_and_predicts_held_out_examples() {
        let data = toy_data();
        let mut model = LinearClassifier::new(2, 2).unwrap();
        model.train(&data, &TrainingConfig::default()).unwrap();
        assert!(model.accuracy(&data).unwrap() >= 0.99);
        assert_eq!(model.predict(&[1.8, 1.2]).unwrap(), 1);
        assert_eq!(model.predict(&[-1.8, -1.2]).unwrap(), 0);
    }

    #[test]
    fn checkpoint_round_trip_preserves_predictions() {
        let data = toy_data();
        let mut model = LinearClassifier::new(2, 2).unwrap();
        model.train(&data, &TrainingConfig::default()).unwrap();
        let restored = LinearClassifier::from_json(&model.to_json().unwrap()).unwrap();
        assert_eq!(restored, model);
        assert_eq!(restored.predict(&[1.0, 1.0]).unwrap(), 1);
    }

    #[test]
    fn rejects_bad_data_and_config() {
        let mut model = LinearClassifier::new(2, 2).unwrap();
        assert_eq!(model.train(&[], &TrainingConfig::default()), Err(MiniLabError::EmptyDataset));
        assert_eq!(model.train(&toy_data(), &TrainingConfig { epochs: 0, ..Default::default() }), Err(MiniLabError::InvalidConfig));
        assert_eq!(model.predict(&[1.0]), Err(MiniLabError::InvalidFeatureCount));
    }
    #[test]
    fn motion_bootstrap_trains_and_serializes_a_small_model() {
        let json = train_motion_bootstrap_json().unwrap();
        let report: MotionBootstrapReport = serde_json::from_str(&json).unwrap();
        assert_eq!(report.model_id, "northstar-motion-bootstrap-v1");
        assert_eq!(report.training_examples, 120);
        assert_eq!(report.validation_examples, 36);
        assert_eq!(report.parameter_count, 21);
        assert!(report.validation_accuracy >= 0.90);
    }

}
