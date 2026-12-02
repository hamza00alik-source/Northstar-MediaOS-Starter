import tempfile
import unittest
from pathlib import Path
from minilab.motion.model import MotionClassifier
from minilab.motion.train import train

class MotionModelTests(unittest.TestCase):
    def test_cpu_training_meets_heldout_gate(self):
        model, metrics = train(steps=1200)
        self.assertGreaterEqual(metrics["test_accuracy"], 0.90)
        self.assertFalse(metrics["real_media_training"])
        self.assertEqual(model.predict([0.9,0.0,0.0,0.6,0.9,0.1])[0], "pan")

    def test_checkpoint_round_trip(self):
        model, metrics = train(steps=1200)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.json"
            model.save(path, metrics)
            restored = MotionClassifier.load(path)
            self.assertEqual(model.predict([0,0,0,0,0,0])[0], restored.predict([0,0,0,0,0,0])[0])

    def test_rejects_wrong_feature_count(self):
        with self.assertRaises(ValueError):
            MotionClassifier().predict([1,2])

if __name__ == "__main__":
    unittest.main()
