"""Read-only audit of a split Roboflow classification export."""

from __future__ import annotations

import argparse
import hashlib
from itertools import combinations
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


CLASSES = ["Black Soil", "Cinder Soil", "Laterite Soil", "Peat Soil", "Yellow Soil"]
SPLITS = ("train", "valid", "test")
FORMATS = {"JPEG", "PNG", "WEBP"}


def perceptual_hash(image: Image.Image) -> int:
    pixels = np.asarray(ImageOps.exif_transpose(image).convert("L").resize((32, 32)), dtype=np.float32)
    frequencies = np.arange(32)
    basis = np.cos((2 * frequencies[:, None] + 1) * frequencies[None, :] * np.pi / 64)
    basis[:, 0] *= 1 / np.sqrt(2)
    basis *= np.sqrt(2 / 32)
    low = (basis.T @ pixels @ basis)[:8, :8]
    values = low.flatten()[1:]
    median = float(np.median(values))
    bits = (low.flatten() > median).tolist()
    return sum((1 << index) for index, bit in enumerate(bits) if bit)


def inspect_image(path: Path, split: str, label: str) -> tuple[dict, str | None]:
    record = {"path": str(path), "split": split, "class": label}
    try:
        with Image.open(path) as image:
            if image.format not in FORMATS:
                raise ValueError(f"unsupported decoded format: {image.format}")
            record["format"] = image.format
            record["dimensions"] = list(image.size)
            image.verify()
        with Image.open(path) as image:
            image.load()
            record["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            record["phash"] = perceptual_hash(image)
        return record, None
    except Exception as error:
        return record, f"{path}: {type(error).__name__}: {error}"


def audit(root: Path, compare_local: Path | None = None, classes: list[str] | None = None) -> dict:
    expected_classes = classes or CLASSES
    files: list[dict] = []
    class_counts: dict[str, dict[str, int]] = {}
    unreadable: list[str] = []
    for split in SPLITS:
        split_dir = root / split
        actual_classes = sorted(path.name for path in split_dir.iterdir() if path.is_dir()) if split_dir.is_dir() else []
        if actual_classes != sorted(expected_classes):
            raise ValueError(f"{split_dir}: expected class folders {expected_classes}; found {actual_classes}")
        class_counts[split] = {}
        for label in expected_classes:
            class_dir = split_dir / label
            images = sorted(path for path in class_dir.iterdir() if path.is_file())
            class_counts[split][label] = len(images)
            if not images:
                raise ValueError(f"No files found for class {label!r} in split {split!r}")
            for path in images:
                record, error = inspect_image(path, split, label)
                if error:
                    unreadable.append(error)
                files.append(record)

    by_sha: dict[str, list[dict]] = {}
    valid_files = [record for record in files if "sha256" in record]
    for record in valid_files:
        by_sha.setdefault(record["sha256"], []).append(record)
    exact_groups = [group for group in by_sha.values() if len(group) > 1]
    exact_cross_split = [group for group in exact_groups if len({item["split"] for item in group}) > 1]

    near_pairs = []
    for left, right in combinations(valid_files, 2):
        if left["sha256"] == right["sha256"]:
            continue
        distance = (left["phash"] ^ right["phash"]).bit_count()
        if distance <= 5:
            near_pairs.append({
                "left": left["path"], "right": right["path"],
                "hamming_distance": distance,
                "cross_split": left["split"] != right["split"],
            })

    dimensions = sorted({tuple(record["dimensions"]) for record in valid_files})
    result = {
        "root": str(root), "class_counts": class_counts,
        "total_images": len(files), "decoded_images": len(valid_files),
        "formats": sorted({record["format"] for record in valid_files}),
        "dimensions": [list(value) for value in dimensions],
        "unreadable": unreadable,
        "exact_duplicate_groups": [[item["path"] for item in group] for group in exact_groups],
        "exact_duplicates_cross_split": [[item["path"] for item in group] for group in exact_cross_split],
        "perceptual_near_duplicate_pairs_hamming_le_5": near_pairs,
    }
    if compare_local is not None:
        local_classes = sorted(path.name for path in compare_local.iterdir() if path.is_dir())
        local_files = []
        local_unreadable = []
        for label in local_classes:
            for path in sorted((compare_local / label).iterdir()):
                if not path.is_file():
                    continue
                record, error = inspect_image(path, "local_existing", label)
                if error:
                    local_unreadable.append(error)
                elif "sha256" in record:
                    local_files.append(record)
        exact_matches = [
            {"existing": left["path"], "public_export": right["path"], "class_match": left["class"] == right["class"]}
            for left in local_files for right in valid_files if left["sha256"] == right["sha256"]
        ]
        near_matches = []
        exact_paths = {(item["existing"], item["public_export"]) for item in exact_matches}
        for left in local_files:
            for right in valid_files:
                if (left["path"], right["path"]) in exact_paths:
                    continue
                distance = (left["phash"] ^ right["phash"]).bit_count()
                if distance <= 5:
                    near_matches.append({"existing": left["path"], "public_export": right["path"],
                                         "hamming_distance": distance, "class_match": left["class"] == right["class"]})
        result["local_dataset_comparison"] = {
            "root": str(compare_local), "readable_images": len(local_files),
            "unreadable": local_unreadable, "exact_matches": exact_matches,
            "perceptual_near_matches_hamming_le_5": near_matches,
        }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path, help="Directory containing train/valid/test class folders")
    parser.add_argument("--compare-local", type=Path, help="Existing class-folder dataset to check for overlapping images")
    args = parser.parse_args()
    root = args.dataset.resolve()
    manifest_path = root / "dataset_manifest.json"
    classes = json.loads(manifest_path.read_text(encoding="utf-8")).get("classes", CLASSES) if manifest_path.is_file() else CLASSES
    report = audit(root, args.compare_local.resolve() if args.compare_local else None, classes)
    print(json.dumps(report, indent=2))
    return 1 if report["unreadable"] or report["exact_duplicates_cross_split"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
