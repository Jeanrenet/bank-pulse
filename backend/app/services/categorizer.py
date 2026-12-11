"""Rule-based automatic categorization engine and French bank label cleaner."""

from __future__ import annotations

import re
from sqlalchemy.orm import Session

from app.models import Category, CategorizationRule, Transaction

# Common noisy prefixes on French / Caisse d'Epargne bank statements
_PREFIX_PATTERNS = [
    re.compile(r"^(?:FACTURE\s+)?CARTE\s+(?:DU\s+)?\d{2}[/-]\d{2}(?:[/-]\d{2,4})?\s*", re.IGNORECASE),
    re.compile(r"^CB\s+\*?\d{0,4}\s*", re.IGNORECASE),
    re.compile(r"^PRLV\s+SEPA\s+", re.IGNORECASE),
    re.compile(r"^PRELEVEMENT\s+(?:SEPA\s+)?", re.IGNORECASE),
    re.compile(r"^VIR(?:EMENT)?\s+(?:SEPA\s+)?(?:RECU\s+|EMIS\s+|INST\s+|INSTANTANE\s+)?(?:DE\s+|POUR\s+)?", re.IGNORECASE),
    re.compile(r"^PAIEMENT\s+PSC\s+\d{4}\s*", re.IGNORECASE),
    re.compile(r"^RETRAIT\s+DAB\s+", re.IGNORECASE),
]

_SUFFIX_PATTERNS = [
    re.compile(r"\s+CARTE\s+\d{4}\*?$", re.IGNORECASE),
    re.compile(r"\s+\d{2}[/-]\d{2}(?:[/-]\d{2,4})?$"),
    re.compile(r"\s+FR\s*$"),
]


def clean_transaction_label(creditor_name: str, remittance_information: str) -> str:
    """Return a clean, human-readable label for display in the ledger."""
    raw = (creditor_name or "").strip() or (remittance_information or "").strip()
    if not raw:
        return "Opération bancaire"

    cleaned = re.sub(r"\s+", " ", raw).strip()
    for pat in _PREFIX_PATTERNS:
        cleaned = pat.sub("", cleaned).strip()
    for pat in _SUFFIX_PATTERNS:
        cleaned = pat.sub("", cleaned).strip()

    if not cleaned:
        cleaned = raw

    # Title-case ALL CAPS bank labels while preserving short acronyms
    if cleaned.isupper() and len(cleaned) > 4:
        words = []
        for w in cleaned.split(" "):
            if len(w) <= 3 and w.isalpha():
                words.append(w)
            else:
                words.append(w.capitalize())
        cleaned = " ".join(words)

    return cleaned[:120]


def suggest_rule_pattern(creditor_name: str, remittance_information: str) -> str:
    """Suggest a concise keyword pattern when the user applies a category to similar transactions."""
    label = clean_transaction_label(creditor_name, remittance_information)
    # Strip trailing digits/store numbers (e.g. "Carrefour Market 4512" -> "Carrefour Market")
    pattern = re.sub(r"\b\d{3,}\b", "", label).strip()
    pattern = re.sub(r"\s+", " ", pattern).strip(" -_/")
    return pattern or label


def _rule_matches(pattern: str, haystack: str) -> bool:
    """Case-insensitive regex match with safe literal substring fallback."""
    if not pattern:
        return False
    try:
        return re.search(pattern, haystack, flags=re.IGNORECASE) is not None
    except re.error:
        return pattern.lower() in haystack.lower()


def get_uncategorized_category_id(db: Session) -> int | None:
    cat = db.query(Category).filter(Category.name == "Non catégorisé").first()
    return cat.id if cat else None


def match_category_id(
    db: Session,
    creditor_name: str,
    remittance_information: str,
    rules: list[CategorizationRule] | None = None,
) -> int | None:
    """Match a transaction against categorization_rules ordered by priority DESC."""
    haystack = f"{creditor_name or ''} {remittance_information or ''}".strip()
    if rules is None:
        rules = (
            db.query(CategorizationRule)
            .order_by(CategorizationRule.priority.desc(), CategorizationRule.id.desc())
            .all()
        )

    for rule in rules:
        if _rule_matches(rule.keyword_or_regex, haystack):
            return rule.category_id

    return get_uncategorized_category_id(db)


def apply_rule_to_existing_transactions(
    db: Session,
    pattern: str,
    category_id: int,
    *,
    exclude_transaction_id: int | None = None,
) -> int:
    """
    Apply a newly created rule to existing transactions that are not manually locked.
    Returns the number of updated transactions.
    """
    query = db.query(Transaction).filter(Transaction.is_manual_category.is_(False))
    if exclude_transaction_id is not None:
        query = query.filter(Transaction.id != exclude_transaction_id)

    updated = 0
    for tx in query.all():
        haystack = f"{tx.creditor_name or ''} {tx.remittance_information or ''}".strip()
        if _rule_matches(pattern, haystack):
            tx.category_id = category_id
            updated += 1

    return updated
