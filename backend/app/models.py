"""SQLAlchemy ORM models matching the personal finance SQLite schema."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BankSession(Base):
    __tablename__ = "sessions"

    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    bank_name: Mapped[str] = mapped_column(String(128), nullable=False, default="Banque")
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    accounts: Mapped[list["Account"]] = relationship(
        "Account", back_populates="session", cascade="all, delete-orphan"
    )


class Account(Base):
    __tablename__ = "accounts"

    uid: Mapped[str] = mapped_column(String(128), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    iban_masked: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="EUR")
    balance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    session: Mapped["BankSession"] = relationship("BankSession", back_populates="accounts")
    transactions: Mapped[list["Transaction"]] = relationship(
        "Transaction", back_populates="account", cascade="all, delete-orphan"
    )


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    color: Mapped[str] = mapped_column(String(16), nullable=False)
    icon: Mapped[str] = mapped_column(String(64), nullable=False)
    is_income: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    rules: Mapped[list["CategorizationRule"]] = relationship(
        "CategorizationRule", back_populates="category", cascade="all, delete-orphan"
    )
    transactions: Mapped[list["Transaction"]] = relationship("Transaction", back_populates="category")


class CategorizationRule(Base):
    __tablename__ = "categorization_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    keyword_or_regex: Mapped[str] = mapped_column(String(255), nullable=False)
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="CASCADE"), nullable=False
    )
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=10)

    category: Mapped["Category"] = relationship("Category", back_populates="rules")


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_uid: Mapped[str] = mapped_column(
        String(128), ForeignKey("accounts.uid", ondelete="CASCADE"), nullable=False, index=True
    )
    entry_reference: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    booking_date: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # YYYY-MM-DD
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="EUR")
    creditor_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    remittance_information: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    is_manual_category: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    account: Mapped["Account"] = relationship("Account", back_populates="transactions")
    category: Mapped["Category | None"] = relationship("Category", back_populates="transactions")

    __table_args__ = (
        Index("ix_transactions_account_date", "account_uid", "booking_date"),
    )


class OAuthState(Base):
    """Stores CSRF state tokens issued by GET /api/bank/connect until GET /callback."""

    __tablename__ = "oauth_states"

    state: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class SyncLog(Base):
    """Tracks manual and scheduled synchronization runs for status display & rate-limit visibility."""

    __tablename__ = "sync_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")  # running|success|error
    trigger: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")  # manual|scheduled|callback
    transactions_added: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accounts_synced: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class WealthAsset(Base):
    """Investment or savings envelope (e.g. PEA, CTO, Assurance-Vie), manual or Woob-synced."""

    __tablename__ = "wealth_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(32), nullable=False, default="PEA")
    institution: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    current_value: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    invested_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    cash_balance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="EUR")
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")  # manual|woob
    external_uid: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    positions: Mapped[list["WealthPosition"]] = relationship(
        "WealthPosition", back_populates="asset", cascade="all, delete-orphan"
    )


class WealthPosition(Base):
    """Individual security (ETF/stock) held inside a PEA/CTO with automated live market pricing."""

    __tablename__ = "wealth_positions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("wealth_assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    isin: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    avg_buy_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="EUR")
    price_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    monthly_prices_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    asset: Mapped["WealthAsset"] = relationship("WealthAsset", back_populates="positions")


class WoobConnection(Base):
    """Encrypted local Woob bank/broker connection (supports PEA, CTO, Assurance-Vie, Livrets, and checking)."""

    __tablename__ = "woob_connections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    module_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    sync_scope: Mapped[str] = mapped_column(String(32), nullable=False, default="all")  # all|wealth_only
    credentials_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")  # ok|2fa_required|error|pending
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class WealthSnapshot(Base):
    """Daily/periodic snapshots of total net wealth for tracking enrichment over time."""

    __tablename__ = "wealth_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_date: Mapped[str] = mapped_column(String(16), nullable=False, unique=True, index=True)  # YYYY-MM-DD
    liquid_balance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    invested_balance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_wealth: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

