#!/usr/bin/env python3
"""
SEC Filing Monitor
==================
Checks SEC EDGAR for new 10-Q, 10-K, and 8-K filings from the coverage universe
and estimates each company's next quarterly report from its filing cadence.

Run:
    pip install requests
    export SEC_USER_AGENT="Your Name your@email.com"   # SEC asks clients to identify themselves
    python saas_sec_monitor.py               # all six companies, last 7 days
    python saas_sec_monitor.py --ticker NOW  # one company
    python saas_sec_monitor.py --days 14     # longer lookback

Uses the EDGAR submissions API (data.sec.gov). CIKs are shared with
saas_coverage_monitor.py so the two scripts can't drift apart.
"""

import argparse
from datetime import date, datetime, timedelta

import edgar
from saas_coverage_monitor import COVERAGE


def run_check(ticker=None, days=7):
    universe = [co for co in COVERAGE if not ticker or co["ticker"] == ticker.upper()]
    if not universe:
        raise SystemExit(f"{ticker} is not in the coverage universe: {', '.join(c['ticker'] for c in COVERAGE)}")
    cutoff = (date.today() - timedelta(days=days)).isoformat()

    lines = ["=" * 78, "SEC FILING MONITOR", f"Run {datetime.now():%Y-%m-%d %H:%M}   lookback {days} days", "=" * 78]
    found = 0
    for co in universe:
        new = [f for f in edgar.recent_filings(co["cik"]) if f["filed"] >= cutoff]
        found += len(new)
        n = edgar.next_report_estimate(co["cik"])
        lines += ["", f"{co['ticker']}  {co['name']}  (CIK {co['cik']})   next quarterly report est. {n['next_est']}"]
        if not new:
            lines.append("  no new 10-Q, 10-K, or 8-K filings")
        for f in new:
            lines.append(f"  {f['form']:<5} filed {f['filed']}  period {f['period'] or 'n/a':<10}  {f['url']}")

    lines += ["", f"{found} new filing(s). Next-report dates are estimates from the gap between past 10-Q/10-K filings.",
              "=" * 78]
    report = "\n".join(lines)
    print(report)
    fname = f"sec_filing_report_{datetime.now():%Y%m%d_%H%M}.txt"
    with open(fname, "w") as fh:
        fh.write(report)
    print(f"\nSaved {fname}")
    return found


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="SEC filing monitor for the SaaS coverage universe")
    p.add_argument("--ticker", default=None, help="check one ticker, e.g. --ticker HUBS")
    p.add_argument("--days", type=int, default=7, help="lookback window in days (default 7)")
    a = p.parse_args()
    run_check(a.ticker, a.days)
