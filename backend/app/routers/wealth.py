"""Wealth / investment assets (PEA, CTO, Assurance-Vie), live market positions, CSV import, and snapshots."""

from __future__ import annotations

import base64
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Account, WealthAsset, WealthPosition, WealthSnapshot, utcnow
from app.schemas import (
    CsvImportOut,
    CsvImportRequest,
    SecuritySearchItem,
    WealthAssetCreate,
    WealthAssetOut,
    WealthAssetUpdate,
    WealthPositionCreate,
    WealthPositionOut,
    WealthPositionUpdate,
    WealthRefreshOut,
)
from app.services.market_data import (
    fetch_quote_and_history,
    recalculate_asset_from_positions,
    refresh_all_wealth_assets,
    refresh_asset_positions,
    resolve_symbol,
    search_securities,
)
from app.services.pea_csv_importer import parse_broker_portfolio_csv

router = APIRouter(prefix="/api/wealth", tags=["wealth"])


def serialize_position(pos: WealthPosition) -> WealthPositionOut:
    unit_price = pos.last_price if pos.last_price is not None else (pos.avg_buy_price or 0.0)
    market_value = round(pos.quantity * unit_price, 2)
    gain: float | None = None
    gain_pct: float | None = None
    if pos.avg_buy_price is not None and pos.avg_buy_price > 0 and pos.last_price is not None:
        cost = pos.quantity * pos.avg_buy_price
        gain = round(market_value - cost, 2)
        gain_pct = round((gain / cost) * 100, 1) if cost > 0 else None

    return WealthPositionOut(
        id=pos.id,
        asset_id=pos.asset_id,
        isin=pos.isin,
        symbol=pos.symbol,
        name=pos.name,
        quantity=pos.quantity,
        avg_buy_price=round(pos.avg_buy_price, 4) if pos.avg_buy_price is not None else None,
        last_price=round(pos.last_price, 4) if pos.last_price is not None else None,
        market_value=market_value,
        gain=gain,
        gain_pct=gain_pct,
        currency=pos.currency,
        price_updated_at=pos.price_updated_at,
    )


def serialize_asset(asset: WealthAsset) -> WealthAssetOut:
    positions_out = [
        serialize_position(p)
        for p in sorted(
            asset.positions or [],
            key=lambda p: p.quantity * (p.last_price or p.avg_buy_price or 0.0),
            reverse=True,
        )
    ]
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
        cash_balance=round(asset.cash_balance or 0.0, 2),
        gain=gain,
        gain_pct=gain_pct,
        currency=asset.currency,
        source=getattr(asset, "source", "manual") or "manual",
        updated_at=asset.updated_at,
        positions=positions_out,
        is_live_tracked=len(positions_out) > 0,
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


def _get_asset_with_positions(db: Session, asset_id: int) -> WealthAsset | None:
    return (
        db.query(WealthAsset)
        .options(joinedload(WealthAsset.positions))
        .filter(WealthAsset.id == asset_id)
        .first()
    )


@router.get("/search", response_model=list[SecuritySearchItem])
async def search_market_securities(
    q: str = Query(default="", description="Code ISIN, ticker (CW8, WPEA, ESE…) ou nom"),
) -> list[SecuritySearchItem]:
    """Search ETFs and stocks eligible for PEA/CTO by ISIN, ticker, or name."""
    results = await search_securities(q)
    return [SecuritySearchItem(**r) for r in results]


@router.get("/assets", response_model=list[WealthAssetOut])
def list_wealth_assets(db: Session = Depends(get_db)) -> list[WealthAssetOut]:
    assets = (
        db.query(WealthAsset)
        .options(joinedload(WealthAsset.positions))
        .order_by(WealthAsset.current_value.desc(), WealthAsset.id.asc())
        .all()
    )
    return [serialize_asset(a) for a in assets]


@router.post("/assets", response_model=WealthAssetOut, status_code=201)
def create_wealth_asset(payload: WealthAssetCreate, db: Session = Depends(get_db)) -> WealthAssetOut:
    initial_val = round(payload.current_value if payload.current_value > 0 else payload.cash_balance, 2)
    asset = WealthAsset(
        name=payload.name.strip(),
        asset_type=payload.asset_type.strip() or "PEA",
        institution=payload.institution.strip(),
        current_value=initial_val,
        invested_amount=round(payload.invested_amount, 2) if payload.invested_amount is not None else None,
        cash_balance=round(payload.cash_balance, 2),
        currency=payload.currency.strip().upper() or "EUR",
        updated_at=utcnow(),
    )
    db.add(asset)
    db.commit()
    asset = _get_asset_with_positions(db, asset.id)
    record_wealth_snapshot(db)
    return serialize_asset(asset)


@router.patch("/assets/{asset_id}", response_model=WealthAssetOut)
def update_wealth_asset(
    asset_id: int,
    payload: WealthAssetUpdate,
    db: Session = Depends(get_db),
) -> WealthAssetOut:
    asset = _get_asset_with_positions(db, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Placement introuvable.")

    if payload.name is not None:
        asset.name = payload.name.strip()
    if payload.asset_type is not None:
        asset.asset_type = payload.asset_type.strip() or asset.asset_type
    if payload.institution is not None:
        asset.institution = payload.institution.strip()
    if payload.cash_balance is not None:
        asset.cash_balance = round(payload.cash_balance, 2)
    if payload.invested_amount is not None:
        asset.invested_amount = round(payload.invested_amount, 2)

    if asset.positions:
        recalculate_asset_from_positions(db, asset)
    elif payload.current_value is not None:
        asset.current_value = round(payload.current_value, 2)

    asset.updated_at = utcnow()
    db.commit()
    asset = _get_asset_with_positions(db, asset_id)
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


@router.post("/assets/{asset_id}/positions", response_model=WealthAssetOut, status_code=201)
async def add_position(
    asset_id: int,
    payload: WealthPositionCreate,
    db: Session = Depends(get_db),
) -> WealthAssetOut:
    """Add an ETF or stock position to a PEA/CTO, automatically resolving ticker and live market quote."""
    asset = _get_asset_with_positions(db, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Placement introuvable.")

    resolved_symbol, resolved_name = await resolve_symbol(
        isin=payload.isin,
        symbol=payload.symbol,
        name=payload.name,
    )
    if not resolved_symbol and not payload.isin and not payload.name:
        raise HTTPException(
            status_code=400,
            detail="Veuillez renseigner un code ISIN, un ticker (ex: CW8.PA) ou un nom de titre.",
        )

    quote = await fetch_quote_and_history(resolved_symbol, payload.isin)
    final_name = (payload.name or "").strip() or (quote.get("name") if quote else None) or resolved_name or resolved_symbol or payload.isin

    pos = WealthPosition(
        asset_id=asset.id,
        isin=(payload.isin or "").strip().upper(),
        symbol=resolved_symbol,
        name=str(final_name)[:255],
        quantity=round(payload.quantity, 6),
        avg_buy_price=round(payload.avg_buy_price, 4) if payload.avg_buy_price is not None else None,
        last_price=quote["last_price"] if quote else payload.avg_buy_price,
        currency=(quote["currency"] if quote else asset.currency) or "EUR",
        price_updated_at=utcnow() if quote else None,
        monthly_prices_json=json.dumps(quote["monthly_prices"]) if quote else "{}",
    )
    db.add(pos)
    db.flush()

    recalculate_asset_from_positions(db, asset)
    db.commit()
    asset = _get_asset_with_positions(db, asset_id)
    record_wealth_snapshot(db)
    return serialize_asset(asset)


@router.patch("/positions/{position_id}", response_model=WealthAssetOut)
def update_position(
    position_id: int,
    payload: WealthPositionUpdate,
    db: Session = Depends(get_db),
) -> WealthAssetOut:
    pos = db.get(WealthPosition, position_id)
    if pos is None:
        raise HTTPException(status_code=404, detail="Ligne de titre introuvable.")

    if payload.quantity is not None:
        pos.quantity = round(payload.quantity, 6)
    if payload.avg_buy_price is not None:
        pos.avg_buy_price = round(payload.avg_buy_price, 4)
    if payload.name is not None:
        pos.name = payload.name.strip()

    asset = _get_asset_with_positions(db, pos.asset_id)
    recalculate_asset_from_positions(db, asset)
    db.commit()
    asset = _get_asset_with_positions(db, pos.asset_id)
    record_wealth_snapshot(db)
    return serialize_asset(asset)


@router.delete("/positions/{position_id}", response_model=WealthAssetOut)
def delete_position(position_id: int, db: Session = Depends(get_db)) -> WealthAssetOut:
    pos = db.get(WealthPosition, position_id)
    if pos is None:
        raise HTTPException(status_code=404, detail="Ligne de titre introuvable.")

    asset_id = pos.asset_id
    db.delete(pos)
    db.flush()

    asset = _get_asset_with_positions(db, asset_id)
    if asset.positions:
        recalculate_asset_from_positions(db, asset)
    else:
        asset.current_value = round(asset.cash_balance or 0.0, 2)
        asset.updated_at = utcnow()
    db.commit()
    asset = _get_asset_with_positions(db, asset_id)
    record_wealth_snapshot(db)
    return serialize_asset(asset)


@router.post("/assets/{asset_id}/import-csv", response_model=CsvImportOut)
async def import_asset_csv(
    asset_id: int,
    payload: CsvImportRequest,
    db: Session = Depends(get_db),
) -> CsvImportOut:
    """Import PEA/CTO positions from a broker CSV export (Fortuneo, BoursoBank, Bourse Direct, etc.)."""
    asset = _get_asset_with_positions(db, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Placement introuvable.")

    if payload.csv_base64:
        try:
            raw_bytes = base64.b64decode(payload.csv_base64)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Contenu CSV base64 invalide.") from exc
    elif payload.csv_text:
        raw_bytes = payload.csv_text.encode("utf-8")
    else:
        raise HTTPException(status_code=400, detail="Aucun fichier CSV fourni.")

    parsed = parse_broker_portfolio_csv(raw_bytes)
    parsed_positions = parsed["positions"]
    detected_cash = parsed["cash_balance"]

    if not parsed_positions and detected_cash is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Aucune ligne de titre détectée dans ce CSV. Vérifiez qu'il contient des colonnes "
                "ISIN/Code, Libellé et Quantité (export portefeuille Fortuneo, BoursoBank, Bourse Direct…)."
            ),
        )

    if payload.replace_existing:
        db.query(WealthPosition).filter(WealthPosition.asset_id == asset.id).delete()
        db.flush()

    if detected_cash is not None:
        asset.cash_balance = detected_cash

    for row in parsed_positions:
        sym, resolved_name = await resolve_symbol(row["isin"], row["symbol"], row["name"])
        db.add(
            WealthPosition(
                asset_id=asset.id,
                isin=row["isin"],
                symbol=sym,
                name=(row["name"] or resolved_name or sym or row["isin"])[:255],
                quantity=row["quantity"],
                avg_buy_price=row["avg_buy_price"],
                last_price=row["last_price"],
                currency=asset.currency or "EUR",
            )
        )

    db.flush()
    updated_count, _total = await refresh_asset_positions(db, asset)
    asset = _get_asset_with_positions(db, asset_id)
    record_wealth_snapshot(db)

    return CsvImportOut(
        asset=serialize_asset(asset),
        imported_count=len(parsed_positions),
        prices_updated=updated_count,
        detected_cash=detected_cash,
    )


@router.post("/refresh", response_model=WealthRefreshOut)
async def refresh_wealth_quotes(db: Session = Depends(get_db)) -> WealthRefreshOut:
    """Fetch fresh live market prices and 6-month history for all PEA/CTO positions."""
    stats = await refresh_all_wealth_assets(db)
    return WealthRefreshOut(
        **stats,
        message=(
            f"Cours mis à jour : {stats['positions_updated']}/{stats['positions_total']} titre(s) actualisé(s)."
            if stats["positions_total"] > 0
            else "Aucun titre suivi pour le moment. Ajoutez les lignes de votre PEA pour activer la valorisation automatique."
        ),
    )
