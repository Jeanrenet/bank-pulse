"""Automated tests for BankPulse backend: RS256 JWT, BOOK-only deduplication, categorization, and API."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import Account, BankSession, Category, Transaction, utcnow
from app.seed import seed_database
from app.services.enable_banking import EnableBankingClient
from app.services.sync_service import (
    compute_fallback_reference,
    extract_best_balance,
    mask_iban,
    parse_booked_transaction,
    sync_all_accounts,
)


@pytest.fixture()
def db_session(tmp_path: Path):
    db_file = tmp_path / "test_finances.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = TestingSession()
    seed_database(session)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def api_client(db_session):
    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_rs256_jwt_generation(tmp_path: Path):
    """Verify RS256 JWT header (alg, kid) and payload (iss, aud, iat, exp)."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem_private = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pem_public = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    key_file = tmp_path / "private.pem"
    key_file.write_bytes(pem_private)

    client = EnableBankingClient(app_id="test-app-id-123", private_key_path=key_file)
    now = 1_750_000_000
    token = client.generate_jwt(now_ts=now)

    header = jwt.get_unverified_header(token)
    assert header["alg"] == "RS256"
    assert header["kid"] == "test-app-id-123"

    decoded = jwt.decode(
        token,
        pem_public,
        algorithms=["RS256"],
        audience="api.enablebanking.com",
        issuer="enablebanking.com",
        options={"verify_exp": False},
    )
    assert decoded["iat"] == now
    assert decoded["exp"] == now + 3600


def test_parse_booked_transaction_ignores_pending_and_computes_sha256():
    """PDNG transactions must be ignored; BOOK without entry_reference gets deterministic SHA-256."""
    pending = {
        "status": "PDNG",
        "booking_date": "2026-12-01",
        "transaction_amount": {"amount": "42.50", "currency": "EUR"},
        "credit_debit_indicator": "DBIT",
        "remittance_information": ["CARREFOUR MARKET"],
    }
    assert parse_booked_transaction("acc-1", pending) is None

    booked_no_ref = {
        "status": "BOOK",
        "booking_date": "2026-12-01",
        "transaction_amount": {"amount": "42.50", "currency": "EUR"},
        "credit_debit_indicator": "DBIT",
        "creditor": {"name": "CARREFOUR MARKET"},
        "remittance_information": ["CB 1234 CARREFOUR MARKET PARIS"],
    }
    parsed = parse_booked_transaction("acc-1", booked_no_ref)
    assert parsed is not None
    assert parsed["amount"] == -42.50
    expected_ref = compute_fallback_reference("acc-1", "2026-12-01", -42.50, "CB 1234 CARREFOUR MARKET PARIS")
    assert parsed["entry_reference"] == expected_ref


def test_mask_iban_and_balance_selection():
    assert mask_iban("FR7617515900000412345678901") == "FR76 •••• •••• •••• 8901"
    bal = extract_best_balance(
        {
            "balances": [
                {"balance_type": "PRCD", "balance_amount": {"amount": "100.00", "currency": "EUR"}},
                {"balance_type": "ITBD", "balance_amount": {"amount": "2450.75", "currency": "EUR"}},
            ]
        }
    )
    assert bal == (2450.75, "EUR")


def test_sync_pagination_deduplication_and_manual_lock(db_session):
    """Sync handles continuation_key pagination, skips PDNG, deduplicates, and preserves manual locks."""
    session = BankSession(
        session_id="sess-1",
        bank_name="Caisse d'Epargne",
        valid_until=datetime.now(timezone.utc) + timedelta(days=45),
        created_at=utcnow(),
    )
    account = Account(
        uid="acc-1",
        session_id="sess-1",
        name="Compte Courant",
        iban_masked="FR76 •••• •••• •••• 1234",
        currency="EUR",
        balance=0.0,
        updated_at=utcnow(),
    )
    db_session.add_all([session, account])
    db_session.commit()

    class FakeEnableBankingClient:
        async def get_account_details(self, account_uid: str):
            return {"name": "Compte Courant"}

        async def get_account_balances(self, account_uid: str):
            return {
                "balances": [
                    {"balance_type": "ITBD", "balance_amount": {"amount": "3200.50", "currency": "EUR"}}
                ]
            }

        async def get_account_transactions(self, account_uid: str, *, date_from=None, continuation_key=None):
            if continuation_key is None:
                return {
                    "transactions": [
                        {
                            "status": "BOOK",
                            "entry_reference": "REF-001",
                            "booking_date": "2026-12-05",
                            "transaction_amount": {"amount": "64.20", "currency": "EUR"},
                            "credit_debit_indicator": "DBIT",
                            "creditor": {"name": "CARREFOUR CITY"},
                            "remittance_information": ["CARTE 05/12 CARREFOUR CITY"],
                        },
                        {
                            "status": "PDNG",
                            "entry_reference": "REF-PENDING",
                            "booking_date": "2026-12-06",
                            "transaction_amount": {"amount": "19.99", "currency": "EUR"},
                            "credit_debit_indicator": "DBIT",
                            "creditor": {"name": "NETFLIX"},
                        },
                    ],
                    "continuation_key": "page-2",
                }
            return {
                "transactions": [
                    {
                        "status": "BOOK",
                        "entry_reference": "REF-002",
                        "booking_date": "2026-12-01",
                        "transaction_amount": {"amount": "2800.00", "currency": "EUR"},
                        "credit_debit_indicator": "CRDT",
                        "debtor": {"name": "ACME SAS"},
                        "remittance_information": ["VIR SEPA SALAIRE DECEMBRE"],
                    }
                ],
                "continuation_key": None,
            }

    log1 = asyncio.run(sync_all_accounts(db_session, client=FakeEnableBankingClient(), trigger="manual"))
    assert log1.status == "success"
    assert log1.transactions_added == 2
    assert db_session.get(Account, "acc-1").balance == 3200.50

    # Verify auto-categorization
    tx1 = db_session.query(Transaction).filter_by(entry_reference="REF-001").one()
    tx2 = db_session.query(Transaction).filter_by(entry_reference="REF-002").one()
    assert tx1.category.name == "Alimentation & Courses"
    assert tx2.category.name == "Revenus & Virements"

    # Manually override tx1 category and re-sync: must NOT be overwritten or duplicated
    sante = db_session.query(Category).filter_by(name="Santé").one()
    tx1.category_id = sante.id
    tx1.is_manual_category = True
    db_session.commit()

    log2 = asyncio.run(sync_all_accounts(db_session, client=FakeEnableBankingClient(), trigger="manual"))
    assert log2.transactions_added == 0
    db_session.refresh(tx1)
    assert tx1.category_id == sante.id
    assert tx1.is_manual_category is True


def test_api_dashboard_and_apply_to_similar(api_client, db_session):
    """Test KPI summary, category update, and apply_to_similar rule creation."""
    session = BankSession(
        session_id="sess-api",
        bank_name="Caisse d'Epargne",
        valid_until=datetime.now(timezone.utc) + timedelta(days=5),  # < 10 days -> expiring soon
        created_at=utcnow(),
    )
    account = Account(
        uid="acc-api",
        session_id="sess-api",
        name="Compte Courant",
        iban_masked="FR76 •••• •••• •••• 9999",
        currency="EUR",
        balance=4100.00,
        updated_at=utcnow(),
    )
    uncat = db_session.query(Category).filter_by(name="Non catégorisé").one()
    loisirs = db_session.query(Category).filter_by(name="Restaurants & Loisirs").one()

    db_session.add_all([session, account])
    db_session.flush()

    t1 = Transaction(
        account_uid="acc-api",
        entry_reference="API-1",
        booking_date="2026-12-03",
        amount=-18.50,
        currency="EUR",
        creditor_name="BISTROT DU COIN",
        remittance_information="CARTE 03/12 BISTROT DU COIN",
        category_id=uncat.id,
        is_manual_category=False,
    )
    t2 = Transaction(
        account_uid="acc-api",
        entry_reference="API-2",
        booking_date="2026-12-08",
        amount=-24.00,
        currency="EUR",
        creditor_name="BISTROT DU COIN",
        remittance_information="CARTE 08/12 BISTROT DU COIN",
        category_id=uncat.id,
        is_manual_category=False,
    )
    t3 = Transaction(
        account_uid="acc-api",
        entry_reference="API-3",
        booking_date="2026-12-01",
        amount=3000.00,
        currency="EUR",
        creditor_name="EMPLOYEUR",
        remittance_information="SALAIRE DECEMBRE",
        category_id=uncat.id,
        is_manual_category=False,
    )
    db_session.add_all([t1, t2, t3])
    db_session.commit()

    # Check status flags consent_expiring_soon
    status_resp = api_client.get("/api/bank/status")
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["connected"] is True
    assert status_data["consent_expiring_soon"] is True

    # Apply category to t1 + similar
    patch_resp = api_client.patch(
        f"/api/transactions/{t1.id}/category",
        json={"category_id": loisirs.id, "apply_to_similar": True},
    )
    assert patch_resp.status_code == 200
    patch_data = patch_resp.json()
    assert patch_data["transaction"]["is_manual_category"] is True
    assert patch_data["updated_similar_count"] == 1
    assert patch_data["created_rule"] is not None

    # Check dashboard summary KPIs
    dash_resp = api_client.get("/api/dashboard/summary?month=2026-12")
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["total_balance"] == 4100.00
    assert dash["monthly_income"] == 3000.00
    assert dash["monthly_expenses"] == 42.50
    assert dash["monthly_net"] == 2957.50
    assert len(dash["monthly_cashflow"]) == 6
    assert dash["category_breakdown"][0]["name"] == "Restaurants & Loisirs"
    assert dash["category_breakdown"][0]["amount"] == 42.50


def test_multi_session_and_partial_account_isolation(db_session):
    """All accounts across multiple active sessions sync; a failing /transactions on a Livret does not block others."""
    from app.services.enable_banking import EnableBankingError
    from app.services.sync_service import save_session_and_accounts

    save_session_and_accounts(
        db_session,
        {
            "session_id": "sess-ce-1",
            "aspsp": {"name": "Caisse d'Epargne"},
            "access": {"valid_until": (datetime.now(timezone.utc) + timedelta(days=80)).isoformat()},
            "accounts": [
                {
                    "uid": "acc-courant",
                    "name": "Compte Courant",
                    "account_id": {"iban": "FR7617515900000412345678901"},
                    "currency": "EUR",
                },
                {
                    "uid": "acc-livret",
                    "cash_account_type": "SVGS",
                    "account_id": {"other": {"identification": "00012345678"}},
                    "currency": "EUR",
                },
            ],
        },
    )
    save_session_and_accounts(
        db_session,
        {
            "session_id": "sess-ce-2",
            "aspsp": {"name": "Caisse d'Epargne"},
            "access": {"valid_until": (datetime.now(timezone.utc) + timedelta(days=75)).isoformat()},
            "accounts": [
                {
                    "uid": "acc-joint",
                    "product": "Compte Joint",
                    "account_id": {"iban": "FR7617515900000498765432109"},
                    "currency": "EUR",
                },
            ],
        },
    )

    class PartialFakeClient:
        async def get_account_details(self, account_uid: str):
            return {"name": "Livret A"} if account_uid == "acc-livret" else {}

        async def get_account_balances(self, account_uid: str):
            balances = {"acc-courant": "1500.00", "acc-livret": "10000.00", "acc-joint": "2200.50"}
            return {
                "balances": [
                    {"balance_type": "ITBD", "balance_amount": {"amount": balances[account_uid], "currency": "EUR"}}
                ]
            }

        async def get_account_transactions(self, account_uid: str, *, date_from=None, continuation_key=None):
            if account_uid == "acc-livret":
                raise EnableBankingError("Transactions non supportées sur ce livret", status_code=400)
            return {
                "transactions": [
                    {
                        "status": "BOOK",
                        "entry_reference": f"REF-{account_uid}",
                        "booking_date": "2026-12-10",
                        "transaction_amount": {"amount": "50.00", "currency": "EUR"},
                        "credit_debit_indicator": "DBIT",
                        "creditor": {"name": "CARREFOUR"},
                    }
                ]
            }

    log = asyncio.run(sync_all_accounts(db_session, client=PartialFakeClient(), trigger="manual"))
    assert log.status == "success"
    assert log.accounts_synced == 3
    assert log.transactions_added == 2
    assert db_session.get(Account, "acc-courant").balance == 1500.00
    assert db_session.get(Account, "acc-livret").balance == 10000.00
    assert db_session.get(Account, "acc-livret").iban_masked == "0001 •••• •••• •••• 5678"
    assert db_session.get(Account, "acc-joint").balance == 2200.50


def test_auto_connect_pending_banks(api_client, db_session, monkeypatch):
    """Banks listed in AUTO_CONNECT_BANKS without an active session appear in pending_banks."""
    from app.config import settings

    monkeypatch.setattr(
        settings,
        "auto_connect_banks",
        "Fortuneo:FR, Caisse d'Epargne Ile-de-France:FR, BoursoBank",
    )
    db_session.add(
        BankSession(
            session_id="sess-fort",
            bank_name="Fortuneo",
            valid_until=datetime.now(timezone.utc) + timedelta(days=60),
            created_at=utcnow(),
        )
    )
    db_session.commit()

    resp = api_client.get("/api/bank/status")
    assert resp.status_code == 200
    pending = resp.json()["pending_banks"]
    assert pending == [
        {"name": "Caisse d'Epargne Ile-de-France", "country": "FR"},
        {"name": "BoursoBank", "country": "FR"},
    ]


def test_wealth_assets_pea_and_enrichment(api_client, db_session):
    """Creating/updating a PEA asset updates total_wealth, gain_pct, and 6-month wealth_history."""
    session = BankSession(
        session_id="sess-w",
        bank_name="Fortuneo",
        valid_until=datetime.now(timezone.utc) + timedelta(days=80),
        created_at=utcnow(),
    )
    account = Account(
        uid="acc-w",
        session_id="sess-w",
        name="Compte Courant",
        iban_masked="FR76 •••• •••• •••• 1111",
        currency="EUR",
        balance=5000.00,
        updated_at=utcnow(),
    )
    db_session.add_all([session, account])
    db_session.commit()

    create_resp = api_client.post(
        "/api/wealth/assets",
        json={
            "name": "PEA Fortuneo",
            "asset_type": "PEA",
            "current_value": 15000.00,
            "invested_amount": 12000.00,
        },
    )
    assert create_resp.status_code == 201
    pea = create_resp.json()
    assert pea["gain"] == 3000.00
    assert pea["gain_pct"] == 25.0

    dash = api_client.get("/api/dashboard/summary?month=2026-12").json()
    assert dash["total_balance"] == 5000.00
    assert dash["invested_balance"] == 15000.00
    assert dash["total_wealth"] == 20000.00
    assert len(dash["wealth_history"]) == 6
    assert dash["wealth_history"][-1]["total"] == 20000.00
    assert len(dash["wealth_assets"]) == 1


def test_pea_csv_import_and_live_historical_valuation(api_client, monkeypatch):
    """Importing a Fortuneo-style CSV resolves ISINs, fetches live/historical quotes, and drives the enrichment curve."""
    from app.routers import wealth as wealth_router
    from app.services import market_data

    async def fake_fetch_quote(symbol: str, isin: str = ""):
        if symbol == "CW8.PA":
            return {
                "last_price": 550.0,
                "currency": "EUR",
                "name": "Amundi MSCI World UCITS ETF (CW8)",
                "monthly_prices": {
                    "2026-07": 500.0,
                    "2026-08": 510.0,
                    "2026-09": 520.0,
                    "2026-10": 530.0,
                    "2026-11": 540.0,
                    "2026-12": 550.0,
                },
            }
        if symbol == "AI.PA":
            return {
                "last_price": 175.0,
                "currency": "EUR",
                "name": "Air Liquide",
                "monthly_prices": {
                    "2026-07": 160.0,
                    "2026-11": 170.0,
                    "2026-12": 175.0,
                },
            }
        return None

    monkeypatch.setattr(market_data, "fetch_quote_and_history", fake_fetch_quote)
    monkeypatch.setattr(wealth_router, "fetch_quote_and_history", fake_fetch_quote)

    # 1. Create empty PEA envelope
    pea = api_client.post("/api/wealth/assets", json={"name": "PEA", "asset_type": "PEA"}).json()
    asset_id = pea["id"]

    # 2. Import Fortuneo-style semicolon CSV with metadata preamble, French commas, and cash row
    csv_sample = (
        "Portefeuille PEA;Export du 19/12/2026\n"
        "\n"
        "Libellé;Code ISIN;Quantité;PRU;Cours;Valorisation\n"
        "AMUNDI MSCI WORLD;LU1681043599;10;480,00 €;548,50 €;5 485,00 €\n"
        "AIR LIQUIDE;FR0000120073;20;150,00 €;172,00 €;3 440,00 €\n"
        "Solde espèces;;;;;150,50 €\n"
        "Total portefeuille;;;;;9 075,50 €\n"
    )
    imp = api_client.post(
        f"/api/wealth/assets/{asset_id}/import-csv",
        json={"csv_text": csv_sample, "replace_existing": True},
    )
    assert imp.status_code == 200
    imp_data = imp.json()
    assert imp_data["imported_count"] == 2
    assert imp_data["prices_updated"] == 2
    assert imp_data["detected_cash"] == 150.50

    # Expected current value: 10*550 + 20*175 + 150.50 = 5500 + 3500 + 150.50 = 9150.50
    asset_out = imp_data["asset"]
    assert asset_out["is_live_tracked"] is True
    assert asset_out["current_value"] == 9150.50
    # Expected invested amount (cost basis): 10*480 + 20*150 + 150.50 = 7950.50 -> gain = 1200.00
    assert asset_out["invested_amount"] == 7950.50
    assert asset_out["gain"] == 1200.00

    # 3. Verify 6-month enrichment curve reflects real historical PEA growth
    dash = api_client.get("/api/dashboard/summary?month=2026-12").json()
    history = {p["month"]: p for p in dash["wealth_history"]}
    # 2026-07: 10*500 + 20*160 + 150.50 = 8350.50
    assert history["2026-07"]["invested"] == 8350.50
    # 2026-11: 10*540 + 20*170 + 150.50 = 8950.50
    assert history["2026-11"]["invested"] == 8950.50
    # 2026-12: 9150.50 -> monthly enrichment on Dec = +200.00
    assert history["2026-12"]["invested"] == 9150.50
    assert dash["monthly_enrichment"] == 200.00


def test_woob_status_modules_and_encryption(api_client, tmp_path, monkeypatch):
    """Verify local Fernet encryption round-trip, /api/woob/status, and /api/woob/modules."""
    from cryptography.fernet import Fernet
    from app.config import settings
    from app.services.woob_service import decrypt_credentials, encrypt_credentials

    monkeypatch.setattr(settings, "woob_encryption_key", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setattr(settings, "woob_data_dir", str(tmp_path / "woob_data"))

    secret = {"login": "12345678", "password": "super-secret-password"}
    token = encrypt_credentials(secret)
    assert "super-secret-password" not in token
    assert decrypt_credentials(token) == secret

    st = api_client.get("/api/woob/status")
    assert st.status_code == 200
    st_data = st.json()
    assert st_data["installed"] is True
    assert st_data["version"]
    assert st_data["connections"] == []

    mods = api_client.get("/api/woob/modules?search=fortuneo")
    assert mods.status_code == 200
    mod_list = mods.json()
    assert any(m["name"] == "fortuneo" and m["supports_wealth"] is True for m in mod_list)


def test_woob_2fa_scopes_and_cleanup(api_client, db_session, tmp_path, monkeypatch):
    """Verify Woob 2FA OTP flow, wealth_only vs all sync scopes, deduplication, and cascade delete."""
    from cryptography.fernet import Fernet
    from app.config import settings
    from app.models import WealthAsset, WealthPosition, WoobConnection
    from app.services import woob_service

    monkeypatch.setattr(settings, "woob_encryption_key", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setattr(settings, "woob_data_dir", str(tmp_path / "woob_data"))

    async def noop_enrich(db, conn_id):
        return None

    monkeypatch.setattr(woob_service, "_enrich_positions_history", noop_enrich)

    sample_accounts = [
        {
            "id": "chk-1",
            "label": "Compte Courant Fortuneo",
            "iban": "FR7614518000001234567890123",
            "number": "12345678901",
            "currency": "EUR",
            "balance": 2400.00,
            "is_wealth": False,
            "asset_type": "Placement",
            "invested_amount": None,
            "cash_balance": 0.0,
            "investments": [],
            "transactions": [
                {
                    "id": "tx-woob-1",
                    "booking_date": "2026-12-12",
                    "amount": -52.40,
                    "label": "CARREFOUR MARKET",
                    "raw_label": "CARTE 12/12 CARREFOUR MARKET",
                }
            ],
        },
        {
            "id": "pea-1",
            "label": "PEA Fortuneo",
            "iban": "",
            "number": "PEA001",
            "currency": "EUR",
            "balance": 12500.00,
            "is_wealth": True,
            "asset_type": "PEA",
            "invested_amount": 10000.00,
            "cash_balance": 350.00,
            "investments": [
                {
                    "isin": "LU1681043599",
                    "symbol": "CW8.PA",
                    "name": "Amundi MSCI World",
                    "quantity": 15.0,
                    "avg_buy_price": 480.0,
                    "last_price": 550.0,
                    "currency": "EUR",
                },
                {
                    "isin": "FR0000120073",
                    "symbol": "AI.PA",
                    "name": "Air Liquide",
                    "quantity": 22.0,
                    "avg_buy_price": 150.0,
                    "last_price": 177.2727,
                    "currency": "EUR",
                },
            ],
            "transactions": [],
        },
    ]

    received_calls = []

    def fake_fetch(conn_id, module_name, creds, sync_scope, *, interactive=True, extra_params=None, resume=False):
        received_calls.append({"extra_params": extra_params, "sync_scope": sync_scope, "interactive": interactive})
        if len(received_calls) == 1:
            return {
                "status": "2fa_otp",
                "message": "Veuillez saisir le code SMS reçu.",
                "challenge_fields": [{"id": "otp_sms", "label": "Code SMS", "masked": False}],
                "medium_type": "sms",
                "medium_label": "06 •• •• •• 42",
            }
        return {"status": "ok", "accounts": sample_accounts}

    monkeypatch.setattr(woob_service, "_fetch_from_real_woob", fake_fetch)

    # 1. Create connection (wealth_only) -> triggers 2FA OTP
    create_resp = api_client.post(
        "/api/woob/connections",
        json={
            "module_name": "fortuneo",
            "display_name": "Fortuneo",
            "sync_scope": "wealth_only",
            "credentials": {"login": "99887766", "password": "secret"},
        },
    )
    assert create_resp.status_code == 201
    c_data = create_resp.json()
    assert c_data["status"] == "2fa_otp"
    assert c_data["connection"]["status"] == "2fa_required"
    assert c_data["challenge_fields"][0]["id"] == "otp_sms"
    conn_id = c_data["connection"]["id"]

    # 2. Submit OTP -> completes wealth_only sync (PEA synced, checking skipped)
    otp_resp = api_client.post(
        f"/api/woob/connections/{conn_id}/sync",
        json={"answers": {"otp_sms": "654321"}},
    )
    assert otp_resp.status_code == 200
    otp_data = otp_resp.json()
    assert otp_data["status"] == "ok"
    assert otp_data["wealth_assets_synced"] == 1
    assert otp_data["positions_synced"] == 2
    assert otp_data["accounts_synced"] == 0
    assert received_calls[1]["extra_params"] == {"otp_sms": "654321"}

    pea_asset = db_session.query(WealthAsset).filter_by(source="woob").one()
    assert pea_asset.asset_type == "PEA"
    assert pea_asset.cash_balance == 350.00
    assert db_session.query(WealthPosition).filter_by(asset_id=pea_asset.id).count() == 2
    assert db_session.query(Account).count() == 0

    bank_status = api_client.get("/api/bank/status").json()
    assert bank_status["connected"] is True
    assert bank_status["woob_connections_count"] == 1
    assert bank_status["consent_expired"] is False

    # 3. Switch scope to "all" and re-sync -> imports checking account + booked tx (deduplicated on repeat)
    patch_resp = api_client.patch(f"/api/woob/connections/{conn_id}", json={"sync_scope": "all"})
    assert patch_resp.status_code == 200
    assert patch_resp.json()["sync_scope"] == "all"

    all_sync_1 = api_client.post(f"/api/woob/connections/{conn_id}/sync", json={}).json()
    assert all_sync_1["accounts_synced"] == 1
    assert all_sync_1["transactions_added"] == 1
    tx = db_session.query(Transaction).one()
    assert tx.category.name == "Alimentation & Courses"

    all_sync_2 = api_client.post(f"/api/woob/connections/{conn_id}/sync", json={}).json()
    assert all_sync_2["transactions_added"] == 0

    # 4. Delete connection -> cascades cleanly to WealthAsset, WealthPosition, Account, Transaction
    del_resp = api_client.delete(f"/api/woob/connections/{conn_id}")
    assert del_resp.status_code == 204
    assert db_session.query(WoobConnection).count() == 0
    assert db_session.query(WealthAsset).count() == 0
    assert db_session.query(WealthPosition).count() == 0
    assert db_session.query(Account).count() == 0
    assert db_session.query(Transaction).count() == 0




