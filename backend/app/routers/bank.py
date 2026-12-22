"""Bank connection (Enable Banking OAuth/DSP2), callback, status, and sync endpoints."""

from __future__ import annotations

import logging
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Account, BankSession, OAuthState, SyncLog, WoobConnection, utcnow
from app.schemas import BankStatusOut, ConnectResponse, PendingBankOut, SyncResponse
from app.services.enable_banking import EnableBankingClient, EnableBankingError
from app.services.sync_service import save_session_and_accounts, sync_all_accounts
from app.services.woob_service import sync_woob_connection

logger = logging.getLogger(__name__)

router = APIRouter(tags=["bank"])


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _normalize_bank_name(name: str) -> str:
    decomposed = unicodedata.normalize("NFD", (name or "").strip().lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _compute_pending_banks(active_sessions: list[BankSession]) -> list[PendingBankOut]:
    active_names = {_normalize_bank_name(s.bank_name) for s in active_sessions}
    pending: list[PendingBankOut] = []
    for name, country in settings.parsed_auto_connect_banks():
        if _normalize_bank_name(name) not in active_names:
            pending.append(PendingBankOut(name=name, country=country))
    return pending


@router.get("/api/bank/status", response_model=BankStatusOut)
def get_bank_status(db: Session = Depends(get_db)) -> BankStatusOut:
    """Return DSP2 + Woob connection health, earliest DSP2 consent expiry, and last sync info."""
    client = EnableBankingClient()
    configured = client.is_configured()

    all_sessions = db.query(BankSession).order_by(BankSession.created_at.desc()).all()
    woob_conns = db.query(WoobConnection).all()
    last_sync = db.query(SyncLog).order_by(SyncLog.started_at.desc()).first()

    if not all_sessions and not woob_conns:
        return BankStatusOut(
            connected=False,
            configured=configured,
            last_sync_at=_as_utc(last_sync.finished_at or last_sync.started_at) if last_sync else None,
            last_sync_status=last_sync.status if last_sync else None,
            last_sync_error=last_sync.error_message if last_sync else None,
            accounts_count=0,
            sessions_count=0,
            woob_connections_count=0,
            pending_banks=_compute_pending_banks([]),
        )

    now = datetime.now(timezone.utc)
    dsp2_sessions = [s for s in all_sessions if not s.session_id.startswith("woob:")]
    active_dsp2 = [s for s in dsp2_sessions if (_as_utc(s.valid_until) or now) > now]
    active_all = [s for s in all_sessions if (_as_utc(s.valid_until) or now) > now]

    accounts_count = db.query(Account).count()
    bank_names = list(dict.fromkeys([s.bank_name for s in active_all] + [c.display_name for c in woob_conns]))
    bank_label = ", ".join(bank_names) if bank_names else None

    valid_until = None
    days_remaining = None
    consent_expired = False
    consent_expiring_soon = False
    ref_session_id = None

    if dsp2_sessions:
        ref_session = (
            min(active_dsp2, key=lambda s: _as_utc(s.valid_until) or now)
            if active_dsp2
            else dsp2_sessions[0]
        )
        ref_session_id = ref_session.session_id
        valid_until = _as_utc(ref_session.valid_until)
        delta = valid_until - now if valid_until else timedelta(0)
        days_remaining = max(int(delta.total_seconds() // 86400), 0)
        consent_expired = len(active_dsp2) == 0 and len(woob_conns) == 0
        consent_expiring_soon = (len(active_dsp2) > 0) and (days_remaining < 10)

    return BankStatusOut(
        connected=True,
        configured=configured,
        bank_name=bank_label,
        session_id=ref_session_id,
        valid_until=valid_until,
        days_remaining=days_remaining,
        consent_expiring_soon=consent_expiring_soon,
        consent_expired=consent_expired,
        last_sync_at=_as_utc(last_sync.finished_at or last_sync.started_at) if last_sync else None,
        last_sync_status=last_sync.status if last_sync else None,
        last_sync_error=last_sync.error_message if last_sync else None,
        accounts_count=accounts_count,
        sessions_count=len(active_dsp2),
        woob_connections_count=len(woob_conns),
        pending_banks=_compute_pending_banks(active_all),
    )


@router.get("/api/bank/aspsps")
async def list_available_aspsps(
    country: str | None = Query(default="FR"),
    search: str | None = Query(default=None),
):
    """List available banks (ASPSPs) from Enable Banking for the configured application."""
    client = EnableBankingClient()
    aspsps = await client.get_aspsps(country=country or "")
    # Fallback to all countries (e.g. Sandbox Mock ASPSP) if country filter returned empty
    if not aspsps and country:
        aspsps = await client.get_aspsps(country="")
    if search and search.strip():
        needle = search.strip().lower()
        aspsps = [a for a in aspsps if needle in str(a.get("name") or "").lower()]
    return [
        {
            "name": a.get("name"),
            "country": a.get("country"),
            "logo": a.get("logo"),
            "maximum_consent_validity": a.get("maximum_consent_validity"),
        }
        for a in aspsps
    ]


@router.get("/api/bank/connect", response_model=ConnectResponse)
async def connect_bank(
    aspsp_name: str | None = Query(default=None, description="Nom exact de la banque Enable Banking"),
    aspsp_country: str | None = Query(default=None, description="Code pays ISO (défaut: FR)"),
    db: Session = Depends(get_db),
) -> ConnectResponse:
    """
    Initiate read-only DSP2 consent via Enable Banking POST /auth.
    Generates a CSRF UUID state stored locally and verified on GET /callback.
    """
    if not aspsp_name or not aspsp_name.strip():
        raise EnableBankingError(
            message="Sélectionnez votre banque dans la liste disponible.",
            status_code=422,
            code="SELECT_BANK",
        )

    # Clean up expired OAuth states (> 1 hour)
    cutoff = utcnow() - timedelta(hours=1)
    db.query(OAuthState).filter(OAuthState.created_at < cutoff).delete()

    state = str(uuid.uuid4())
    db.add(OAuthState(state=state, created_at=utcnow()))
    db.commit()

    client = EnableBankingClient()
    target_country = (aspsp_country or client.DEFAULT_COUNTRY).strip().upper()
    target_name = aspsp_name.strip()

    try:
        auth_response = await client.start_auth(
            state=state,
            aspsp_name=target_name,
            aspsp_country=target_country,
        )
    except EnableBankingError as exc:
        if exc.status_code == 422 and "WRONG_ASPSP" in exc.code:
            raise EnableBankingError(
                message="Banque non reconnue. Sélectionnez votre établissement dans la liste.",
                status_code=422,
                code="SELECT_BANK",
            ) from exc
        raise

    auth_url = auth_response.get("url")
    if not auth_url:
        raise HTTPException(
            status_code=502,
            detail="Réponse Enable Banking invalide : URL d'authentification absente.",
        )

    return ConnectResponse(url=str(auth_url), state=state)


@router.get("/callback")
async def bank_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """
    OAuth / DSP2 callback endpoint registered as REDIRECT_URL.
    Verifies CSRF state, calls POST /sessions, saves session & accounts, runs initial sync,
    and redirects back to the React dashboard.
    """
    frontend_base = settings.frontend_url.rstrip("/")

    if error:
        msg = error_description or error
        return RedirectResponse(url=f"{frontend_base}/?{urlencode({'auth_error': msg})}", status_code=302)

    if not code or not state:
        return RedirectResponse(
            url=f"{frontend_base}/?{urlencode({'auth_error': 'Paramètres code ou state manquants.'})}",
            status_code=302,
        )

    stored_state = db.get(OAuthState, state)
    if stored_state is None:
        return RedirectResponse(
            url=f"{frontend_base}/?{urlencode({'auth_error': 'Jeton state invalide ou expiré. Veuillez réessayer.'})}",
            status_code=302,
        )

    # Consume state (one-time use)
    created_at = _as_utc(stored_state.created_at)
    db.delete(stored_state)
    db.commit()

    if created_at and (datetime.now(timezone.utc) - created_at) > timedelta(hours=1):
        return RedirectResponse(
            url=f"{frontend_base}/?{urlencode({'auth_error': 'La session d’authentification a expiré. Veuillez réessayer.'})}",
            status_code=302,
        )

    client = EnableBankingClient()
    try:
        session_payload = await client.create_session(code=code)
        save_session_and_accounts(db, session_payload)
    except EnableBankingError as exc:
        return RedirectResponse(
            url=f"{frontend_base}/?{urlencode({'auth_error': exc.message})}",
            status_code=302,
        )

    # Attempt an immediate initial sync; if bank rate-limits or hiccups, still redirect as connected
    try:
        await sync_all_accounts(db, client=client, trigger="callback")
    except Exception as exc:
        logger.warning("Initial sync after callback failed (session saved): %s", exc)
        return RedirectResponse(
            url=f"{frontend_base}/?{urlencode({'connected': '1', 'sync_warning': str(exc)})}",
            status_code=302,
        )

    return RedirectResponse(url=f"{frontend_base}/?connected=1", status_code=302)


@router.post("/api/bank/sync", response_model=SyncResponse)
async def trigger_sync(db: Session = Depends(get_db)) -> SyncResponse:
    """Manually trigger synchronization for all Enable Banking (DSP2) and Woob connections."""
    dsp2_sessions = [
        s for s in db.query(BankSession).all() if not s.session_id.startswith("woob:")
    ]
    woob_conns = db.query(WoobConnection).all()

    total_accounts = 0
    total_tx = 0
    woob_2fa_needed: list[str] = []
    synced_at = utcnow()

    if dsp2_sessions:
        sync_log = await sync_all_accounts(db, trigger="manual")
        total_accounts += sync_log.accounts_synced
        total_tx += sync_log.transactions_added
        synced_at = _as_utc(sync_log.finished_at or sync_log.started_at) or synced_at

    for conn in woob_conns:
        res = await sync_woob_connection(db, conn, interactive=False)
        if res["status"] == "ok":
            total_accounts += res.get("accounts_synced", 0) + res.get("wealth_assets_synced", 0)
            total_tx += res.get("transactions_added", 0)
        elif res["status"] in ("2fa_otp", "2fa_app") or conn.status == "2fa_required":
            woob_2fa_needed.append(conn.display_name)

    if not dsp2_sessions and not woob_conns:
        raise EnableBankingError(
            "Aucune banque connectée (ni Enable Banking ni Woob).",
            status_code=400,
            code="NO_SESSION",
        )

    msg = f"Synchronisation terminée : {total_accounts} compte(s)/placement(s) mis à jour, {total_tx} nouvelle(s) opération(s)."
    if woob_2fa_needed:
        msg += f" Validation 2FA requise dans Woob pour : {', '.join(woob_2fa_needed)}."

    return SyncResponse(
        status="success",
        accounts_synced=total_accounts,
        transactions_added=total_tx,
        synced_at=synced_at,
        message=msg,
    )
