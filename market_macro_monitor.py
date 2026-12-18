#!/usr/bin/env python3
"""
Market and Macro Monitor
========================
Weekly snapshot from free public sources, no API keys:
  * Equity indices, VIX, and the software ETF (IGV)    Yahoo Finance chart API
  * Coverage universe prices                           Yahoo Finance chart API
  * 10Y and 2Y Treasury yields                         U.S. Treasury daily par yield curve CSV
  * Effective fed funds rate                           FRED CSV download
  * Next report dates for the coverage universe        estimated from SEC EDGAR filing cadence

Every number prints with the date it is from. Nothing in the report is typed in by hand.

Run:
    pip install requests
    python market_macro_monitor.py
"""

import csv
import io
from datetime import datetime

import requests

import edgar
from saas_coverage_monitor import COVERAGE

INDICES = {
    "S&P 500": "^GSPC",
    "Nasdaq 100": "^NDX",
    "Russell 2000": "^RUT",
    "Dow Jones": "^DJI",
    "VIX": "^VIX",
    "IGV (software ETF)": "IGV",
}

TREASURY_CSV = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
                "daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&_format=csv")


def get_treasury_curve():
    """Latest daily par yields from Treasury. Falls back to last year's file in early January."""
    for year in (datetime.now().year, datetime.now().year - 1):
        try:
            resp = requests.get(TREASURY_CSV.format(year=year), headers=edgar.YAHOO_HEADERS, timeout=30)
            resp.raise_for_status()
            rows = list(csv.DictReader(io.StringIO(resp.text)))
            if rows:
                return rows[0]           # newest first
        except Exception:
            continue
    return None


def get_fred(series_id: str):
    """Latest non-missing observation and its date from FRED's public CSV."""
    try:
        resp = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv",
                            params={"id": series_id}, headers=edgar.YAHOO_HEADERS, timeout=45)
        resp.raise_for_status()
        rows = [r for r in csv.reader(io.StringIO(resp.text))][1:]
        for d, v in reversed(rows):
            if v not in (".", ""):
                return float(v), d
    except Exception:
        pass
    return None, None


def run_monitor():
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    W = 80
    lines = ["=" * W, "MARKET AND MACRO MONITOR", f"Generated {now_str}", "=" * W]

    def quote_line(label, symbol):
        q = edgar.get_quote(symbol)
        if "error" in q:
            return f"  {label:<22}{symbol:<7}  unavailable: {q['error']}"
        chg = f"{q['change_pct']:+.2f}%" if q["change_pct"] is not None else "n/a"
        hi = f"{q['from_high']:+.1f}% from 52w high" if q["from_high"] is not None else ""
        return f"  {label:<22}{symbol:<7}{q['price']:>11,.2f}{chg:>9}   {hi}   ({q['as_of']})"

    lines += ["", "-- INDICES   Yahoo Finance, day change = last close vs prior close " + "-" * 12]
    lines += [quote_line(n, s) for n, s in INDICES.items()]

    lines += ["", "-- COVERAGE UNIVERSE " + "-" * (W - 21)]
    lines += [quote_line(co["name"], co["ticker"]) for co in COVERAGE]

    lines += ["", "-- RATES   U.S. Treasury par yield curve, FRED " + "-" * 33]
    curve = get_treasury_curve()
    if curve:
        y10, y2 = float(curve["10 Yr"]), float(curve["2 Yr"])
        lines.append(f"  10Y Treasury                    {y10:>7.2f}%   (Treasury, {curve['Date']})")
        lines.append(f"  2Y Treasury                     {y2:>7.2f}%   (Treasury, {curve['Date']})")
        spread = y10 - y2
        shape = "inverted" if spread < 0 else "flat" if spread < 0.25 else "upward sloping"
        lines.append(f"  10Y minus 2Y                    {spread:>+7.2f}%   curve is {shape}")
    else:
        lines.append("  Treasury curve unavailable")
    ff, ff_date = get_fred("FEDFUNDS")
    lines.append(f"  Fed funds, effective (monthly)  {(f'{ff:.2f}%' if ff is not None else 'n/a'):>8}   (FRED FEDFUNDS, {ff_date})")

    lines += ["", "-- NEXT COVERAGE REPORTS   estimated from EDGAR filing cadence " + "-" * 15]
    for co in COVERAGE:
        try:
            n = edgar.next_report_estimate(co["cik"])
            lines.append(f"  {co['ticker']:<6}last {n['last_form']} filed {n['last_filed']}   next est. {n['next_est']}")
        except Exception as e:
            lines.append(f"  {co['ticker']:<6}unavailable: {e}")

    lines += ["", "For FOMC dates see federalreserve.gov/monetarypolicy/fomccalendars.htm",
              "For data release dates see bls.gov/schedule/news_release", "=" * W]

    report = "\n".join(lines)
    print(report)
    fname = f"macro_report_{datetime.now().strftime('%Y%m%d_%H%M')}.txt"
    with open(fname, "w") as f:
        f.write(report)
    print(f"\nSaved {fname}")
    return report


if __name__ == "__main__":
    run_monitor()
