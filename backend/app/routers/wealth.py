"""Manual wealth / investment assets (PEA, CTO, Assurance-Vie) and snapshot tracking endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Account, WealthAsset, WealthSnapshot, utcnow
from app.schemas import WealthAssetCreate, WealthAssetOut, WealthAssetUpdate

router = APIRouter(prefix="/api/wealth", tags=["wealth"])


def serialize_asset(asset: WealthAsset) -> WealthAssetOut:
    gain: float | None = None
    gain_pct: float | None = None
    if asset.invested_amount is not None and asset.invested_amount > 0:
        gain = round(asset.current_value - asset.invested_amount, 2)
        gain_pct = round((gain / asset.invested_amount) * 100, 1)
    return WealthAssetOut(
        id=asset.id,
        name=asset.name,
        asset_type=asset.asset_type,
        institution=asset.institution,
        current_value=round(asset.current_value, 2),
        invested_amount=round(asset.invested_amount, 2) if asset.invested_amount is not None else None,
        gain=gain,
        gain_pct=gain_pct,
        currency=asset.currency,
        updated_at=asset.updated_at,
    )


def record_wealth_snapshot(db: Session) -> WealthSnapshot:
    """Upsert today's net wealth snapshot (liquid bank accounts + PEA/investment assets)."""
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    liquid = round(sum(a.balance for a in db.query(Account).all()), 2)
    invested = round(sum(a.current_value for a in db.query(WealthAsset).all()), 2)
    total = round(liquid + invested, 2)

    snap = db.query(WealthSnapshot).filter(WealthSnapshot.snapshot_date == today_str).first()
    if snap is None:
        snap = WealthSnapshot(
            snapshot_date=today_str,
            liquid_balance=liquid,
            invested_balance=invested,
            total_wealth=total,
            created_at=utcnow(),
        )
        db.add(snap)
    else:
        snap.liquid_balance = liquid
        snap.invested_balance = invested
        snap.total_wealth = total

    db.commit()
    db.refresh(snap)
    return snap


@router.get("/assets", response_model=list[WealthAssetOut])
def list_wealth_assets(db: Session = Depends(get_db)) -> list[WealthAssetOut]:
    assets = db.query(WealthAsset).order_by(WealthAsset.current_value.desc(), WealthAsset.id.asc()).all()
    return [serialize_asset(a) for a in assets]


@router.post("/assets", response_model=WealthAssetOut, status_code=201)
def create_wealth_asset(payload: WealthAssetCreate, db: Session = Depends(get_db)) -> WealthAssetOut:
    asset = WealthAsset(
        name=payload.name.strip(),
        asset_type=payload.asset_type.strip() or "PEA",
        institution=payload.institution.strip(),
        current_value=round(payload.current_value, 2),
        invested_amount=round(payload.invested_amount, 2) if payload.invested_amount is not None else None,
        currency=payload.currency.strip().upper() or "EUR",
        updated_at=utcnow(),
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    record_wealth_snapshot(db)
    return serialize_asset(asset)


@router.patch("/assets/{asset_id}", response_model=WealthAssetOut)
def update_wealth_asset(
    asset_id: int,
    payload: WealthAssetUpdate,
    db: Session = Depends(get_db),
) -> WealthAssetOut:
    asset = db.get(WealthAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Placement introuvable.")

    if payload.name is not None:
        asset.name = payload.name.strip()
    if payload.asset_type is not None:
        asset.asset_type = payload.asset_type.strip() or asset.asset_type
    if payload.institution is not None:
        asset.institution = payload.institution.strip()
    if payload.current_value is not None:
        asset.current_value = round(payload.current_value, 2)
    if payload.invested_amount is not None:
        asset.invested_amount = round(payload.invested_amount, 2)

    asset.updated_at = utcnow()
    db.commit()
    db.refresh(asset)
    record_wealth_snapshot(db)
    return serialize_asset(asset)


@router.delete("/assets/{asset_id}", status_code=204, response_class=Response)
def delete_wealth_asset(asset_id: int, db: Session = Depends(get_db)) -> Response:
    asset = db.get(WealthAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Placement introuvable.")
    db.delete(asset)
    db.commit()
    record_wealth_snapshot(db)
    return Response(status_code=204)
