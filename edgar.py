"""
Shared data layer for the coverage scripts: SEC EDGAR XBRL fundamentals and
Yahoo Finance prices. Free sources, no API keys.

SEC asks every client to identify itself. Set SEC_USER_AGENT to
"Your Name your@email.com" before running. The default below works for light use.
"""

import os
import time
from datetime import date, datetime, timedelta
from typing import Optional

import requests

SEC_HEADERS = {"User-Agent": os.environ.get("SEC_USER_AGENT", "finance-tools coverage script contact@example.com")}
YAHOO_HEADERS = {"User-Agent": "Mozilla/5.0"}

# Data older than this is flagged STALE. A 10-Q is due 40 to 45 days after
# quarter end, so a period end more than 92 + 45 days back means a newer
# filing should already exist.
STALE_FILING_DAYS = 137
STALE_NOTE_DAYS = 92          # hand-written notes (theses, retention metrics)

_cache: dict = {}


def _get_json(url: str, headers: dict, params: Optional[dict] = None) -> dict:
    key = (url, tuple(sorted((params or {}).items())))
    if key not in _cache:
        resp = requests.get(url, headers=headers, params=params, timeout=20)
        resp.raise_for_status()
        _cache[key] = resp.json()
        time.sleep(0.15)       # stay well under SEC's 10 requests/second
    return _cache[key]


def days_old(iso_date: str, today: Optional[date] = None) -> int:
    today = today or date.today()
    return (today - date.fromisoformat(iso_date)).days


# ─────────────────────────────────────────────────────────────
# PRICES (Yahoo chart API)
# ─────────────────────────────────────────────────────────────

def get_quote(symbol: str) -> dict:
    """Last price, one-day change, and 52-week range.

    The one-day change compares the last two daily closes in the series.
    chartPreviousClose is the close before the whole window, so with a
    5-day window it gives a five-day move, not a one-day move.
    """
    try:
        data = _get_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
                         YAHOO_HEADERS, {"interval": "1d", "range": "5d"})
        res = data["chart"]["result"][0]
        meta = res["meta"]
        closes = [c for c in res["indicators"]["quote"][0]["close"] if c is not None]
        price = meta.get("regularMarketPrice") or closes[-1]
        prev = closes[-2] if len(closes) >= 2 else None
        hi, lo = meta.get("fiftyTwoWeekHigh"), meta.get("fiftyTwoWeekLow")
        return {
            "price": price,
            "change_pct": (price / prev - 1) * 100 if prev else None,
            "52w_high": hi,
            "52w_low": lo,
            "from_high": (price / hi - 1) * 100 if hi else None,
            "as_of": datetime.fromtimestamp(meta["regularMarketTime"]).strftime("%Y-%m-%d %H:%M"),
        }
    except Exception as e:      # network or schema errors are shown in the report, not raised
        return {"error": str(e)}


# ─────────────────────────────────────────────────────────────
# FILINGS (EDGAR submissions API)
# ─────────────────────────────────────────────────────────────

def get_submissions(cik: int) -> dict:
    return _get_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", SEC_HEADERS)


def recent_filings(cik: int, forms=("10-Q", "10-K", "8-K")) -> list:
    r = get_submissions(cik)["filings"]["recent"]
    out = []
    for form, filed, acc, doc, period in zip(r["form"], r["filingDate"], r["accessionNumber"],
                                            r["primaryDocument"], r["reportDate"]):
        if form in forms:
            out.append({
                "form": form, "filed": filed, "period": period,
                "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}",
            })
    return out


def next_report_estimate(cik: int) -> dict:
    """Estimate the next quarterly report from the filing cadence.

    Next filing date is estimated as the last 10-Q or 10-K filing date plus the
    median gap between the last four periodic filings. These companies file
    the 10-Q within a day or two of the earnings release, so this lands close
    to the earnings date. It is an estimate. The company IR page has the real date.
    """
    periodic = [f for f in recent_filings(cik, ("10-Q", "10-K"))][:5]
    dates = [date.fromisoformat(f["filed"]) for f in periodic]
    gaps = sorted((a - b).days for a, b in zip(dates, dates[1:]))
    gap = gaps[len(gaps) // 2] if gaps else 91
    return {"last_form": periodic[0]["form"], "last_filed": periodic[0]["filed"],
            "last_period": periodic[0]["period"],
            "next_est": (dates[0] + timedelta(days=gap)).isoformat(), "gap_days": gap}


# ─────────────────────────────────────────────────────────────
# FUNDAMENTALS (EDGAR XBRL companyfacts)
# ─────────────────────────────────────────────────────────────

def get_facts(cik: int) -> dict:
    return _get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", SEC_HEADERS)


def _series(facts: dict, tag: str, unit: str = "USD") -> list:
    """All values for one us-gaap tag, deduplicated on (start, end), latest filing wins."""
    try:
        rows = facts["facts"]["us-gaap"][tag]["units"][unit]
    except KeyError:
        return []
    best = {}
    for r in rows:
        k = (r.get("start"), r["end"])
        if k not in best or r["filed"] > best[k]["filed"]:
            best[k] = r
    return list(best.values())


def _dur(r: dict) -> int:
    return (date.fromisoformat(r["end"]) - date.fromisoformat(r["start"])).days


def _pick_flow_tag(facts: dict, tags: list) -> list:
    """Of several candidate tags, use the one with the most recent data."""
    best = []
    for t in tags:
        s = [r for r in _series(facts, t) if r.get("start")]
        if s and (not best or max(r["end"] for r in s) > max(r["end"] for r in best)):
            best = s
    return best


def _ltm(series: list, end: str) -> Optional[float]:
    """Last-twelve-months value of a flow ending on `end`.

    10-Q cash flow figures are year to date, so LTM is built as
    last fiscal year + current YTD - prior-year YTD of the same length.
    """
    at_end = [r for r in series if r["end"] == end]
    if not at_end:
        return None
    ytd = max(at_end, key=_dur)
    if _dur(ytd) > 350:
        return ytd["val"]
    end_d = date.fromisoformat(end)
    prior = [r for r in series
             if abs((end_d - date.fromisoformat(r["end"])).days - 365) <= 7 and abs(_dur(r) - _dur(ytd)) <= 7]
    annual = [r for r in series
              if _dur(r) > 350 and date.fromisoformat(r["end"]) < end_d
              and (end_d - date.fromisoformat(r["end"])).days < 330]
    if not prior or not annual:
        return None
    return max(annual, key=lambda r: r["end"])["val"] + ytd["val"] - prior[0]["val"]


def _quarter(series: list, end: str) -> Optional[float]:
    """Three-month value ending on `end`. A 10-K has no Q4 figure, so Q4 = full year - nine-month YTD."""
    at_end = [r for r in series if r["end"] == end]
    q = [r for r in at_end if 80 <= _dur(r) <= 100]
    if q:
        return q[0]["val"]
    for longer in at_end:
        n = round(_dur(longer) / 91.3)
        shorter = [r for r in series if r.get("start") == longer["start"] and round(_dur(r) / 91.3) == n - 1]
        if n > 1 and shorter:
            return longer["val"] - shorter[0]["val"]
    return None


def _balance(facts: dict, tags: list, as_of: str) -> tuple:
    """Sum of balance-sheet tags reported exactly at `as_of`. Tags with no value that day count as zero."""
    total, used = 0.0, []
    for t in tags:
        vals = [r["val"] for r in _series(facts, t) if r["end"] == as_of and not r.get("start")]
        if vals:
            total += vals[0]
            used.append(f"{t}={vals[0] / 1e6:,.0f}M")
    return total, used


REVENUE_TAGS = ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues"]
GROSS_PROFIT_TAGS = ["GrossProfit"]
CFO_TAGS = ["NetCashProvidedByUsedInOperatingActivities"]
CAPEX_TAGS = ["PaymentsToAcquirePropertyPlantAndEquipment"]
CAP_SOFTWARE_TAGS = ["PaymentsToDevelopSoftware", "PaymentsForSoftware"]


def fundamentals(cik: int, cash_tags: list, debt_tags: list) -> dict:
    """LTM revenue, growth, margins, shares, cash, and debt from the latest 10-Q or 10-K."""
    facts = get_facts(cik)
    rev = _pick_flow_tag(facts, REVENUE_TAGS)
    end = max(r["end"] for r in rev)
    end_d = date.fromisoformat(end)
    prior_end = next((r["end"] for r in sorted(rev, key=lambda r: r["end"], reverse=True)
                      if abs((end_d - date.fromisoformat(r["end"])).days - 365) <= 7), None)

    ltm_rev = _ltm(rev, end)
    q_rev, q_rev_prior = _quarter(rev, end), _quarter(rev, prior_end) if prior_end else None
    gp = _pick_flow_tag(facts, GROSS_PROFIT_TAGS)
    cfo = _pick_flow_tag(facts, CFO_TAGS)
    capex = _pick_flow_tag(facts, CAPEX_TAGS)
    capsw = _pick_flow_tag(facts, CAP_SOFTWARE_TAGS)

    ltm_gp = _ltm(gp, end) if gp else None
    ltm_fcf = None
    if cfo and _ltm(cfo, end) is not None:
        # FCF = operating cash flow - capex - capitalized software
        ltm_fcf = _ltm(cfo, end) - sum(_ltm(s, end) or 0 for s in (capex, capsw) if s)

    shares = [r for r in _series(facts, "WeightedAverageNumberOfDilutedSharesOutstanding", "shares")
              if r["end"] == end and r.get("start") and _dur(r) < 100]
    cash, cash_used = _balance(facts, cash_tags, end)
    debt, debt_used = _balance(facts, debt_tags, end)
    form = next((r["form"] for r in rev if r["end"] == end), "")
    filed = max(r["filed"] for r in rev if r["end"] == end)

    return {
        "period_end": end, "form": form, "filed": filed,
        "ltm_rev": ltm_rev,
        "q_rev_growth": (q_rev / q_rev_prior - 1) * 100 if q_rev and q_rev_prior else None,
        "gross_margin": ltm_gp / ltm_rev * 100 if ltm_gp and ltm_rev else None,
        "fcf_margin": ltm_fcf / ltm_rev * 100 if ltm_fcf is not None and ltm_rev else None,
        "diluted_shares": shares[0]["val"] if shares else None,
        "cash": cash, "debt": debt,
        "cash_tags": cash_used, "debt_tags": debt_used,
    }
