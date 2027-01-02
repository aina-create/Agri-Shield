"""Loader for ai-engine/detector.py (handles the hyphenated folder name)."""

from __future__ import annotations

import importlib.util
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any

from app.core.config import get_settings

REPO_ROOT = Path(__file__).resolve().parents[3]
DETECTOR_PATH = REPO_ROOT / "ai-engine" / "detector.py"


@lru_cache(maxsize=1)
def _load_detector_module() -> ModuleType:
    if not DETECTOR_PATH.is_file():
        raise FileNotFoundError(f"AI detector module not found at {DETECTOR_PATH}")

    spec = importlib.util.spec_from_file_location("agrishield_ai_detector", DETECTOR_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load module spec from {DETECTOR_PATH}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_wildlife_detection(
    image_bytes: bytes,
    filename: str | None = None,
    *,
    species_hint: str | None = None,
    confidence_hint: float | None = None,
    count_hint: int | None = None,
    force_mock: bool = False,
) -> dict[str, Any]:
    """Invoke ai-engine/detector.py cleanly via importlib using app settings."""
    settings = get_settings()
    module = _load_detector_module()
    mode = "mock" if force_mock else settings.ai_detector_mode
    return module.detect_wildlife(
        image_bytes,
        filename=filename,
        species_hint=species_hint,
        confidence_hint=confidence_hint,
        count_hint=count_hint,
        mode=mode,
        model_name=settings.ai_model_name,
        conf_floor=settings.ai_confidence_floor,
    )
