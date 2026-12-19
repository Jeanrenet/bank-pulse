"""Pydantic schemas for API requests and responses."""

from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class CategoryOut(BaseModel):
    id: int
    name: str
    color: str
    icon: str
    is_income: bool

    model_config = ConfigDict(from_attributes=True)


class RuleOut(BaseModel):
    id: int
    keyword_or_regex: str
    category_id: int
    priority: int

    model_config = ConfigDict(from_attributes=True)


class RuleCreate(BaseModel):
    keyword_or_regex: str = Field(..., min_length=1, max_length=255)
    category_id: int
    priority: int = 50


class AccountOut(BaseModel):
    uid: str
    session_id: str
    name: str
    iban_masked: str
    currency: str
    balance: float
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TransactionOut(BaseModel):
    id: int
    account_uid: str
    account_name: str
    entry_reference: str
    booking_date: str
    amount: float
    currency: str
    creditor_name: str
    remittance_information: str
    cleaned_label: str
    suggested_pattern: str
    category_id: int | None
    category: CategoryOut | None
    is_manual_category: bool


class UpdateCategoryRequest(BaseModel):
    category_id: int
    apply_to_similar: bool = False
    pattern: str | None = None


class UpdateCategoryResponse(BaseModel):
    transaction: TransactionOut
    updated_similar_count: int = 0
    created_rule: RuleOut | None = None


class CategoryBreakdownItem(BaseModel):
    category_id: int
    name: str
    color: str
    icon: str
    amount: float
    percentage: float
    count: int


class MonthlyCashflowItem(BaseModel):
    month: str  # YYYY-MM
    label: str  # e.g. "Déc. 2026"
    income: float
    expenses: float
    net: float


class WealthAssetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    asset_type: str = Field(default="PEA", max_length=32)
    institution: str = Field(default="", max_length=128)
    current_value: float = Field(..., ge=0)
    invested_amount: float | None = Field(default=None, ge=0)
    currency: str = Field(default="EUR", max_length=8)


class WealthAssetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    asset_type: str | None = Field(default=None, max_length=32)
    institution: str | None = Field(default=None, max_length=128)
    current_value: float | None = Field(default=None, ge=0)
    invested_amount: float | None = Field(default=None, ge=0)


class WealthAssetOut(BaseModel):
    id: int
    name: str
    asset_type: str
    institution: str
    current_value: float
    invested_amount: float | None
    gain: float | None = None
    gain_pct: float | None = None
    currency: str
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class WealthHistoryPoint(BaseModel):
    month: str  # YYYY-MM
    label: str
    liquid: float
    invested: float
    total: float
    change: float


class DashboardSummaryOut(BaseModel):
    month: str
    total_balance: float
    invested_balance: float = 0.0
    total_wealth: float = 0.0
    monthly_income: float
    monthly_expenses: float
    monthly_net: float
    monthly_enrichment: float = 0.0
    monthly_enrichment_pct: float | None = None
    savings_rate: float | None
    currency: str
    category_breakdown: list[CategoryBreakdownItem]
    monthly_cashflow: list[MonthlyCashflowItem]
    wealth_history: list[WealthHistoryPoint] = Field(default_factory=list)
    wealth_assets: list[WealthAssetOut] = Field(default_factory=list)
    accounts: list[AccountOut]


class PendingBankOut(BaseModel):
    name: str
    country: str


class BankStatusOut(BaseModel):
    connected: bool
    configured: bool
    bank_name: str | None = None
    session_id: str | None = None
    valid_until: datetime | None = None
    days_remaining: int | None = None
    consent_expiring_soon: bool = False
    consent_expired: bool = False
    last_sync_at: datetime | None = None
    last_sync_status: str | None = None
    last_sync_error: str | None = None
    accounts_count: int = 0
    sessions_count: int = 0
    pending_banks: list[PendingBankOut] = Field(default_factory=list)


class ConnectResponse(BaseModel):
    url: str
    state: str


class SyncResponse(BaseModel):
    status: str
    accounts_synced: int
    transactions_added: int
    synced_at: datetime
    message: str
