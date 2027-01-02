"""Wildlife detection interface for AgriShield (Ultralytics YOLO + mock fallback).

Currently detects elephants only using a small pretrained COCO YOLO model
(default: ``yolo11n.pt``). If no elephant is found, it explicitly returns
``"no target animal detected"`` and never guesses another species.

The mock detector remains available via ``mode="mock"`` for automated tests
and the Raspberry Pi simulator.
"""

from __future__ import annotations

import hashlib
import io
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image

SUPPORTED_SPECIES: tuple[str, ...] = ("elephant", "wild boar", "monkey", "deer")
NO_TARGET_LABEL = "no target animal detected"
TARGET_COCO_SPECIES: tuple[str, ...] = ("elephant",)

DEFAULT_MODEL_NAME = "yolo11n.pt"
MODELS_DIR = Path(__file__).resolve().parent / "models"

FILENAME_KEYWORDS: dict[str, str] = {
    "elephant": "elephant",
    "boar": "wild boar",
    "pig": "wild boar",
    "hog": "wild boar",
    "monkey": "monkey",
    "macaque": "monkey",
    "deer": "deer",
    "stag": "deer",
    "spotted": "deer",
}

DEFAULT_CONFIDENCES: dict[str, float] = {
    "elephant": 0.94,
    "wild boar": 0.88,
    "monkey": 0.84,
    "deer": 0.91,
}


def _normalize_species(species: str) -> str:
    return " ".join(species.strip().lower().replace("_", " ").replace("-", " ").split())


def _infer_mock_species(image_bytes: bytes, filename: str | None) -> str:
    if filename:
        stem = Path(filename).stem.lower().replace("-", " ").replace("_", " ")
        for keyword, canonical in FILENAME_KEYWORDS.items():
            if keyword in stem:
                return canonical

    digest = hashlib.sha256(image_bytes).digest()
    return SUPPORTED_SPECIES[digest[0] % len(SUPPORTED_SPECIES)]


def _mock_detect(
    image_bytes: bytes,
    filename: str | None = None,
    *,
    species_hint: str | None = None,
    confidence_hint: float | None = None,
    count_hint: int | None = None,
) -> dict[str, Any]:
    if species_hint and species_hint.strip():
        species = _normalize_species(species_hint)
        if species != NO_TARGET_LABEL and species not in SUPPORTED_SPECIES:
            supported = ", ".join(SUPPORTED_SPECIES)
            raise ValueError(f"Unsupported species {species_hint!r}. Must be one of: {supported}.")
    else:
        species = _infer_mock_species(image_bytes, filename)

    if species == NO_TARGET_LABEL:
        return {
            "species": NO_TARGET_LABEL,
            "confidence": 0.0,
            "animal_count": 0,
            "is_mock": True,
            "detector": "mock-detector",
        }

    if confidence_hint is not None:
        if not 0.0 <= confidence_hint <= 1.0:
            raise ValueError("Confidence must be between 0.0 and 1.0.")
        confidence = round(float(confidence_hint), 4)
    else:
        confidence = DEFAULT_CONFIDENCES[species]

    if count_hint is not None:
        if count_hint < 1:
            raise ValueError("Animal count must be at least 1.")
        animal_count = int(count_hint)
    else:
        animal_count = 1

    return {
        "species": species,
        "confidence": confidence,
        "animal_count": animal_count,
        "is_mock": True,
        "detector": "mock-detector",
    }


def _resolve_model_ref(model_name: str) -> str:
    """Resolve explicit path or store downloaded pretrained weights under ai-engine/models/."""
    candidate = Path(model_name)
    if candidate.is_absolute() or candidate.exists():
        return str(candidate)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    return str(MODELS_DIR / model_name)


def _display_model_name(model_name: str) -> str:
    """Return a clean human-readable model identifier without directory paths."""
    return Path(model_name).name


@lru_cache(maxsize=2)
def _load_yolo_model(model_name: str):
    """Load and cache an Ultralytics YOLO model (imported lazily so mock mode needs no torch)."""
    from ultralytics import YOLO  # noqa: PLC0415

    model_ref = _resolve_model_ref(model_name)
    return YOLO(model_ref)


def _yolo_detect(
    image_bytes: bytes,
    *,
    model_name: str = DEFAULT_MODEL_NAME,
    conf_floor: float = 0.25,
) -> dict[str, Any]:
    """Run pretrained COCO YOLO inference filtering strictly for target species (elephant)."""
    model = _load_yolo_model(model_name)
    detector_label = _display_model_name(model_name)

    with Image.open(io.BytesIO(image_bytes)) as img:
        rgb_image = img.convert("RGB")
        results = model.predict(source=rgb_image, conf=conf_floor, verbose=False)

    elephant_confidences: list[float] = []
    for result in results:
        names = result.names or getattr(model, "names", {})
        boxes = getattr(result, "boxes", None)
        if boxes is None:
            continue
        cls_list = boxes.cls.tolist() if hasattr(boxes.cls, "tolist") else list(boxes.cls)
        conf_list = boxes.conf.tolist() if hasattr(boxes.conf, "tolist") else list(boxes.conf)
        for cls_id, conf in zip(cls_list, conf_list):
            label = str(names.get(int(cls_id), "")).strip().lower()
            if label in TARGET_COCO_SPECIES:
                elephant_confidences.append(float(conf))

    if not elephant_confidences:
        return {
            "species": NO_TARGET_LABEL,
            "confidence": 0.0,
            "animal_count": 0,
            "is_mock": False,
            "detector": detector_label,
        }

    return {
        "species": "elephant",
        "confidence": round(max(elephant_confidences), 4),
        "animal_count": len(elephant_confidences),
        "is_mock": False,
        "detector": detector_label,
    }


def detect_wildlife(
    image_bytes: bytes,
    filename: str | None = None,
    *,
    species_hint: str | None = None,
    confidence_hint: float | None = None,
    count_hint: int | None = None,
    mode: str | None = None,
    model_name: str | None = None,
    conf_floor: float | None = None,
) -> dict[str, Any]:
    """Run wildlife detection on raw image bytes.

    Args:
        image_bytes: Validated raw image bytes.
        filename: Optional original filename (used only in mock mode).
        species_hint: Optional species override (used only in mock mode).
        confidence_hint: Optional confidence override (used only in mock mode).
        count_hint: Optional count override (used only in mock mode).
        mode: ``"yolo"`` or ``"mock"``. Defaults to ``AI_DETECTOR_MODE`` env var or ``"yolo"``.
        model_name: Pretrained YOLO weights name/path (default ``AI_MODEL_NAME`` or ``yolo11n.pt``).
        conf_floor: Inference confidence floor (default ``AI_CONFIDENCE_FLOOR`` or ``0.25``).

    Returns:
        Dictionary with ``species``, ``confidence``, ``animal_count``,
        ``is_mock``, and ``detector``.
    """
    resolved_mode = (mode or os.getenv("AI_DETECTOR_MODE", "yolo")).strip().lower()

    if resolved_mode == "mock":
        return _mock_detect(
            image_bytes,
            filename=filename,
            species_hint=species_hint,
            confidence_hint=confidence_hint,
            count_hint=count_hint,
        )

    if resolved_mode != "yolo":
        raise ValueError(
            f"Unsupported AI detector mode {resolved_mode!r}. Expected 'yolo' or 'mock'."
        )

    resolved_model = (model_name or os.getenv("AI_MODEL_NAME", DEFAULT_MODEL_NAME)).strip()
    resolved_floor = (
        float(conf_floor)
        if conf_floor is not None
        else float(os.getenv("AI_CONFIDENCE_FLOOR", "0.25"))
    )

    return _yolo_detect(
        image_bytes,
        model_name=resolved_model,
        conf_floor=resolved_floor,
    )
