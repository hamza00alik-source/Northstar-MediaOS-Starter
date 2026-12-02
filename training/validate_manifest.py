"""Validate a JSONL media-training manifest before any training process starts."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate(manifest: Path) -> list[str]:
    errors = []
    seen = set()
    root = manifest.parent
    with manifest.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                errors.append(f"line {line_number}: invalid JSON: {exc}")
                continue

            required = ("asset_id", "media_type", "path", "caption", "rights_status",
                        "training_allowed", "sha256")
            missing = [key for key in required if key not in item]
            if missing:
                errors.append(f"line {line_number}: missing fields: {', '.join(missing)}")
                continue
            asset_id = str(item["asset_id"])
            if not asset_id.strip():
                errors.append(f"line {line_number}: asset_id must not be empty")
            elif asset_id in seen:
                errors.append(f"line {line_number}: duplicate asset_id {asset_id}")
            seen.add(asset_id)

            if item["media_type"] not in ("image", "video"):
                errors.append(f"line {line_number}: media_type must be image or video")
            if item["rights_status"] != "approved" or item["training_allowed"] is not True:
                errors.append(f"line {line_number}: asset is not explicitly approved for training")
            if not isinstance(item["caption"], str) or not item["caption"].strip():
                errors.append(f"line {line_number}: caption must be a non-empty string")

            relative = Path(str(item["path"]))
            if relative.is_absolute():
                errors.append(f"line {line_number}: path must be relative to the manifest")
                continue
            asset_path = (root / relative).resolve()
            try:
                asset_path.relative_to(root.resolve())
            except ValueError:
                errors.append(f"line {line_number}: path escapes the manifest directory")
                continue
            if not asset_path.is_file():
                errors.append(f"line {line_number}: asset file not found: {relative}")
                continue
            expected = str(item["sha256"]).lower()
            if len(expected) != 64 or any(ch not in "0123456789abcdef" for ch in expected):
                errors.append(f"line {line_number}: sha256 must be 64 hexadecimal characters")
            elif sha256_file(asset_path) != expected:
                errors.append(f"line {line_number}: sha256 mismatch for {relative}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="Path to JSONL manifest")
    args = parser.parse_args()
    errors = validate(args.manifest)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        print(f"Manifest rejected: {len(errors)} issue(s).", file=sys.stderr)
        return 1
    print("Manifest accepted: all listed assets exist, hashes match, and training rights are approved.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
