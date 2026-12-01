"""Train Northstar StoryScore from a CSV of human editorial ratings.

CSV columns: text,rating
Run: python -m research.train_story_model dataset/story_ratings.csv models/storyscore.json
"""
import csv
import sys
from pathlib import Path

from northstar_story_model import train


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: python research/train_story_model.py INPUT.csv OUTPUT.json")
        return 2
    source, destination = map(Path, sys.argv[1:])
    with source.open(newline="", encoding="utf-8") as handle:
        rows = [(row["text"], float(row["rating"])) for row in csv.DictReader(handle)
                if row.get("text", "").strip() and row.get("rating", "").strip()]
    model = train(rows)
    destination.parent.mkdir(parents=True, exist_ok=True)
    model.save(destination)
    print(f"Trained Northstar StoryScore on {len(rows)} human-rated examples -> {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
