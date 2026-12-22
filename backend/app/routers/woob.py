"""Woob API endpoints for direct French bank & PEA/CTO/Assurance-Vie synchronization."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import WoobConnection, utcnow
from app.schemas import (
    WoobChallengeField,
    WoobConnectionCreate,
    WoobConnectionOut,
    WoobConnectionUpdate,
    WoobFieldOut,
    WoobModuleOut,
    WoobStatusOut,
    WoobSyncRequest,
    WoobSyncResultOut,
)
from app.services.woob_service import (
    POPULAR_FRENCH_MODULES,
    WoobServiceError,
    delete_woob_connection_data,
    encrypt_credentials,
    get_woob_module_fields,
    get_woob_version,
    is_woob_installed,
    list_woob_modules,
    sync_woob_connection,
    update_woob_modules,
)

router = APIRouter(prefix="/api/woob", tags=["woob"])


def _to_sync_result(raw: dict) -> WoobSyncResultOut:
    return WoobSyncResultOut(
        status=raw["status"],
        connection=WoobConnectionOut.model_validate(raw["connection"]),
        message=raw["message"],
        accounts_synced=raw.get("accounts_synced", 0),
        wealth_assets_synced=raw.get("wealth_assets_synced", 0),
        positions_synced=raw.get("positions_synced", 0),
        transactions_added=raw.get("transactions_added", 0),
        challenge_fields=[WoobChallengeField(**f) for f in raw.get("challenge_fields", [])],
        medium_type=raw.get("medium_type"),
        medium_label=raw.get("medium_label"),
    )


@router.get("/status", response_model=WoobStatusOut)
def get_woob_status(db: Session = Depends(get_db)) -> WoobStatusOut:
    """Return whether Woob is installed locally and list configured bank connections (without passwords)."""
    conns = db.query(WoobConnection).order_by(WoobConnection.id.asc()).all()
    return WoobStatusOut(
        installed=is_woob_installed(),
        version=get_woob_version(),
        connections=[WoobConnectionOut.model_validate(c) for c in conns],
    )


@router.get("/modules", response_model=list[WoobModuleOut])
async def get_woob_modules(
    search: str = Query(default="", description="Filtrer les modules bancaires Woob"),
) -> list[WoobModuleOut]:
    modules = await asyncio.to_thread(list_woob_modules, search)
    return [WoobModuleOut(**m) for m in modules]


@router.post("/update-modules")
async def trigger_woob_modules_update():
    """Update Woob upstream bank modules."""
    try:
        return await asyncio.to_thread(update_woob_modules)
    except WoobServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/modules/{module_name}/fields", response_model=list[WoobFieldOut])
async def get_module_login_fields(module_name: str) -> list[WoobFieldOut]:
    """Return the exact login configuration fields (e.g. login, password, website) required by a Woob module."""
    try:
        fields = await asyncio.to_thread(get_woob_module_fields, module_name)
        return [WoobFieldOut(**f) for f in fields]
    except WoobServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/connections", response_model=WoobSyncResultOut, status_code=201)
async def create_woob_connection(
    payload: WoobConnectionCreate,
    db: Session = Depends(get_db),
) -> WoobSyncResultOut:
    """Save an encrypted local Woob connection and immediately launch the first sync (handles 2FA)."""
    mod_name = payload.module_name.strip().lower()
    scope = payload.sync_scope if payload.sync_scope in ("all", "wealth_only") else "wealth_only"

    default_label = next(
        (m["label"] for m in POPULAR_FRENCH_MODULES if m["name"] == mod_name),
        mod_name.capitalize(),
    )
    display_name = payload.display_name.strip() or default_label

    clean_creds = {str(k): str(v) for k, v in payload.credentials.items() if v is not None}
    encrypted = encrypt_credentials(clean_creds)

    conn = WoobConnection(
        module_name=mod_name,
        display_name=display_name,
        sync_scope=scope,
        credentials_encrypted=encrypted,
        status="pending",
        created_at=utcnow(),
    )
    db.add(conn)
    db.commit()
    db.refresh(conn)

    try:
        result = await sync_woob_connection(db, conn, interactive=True)
        return _to_sync_result(result)
    except WoobServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/connections/{conn_id}/sync", response_model=WoobSyncResultOut)
async def sync_single_woob_connection(
    conn_id: int,
    payload: WoobSyncRequest | None = None,
    db: Session = Depends(get_db),
) -> WoobSyncResultOut:
    """Sync a Woob connection (or resume an ongoing 2FA OTP / mobile app validation)."""
    conn = db.get(WoobConnection, conn_id)
    if conn is None:
        raise HTTPException(status_code=404, detail="Connexion Woob introuvable.")

    body = payload or WoobSyncRequest()
    try:
        result = await sync_woob_connection(
            db,
            conn,
            interactive=True,
            extra_params=body.answers or None,
            resume=body.resume,
        )
        return _to_sync_result(result)
    except WoobServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.patch("/connections/{conn_id}", response_model=WoobConnectionOut)
def update_woob_connection(
    conn_id: int,
    payload: WoobConnectionUpdate,
    db: Session = Depends(get_db),
) -> WoobConnectionOut:
    conn = db.get(WoobConnection, conn_id)
    if conn is None:
        raise HTTPException(status_code=404, detail="Connexion Woob introuvable.")

    if payload.display_name is not None:
        conn.display_name = payload.display_name.strip() or conn.display_name
    if payload.sync_scope in ("all", "wealth_only"):
        conn.sync_scope = payload.sync_scope
    if payload.credentials:
        clean_creds = {str(k): str(v) for k, v in payload.credentials.items() if v is not None}
        conn.credentials_encrypted = encrypt_credentials(clean_creds)

    db.commit()
    db.refresh(conn)
    return WoobConnectionOut.model_validate(conn)


@router.delete("/connections/{conn_id}", status_code=204, response_class=Response)
def delete_woob_connection(conn_id: int, db: Session = Depends(get_db)) -> Response:
    conn = db.get(WoobConnection, conn_id)
    if conn is None:
        raise HTTPException(status_code=404, detail="Connexion Woob introuvable.")
    delete_woob_connection_data(db, conn)
    return Response(status_code=204)
