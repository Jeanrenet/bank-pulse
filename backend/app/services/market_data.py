"""Read-only live market data service for PEA/CTO securities (Yahoo Finance + Euronext fallback)."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.models import WealthAsset, WealthPosition, utcnow

logger = logging.getLogger(__name__)

_HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json,text/plain,*/*",
}

# Built-in instant directory for the most popular French PEA ETFs & equities (ISIN -> symbol, name)
KNOWN_PEA_SECURITIES: dict[str, dict[str, str]] = {
    "LU1681043599": {"symbol": "CW8.PA", "name": "Amundi MSCI World UCITS ETF (CW8)", "currency": "EUR"},
    "IE0002XZSHO1": {"symbol": "WPEA.PA", "name": "iShares MSCI World Swap PEA UCITS ETF (WPEA)", "currency": "EUR"},
    "FR001400U5Q4": {"symbol": "DCAM.PA", "name": "Amundi PEA Monde MSCI World UCITS ETF (DCAM)", "currency": "EUR"},
    "FR0011869353": {"symbol": "EWLD.PA", "name": "Amundi PEA MSCI World UCITS ETF (EWLD)", "currency": "EUR"},
    "FR0011550185": {"symbol": "ESE.PA", "name": "BNP Paribas Easy S&P 500 UCITS ETF (ESE)", "currency": "EUR"},
    "FR0013412285": {"symbol": "PE500.PA", "name": "Amundi PEA S&P 500 UCITS ETF (PE500)", "currency": "EUR"},
    "FR0011871110": {"symbol": "PUST.PA", "name": "Amundi PEA Nasdaq-100 UCITS ETF (PUST)", "currency": "EUR"},
    "FR0013412020": {"symbol": "PAEEM.PA", "name": "Amundi PEA MSCI Emerging Markets (PAEEM)", "currency": "EUR"},
    "FR0011550177": {"symbol": "ETZ.PA", "name": "BNP Paribas Easy STOXX Europe 600 (ETZ)", "currency": "EUR"},
    "FR0007052782": {"symbol": "CAC.PA", "name": "Amundi CAC 40 UCITS ETF (CAC)", "currency": "EUR"},
    "FR0000120073": {"symbol": "AI.PA", "name": "Air Liquide", "currency": "EUR"},
    "FR0000121014": {"symbol": "MC.PA", "name": "LVMH", "currency": "EUR"},
    "FR0000120271": {"symbol": "TTE.PA", "name": "TotalEnergies", "currency": "EUR"},
    "FR0000121972": {"symbol": "SU.PA", "name": "Schneider Electric", "currency": "EUR"},
    "FR0000120578": {"symbol": "SAN.PA", "name": "Sanofi", "currency": "EUR"},
    "FR0000120321": {"symbol": "OR.PA", "name": "L'Oréal", "currency": "EUR"},
    "FR0000052292": {"symbol": "RMS.PA", "name": "Hermès International", "currency": "EUR"},
    "FR0000131104": {"symbol": "BNP.PA", "name": "BNP Paribas", "currency": "EUR"},
    "NL0000235190": {"symbol": "AIR.PA", "name": "Airbus", "currency": "EUR"},
    "FR0000073272": {"symbol": "SAF.PA", "name": "Safran", "currency": "EUR"},
    "FR0000120628": {"symbol": "CS.PA", "name": "AXA", "currency": "EUR"},
    "FR0000125486": {"symbol": "DG.PA", "name": "Vinci", "currency": "EUR"},
}

ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")


def is_valid_isin(value: str) -> bool:
    return bool(ISIN_RE.match((value or "").strip().upper()))


def _rank_yahoo_quote(quote: dict[str, Any]) -> int:
    """Prefer Euronext Paris (.PA / EPA) EUR equities and ETFs for French PEA investors."""
    sym = str(quote.get("symbol") or "").upper()
    exch = str(quote.get("exchange") or "").upper()
    qtype = str(quote.get("quoteType") or "").upper()
    score = 100
    if sym.endswith(".PA") or exch in ("PAR", "EPA"):
        score -= 50
    elif any(sym.endswith(suf) for suf in (".AS", ".BR", ".DE", ".MI", ".LS")):
        score -= 25
    if qtype in ("ETF", "EQUITY"):
        score -= 15
    return score


async def search_securities(query: str) -> list[dict[str, Any]]:
    """Search securities by ISIN, ticker, or name using built-in PEA catalog + Yahoo Finance."""
    q = (query or "").strip()
    if not q:
        return [
            {
                "symbol": info["symbol"],
                "isin": isin,
                "name": info["name"],
                "exchange": "EPA",
                "quote_type": "ETF" if "ETF" in info["name"] else "EQUITY",
                "currency": info["currency"],
            }
            for isin, info in list(KNOWN_PEA_SECURITIES.items())[:10]
        ]

    q_upper = q.upper()
    results: list[dict[str, Any]] = []
    seen_symbols: set[str] = set()

    # 1. Check built-in PEA directory first (instant match for CW8, WPEA, ESE, etc.)
    for isin, info in KNOWN_PEA_SECURITIES.items():
        if (
            q_upper == isin
            or q_upper in info["symbol"].upper()
            or q.lower() in info["name"].lower()
        ):
            results.append(
                {
                    "symbol": info["symbol"],
                    "isin": isin,
                    "name": info["name"],
                    "exchange": "EPA",
                    "quote_type": "ETF" if "ETF" in info["name"] else "EQUITY",
                    "currency": info["currency"],
                }
            )
            seen_symbols.add(info["symbol"].upper())

    # 2. Query Yahoo Finance Search API
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        url = f"https://{host}/v1/finance/search"
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(10.0), headers=_HTTP_HEADERS) as client:
                resp = await client.get(
                    url,
                    params={"q": q, "quotesCount": 10, "newsCount": 0, "enableFuzzyQuery": "false"},
                )
            if resp.status_code == 200:
                payload = resp.json()
                quotes = payload.get("quotes") or []
                quotes_sorted = sorted(quotes, key=_rank_yahoo_quote)
                for item in quotes_sorted:
                    sym = str(item.get("symbol") or "").strip()
                    if not sym or sym.upper() in seen_symbols:
                        continue
                    qtype = str(item.get("quoteType") or "").upper()
                    if qtype not in ("ETF", "EQUITY", "MUTUALFUND", "INDEX", ""):
                        continue
                    name = str(item.get("shortname") or item.get("longname") or sym).strip()
                    results.append(
                        {
                            "symbol": sym,
                            "isin": q_upper if is_valid_isin(q_upper) else "",
                            "name": name,
                            "exchange": str(item.get("exchDisp") or item.get("exchange") or ""),
                            "quote_type": qtype or "EQUITY",
                            "currency": "EUR" if sym.endswith((".PA", ".AS", ".BR", ".DE", ".MI")) else "",
                        }
                    )
                    seen_symbols.add(sym.upper())
                break
        except Exception as exc:
            logger.debug("Yahoo Finance search failed on %s: %s", host, exc)

    return results[:12]


async def resolve_symbol(isin: str = "", symbol: str = "", name: str = "") -> tuple[str, str]:
    """Resolve the best Yahoo Finance ticker symbol from an ISIN, ticker, or name."""
    sym_clean = (symbol or "").strip().upper()
    isin_clean = (isin or "").strip().upper()

    if isin_clean in KNOWN_PEA_SECURITIES:
        info = KNOWN_PEA_SECURITIES[isin_clean]
        return info["symbol"], name or info["name"]

    if sym_clean:
        # Check if user entered shorthand like "CW8" or "WPEA" without ".PA"
        for known in KNOWN_PEA_SECURITIES.values():
            if known["symbol"].upper() in (sym_clean, f"{sym_clean}.PA"):
                return known["symbol"], name or known["name"]
        if "." in sym_clean:
            return sym_clean, name or sym_clean

    # Search Yahoo Finance by ISIN first, then ticker, then name
    for query in (isin_clean, sym_clean, (name or "").strip()):
        if not query:
            continue
        matches = await search_securities(query)
        if matches:
            best = matches[0]
            return best["symbol"], name or best["name"]

    # Fallback: if ticker looks like Euronext Paris mnemonic, try .PA
    if sym_clean and "." not in sym_clean and len(sym_clean) <= 6:
        return f"{sym_clean}.PA", name or sym_clean

    return sym_clean, name or isin_clean or sym_clean


async def _fetch_euronext_fallback_price(isin: str) -> float | None:
    """Fallback quote fetch from Euronext Paris public quote widget when Yahoo is unavailable."""
    if not is_valid_isin(isin):
        return None
    url = f"https://live.euronext.com/en/ajax/getDetailedQuote/{isin.upper()}-XPAR"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0), headers=_HTTP_HEADERS) as client:
            resp = await client.get(url)
        if resp.status_code != 200:
            return None
        match = re.search(r'id="header-instrument-price"[^>]*>\s*([0-9.,\s]+)\s*<', resp.text)
        if match:
            raw = match.group(1).replace(" ", "").replace(",", ".")
            return round(float(raw), 4)
    except Exception as exc:
        logger.debug("Euronext fallback failed for %s: %s", isin, exc)
    return None


async def fetch_quote_and_history(symbol: str, isin: str = "") -> dict[str, Any] | None:
    """
    Fetch live unit price + 6-month month-end closing prices for a Yahoo Finance symbol.
    Returns {"last_price": float, "currency": str, "name": str | None, "monthly_prices": {YYYY-MM: float}}
    or None if unavailable.
    """
    sym = (symbol or "").strip()
    if sym:
        for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
            url = f"https://{host}/v8/finance/chart/{sym}"
            try:
                async with httpx.AsyncClient(timeout=httpx.Timeout(12.0), headers=_HTTP_HEADERS) as client:
                    resp = await client.get(url, params={"range": "6mo", "interval": "1d"})
                if resp.status_code != 200:
                    continue

                payload = resp.json()
                result_list = (payload.get("chart") or {}).get("result") or []
                if not result_list:
                    continue
                chart = result_list[0]
                meta = chart.get("meta") or {}
                timestamps = chart.get("timestamp") or []
                closes = (((chart.get("indicators") or {}).get("quote") or [{}])[0]).get("close") or []

                monthly_prices: dict[str, float] = {}
                last_close: float | None = None
                for ts, close in zip(timestamps, closes):
                    if close is None:
                        continue
                    try:
                        val = round(float(close), 4)
                    except (TypeError, ValueError):
                        continue
                    dt = datetime.fromtimestamp(int(ts), tz=timezone.utc)
                    month_key = dt.strftime("%Y-%m")
                    monthly_prices[month_key] = val
                    last_close = val

                raw_market = meta.get("regularMarketPrice")
                last_price = round(float(raw_market), 4) if raw_market is not None else last_close
                if last_price is None:
                    continue

                current_month = datetime.now(timezone.utc).strftime("%Y-%m")
                monthly_prices[current_month] = last_price

                return {
                    "last_price": last_price,
                    "currency": str(meta.get("currency") or "EUR").upper(),
                    "name": meta.get("shortName") or meta.get("longName"),
                    "monthly_prices": monthly_prices,
                }
            except Exception as exc:
                logger.debug("Yahoo Finance chart failed for %s on %s: %s", sym, host, exc)

    # Euronext fallback if ISIN is available
    euronext_price = await _fetch_euronext_fallback_price(isin)
    if euronext_price is not None:
        current_month = datetime.now(timezone.utc).strftime("%Y-%m")
        return {
            "last_price": euronext_price,
            "currency": "EUR",
            "name": None,
            "monthly_prices": {current_month: euronext_price},
        }

    return None


def recalculate_asset_from_positions(db: Session, asset: WealthAsset) -> None:
    """Recompute WealthAsset current_value & invested_amount whenever it holds positions."""
    positions = db.query(WealthPosition).filter(WealthPosition.asset_id == asset.id).all()
    if not positions:
        return

    total_market = float(asset.cash_balance or 0.0)
    total_cost = float(asset.cash_balance or 0.0)
    has_cost_basis = False

    for pos in positions:
        unit_price = pos.last_price if pos.last_price is not None else (pos.avg_buy_price or 0.0)
        total_market += pos.quantity * unit_price
        if pos.avg_buy_price is not None and pos.avg_buy_price > 0:
            total_cost += pos.quantity * pos.avg_buy_price
            has_cost_basis = True

    asset.current_value = round(total_market, 2)
    if has_cost_basis:
        asset.invested_amount = round(total_cost, 2)
    asset.updated_at = utcnow()


async def refresh_asset_positions(db: Session, asset: WealthAsset) -> tuple[int, int]:
    """
    Fetch fresh market prices and 6-month histories for all positions in an asset.
    Returns (updated_count, total_positions).
    """
    positions = db.query(WealthPosition).filter(WealthPosition.asset_id == asset.id).all()
    if not positions:
        return 0, 0

    updated = 0
    for pos in positions:
        if not pos.symbol:
            resolved_sym, resolved_name = await resolve_symbol(pos.isin, pos.symbol, pos.name)
            if resolved_sym:
                pos.symbol = resolved_sym
            if not pos.name and resolved_name:
                pos.name = resolved_name

        quote = await fetch_quote_and_history(pos.symbol, pos.isin)
        if quote:
            pos.last_price = quote["last_price"]
            pos.currency = quote["currency"] or pos.currency
            pos.price_updated_at = utcnow()
            # Merge with any previously cached monthly prices
            try:
                existing_hist = json.loads(pos.monthly_prices_json or "{}")
            except json.JSONDecodeError:
                existing_hist = {}
            existing_hist.update(quote["monthly_prices"])
            pos.monthly_prices_json = json.dumps(existing_hist)
            updated += 1

    recalculate_asset_from_positions(db, asset)
    db.commit()
    return updated, len(positions)


async def refresh_all_wealth_assets(db: Session) -> dict[str, int]:
    """Refresh live market quotes across all PEA/investment assets that have positions."""
    assets = db.query(WealthAsset).all()
    total_updated = 0
    total_positions = 0
    assets_refreshed = 0

    for asset in assets:
        upd, cnt = await refresh_asset_positions(db, asset)
        if cnt > 0:
            assets_refreshed += 1
            total_updated += upd
            total_positions += cnt

    if assets_refreshed > 0:
        from app.routers.wealth import record_wealth_snapshot
        record_wealth_snapshot(db)

    return {
        "assets_refreshed": assets_refreshed,
        "positions_updated": total_updated,
        "positions_total": total_positions,
    }
