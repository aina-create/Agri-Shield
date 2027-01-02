"""AgriShield FastAPI application entry point (Phase 1 setup)."""

from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.time_utils import utcnow
from app.routes.alerts import router as alerts_router
from app.routes.analytics import router as analytics_router
from app.routes.auth import router as auth_router
from app.routes.dashboard import router as dashboard_router
from app.routes.detections import router as detections_router
from app.routes.devices import router as devices_router
from app.routes.farms import router as farms_router
from app.routes.identify import router as identify_router
from app.routes.map import router as map_router
from app.routes.reports import router as reports_router

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.5.0",
    description="AI + IoT + GIS wildlife intrusion detection backend",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(farms_router)
app.include_router(devices_router)
app.include_router(detections_router)
app.include_router(identify_router)
app.include_router(alerts_router)
app.include_router(map_router)
app.include_router(dashboard_router)
app.include_router(analytics_router)
app.include_router(reports_router)


@app.get("/api/health", tags=["health"])
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    """Verify API process and database connectivity."""
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection failed",
        ) from exc

    return {
        "status": "ok",
        "service": settings.app_name,
        "timezone": settings.app_timezone,
        "timestamp_utc": utcnow().isoformat(),
    }
