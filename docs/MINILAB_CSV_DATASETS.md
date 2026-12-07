# MiniLab CSV dataset pipeline

The Android MiniLab can import a UTF-8 CSV through Android's document picker and pass it to the native Rust CPU engine. The current starter adapter supports numeric two-feature classification only:

```csv
x1,x2,label
-1.2,-0.8,0
1.1,0.9,1
```

Constraints: exact header `x1,x2,label`; binary labels 0/1; at least 12 rows and four examples per class; maximum 10 MB and 100,000 rows. The engine validates finite numeric values, uses a deterministic stratified split, trains only on the training partition, reports validation and held-out test accuracy, and saves/reloads the checkpoint in app-private storage.

The user must affirm that they own or have permission to use the dataset before training. This UI acknowledgement is a workflow guard, not legal verification. Imported data is copied to the app cache and is not uploaded.

This is a generic feature-vector pipeline, not a raw photo/audio/video trainer. Media training will require modality-specific encoders, approved feature extraction, larger dataset formats and model architectures. The current checkpoint stores a small two-class linear classifier only.
