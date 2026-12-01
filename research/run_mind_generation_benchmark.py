"""Generate a reproducible, human-reviewable Northstar Mind quality set.

This is an evaluation-only harness. Prompts are not added to training data.
It compares checkpoint generations with a simple training-corpus byte bigram
sampler and records deterministic diagnostics without pretending they measure
editorial quality.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import torch

try:
    from .northstar_mind import load_checkpoint
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from research.northstar_mind import load_checkpoint


PROMPTS = [
    {
        "prompt_id": "product_story_001",
        "category": "product_storytelling",
        "prompt": "Write a 20-second product story about Pakistani pink salt. Use only these facts: it is pink salt from Pakistan. Do not invent health benefits, certifications, awards, or statistics. Include a hook and a clear ending.",
    },
    {
        "prompt_id": "video_script_002",
        "category": "short_form_video",
        "prompt": "Create a concise 20-second vertical video script about a Pakistani-made product. Separate the opening hook, visual direction, narration, and closing line. Do not invent product facts.",
    },
    {
        "prompt_id": "buyer_message_003",
        "category": "buyer_communication",
        "prompt": "Write a professional first message to an international buyer who is looking for a Pakistani supplier. Ask about product specifications, quantity, destination, and required documents. Do not invent prices or supplier credentials.",
    },
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def diagnostics(text: str) -> dict[str, float | int]:
    raw = text.encode("utf-8")
    tokens = text.split()
    grams = [raw[i:i + 4] for i in range(max(0, len(raw) - 3))]
    repeated = 0.0 if not grams else 1.0 - len(set(grams)) / len(grams)
    return {
        "output_bytes": len(raw),
        "word_count": len(tokens),
        "unique_word_ratio": 0.0 if not tokens else len(set(t.lower() for t in tokens)) / len(tokens),
        "repeated_4gram_ratio": repeated,
        "replacement_character_count": text.count("\ufffd"),
    }


class BigramSampler:
    """Transparent byte-level Markov baseline fitted only on training bytes."""

    def __init__(self, corpus: bytes):
        self.transitions: dict[int, Counter[int]] = defaultdict(Counter)
        self.unigram = Counter(corpus)
        for left, right in zip(corpus, corpus[1:]):
            self.transitions[left][right] += 1
        self.fallback = list(self.unigram.items())
        if not self.fallback:
            raise ValueError("Training corpus is empty")

    def generate(self, prompt: str, max_new_bytes: int, seed: int) -> str:
        rng = random.Random(seed)
        output = bytearray(prompt.encode("utf-8"))
        current = output[-1] if output else self.fallback[0][0]
        for _ in range(max_new_bytes):
            choices = self.transitions.get(current)
            if not choices:
                choices = self.unigram
            values = list(choices.keys())
            weights = list(choices.values())
            current = rng.choices(values, weights=weights, k=1)[0]
            output.append(current)
        return bytes(output).decode("utf-8", errors="replace")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("training_corpus", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("research/generation-results"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-new-tokens", type=int, default=220)
    parser.add_argument("--temperature", type=float, default=0.8)
    parser.add_argument("--top-k", type=int, default=40)
    args = parser.parse_args()
    if args.max_new_tokens < 1 or args.top_k < 0 or args.temperature <= 0:
        parser.error("max-new-tokens and temperature must be positive; top-k cannot be negative")

    training_bytes = args.training_corpus.read_bytes()
    if len(training_bytes) < 2:
        parser.error("Training corpus must contain at least two bytes")
    model = load_checkpoint(args.checkpoint, device="cpu")
    checkpoint_hash = sha256_file(args.checkpoint)
    corpus_hash = hashlib.sha256(training_bytes).hexdigest()
    baseline = BigramSampler(training_bytes)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    jsonl_path = args.output_dir / "mind_generation_samples.jsonl"
    review_path = args.output_dir / "mind_generation_review.csv"
    records = []
    for index, item in enumerate(PROMPTS):
        run_seed = args.seed + index
        torch.manual_seed(run_seed)
        neural_text = model.generate(
            item["prompt"], max_new_tokens=args.max_new_tokens,
            temperature=args.temperature, top_k=args.top_k,
        )
        baseline_text = baseline.generate(
            item["prompt"], max_new_bytes=args.max_new_tokens, seed=run_seed,
        )
        records.append({
            **item,
            "seed": run_seed,
            "checkpoint_sha256": checkpoint_hash,
            "training_corpus_sha256": corpus_hash,
            "neural_output": neural_text,
            "bigram_baseline_output": baseline_text,
            "neural_diagnostics": diagnostics(neural_text),
            "bigram_diagnostics": diagnostics(baseline_text),
            "evaluation_only_not_training_data": True,
        })

    with jsonl_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    fields = [
        "prompt_id", "category", "seed", "checkpoint_sha256",
        "neural_output", "bigram_baseline_output",
        "neural_coherence_1to5", "neural_brief_adherence_1to5",
        "neural_factual_grounding_1to5", "neural_repetition_1to5",
        "neural_editorial_usefulness_1to5",
        "baseline_coherence_1to5", "baseline_brief_adherence_1to5",
        "baseline_factual_grounding_1to5", "baseline_repetition_1to5",
        "baseline_editorial_usefulness_1to5", "reviewer_notes",
    ]
    with review_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in records:
            writer.writerow({
                "prompt_id": record["prompt_id"],
                "category": record["category"],
                "seed": record["seed"],
                "checkpoint_sha256": checkpoint_hash,
                "neural_output": record["neural_output"],
                "bigram_baseline_output": record["bigram_baseline_output"],
            })

    print(f"generation_samples={len(records)}")
    print(f"checkpoint_sha256={checkpoint_hash}")
    print(f"training_corpus_sha256={corpus_hash}")
    print(f"jsonl={jsonl_path}")
    print(f"human_review_csv={review_path}")
    print("Ratings are intentionally blank until a human reviewer scores each output.")


if __name__ == "__main__":
    main()
