"""Local Woob integration service for syncing French bank accounts, PEA, CTO, and Assurance-Vie."""

from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    Account,
    BankSession,
    CategorizationRule,
    SyncLog,
    Transaction,
    WealthAsset,
    WealthPosition,
    WoobConnection,
    utcnow,
)
from app.services.categorizer import match_category_id
from app.services.market_data import is_valid_isin, resolve_symbol, fetch_quote_and_history
from app.services.sync_service import mask_iban

logger = logging.getLogger(__name__)

# Popular French banking & investment modules supported by Woob
POPULAR_FRENCH_MODULES: list[dict[str, Any]] = [
    {"name": "fortuneo", "label": "Fortuneo", "description": "Comptes courants, Livrets, PEA, CTO, Assurance-Vie", "supports_wealth": True},
    {"name": "caissedepargne", "label": "Caisse d'Épargne", "description": "Comptes courants, Livret A, LDDS, PEL, PEA, Assurance-Vie", "supports_wealth": True},
    {"name": "boursorama", "label": "BoursoBank (Boursorama)", "description": "Comptes courants, Livrets, PEA, CTO, Assurance-Vie", "supports_wealth": True},
    {"name": "boursedirect", "label": "Bourse Direct", "description": "PEA, PEA-PME, Compte-Titres", "supports_wealth": True},
    {"name": "cragr", "label": "Crédit Agricole", "description": "Comptes courants, Livrets, PEA, Assurance-Vie", "supports_wealth": True},
    {"name": "bnporc", "label": "BNP Paribas", "description": "Comptes courants, Livrets, PEA, CTO, Assurance-Vie", "supports_wealth": True},
    {"name": "societegenerale", "label": "Société Générale", "description": "Comptes courants, Livrets, PEA, Assurance-Vie", "supports_wealth": True},
    {"name": "creditmutuel", "label": "Crédit Mutuel", "description": "Comptes courants, Livrets, PEA, Assurance-Vie", "supports_wealth": True},
    {"name": "cic", "label": "CIC", "description": "Comptes courants, Livrets, PEA, Assurance-Vie", "supports_wealth": True},
    {"name": "bp", "label": "La Banque Postale", "description": "Comptes courants, Livrets, PEA", "supports_wealth": True},
    {"name": "lcl", "label": "LCL", "description": "Comptes courants, Livrets, PEA, Assurance-Vie", "supports_wealth": True},
    {"name": "banquepopulaire", "label": "Banque Populaire", "description": "Comptes courants, Livrets, PEA", "supports_wealth": True},
    {"name": "hellobank", "label": "Hello bank!", "description": "Comptes courants, Livrets, PEA", "supports_wealth": True},
    {"name": "linxea", "label": "Linxea", "description": "Assurance-Vie, PER", "supports_wealth": True},
    {"name": "amundi", "label": "Amundi Épargne Salariale", "description": "PEE, PERCOL", "supports_wealth": True},
    {"name": "natixis", "label": "Natixis Interépargne", "description": "PEE, PERCO", "supports_wealth": True},
]

# Woob AccountType integer constants for investment/wealth accounts
INVESTMENT_ACCOUNT_TYPES: dict[int, str] = {
    13: "PEA",             # TYPE_PEA
    5: "CTO",              # TYPE_MARKET
    8: "Assurance-Vie",    # TYPE_LIFE_INSURANCE
    14: "Assurance-Vie",   # TYPE_CAPITALISATION
    20: "PER",             # TYPE_PER
    15: "PER",             # TYPE_PERP
    16: "PER",             # TYPE_MADELIN
    11: "PER",             # TYPE_ARTICLE_83
    9: "PEE",              # TYPE_PEE
    10: "PEE",             # TYPE_PERCO
    12: "PEE",             # TYPE_RSP
    21: "Immobilier",      # TYPE_REAL_ESTATE
    22: "Placement",       # TYPE_CROWDLENDING
}

TRANSIENT_CONFIG_KEYS = {
    "request_information",
    "resume",
    "captcha_response",
    "otp_sms",
    "otp_email",
    "otp_app",
    "code",
    "auth_uri",
}


class WoobServiceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def is_woob_installed() -> bool:
    try:
        import woob  # noqa: F401
        return True
    except ImportError:
        return False


def get_woob_version() -> str | None:
    try:
        import woob
        return getattr(woob, "__version__", "unknown")
    except ImportError:
        return None


def _get_woob_dir() -> Path:
    base = Path(settings.woob_data_dir)
    if not base.is_absolute():
        root = Path(__file__).resolve().parents[2]
        base = root / settings.woob_data_dir
    base.mkdir(parents=True, exist_ok=True)
    return base


def _get_fernet() -> Fernet:
    """Return Fernet cipher using WOOB_ENCRYPTION_KEY or a locally generated .woob_secret.key file."""
    env_key = (settings.woob_encryption_key or "").strip()
    if env_key:
        return Fernet(env_key.encode("utf-8"))

    key_file = Path(__file__).resolve().parents[2] / ".woob_secret.key"
    if key_file.is_file():
        key_bytes = key_file.read_bytes().strip()
        return Fernet(key_bytes)

    new_key = Fernet.generate_key()
    key_file.write_bytes(new_key)
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    return Fernet(new_key)


def encrypt_credentials(creds: dict[str, str]) -> str:
    fernet = _get_fernet()
    raw = json.dumps(creds, ensure_ascii=False).encode("utf-8")
    return fernet.encrypt(raw).decode("utf-8")


def decrypt_credentials(token: str) -> dict[str, str]:
    fernet = _get_fernet()
    try:
        raw = fernet.decrypt(token.encode("utf-8"))
        data = json.loads(raw.decode("utf-8"))
        return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except (InvalidToken, json.JSONDecodeError) as exc:
        raise WoobServiceError(
            "Impossible de déchiffrer les identifiants Woob locaux (vérifiez .woob_secret.key).",
            status_code=500,
        ) from exc


def _create_woob_instance():
    if not is_woob_installed():
        raise WoobServiceError(
            "Woob n'est pas installé dans votre environnement Python. Exécutez : pip install woob",
            status_code=400,
        )
    from woob.core import Woob

    woob_dir = _get_woob_dir()
    workdir = woob_dir / "config"
    datadir = woob_dir / "data"
    workdir.mkdir(parents=True, exist_ok=True)
    datadir.mkdir(parents=True, exist_ok=True)
    return Woob(workdir=str(workdir), datadir=str(datadir))


def _ensure_repositories_ready(w) -> None:
    """Update Woob modules index automatically if no modules are indexed yet."""
    try:
        all_mods = w.repositories.get_all_modules_info()
        if not all_mods:
            logger.info("Woob repository index empty — running initial woob.update()...")
            w.update()
    except Exception as exc:
        logger.warning("Woob repository check/update warning: %s", exc)


def update_woob_modules() -> dict[str, Any]:
    """Download/update Woob bank modules from upstream repositories."""
    w = _create_woob_instance()
    try:
        w.update()
        mods = w.repositories.get_all_modules_info()
        return {"status": "ok", "modules_count": len(mods)}
    finally:
        w.deinit()


def list_woob_modules(search: str = "") -> list[dict[str, Any]]:
    """Return popular French modules merged with available CapBank modules from Woob."""
    merged: dict[str, dict[str, Any]] = {m["name"]: dict(m) for m in POPULAR_FRENCH_MODULES}

    if is_woob_installed():
        w = None
        try:
            from woob.capabilities.bank import CapBank
            from woob.capabilities.bank.wealth import CapBankWealth

            w = _create_woob_instance()
            all_info = w.repositories.get_all_modules_info(caps=[CapBank])
            for name, minfo in all_info.items():
                if name in merged:
                    continue
                caps = getattr(minfo, "capabilities", ()) or ()
                has_wealth = any(
                    c == CapBankWealth or getattr(c, "__name__", str(c)) == "CapBankWealth"
                    for c in caps
                )
                merged[name] = {
                    "name": name,
                    "label": str(getattr(minfo, "description", "") or name.capitalize())[:80],
                    "description": str(getattr(minfo, "description", "") or ""),
                    "supports_wealth": has_wealth,
                }
        except Exception as exc:
            logger.debug("Could not enumerate remote Woob modules (using curated list): %s", exc)
        finally:
            if w is not None:
                try:
                    w.deinit()
                except Exception:
                    pass

    items = list(merged.values())
    if search and search.strip():
        needle = search.strip().lower()
        items = [
            m
            for m in items
            if needle in m["name"].lower()
            or needle in m["label"].lower()
            or needle in m["description"].lower()
        ]
    return items


def get_woob_module_fields(module_name: str) -> list[dict[str, Any]]:
    """Dynamically load/install a Woob module and return its required login configuration fields."""
    mod_name = (module_name or "").strip().lower()
    if not mod_name:
        raise WoobServiceError("Nom de module Woob manquant.", status_code=400)

    w = _create_woob_instance()
    try:
        _ensure_repositories_ready(w)
        try:
            module = w.load_or_install_module(mod_name)
        except Exception:
            # Retry once after updating repositories in case module index was stale
            w.update()
            module = w.load_or_install_module(mod_name)

        fields: list[dict[str, Any]] = []
        config_def = getattr(module, "CONFIG", None) or {}
        for key, val in config_def.items():
            if key in TRANSIENT_CONFIG_KEYS or getattr(val, "transient", False):
                continue

            choices_out: list[dict[str, str]] = []
            raw_choices = getattr(val, "choices", None)
            if isinstance(raw_choices, dict):
                choices_out = [{"value": str(k), "label": str(v)} for k, v in raw_choices.items()]
            elif isinstance(raw_choices, (list, tuple)):
                choices_out = [{"value": str(c), "label": str(c)} for c in raw_choices]

            default_val = getattr(val, "default", None)
            default_str = "" if default_val is None else str(default_val)
            # Ignore Woob's NoDefault sentinel string representation
            if "NoDefault" in type(default_val).__name__:
                default_str = ""

            fields.append(
                {
                    "id": str(key),
                    "label": str(getattr(val, "label", "") or key.capitalize()),
                    "description": str(getattr(val, "description", "") or ""),
                    "masked": bool(getattr(val, "masked", False)),
                    "required": bool(getattr(val, "required", True)),
                    "default": default_str,
                    "choices": choices_out,
                }
            )
        return fields
    except WoobServiceError:
        raise
    except Exception as exc:
        raise WoobServiceError(
            f"Impossible de charger le module Woob « {mod_name} » : {exc}",
            status_code=400,
        ) from exc
    finally:
        try:
            w.deinit()
        except Exception:
            pass


def _is_empty(val: Any) -> bool:
    if val is None:
        return True
    try:
        from woob.capabilities.base import empty
        if empty(val):
            return True
    except ImportError:
        pass
    return type(val).__name__ in ("NotLoadedType", "NotAvailableType")


def _to_float(val: Any, default: float | None = None) -> float | None:
    if _is_empty(val):
        return default
    try:
        if isinstance(val, Decimal):
            return float(val)
        return float(val)
    except (TypeError, ValueError):
        return default


def _to_str(val: Any, default: str = "") -> str:
    if _is_empty(val):
        return default
    return str(val).strip()


def _is_liquidity_investment(inv_code: str, inv_label: str) -> bool:
    code_up = (inv_code or "").upper()
    lbl_low = (inv_label or "").lower()
    return (
        code_up == "XX-LIQUIDITY"
        or "liquidit" in lbl_low
        or "espèces" in lbl_low
        or "especes" in lbl_low
        or lbl_low == "cash"
    )


def _compute_woob_tx_ref(account_uid: str, booking_date: str, amount: float, raw_label: str, tx_id: str = "") -> str:
    base = f"woob|{account_uid}|{tx_id}|{booking_date}|{amount:.2f}|{raw_label}"
    digest = hashlib.sha256(base.encode("utf-8")).hexdigest()
    return f"woob:{digest}"


def _persist_woob_data(
    db: Session,
    conn: WoobConnection,
    fetched_accounts: list[dict[str, Any]],
) -> dict[str, int]:
    """Persist fetched Woob bank accounts, transactions, and PEA/CTO/AV wealth assets & positions."""
    accounts_synced = 0
    wealth_assets_synced = 0
    positions_synced = 0
    transactions_added = 0

    rules = (
        db.query(CategorizationRule)
        .order_by(CategorizationRule.priority.desc(), CategorizationRule.id.desc())
        .all()
    )

    synthetic_session_id = f"woob:{conn.id}"
    has_bank_accounts = any(not a["is_wealth"] for a in fetched_accounts)

    if conn.sync_scope == "all" and has_bank_accounts:
        bank_session = db.get(BankSession, synthetic_session_id)
        far_future = datetime.now(timezone.utc) + timedelta(days=3650)
        if bank_session is None:
            bank_session = BankSession(
                session_id=synthetic_session_id,
                bank_name=conn.display_name,
                valid_until=far_future,
                created_at=utcnow(),
            )
            db.add(bank_session)
        else:
            bank_session.bank_name = conn.display_name
            bank_session.valid_until = far_future
        db.flush()

    for acc_data in fetched_accounts:
        if acc_data["is_wealth"]:
            ext_uid = f"woob:{conn.id}:{acc_data['id']}"
            asset = (
                db.query(WealthAsset)
                .filter(WealthAsset.external_uid == ext_uid)
                .first()
            )
            if asset is None:
                asset = WealthAsset(
                    name=acc_data["label"][:128],
                    asset_type=acc_data["asset_type"],
                    institution=conn.display_name[:128],
                    current_value=round(acc_data["balance"], 2),
                    invested_amount=acc_data["invested_amount"],
                    cash_balance=round(acc_data["cash_balance"], 2),
                    currency=acc_data["currency"] or "EUR",
                    source="woob",
                    external_uid=ext_uid,
                    updated_at=utcnow(),
                )
                db.add(asset)
                db.flush()
            else:
                asset.name = acc_data["label"][:128]
                asset.asset_type = acc_data["asset_type"]
                asset.institution = conn.display_name[:128]
                asset.current_value = round(acc_data["balance"], 2)
                if acc_data["invested_amount"] is not None:
                    asset.invested_amount = round(acc_data["invested_amount"], 2)
                asset.cash_balance = round(acc_data["cash_balance"], 2)
                asset.currency = acc_data["currency"] or "EUR"
                asset.source = "woob"
                asset.updated_at = utcnow()

            # Sync individual PEA/CTO/AV investment lines while preserving cached 6-month price histories
            raw_investments = acc_data.get("investments") or []
            if raw_investments:
                existing_positions = (
                    db.query(WealthPosition)
                    .filter(WealthPosition.asset_id == asset.id)
                    .all()
                )
                hist_by_key: dict[str, tuple[str, str]] = {}
                for old_p in existing_positions:
                    key = (old_p.isin or old_p.name).strip().upper()
                    hist_by_key[key] = (old_p.symbol, old_p.monthly_prices_json)

                db.query(WealthPosition).filter(WealthPosition.asset_id == asset.id).delete()
                db.flush()

                for inv in raw_investments:
                    key = (inv["isin"] or inv["name"]).strip().upper()
                    prev_sym, prev_hist = hist_by_key.get(key, ("", "{}"))
                    sym = inv.get("symbol") or prev_sym
                    db.add(
                        WealthPosition(
                            asset_id=asset.id,
                            isin=inv["isin"],
                            symbol=sym,
                            name=inv["name"][:255],
                            quantity=inv["quantity"],
                            avg_buy_price=inv["avg_buy_price"],
                            last_price=inv["last_price"],
                            currency=inv["currency"] or asset.currency,
                            price_updated_at=utcnow(),
                            monthly_prices_json=prev_hist or "{}",
                        )
                    )
                    positions_synced += 1

            wealth_assets_synced += 1
        else:
            if conn.sync_scope != "all":
                continue

            acc_uid = f"woob:{conn.id}:{acc_data['id']}"
            account = db.get(Account, acc_uid)
            masked = mask_iban(acc_data.get("iban") or acc_data.get("number") or "")
            if account is None:
                account = Account(
                    uid=acc_uid,
                    session_id=synthetic_session_id,
                    name=acc_data["label"][:255],
                    iban_masked=masked,
                    currency=acc_data["currency"] or "EUR",
                    balance=round(acc_data["balance"], 2),
                    updated_at=utcnow(),
                )
                db.add(account)
                db.flush()
            else:
                account.session_id = synthetic_session_id
                account.name = acc_data["label"][:255]
                if masked:
                    account.iban_masked = masked
                account.currency = acc_data["currency"] or "EUR"
                account.balance = round(acc_data["balance"], 2)
                account.updated_at = utcnow()

            for tx in acc_data.get("transactions") or []:
                ref = _compute_woob_tx_ref(
                    acc_uid,
                    tx["booking_date"],
                    tx["amount"],
                    tx["raw_label"],
                    tx.get("id", ""),
                )
                exists = db.query(Transaction.id).filter(Transaction.entry_reference == ref).first()
                if exists is not None:
                    continue
                cat_id = match_category_id(db, tx["label"], tx["raw_label"], rules=rules)
                db.add(
                    Transaction(
                        account_uid=acc_uid,
                        entry_reference=ref,
                        booking_date=tx["booking_date"],
                        amount=round(tx["amount"], 2),
                        currency=account.currency,
                        creditor_name=tx["label"][:255],
                        remittance_information=tx["raw_label"],
                        category_id=cat_id,
                        is_manual_category=False,
                    )
                )
                db.flush()
                transactions_added += 1

            accounts_synced += 1

    conn.status = "ok"
    conn.last_sync_at = utcnow()
    conn.last_error = None
    db.commit()

    return {
        "accounts_synced": accounts_synced,
        "wealth_assets_synced": wealth_assets_synced,
        "positions_synced": positions_synced,
        "transactions_added": transactions_added,
    }


def _fetch_from_real_woob(
    conn_id: int,
    module_name: str,
    credentials: dict[str, str],
    sync_scope: str,
    *,
    interactive: bool = True,
    extra_params: dict[str, str] | None = None,
    resume: bool = False,
) -> dict[str, Any]:
    """
    Synchronous Woob execution helper (run inside a worker thread from FastAPI).
    Returns either:
      {"status": "ok", "accounts": [...]}
      {"status": "2fa_otp", "message": ..., "challenge_fields": [...], ...}
      {"status": "2fa_app", "message": ..., ...}
      {"status": "error", "message": ..., "code": ...}
    """
    from woob.capabilities.bank.wealth import CapBankWealth
    from woob.exceptions import (
        ActionNeeded,
        AppValidation,
        AppValidationCancelled,
        AppValidationExpired,
        BrowserIncorrectPassword,
        BrowserQuestion,
        BrowserUnavailable,
        BrowserUserBanned,
        DecoupledValidation,
        NeedInteractiveFor2FA,
        OfflineOTPQuestion,
        ScrapingBlocked,
        SentOTPQuestion,
    )
    from woob.tools.storage import StandardStorage

    woob_dir = _get_woob_dir()
    state_file = woob_dir / f"state_{conn_id}.json"
    storage = StandardStorage(str(state_file))

    w = _create_woob_instance()
    backend = None
    try:
        _ensure_repositories_ready(w)
        try:
            module = w.load_or_install_module(module_name)
        except Exception:
            w.update()
            module = w.load_or_install_module(module_name)

        config_def = getattr(module, "CONFIG", None) or {}
        params = dict(credentials)
        if extra_params:
            params.update({k: v for k, v in extra_params.items() if v is not None})
        if interactive and "request_information" in config_def:
            params["request_information"] = "1"
        if resume and "resume" in config_def:
            params["resume"] = "1"

        backend = w.build_backend(
            module_name,
            params=params,
            storage=storage,
            name=f"bp_{conn_id}",
        )

        fetched: list[dict[str, Any]] = []
        raw_accounts = list(backend.iter_accounts())
        supports_wealth = isinstance(backend, CapBankWealth) or hasattr(backend, "iter_investment")

        for acc in raw_accounts:
            acc_type = int(_to_float(getattr(acc, "type", 0), 0) or 0)
            is_wealth = acc_type in INVESTMENT_ACCOUNT_TYPES
            asset_type = INVESTMENT_ACCOUNT_TYPES.get(acc_type, "Placement")
            balance = _to_float(getattr(acc, "balance", None), 0.0) or 0.0
            val_diff = _to_float(getattr(acc, "valuation_diff", None), None)
            currency = _to_str(getattr(acc, "currency", None), "EUR") or "EUR"
            label = _to_str(getattr(acc, "label", None), f"Compte {acc.id}")

            entry: dict[str, Any] = {
                "id": str(acc.id),
                "label": label,
                "iban": _to_str(getattr(acc, "iban", None), ""),
                "number": _to_str(getattr(acc, "number", None), ""),
                "currency": currency,
                "balance": balance,
                "is_wealth": is_wealth,
                "asset_type": asset_type,
                "invested_amount": round(balance - val_diff, 2) if val_diff is not None else None,
                "cash_balance": 0.0,
                "investments": [],
                "transactions": [],
            }

            if is_wealth and supports_wealth:
                try:
                    cost_total = 0.0
                    has_cost = False
                    for inv in backend.iter_investment(acc):
                        inv_label = _to_str(getattr(inv, "label", None), "Titre")
                        inv_code = _to_str(getattr(inv, "code", None), "")
                        inv_val = _to_float(getattr(inv, "valuation", None), 0.0) or 0.0
                        if _is_liquidity_investment(inv_code, inv_label):
                            entry["cash_balance"] = round(entry["cash_balance"] + inv_val, 2)
                            continue

                        qty = _to_float(getattr(inv, "quantity", None), None)
                        unit_val = _to_float(getattr(inv, "unitvalue", None), None)
                        unit_price = _to_float(getattr(inv, "unitprice", None), None)
                        if (qty is None or qty <= 0) and unit_val and unit_val > 0 and inv_val > 0:
                            qty = round(inv_val / unit_val, 6)
                        if qty is None or qty <= 0:
                            continue

                        if unit_price is not None and unit_price > 0:
                            cost_total += qty * unit_price
                            has_cost = True

                        entry["investments"].append(
                            {
                                "isin": inv_code.upper() if is_valid_isin(inv_code) else "",
                                "symbol": _to_str(getattr(inv, "stock_symbol", None), ""),
                                "name": inv_label,
                                "quantity": round(qty, 6),
                                "avg_buy_price": round(unit_price, 4) if unit_price is not None else None,
                                "last_price": round(unit_val, 4) if unit_val is not None else (
                                    round(inv_val / qty, 4) if inv_val > 0 else None
                                ),
                                "currency": _to_str(getattr(inv, "original_currency", None), currency) or currency,
                            }
                        )

                    if entry["invested_amount"] is None and has_cost:
                        entry["invested_amount"] = round(cost_total + entry["cash_balance"], 2)
                except Exception as inv_exc:
                    logger.warning("Could not fetch investments for Woob account %s: %s", label, inv_exc)

            elif (not is_wealth) and sync_scope == "all":
                try:
                    cutoff_date = (datetime.now(timezone.utc) - timedelta(days=180)).date()
                    for tx in backend.iter_history(acc):
                        if getattr(tx, "coming", False):
                            continue
                        tx_date = getattr(tx, "date", None) or getattr(tx, "rdate", None)
                        if _is_empty(tx_date):
                            continue
                        if isinstance(tx_date, datetime):
                            d_obj = tx_date.date()
                        else:
                            d_obj = tx_date
                        if d_obj < cutoff_date:
                            break
                        amt = _to_float(getattr(tx, "amount", None), None)
                        if amt is None:
                            continue
                        entry["transactions"].append(
                            {
                                "id": _to_str(getattr(tx, "id", None), ""),
                                "booking_date": d_obj.strftime("%Y-%m-%d"),
                                "amount": amt,
                                "label": _to_str(getattr(tx, "label", None), "") or _to_str(getattr(tx, "raw", None), "Opération"),
                                "raw_label": _to_str(getattr(tx, "raw", None), "") or _to_str(getattr(tx, "label", None), ""),
                            }
                        )
                except Exception as tx_exc:
                    logger.warning("Could not fetch history for Woob account %s: %s", label, tx_exc)

            fetched.append(entry)

        return {"status": "ok", "accounts": fetched}

    except (SentOTPQuestion, OfflineOTPQuestion, BrowserQuestion) as exc:
        challenge_fields = []
        for f in getattr(exc, "fields", ()) or ():
            challenge_fields.append(
                {
                    "id": str(getattr(f, "id", "") or "code"),
                    "label": str(getattr(f, "label", "") or "Code de sécurité"),
                    "masked": bool(getattr(f, "masked", False)),
                }
            )
        if not challenge_fields:
            field_name = str(getattr(exc, "field_name", "code") or "code")
            challenge_fields.append({"id": field_name, "label": "Code de validation", "masked": False})

        return {
            "status": "2fa_otp",
            "message": str(getattr(exc, "message", "") or exc or "Veuillez saisir le code de validation reçu."),
            "challenge_fields": challenge_fields,
            "medium_type": getattr(exc, "medium_type", None),
            "medium_label": getattr(exc, "medium_label", None),
        }

    except (AppValidation, DecoupledValidation) as exc:
        return {
            "status": "2fa_app",
            "message": str(
                getattr(exc, "message", "")
                or exc
                or "Validez la demande d'authentification dans votre application bancaire mobile, puis cliquez sur « J'ai validé »."
            ),
            "medium_type": getattr(exc, "medium_type", "mobile_app"),
            "medium_label": getattr(exc, "medium_label", None),
        }

    except (AppValidationExpired, AppValidationCancelled) as exc:
        return {
            "status": "error",
            "code": "2FA_CANCELLED",
            "message": f"Validation mobile expirée ou annulée ({exc}). Relancez la synchronisation.",
        }

    except (BrowserIncorrectPassword, BrowserUserBanned) as exc:
        return {
            "status": "error",
            "code": "BAD_CREDENTIALS",
            "message": f"Identifiant ou mot de passe refusé par la banque : {exc}",
        }

    except NeedInteractiveFor2FA:
        return {
            "status": "error",
            "code": "2FA_REQUIRED",
            "message": "Authentification forte (2FA) requise — cliquez sur « Synchroniser » dans l'interface Woob.",
        }

    except ActionNeeded as exc:
        return {
            "status": "error",
            "code": "ACTION_NEEDED",
            "message": f"Action requise sur l'espace client de la banque : {exc}",
        }

    except (BrowserUnavailable, ScrapingBlocked) as exc:
        return {
            "status": "error",
            "code": "BANK_UNAVAILABLE",
            "message": f"Site bancaire temporairement indisponible ou protégé : {exc}",
        }

    except Exception as exc:
        logger.exception("Unexpected Woob sync error for module %s", module_name)
        return {
            "status": "error",
            "code": "WOOB_ERROR",
            "message": f"Erreur Woob ({module_name}) : {exc}",
        }

    finally:
        if backend is not None:
            try:
                backend.dump_state()
            except Exception as dump_exc:
                logger.debug("Woob dump_state warning: %s", dump_exc)
        try:
            storage.save()
        except Exception as save_exc:
            logger.debug("Woob storage.save warning: %s", save_exc)
        try:
            w.deinit()
        except Exception:
            pass


async def _enrich_positions_history(db: Session, conn_id: int) -> None:
    """Populate 6-month market closing price history for Woob PEA/CTO positions that lack it."""
    assets = (
        db.query(WealthAsset)
        .filter(WealthAsset.external_uid.like(f"woob:{conn_id}:%"))
        .all()
    )
    changed = False
    for asset in assets:
        positions = db.query(WealthPosition).filter(WealthPosition.asset_id == asset.id).all()
        for pos in positions:
            try:
                hist = json.loads(pos.monthly_prices_json or "{}")
            except json.JSONDecodeError:
                hist = {}
            if len(hist) >= 3:
                continue
            sym = pos.symbol
            if not sym and (pos.isin or pos.name):
                sym, _ = await resolve_symbol(pos.isin, pos.symbol, pos.name)
                if sym:
                    pos.symbol = sym
            if not sym:
                continue
            quote = await fetch_quote_and_history(sym, pos.isin)
            if quote and quote.get("monthly_prices"):
                hist.update(quote["monthly_prices"])
                pos.monthly_prices_json = json.dumps(hist)
                changed = True
    if changed:
        db.commit()


async def sync_woob_connection(
    db: Session,
    conn: WoobConnection,
    *,
    interactive: bool = True,
    extra_params: dict[str, str] | None = None,
    resume: bool = False,
    fetcher: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run a full Woob synchronization for one connection, handling 2FA challenges cleanly."""
    import asyncio

    creds = decrypt_credentials(conn.credentials_encrypted)
    run_fetch = fetcher or _fetch_from_real_woob

    result = await asyncio.to_thread(
        run_fetch,
        conn.id,
        conn.module_name,
        creds,
        conn.sync_scope,
        interactive=interactive,
        extra_params=extra_params,
        resume=resume,
    )

    status = result.get("status", "error")

    if status in ("2fa_otp", "2fa_app"):
        conn.status = "2fa_required"
        conn.last_error = result.get("message")
        db.commit()
        db.refresh(conn)
        return {
            "status": status,
            "connection": conn,
            "message": result.get("message", "Validation 2FA requise."),
            "challenge_fields": result.get("challenge_fields", []),
            "medium_type": result.get("medium_type"),
            "medium_label": result.get("medium_label"),
        }

    if status != "ok":
        conn.status = "2fa_required" if result.get("code") == "2FA_REQUIRED" else "error"
        conn.last_error = result.get("message")
        db.commit()
        db.refresh(conn)
        return {
            "status": "error",
            "connection": conn,
            "message": result.get("message", "Erreur de synchronisation Woob."),
        }

    counts = _persist_woob_data(db, conn, result.get("accounts") or [])

    # Best-effort 6-month market history enrichment for PEA/CTO enrichment curve
    if counts["positions_synced"] > 0:
        try:
            await _enrich_positions_history(db, conn.id)
        except Exception as exc:
            logger.debug("Non-fatal Woob history enrichment error: %s", exc)

    # Record daily snapshot & sync log
    try:
        from app.routers.wealth import record_wealth_snapshot
        record_wealth_snapshot(db)
    except Exception as exc:
        logger.debug("Non-fatal wealth snapshot error: %s", exc)

    db.add(
        SyncLog(
            started_at=utcnow(),
            finished_at=utcnow(),
            status="success",
            trigger="woob",
            accounts_synced=counts["accounts_synced"] + counts["wealth_assets_synced"],
            transactions_added=counts["transactions_added"],
        )
    )
    db.commit()
    db.refresh(conn)

    parts = []
    if counts["wealth_assets_synced"]:
        parts.append(f"{counts['wealth_assets_synced']} PEA/placement(s)")
    if counts["positions_synced"]:
        parts.append(f"{counts['positions_synced']} titre(s)")
    if counts["accounts_synced"]:
        parts.append(f"{counts['accounts_synced']} compte(s) bancaire(s)")
    if counts["transactions_added"]:
        parts.append(f"{counts['transactions_added']} nouvelle(s) opération(s)")

    summary_msg = (
        f"Synchronisation Woob ({conn.display_name}) réussie : " + ", ".join(parts) + "."
        if parts
        else f"Synchronisation Woob ({conn.display_name}) terminée (aucune nouvelle donnée)."
    )

    return {
        "status": "ok",
        "connection": conn,
        "message": summary_msg,
        **counts,
    }


def delete_woob_connection_data(db: Session, conn: WoobConnection) -> None:
    """Delete a Woob connection, its local state file, and its synced bank/wealth records."""
    conn_id = conn.id

    # Delete synced wealth assets belonging to this Woob connection (ORM cascade removes WealthPositions)
    woob_assets = (
        db.query(WealthAsset)
        .filter(WealthAsset.external_uid.like(f"woob:{conn_id}:%"))
        .all()
    )
    for asset in woob_assets:
        db.delete(asset)
    # Delete synthetic BankSession (cascades to Accounts and Transactions)
    synth_session = db.get(BankSession, f"woob:{conn_id}")
    if synth_session is not None:
        db.delete(synth_session)

    db.delete(conn)
    db.commit()

    # Delete local Woob cookie/state file
    state_file = _get_woob_dir() / f"state_{conn_id}.json"
    if state_file.is_file():
        try:
            state_file.unlink()
        except OSError:
            pass

    try:
        from app.routers.wealth import record_wealth_snapshot
        record_wealth_snapshot(db)
    except Exception:
        pass
