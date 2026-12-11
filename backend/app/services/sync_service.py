"""Synchronization and strict deduplication service for Enable Banking accounts and transactions."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Account, BankSession, CategorizationRule, SyncLog, Transaction, utcnow
from app.services.categorizer import match_category_id
from app.services.enable_banking import (
    EnableBankingClient,
    EnableBankingError,
    EnableBankingSessionExpiredError,
)

logger = logging.getLogger(__name__)

# Preferred Enable Banking balance types in order of relevance for personal liquid wealth
BALANCE_TYPE_PRIORITY = ("ITBD", "CLBD", "XPCD", "ITAV", "CLAV", "PRCD")


def mask_iban(iban: str | None) -> str:
    """Mask an IBAN keeping country/check prefix and last 4 digits."""
    if not iban:
        return ""
    cleaned = iban.replace(" ", "").upper()
    if len(cleaned) <= 8:
        return cleaned
    return f"{cleaned[:4]} •••• •••• •••• {cleaned[-4:]}"


def compute_fallback_reference(
    account_uid: str,
    booking_date: str,
    amount: float,
    remittance_information: str,
) -> str:
    """Compute a deterministic SHA-256 deduplication key when entry_reference is missing."""
    raw = f"{account_uid}|{booking_date}|{amount:.2f}|{remittance_information}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def extract_best_balance(balances_payload: dict[str, Any]) -> tuple[float, str] | None:
    """Pick the most relevant balance from Enable Banking /balances response."""
    balances = balances_payload.get("balances") or []
    if not balances:
        return None

    def _rank(item: dict[str, Any]) -> int:
        btype = str(item.get("balance_type") or "").upper()
        try:
            return BALANCE_TYPE_PRIORITY.index(btype)
        except ValueError:
            return len(BALANCE_TYPE_PRIORITY)

    chosen = min(balances, key=_rank)
    bal_amount = chosen.get("balance_amount") or {}
    raw_val = bal_amount.get("amount")
    if raw_val is None:
        return None

    try:
        value = float(raw_val)
    except (TypeError, ValueError):
        return None

    # Handle credit/debit indicator if provided on balance
    indicator = str(chosen.get("credit_debit_indicator") or "").upper()
    if indicator == "DBIT" and value > 0:
        value = -value

    currency = str(bal_amount.get("currency") or "EUR")
    return value, currency


def parse_booked_transaction(account_uid: str, raw_tx: dict[str, Any]) -> dict[str, Any] | None:
    """
    Parse a single Enable Banking transaction.
    Returns None if the transaction is NOT booked (e.g. PDNG / Pending is ignored).
    """
    status = str(raw_tx.get("status") or "").upper()
    if status != "BOOK":
        return None

    tx_amount_obj = raw_tx.get("transaction_amount") or {}
    raw_amount = tx_amount_obj.get("amount")
    if raw_amount is None:
        return None

    try:
        amount = float(raw_amount)
    except (TypeError, ValueError):
        return None

    indicator = str(raw_tx.get("credit_debit_indicator") or "").upper()
    if indicator == "DBIT":
        amount = -abs(amount)
    elif indicator == "CRDT":
        amount = abs(amount)

    currency = str(tx_amount_obj.get("currency") or "EUR")
    booking_date = str(
        raw_tx.get("booking_date")
        or raw_tx.get("value_date")
        or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    )[:10]

    # Counterparty name: creditor for outgoing debits, debtor for incoming credits
    creditor = raw_tx.get("creditor") or {}
    debtor = raw_tx.get("debtor") or {}
    if amount < 0:
        counterparty = creditor.get("name") or debtor.get("name") or ""
    else:
        counterparty = debtor.get("name") or creditor.get("name") or ""
    counterparty = str(counterparty).strip()

    remittance = raw_tx.get("remittance_information")
    if isinstance(remittance, list):
        remittance_str = " ".join(str(part).strip() for part in remittance if part).strip()
    else:
        remittance_str = str(remittance or "").strip()

    if not remittance_str and raw_tx.get("note"):
        remittance_str = str(raw_tx["note"]).strip()

    entry_ref = str(raw_tx.get("entry_reference") or "").strip()
    if not entry_ref:
        entry_ref = compute_fallback_reference(account_uid, booking_date, amount, remittance_str)

    return {
        "account_uid": account_uid,
        "entry_reference": entry_ref,
        "booking_date": booking_date,
        "amount": round(amount, 2),
        "currency": currency,
        "creditor_name": counterparty[:255],
        "remittance_information": remittance_str,
    }


def save_session_and_accounts(db: Session, session_payload: dict[str, Any]) -> BankSession:
    """Persist Enable Banking session and authorized accounts from POST /sessions."""
    session_id = str(session_payload.get("session_id") or "")
    if not session_id:
        raise EnableBankingError("Réponse Enable Banking invalide : session_id manquant.", status_code=502)

    aspsp = session_payload.get("aspsp") or {}
    bank_name = str(aspsp.get("name") or EnableBankingClient.ASPSP_NAME)

    access = session_payload.get("access") or {}
    raw_valid_until = access.get("valid_until")
    if raw_valid_until:
        valid_until = datetime.fromisoformat(str(raw_valid_until).replace("Z", "+00:00"))
    else:
        valid_until = datetime.now(timezone.utc) + timedelta(days=89)

    bank_session = db.get(BankSession, session_id)
    if bank_session is None:
        bank_session = BankSession(
            session_id=session_id,
            bank_name=bank_name,
            valid_until=valid_until,
            created_at=utcnow(),
        )
        db.add(bank_session)
    else:
        bank_session.bank_name = bank_name
        bank_session.valid_until = valid_until

    db.flush()

    raw_accounts = session_payload.get("accounts") or []
    for acc_data in raw_accounts:
        uid = str(acc_data.get("uid") or acc_data.get("account_uid") or "")
        if not uid:
            continue

        account_id_obj = acc_data.get("account_id") or {}
        iban = account_id_obj.get("iban") or ""
        name = (
            acc_data.get("name")
            or acc_data.get("product")
            or acc_data.get("details")
            or "Compte Caisse d'Épargne"
        )
        currency = str(acc_data.get("currency") or "EUR")

        account = db.get(Account, uid)
        if account is None:
            account = Account(
                uid=uid,
                session_id=session_id,
                name=str(name)[:255],
                iban_masked=mask_iban(iban),
                currency=currency,
                balance=0.0,
                updated_at=utcnow(),
            )
            db.add(account)
        else:
            account.session_id = session_id
            account.name = str(name)[:255]
            if iban:
                account.iban_masked = mask_iban(iban)
            account.currency = currency
            account.updated_at = utcnow()

    db.commit()
    db.refresh(bank_session)
    return bank_session


async def sync_all_accounts(
    db: Session,
    client: EnableBankingClient | None = None,
    *,
    trigger: str = "manual",
) -> SyncLog:
    """
    Synchronize balances and booked transactions for all accounts of the latest active session.
    Handles full continuation_key pagination, BOOK-only filtering, and strict deduplication.
    """
    eb_client = client or EnableBankingClient()

    latest_session = db.query(BankSession).order_by(BankSession.created_at.desc()).first()
    if latest_session is None:
        raise EnableBankingError(
            "Aucun compte bancaire connecté. Cliquez sur « Connecter Caisse d'Épargne » pour démarrer.",
            status_code=400,
            code="NO_SESSION",
        )

    valid_until = latest_session.valid_until
    if valid_until.tzinfo is None:
        valid_until = valid_until.replace(tzinfo=timezone.utc)
    if valid_until <= datetime.now(timezone.utc):
        raise EnableBankingSessionExpiredError(
            "Votre consentement DSP2 de 90 jours a expiré. Cliquez sur « Renouveler » pour reconnecter votre banque."
        )

    sync_log = SyncLog(started_at=utcnow(), status="running", trigger=trigger)
    db.add(sync_log)
    db.commit()
    db.refresh(sync_log)

    accounts = db.query(Account).filter(Account.session_id == latest_session.session_id).all()
    rules = (
        db.query(CategorizationRule)
        .order_by(CategorizationRule.priority.desc(), CategorizationRule.id.desc())
        .all()
    )

    total_added = 0
    accounts_synced = 0

    try:
        for account in accounts:
            # 1. Optionally enrich account details if name is generic
            if not account.name or account.name == "Compte Caisse d'Épargne":
                try:
                    details = await eb_client.get_account_details(account.uid)
                    enriched_name = details.get("name") or details.get("product") or details.get("details")
                    if enriched_name:
                        account.name = str(enriched_name)[:255]
                except EnableBankingError:
                    # Non-fatal: some ASPSPs return limited /details
                    pass

            # 2. Fetch balances
            balances_payload = await eb_client.get_account_balances(account.uid)
            best_bal = extract_best_balance(balances_payload)
            if best_bal is not None:
                account.balance, account.currency = best_bal
            account.updated_at = utcnow()

            # 3. Compute date_from (7-day overlap from latest booked transaction, or 90 days on first sync)
            latest_date = (
                db.query(func.max(Transaction.booking_date))
                .filter(Transaction.account_uid == account.uid)
                .scalar()
            )
            if latest_date:
                try:
                    dt = datetime.strptime(latest_date, "%Y-%m-%d") - timedelta(days=7)
                    date_from = dt.strftime("%Y-%m-%d")
                except ValueError:
                    date_from = (datetime.now(timezone.utc) - timedelta(days=90)).strftime("%Y-%m-%d")
            else:
                date_from = (datetime.now(timezone.utc) - timedelta(days=90)).strftime("%Y-%m-%d")

            # 4. Paginate /transactions using continuation_key
            continuation_key: str | None = None
            seen_keys: set[str] = set()
            max_pages = 100

            for _ in range(max_pages):
                tx_payload = await eb_client.get_account_transactions(
                    account.uid,
                    date_from=date_from,
                    continuation_key=continuation_key,
                )
                raw_transactions = tx_payload.get("transactions") or []

                for raw_tx in raw_transactions:
                    parsed = parse_booked_transaction(account.uid, raw_tx)
                    if parsed is None:
                        continue  # Ignore PDNG or invalid records

                    # Strict deduplication by entry_reference (or SHA-256 fallback)
                    existing = (
                        db.query(Transaction.id)
                        .filter(Transaction.entry_reference == parsed["entry_reference"])
                        .first()
                    )
                    if existing is not None:
                        continue  # Preserve existing row and manual category lock

                    category_id = match_category_id(
                        db,
                        parsed["creditor_name"],
                        parsed["remittance_information"],
                        rules=rules,
                    )
                    tx = Transaction(
                        account_uid=parsed["account_uid"],
                        entry_reference=parsed["entry_reference"],
                        booking_date=parsed["booking_date"],
                        amount=parsed["amount"],
                        currency=parsed["currency"],
                        creditor_name=parsed["creditor_name"],
                        remittance_information=parsed["remittance_information"],
                        category_id=category_id,
                        is_manual_category=False,
                    )
                    db.add(tx)
                    db.flush()
                    total_added += 1

                next_key = tx_payload.get("continuation_key")
                if not next_key or next_key in seen_keys:
                    break
                seen_keys.add(next_key)
                continuation_key = str(next_key)

            accounts_synced += 1
            db.commit()

        sync_log.status = "success"
        sync_log.finished_at = utcnow()
        sync_log.accounts_synced = accounts_synced
        sync_log.transactions_added = total_added
        db.commit()
        db.refresh(sync_log)
        return sync_log

    except Exception as exc:
        db.rollback()
        sync_log = db.get(SyncLog, sync_log.id)
        if sync_log:
            sync_log.status = "error"
            sync_log.finished_at = utcnow()
            sync_log.accounts_synced = accounts_synced
            sync_log.transactions_added = total_added
            sync_log.error_message = str(exc)
            db.commit()
        raise
