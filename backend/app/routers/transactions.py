"""Transactions ledger listing and 1-click category update endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import CategorizationRule, Category, Transaction
from app.schemas import (
    CategoryOut,
    RuleOut,
    TransactionOut,
    UpdateCategoryRequest,
    UpdateCategoryResponse,
)
from app.services.categorizer import (
    apply_rule_to_existing_transactions,
    clean_transaction_label,
    suggest_rule_pattern,
)

router = APIRouter(prefix="/api/transactions", tags=["transactions"])


def _serialize_transaction(tx: Transaction) -> TransactionOut:
    cleaned = clean_transaction_label(tx.creditor_name, tx.remittance_information)
    suggested = suggest_rule_pattern(tx.creditor_name, tx.remittance_information)
    return TransactionOut(
        id=tx.id,
        account_uid=tx.account_uid,
        account_name=tx.account.name if tx.account else "Compte",
        entry_reference=tx.entry_reference,
        booking_date=tx.booking_date,
        amount=tx.amount,
        currency=tx.currency,
        creditor_name=tx.creditor_name,
        remittance_information=tx.remittance_information,
        cleaned_label=cleaned,
        suggested_pattern=suggested,
        category_id=tx.category_id,
        category=CategoryOut.model_validate(tx.category) if tx.category else None,
        is_manual_category=tx.is_manual_category,
    )


@router.get("", response_model=list[TransactionOut])
def list_transactions(
    month: str | None = Query(default=None, description="Mois au format YYYY-MM"),
    account_uid: str | None = Query(default=None),
    category_id: int | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=500, ge=1, le=2000),
    db: Session = Depends(get_db),
) -> list[TransactionOut]:
    """List booked transactions filtered by month, account, category, and instant search."""
    query = (
        db.query(Transaction)
        .options(joinedload(Transaction.category), joinedload(Transaction.account))
    )

    if month:
        query = query.filter(
            Transaction.booking_date >= f"{month}-01",
            Transaction.booking_date <= f"{month}-31",
        )
    if account_uid:
        query = query.filter(Transaction.account_uid == account_uid)
    if category_id is not None:
        query = query.filter(Transaction.category_id == category_id)

    rows = query.order_by(Transaction.booking_date.desc(), Transaction.id.desc()).limit(limit).all()
    items = [_serialize_transaction(tx) for tx in rows]

    if search and search.strip():
        needle = search.strip().lower()
        needle_dot = needle.replace(",", ".")
        filtered: list[TransactionOut] = []
        for item in items:
            amount_str = f"{item.amount:.2f}"
            amount_fr = amount_str.replace(".", ",")
            if (
                needle in item.cleaned_label.lower()
                or needle in item.creditor_name.lower()
                or needle in item.remittance_information.lower()
                or needle in item.account_name.lower()
                or needle_dot in amount_str
                or needle in amount_fr
            ):
                filtered.append(item)
        return filtered

    return items


@router.patch("/{transaction_id}/category", response_model=UpdateCategoryResponse)
def update_transaction_category(
    transaction_id: int,
    payload: UpdateCategoryRequest,
    db: Session = Depends(get_db),
) -> UpdateCategoryResponse:
    """
    Update a transaction's category in 1 click and lock is_manual_category = True.
    Optionally creates a new categorization rule and applies it to all similar operations.
    """
    tx = (
        db.query(Transaction)
        .options(joinedload(Transaction.category), joinedload(Transaction.account))
        .filter(Transaction.id == transaction_id)
        .first()
    )
    if tx is None:
        raise HTTPException(status_code=404, detail="Opération introuvable.")

    category = db.get(Category, payload.category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Catégorie introuvable.")

    tx.category_id = category.id
    tx.is_manual_category = True

    created_rule: CategorizationRule | None = None
    updated_similar = 0

    if payload.apply_to_similar:
        pattern = (payload.pattern or "").strip() or suggest_rule_pattern(
            tx.creditor_name, tx.remittance_information
        )
        if pattern:
            existing_rule = (
                db.query(CategorizationRule)
                .filter(CategorizationRule.keyword_or_regex.ilike(pattern))
                .first()
            )
            if existing_rule:
                existing_rule.category_id = category.id
                existing_rule.priority = max(existing_rule.priority, 100)
                created_rule = existing_rule
            else:
                created_rule = CategorizationRule(
                    keyword_or_regex=pattern,
                    category_id=category.id,
                    priority=100,
                )
                db.add(created_rule)
            db.flush()

            updated_similar = apply_rule_to_existing_transactions(
                db,
                pattern,
                category.id,
                exclude_transaction_id=tx.id,
            )

    db.commit()
    db.refresh(tx)
    if created_rule:
        db.refresh(created_rule)

    return UpdateCategoryResponse(
        transaction=_serialize_transaction(tx),
        updated_similar_count=updated_similar,
        created_rule=RuleOut.model_validate(created_rule) if created_rule else None,
    )
