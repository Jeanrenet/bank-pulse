"""CSV portfolio importer supporting Fortuneo, BoursoBank, Bourse Direct, Trade Republic, and generic broker exports."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from typing import Any

from app.services.market_data import is_valid_isin


def _normalize_header(text: str) -> str:
    s = unicodedata.normalize("NFD", (text or "").strip().lower())
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _parse_french_number(raw: Any) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s in ("-", "—", "N/A", "n/a"):
        return None
    # Remove currency symbols, percent, non-breaking spaces, regular spaces
    s = s.replace("\xa0", "").replace("\u202f", "").replace(" ", "")
    s = re.sub(r"[€$£%]", "", s)
    # Handle French format "1.234,56" vs English "1,234.56"
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _decode_bytes(raw_bytes: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="ignore")


def _detect_delimiter(sample: str) -> str:
    counts = {";": sample.count(";"), ",": sample.count(","), "\t": sample.count("\t")}
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ";"


def _find_col(headers: list[str], candidates: tuple[str, ...]) -> int | None:
    norm_headers = [_normalize_header(h) for h in headers]
    for cand in candidates:
        for idx, h in enumerate(norm_headers):
            if h == cand or cand in h:
                return idx
    return None


def parse_broker_portfolio_csv(raw_bytes: bytes) -> dict[str, Any]:
    """
    Parse a broker portfolio CSV export (Fortuneo, BoursoBank, Bourse Direct, Trade Republic, generic).
    Returns {"positions": [...], "cash_balance": float | None}.
    """
    text = _decode_bytes(raw_bytes)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return {"positions": [], "cash_balance": None}

    delimiter = _detect_delimiter("\n".join(lines[:15]))

    # Broker CSVs (notably Fortuneo & Bourse Direct) often have 1-6 metadata header rows before the table header
    header_row_idx = 0
    best_score = -1
    parsed_rows: list[list[str]] = list(csv.reader(io.StringIO(text), delimiter=delimiter))

    qty_keywords = ("quantite", "qte", "nb", "nombre", "parts", "shares", "quantity", "qty")
    id_keywords = ("isin", "code", "ticker", "symbole", "symbol", "libelle", "valeur", "titre", "name")

    for idx, row in enumerate(parsed_rows[:20]):
        norm_cells = [_normalize_header(c) for c in row]
        score = 0
        if any(any(k in cell for k in qty_keywords) for cell in norm_cells):
            score += 2
        if any(any(k in cell for k in id_keywords) for cell in norm_cells):
            score += 2
        if score > best_score:
            best_score = score
            header_row_idx = idx

    if best_score < 2 or header_row_idx >= len(parsed_rows):
        return {"positions": [], "cash_balance": None}

    headers = parsed_rows[header_row_idx]
    col_isin = _find_col(headers, ("code isin", "isin", "code valeur", "code"))
    col_symbol = _find_col(headers, ("ticker", "symbole", "symbol", "mnemonique", "mnemo"))
    col_name = _find_col(headers, ("libelle", "valeur", "titre", "nom", "designation", "name", "instrument"))
    col_qty = _find_col(headers, ("quantite", "qte", "nombre", "parts", "shares", "quantity", "qty"))
    col_pru = _find_col(headers, ("pru", "prix de revient", "prix moyen", "avg price", "average price", "cout moyen"))
    col_price = _find_col(headers, ("dernier cours", "cours", "prix", "price", "last price", "vl"))
    col_val = _find_col(headers, ("valorisation", "montant", "valeur", "value", "total"))

    positions: list[dict[str, Any]] = []
    detected_cash: float | None = None

    for row in parsed_rows[header_row_idx + 1 :]:
        if not row or all(not c.strip() for c in row):
            continue

        def _cell(i: int | None) -> str:
            if i is None or i >= len(row):
                return ""
            return row[i].strip()

        raw_name = _cell(col_name)
        raw_isin = _cell(col_isin).upper()
        raw_sym = _cell(col_symbol).upper()

        # Check for cash line ("Espèces", "Solde espèces", "Liquidités", "Cash")
        norm_name = _normalize_header(raw_name)
        if any(k in norm_name for k in ("especes", "liquidite", "solde espece", "cash")):
            cash_val = _parse_french_number(_cell(col_val)) or _parse_french_number(_cell(col_price))
            if cash_val is not None and cash_val >= 0:
                detected_cash = round(cash_val, 2)
            continue

        # Skip summary / total rows
        if norm_name.startswith("total") or norm_name in ("sous total", "portefeuille"):
            continue

        qty = _parse_french_number(_cell(col_qty))
        if qty is None or qty <= 0:
            continue

        # If ISIN wasn't in its dedicated column, try to extract a 12-char ISIN from any cell in the row
        isin = raw_isin if is_valid_isin(raw_isin) else ""
        if not isin:
            for cell in row:
                token = cell.strip().upper()
                if is_valid_isin(token):
                    isin = token
                    break

        symbol = raw_sym if raw_sym and not is_valid_isin(raw_sym) else ""
        if not symbol and raw_isin and not is_valid_isin(raw_isin):
            symbol = raw_isin

        if not isin and not symbol and not raw_name:
            continue

        pru = _parse_french_number(_cell(col_pru))
        price = _parse_french_number(_cell(col_price))
        if price is None:
            val_total = _parse_french_number(_cell(col_val))
            if val_total is not None and qty > 0:
                price = round(val_total / qty, 4)

        positions.append(
            {
                "isin": isin,
                "symbol": symbol,
                "name": raw_name or isin or symbol,
                "quantity": round(qty, 6),
                "avg_buy_price": round(pru, 4) if pru is not None and pru >= 0 else None,
                "last_price": round(price, 4) if price is not None and price > 0 else None,
            }
        )

    return {"positions": positions, "cash_balance": detected_cash}
