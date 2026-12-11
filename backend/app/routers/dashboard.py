"""Dashboard KPIs, category donut breakdown, 6-month cashflow, and accounts endpoints."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Account, Category, Transaction
from app.schemas import (
    AccountOut,
    CategoryBreakdownItem,
    DashboardSummaryOut,
    MonthlyCashflowItem,
)

router = APIRouter(prefix="/api", tags=["dashboard"])

FRENCH_MONTHS_SHORT = [
    "Janv.",
    "Févr.",
    "Mars",
    "Avr.",
    "Mai",
    "Juin",
    "Juil.",
    "Août",
    "Sept.",
    "Oct.",
    "Nov.",
    "Déc.",
]


def _parse_month(month_str: str | None) -> tuple[int, int, str]:
    if not month_str:
        now = datetime.now(timezone.utc)
        return now.year, now.month, f"{now.year:04d}-{now.month:02d}"
    try:
        parts = month_str.split("-")
        year, month = int(parts[0]), int(parts[1])
        if not (2000 <= year <= 2100 and 1 <= month <= 12):
            raise ValueError
        return year, month, f"{year:04d}-{month:02d}"
    except (ValueError, IndexError) as exc:
        raise HTTPException(
            status_code=400, detail="Format de mois invalide. Utilisez YYYY-MM."
        ) from exc


def _last_n_months(year: int, month: int, n: int = 6) -> list[tuple[int, int, str, str]]:
    result: list[tuple[int, int, str, str]] = []
    y, m = year, month
    for _ in range(n):
        key = f"{y:04d}-{m:02d}"
        label = f"{FRENCH_MONTHS_SHORT[m - 1]} {y}"
        result.append((y, m, key, label))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    result.reverse()
    return result


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(db: Session = Depends(get_db)) -> list[AccountOut]:
    """Return all synchronized accounts ordered by balance descending."""
    accounts = db.query(Account).order_by(Account.balance.desc(), Account.name.asc()).all()
    return [AccountOut.model_validate(a) for a in accounts]


@router.get("/dashboard/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(
    month: str | None = Query(default=None, description="Mois au format YYYY-MM"),
    account_uid: str | None = Query(default=None, description="Filtrer sur un compte précis"),
    db: Session = Depends(get_db),
) -> DashboardSummaryOut:
    """Compute KPI cards, expense donut breakdown, and 6-month income vs expenses chart."""
    year, month_num, month_key = _parse_month(month)

    accounts_query = db.query(Account).order_by(Account.balance.desc(), Account.name.asc())
    all_accounts = accounts_query.all()

    if account_uid:
        selected_accounts = [a for a in all_accounts if a.uid == account_uid]
    else:
        selected_accounts = all_accounts

    total_balance = round(sum(a.balance for a in selected_accounts), 2)
    currency = selected_accounts[0].currency if selected_accounts else "EUR"

    # Build 6-month window ending on selected month
    months_window = _last_n_months(year, month_num, 6)
    start_date = f"{months_window[0][2]}-01"
    end_date = f"{month_key}-31"

    tx_query = db.query(Transaction).filter(
        Transaction.booking_date >= start_date,
        Transaction.booking_date <= end_date,
    )
    if account_uid:
        tx_query = tx_query.filter(Transaction.account_uid == account_uid)

    transactions = tx_query.all()
    categories_map = {c.id: c for c in db.query(Category).all()}
    uncategorized = next((c for c in categories_map.values() if c.name == "Non catégorisé"), None)

    monthly_income_map: dict[str, float] = defaultdict(float)
    monthly_expense_map: dict[str, float] = defaultdict(float)
    expense_by_cat: dict[int, float] = defaultdict(float)
    count_by_cat: dict[int, int] = defaultdict(int)

    for tx in transactions:
        tx_month = tx.booking_date[:7]
        if tx.amount > 0:
            monthly_income_map[tx_month] += tx.amount
        elif tx.amount < 0:
            abs_amt = abs(tx.amount)
            monthly_expense_map[tx_month] += abs_amt
            if tx_month == month_key:
                cat_id = tx.category_id or (uncategorized.id if uncategorized else 0)
                expense_by_cat[cat_id] += abs_amt
                count_by_cat[cat_id] += 1

    monthly_income = round(monthly_income_map[month_key], 2)
    monthly_expenses = round(monthly_expense_map[month_key], 2)
    monthly_net = round(monthly_income - monthly_expenses, 2)
    savings_rate = round((monthly_net / monthly_income) * 100, 1) if monthly_income > 0 else None

    # Build category donut breakdown
    breakdown: list[CategoryBreakdownItem] = []
    for cat_id, amount in sorted(expense_by_cat.items(), key=lambda kv: kv[1], reverse=True):
        cat = categories_map.get(cat_id)
        pct = round((amount / monthly_expenses) * 100, 1) if monthly_expenses > 0 else 0.0
        breakdown.append(
            CategoryBreakdownItem(
                category_id=cat.id if cat else 0,
                name=cat.name if cat else "Non catégorisé",
                color=cat.color if cat else "#94A3B8",
                icon=cat.icon if cat else "Tag",
                amount=round(amount, 2),
                percentage=pct,
                count=count_by_cat[cat_id],
            )
        )

    # Build 6-month cashflow series
    cashflow: list[MonthlyCashflowItem] = []
    for _y, _m, key, label in months_window:
        inc = round(monthly_income_map[key], 2)
        exp = round(monthly_expense_map[key], 2)
        cashflow.append(
            MonthlyCashflowItem(
                month=key,
                label=label,
                income=inc,
                expenses=exp,
                net=round(inc - exp, 2),
            )
        )

    return DashboardSummaryOut(
        month=month_key,
        total_balance=total_balance,
        monthly_income=monthly_income,
        monthly_expenses=monthly_expenses,
        monthly_net=monthly_net,
        savings_rate=savings_rate,
        currency=currency,
        category_breakdown=breakdown,
        monthly_cashflow=cashflow,
        accounts=[AccountOut.model_validate(a) for a in all_accounts],
    )
