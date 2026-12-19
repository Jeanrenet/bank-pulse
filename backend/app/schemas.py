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


class DashboardSummaryOut(BaseModel):
    month: str
    total_balance: float
    monthly_income: float
    monthly_expenses: float
    monthly_net: float
    savings_rate: float | None
    currency: str
    category_breakdown: list[CategoryBreakdownItem]
    monthly_cashflow: list[MonthlyCashflowItem]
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
