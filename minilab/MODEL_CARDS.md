# Northstar MiniLab model cards

## Northstar Motion Classifier v0.1

- **Status:** first CPU-trained research prototype
- **Architecture:** multiclass softmax/logistic-regression classifier
- **Training:** from random zero initialization using deterministic CPU gradient descent
- **Task:** classify six abstract motion descriptors into static, pan, tilt, or zoom
- **Data:** procedurally generated synthetic feature vectors only
- **Held-out split:** 80/20, deterministic seed 20261202
- **Measured local reference result:** 100% held-out accuracy in the reproducibility check for this synthetic, deliberately separable task
- **Hardware:** CPU; Python standard library only
- **Inference:** offline, local JSON checkpoint
- **Limitations:** not trained on pixels, images, clips, or real camera footage; not a video understanding model; not a video generator; the synthetic score does not predict real-world performance.
- **Next evidence required:** real-media dataset approval, feature extraction, source-separated evaluation, robustness tests, memory/latency measurements on Android and low-end PCs.

The 100% synthetic benchmark is a pipeline smoke test, not a claim of production quality.
