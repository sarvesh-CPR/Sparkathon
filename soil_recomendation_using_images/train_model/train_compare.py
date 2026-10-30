"""Compare CNN, MobileNetV2, and EfficientNetB0 on fixed dataset splits."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import sklearn
import tensorflow as tf
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from sklearn.utils.class_weight import compute_class_weight

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from audit_dataset import audit


CLASSES: list[str] = []
IMAGE_SIZE = (224, 224)
SEED = 2026


def require_manifest(dataset: Path) -> dict:
    manifest_path = dataset / "dataset_manifest.json"
    if not manifest_path.is_file():
        raise ValueError(f"Missing provenance manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    required = ("source_url", "version", "provenance_date", "license", "attribution", "classes",
                "label_review", "usage_permission_confirmed", "permission_evidence", "archive_sha256")
    missing = [key for key in required if not manifest.get(key)]
    if missing:
        raise ValueError(f"Dataset provenance is incomplete; fill fields: {', '.join(missing)}")
    classes = manifest["classes"]
    if not isinstance(classes, list) or len(classes) < 2 or not all(isinstance(label, str) and label.strip() for label in classes):
        raise ValueError("Manifest classes must be a reviewed list of at least two unique labels.")
    if len(set(classes)) != len(classes):
        raise ValueError("Manifest classes must be unique.")
    if manifest["usage_permission_confirmed"] is not True:
        raise ValueError("Confirm permission to use this dataset in usage_permission_confirmed only after reviewing its terms.")
    if not isinstance(manifest["archive_sha256"], str) or not re.fullmatch(r"[0-9a-fA-F]{64}", manifest["archive_sha256"]):
        raise ValueError("archive_sha256 must be the 64-character SHA-256 of the supplied archive.")
    if not isinstance(manifest["permission_evidence"], str) or not manifest["permission_evidence"].strip():
        raise ValueError("Record the licence page or written permission that supports the declared use.")
    return manifest


def dataset_for(root: Path, split: str, batch_size: int):
    raw = tf.keras.utils.image_dataset_from_directory(
        root / split,
        labels="inferred",
        class_names=CLASSES,
        label_mode="int",
        image_size=IMAGE_SIZE,
        batch_size=batch_size,
        shuffle=split == "train",
        seed=SEED,
        interpolation="bilinear",
    )
    return raw.map(lambda images, labels: (tf.cast(images, tf.float32) / 255.0, labels),
                   num_parallel_calls=tf.data.AUTOTUNE).prefetch(tf.data.AUTOTUNE)


def augmentation():
    return tf.keras.Sequential([
        tf.keras.layers.RandomFlip("horizontal_and_vertical", seed=SEED),
        tf.keras.layers.RandomRotation(0.08, seed=SEED + 1),
    ], name="train_only_augmentation")


def make_cnn(class_count: int):
    inputs = tf.keras.Input(shape=(*IMAGE_SIZE, 3), name="rgb_0_1")
    x = augmentation()(inputs)
    for filters in (32, 64, 128):
        x = tf.keras.layers.Conv2D(filters, 3, padding="same", activation="relu")(x)
        x = tf.keras.layers.MaxPooling2D()(x)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.35)(x)
    x = tf.keras.layers.Dense(128, activation="relu")(x)
    outputs = tf.keras.layers.Dense(class_count, activation="softmax")(x)
    return tf.keras.Model(inputs, outputs, name="compact_cnn")


def make_mobilenet(class_count: int, weights: str | None):
    inputs = tf.keras.Input(shape=(*IMAGE_SIZE, 3), name="rgb_0_1")
    x = augmentation()(inputs)
    x = tf.keras.layers.Rescaling(2.0, offset=-1.0, name="mobilenet_input_scaling")(x)
    base = tf.keras.applications.MobileNetV2(
        input_shape=(*IMAGE_SIZE, 3), include_top=False, weights=weights
    )
    base.trainable = False
    x = base(x, training=False)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.3)(x)
    outputs = tf.keras.layers.Dense(class_count, activation="softmax")(x)
    return tf.keras.Model(inputs, outputs, name="mobilenet_v2_transfer" if weights else "mobilenet_v2_scratch")


def make_efficientnet(class_count: int, weights: str | None):
    inputs = tf.keras.Input(shape=(*IMAGE_SIZE, 3), name="rgb_0_1")
    x = augmentation()(inputs)
    # Keras EfficientNet includes its own 1/255 rescaling layer and expects 0..255.
    x = tf.keras.layers.Rescaling(255.0, name="efficientnet_input_scaling")(x)
    base = tf.keras.applications.EfficientNetB0(
        input_shape=(*IMAGE_SIZE, 3), include_top=False, weights=weights
    )
    base.trainable = False
    x = base(x, training=False)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.3)(x)
    outputs = tf.keras.layers.Dense(class_count, activation="softmax")(x)
    return tf.keras.Model(inputs, outputs, name="efficientnet_b0_transfer" if weights else "efficientnet_b0_scratch")


def predictions(model, dataset):
    y_true = np.concatenate([labels.numpy() for _, labels in dataset])
    y_score = model.predict(dataset, verbose=0)
    return y_true, np.argmax(y_score, axis=1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path, help="Reviewed train/valid/test export root")
    parser.add_argument("--output", type=Path, default=Path("models"))
    parser.add_argument("--compare-local", type=Path, default=Path(__file__).resolve().parents[1] / "dataset" / "Soil_types")
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--image-size", type=int, nargs=2, metavar=("HEIGHT", "WIDTH"), default=(224, 224))
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--pretrained-weights", choices=("imagenet", "none"), default="imagenet")
    parser.add_argument("--allow-near-duplicates-after-review", action="store_true")
    args = parser.parse_args()

    global IMAGE_SIZE, SEED
    if min(args.image_size) < 32 or max(args.image_size) > 1024:
        parser.error("--image-size dimensions must be between 32 and 1024 pixels")
    if args.epochs < 1 or args.batch_size < 1:
        parser.error("--epochs and --batch-size must be positive")
    IMAGE_SIZE = tuple(args.image_size)
    SEED = args.seed

    dataset = args.dataset.resolve()
    manifest = require_manifest(dataset)
    global CLASSES
    CLASSES = manifest["classes"]
    local_data = args.compare_local.resolve()
    report = audit(dataset, local_data if local_data.is_dir() else None, CLASSES)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "dataset_audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if report["unreadable"]:
        raise ValueError(f"Dataset has unreadable files; see audit report: {args.output / 'dataset_audit.json'}")
    if report["exact_duplicates_cross_split"]:
        raise ValueError("Exact duplicate images cross data splits; remove leakage before training.")
    near_cross_split = [pair for pair in report["perceptual_near_duplicate_pairs_hamming_le_5"] if pair["cross_split"]]
    if near_cross_split and not args.allow_near_duplicates_after_review:
        raise ValueError("Near-duplicate images cross splits; manually review audit_dataset.py output before explicit override.")

    tf.keras.utils.set_random_seed(SEED)
    try:
        tf.config.experimental.enable_op_determinism()
    except Exception:
        pass

    train_ds = dataset_for(dataset, "train", args.batch_size)
    valid_ds = dataset_for(dataset, "valid", args.batch_size)
    test_ds = dataset_for(dataset, "test", args.batch_size)
    counts = np.array([report["class_counts"]["train"][label] for label in CLASSES])
    weights = compute_class_weight("balanced", classes=np.arange(len(CLASSES)), y=np.repeat(np.arange(len(CLASSES)), counts))
    class_weights = {index: float(weight) for index, weight in enumerate(weights)}

    constructors = {
        "compact_cnn": lambda: make_cnn(len(CLASSES)),
        "mobilenet_v2": lambda: make_mobilenet(len(CLASSES), args.pretrained_weights if args.pretrained_weights != "none" else None),
        "efficientnet_b0": lambda: make_efficientnet(len(CLASSES), args.pretrained_weights if args.pretrained_weights != "none" else None),
    }
    candidates = []
    for name, constructor in constructors.items():
        model = constructor()
        model.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss="sparse_categorical_crossentropy", metrics=["accuracy"])
        model_dir = args.output / name
        model_dir.mkdir(parents=True, exist_ok=True)
        checkpoint = model_dir / "best.keras"
        callbacks = [
            tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=5, restore_best_weights=True),
            tf.keras.callbacks.ModelCheckpoint(checkpoint, monitor="val_loss", save_best_only=True),
            tf.keras.callbacks.ReduceLROnPlateau(monitor="val_loss", patience=2, factor=0.3, min_lr=1e-6),
        ]
        history = model.fit(
            train_ds, validation_data=valid_ds, epochs=args.epochs,
            class_weight=class_weights, callbacks=callbacks, verbose=2,
        )
        best = tf.keras.models.load_model(checkpoint, compile=False)
        y_valid, pred_valid = predictions(best, valid_ds)
        score = float(f1_score(y_valid, pred_valid, average="macro"))
        validation_report = classification_report(
            y_valid, pred_valid, labels=np.arange(len(CLASSES)),
            target_names=CLASSES, output_dict=True, zero_division=0,
        )
        validation_metrics = {
            "accuracy": validation_report["accuracy"],
            "macro_precision": validation_report["macro avg"]["precision"],
            "macro_recall": validation_report["macro avg"]["recall"],
            "macro_f1": validation_report["macro avg"]["f1-score"],
        }
        candidates.append({"name": name, "path": checkpoint, "validation_macro_f1": score,
                           "validation_metrics": validation_metrics,
                           "best_validation_loss": float(min(history.history["val_loss"]))})
        print(f"{name}: validation_macro_f1={score:.4f}")
        del model, best
        tf.keras.backend.clear_session()

    winner = max(candidates, key=lambda item: item["validation_macro_f1"])
    selected = tf.keras.models.load_model(winner["path"], compile=False)
    y_test, pred_test = predictions(selected, test_ds)
    test_report = classification_report(y_test, pred_test, labels=np.arange(len(CLASSES)), target_names=CLASSES, output_dict=True, zero_division=0)
    confusion = confusion_matrix(y_test, pred_test, labels=np.arange(len(CLASSES))).tolist()

    selected_dir = args.output / "selected"
    selected_dir.mkdir(parents=True, exist_ok=True)
    selected.save(selected_dir / "soil_classifier.keras")
    selected_model_path = selected_dir / "soil_classifier.keras"
    labels_path = selected_dir / "class_labels.json"
    labels_path.write_text(json.dumps({
        "classes": CLASSES,
        "image_size": list(IMAGE_SIZE),
        "input_preprocessing": "RGB, bilinear resize, float32 divided by 255",
    }, indent=2), encoding="utf-8")
    digest = hashlib.sha256()
    with selected_model_path.open("rb") as artifact:
        for chunk in iter(lambda: artifact.read(1024 * 1024), b""):
            digest.update(chunk)
    model_hash = digest.hexdigest()
    result = {
        "trained_utc": datetime.now(timezone.utc).isoformat(), "seed": SEED,
        "training_config": {
            "architectures": ["compact_cnn", "mobilenet_v2", "efficientnet_b0"],
            "image_size": list(IMAGE_SIZE), "batch_size": args.batch_size,
            "max_epochs": args.epochs, "optimizer": "Adam(0.001)",
            "pretrained_weights": args.pretrained_weights,
            "augmentation": "Random horizontal/vertical flip and rotation on training batches only",
            "input_preprocessing": "RGB, bilinear resize, float32 / 255; architecture-specific scaling is embedded in transfer-learning models",
            "class_weights": class_weights,
            "tensorflow_version": tf.__version__, "numpy_version": np.__version__,
            "scikit_learn_version": sklearn.__version__,
        },
        "dataset_manifest": manifest, "dataset_counts": report["class_counts"],
        "split_policy": "Official train/valid/test folders retained; training augmentation occurs in the model during fit only.",
        "candidates_validation": [{key: value for key, value in item.items() if key != "path"} for item in candidates],
        "selected_model": winner["name"], "selected_model_sha256": model_hash,
        "test_evaluation_once_after_selection": {
            "accuracy": test_report["accuracy"], "macro_precision": test_report["macro avg"]["precision"],
            "macro_recall": test_report["macro avg"]["recall"], "macro_f1": test_report["macro avg"]["f1-score"],
            "per_class": {label: test_report[label] for label in CLASSES}, "confusion_matrix": confusion,
        },
        "score_calibration": "Not evaluated; output score must not be interpreted as calibrated correctness probability.",
        "release_approved": False,
    }
    (selected_dir / "evaluation.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["test_evaluation_once_after_selection"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
