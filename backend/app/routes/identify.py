"""Stateless species identification endpoint for the frontend modal."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile

from app.core.deps import get_current_user
from app.core.time_utils import utcnow
from app.models import User
from app.schemas.detection import IdentifyResponse
from app.services.ai_loader import run_wildlife_detection
from app.services.storage import read_and_validate_image
from risk_engine import evaluate_detection

router = APIRouter(prefix="/api/identify", tags=["identify"])


@router.post("", response_model=IdentifyResponse)
async def identify_animal(
    image: UploadFile = File(...),
    _current_user: User = Depends(get_current_user),
) -> IdentifyResponse:
    """Run mock species identification on an uploaded image.

    Creates NO detection history, saves NO image to disk, and triggers NO alert.
    """
    raw_bytes, _ext, _mime = await read_and_validate_image(image)
    prediction = run_wildlife_detection(raw_bytes, filename=image.filename)
    evaluation = evaluate_detection(
        prediction["species"],
        float(prediction["confidence"]),
        utcnow(),
    )

    return IdentifyResponse(
        species=evaluation.species,
        confidence=evaluation.confidence,
        animal_count=int(prediction["animal_count"]),
        threat_level=evaluation.threat_level,
        is_night=evaluation.is_night,
        meets_alert_threshold=evaluation.should_alert,
        is_mock=bool(prediction.get("is_mock", False)),
        detector=str(prediction.get("detector", "unknown")),
    )
