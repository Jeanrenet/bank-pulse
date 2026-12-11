"""Categories and categorization rules endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import CategorizationRule, Category
from app.schemas import CategoryOut, RuleCreate, RuleOut
from app.services.categorizer import apply_rule_to_existing_transactions

router = APIRouter(prefix="/api", tags=["categories"])


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)) -> list[CategoryOut]:
    """Return all categories ordered with Non catégorisé last."""
    cats = db.query(Category).order_by(Category.id.asc()).all()
    return [CategoryOut.model_validate(c) for c in cats]


@router.get("/rules", response_model=list[RuleOut])
def list_rules(db: Session = Depends(get_db)) -> list[RuleOut]:
    rules = (
        db.query(CategorizationRule)
        .order_by(CategorizationRule.priority.desc(), CategorizationRule.id.desc())
        .all()
    )
    return [RuleOut.model_validate(r) for r in rules]


@router.post("/rules", response_model=RuleOut, status_code=201)
def create_rule(payload: RuleCreate, db: Session = Depends(get_db)) -> RuleOut:
    if db.get(Category, payload.category_id) is None:
        raise HTTPException(status_code=404, detail="Catégorie introuvable.")

    rule = CategorizationRule(
        keyword_or_regex=payload.keyword_or_regex.strip(),
        category_id=payload.category_id,
        priority=payload.priority,
    )
    db.add(rule)
    db.flush()
    apply_rule_to_existing_transactions(db, rule.keyword_or_regex, rule.category_id)
    db.commit()
    db.refresh(rule)
    return RuleOut.model_validate(rule)


@router.delete("/rules/{rule_id}", status_code=204, response_class=Response)
def delete_rule(rule_id: int, db: Session = Depends(get_db)) -> Response:
    rule = db.get(CategorizationRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Règle introuvable.")
    db.delete(rule)
    db.commit()
    return Response(status_code=204)
