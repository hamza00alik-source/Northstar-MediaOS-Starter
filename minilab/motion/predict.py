"""Offline inference CLI for Northstar Motion Classifier."""
import argparse
from .model import MotionClassifier

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="artifacts/motion_classifier.json")
    parser.add_argument("--features", required=True, help="six comma-separated numeric features")
    args = parser.parse_args()
    features = [float(v.strip()) for v in args.features.split(",")]
    label, scores = MotionClassifier.load(args.model).predict(features)
    print({"prediction":label,"probabilities":{k:round(v,6) for k,v in scores.items()}})

if __name__ == "__main__":
    main()
