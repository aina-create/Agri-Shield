"""Farm CRUD routes, strictly scoped to the authenticated farmer."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models import Farm, User
from app.schemas.farm import FarmCreate, FarmResponse, FarmUpdate

router = APIRouter(prefix="/api/farms", tags=["farms"])


def get_owned_farm(db: Session, farm_id: int, user: User) -> Farm:
    """Return farm owned by `user`, or raise 404 without leaking other farms."""
    farm = db.scalar(
        select(Farm).where(Farm.id == farm_id, Farm.owner_id == user.id)
    )
    if farm is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Farm not found.",
        )
    return farm


@router.post("", response_model=FarmResponse, status_code=status.HTTP_201_CREATED)
def create_farm(
    payload: FarmCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Farm:
    farm = Farm(
        owner_id=current_user.id,
        name=payload.name,
        latitude=payload.latitude,
        longitude=payload.longitude,
        boundary_geojson=payload.boundary_geojson,
    )
    db.add(farm)
    db.commit()
    db.refresh(farm)
    return farm


@router.get("", response_model=list[FarmResponse])
def list_farms(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Farm]:
    return list(
        db.scalars(
            select(Farm)
            .where(Farm.owner_id == current_user.id)
            .order_by(Farm.created_at.desc(), Farm.id.desc())
        ).all()
    )


@router.get("/{farm_id}", response_model=FarmResponse)
def get_farm(
    farm_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Farm:
    return get_owned_farm(db, farm_id, current_user)


@router.patch("/{farm_id}", response_model=FarmResponse)
def update_farm(
    farm_id: int,
    payload: FarmUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Farm:
    farm = get_owned_farm(db, farm_id, current_user)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(farm, field, value)
    db.commit()
    db.refresh(farm)
    return farm
