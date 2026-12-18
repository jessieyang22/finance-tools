#!/usr/bin/env python3
"""
SaaS Coverage Monitor
=====================
Six-company SaaS coverage universe: HUBS, CRM, NOW, DDOG, SNOW, ADBE.

What is live and what is not:
  * Price, day change, 52-week range       Yahoo Finance chart API, every run
  * LTM revenue, growth, margins, shares,
    cash, debt                             SEC EDGAR XBRL, latest 10-Q or 10-K, every run
  * EV / LTM revenue, EV / NTM revenue     computed from the two above, every run
  * Retention metrics, theses              written by hand, each with an as_of date

Anything with a period end or as_of date older than a quarter prints a STALE banner.

Run:
    pip install requests
    export SEC_USER_AGENT="Your Name your@email.com"   # SEC asks clients to identify themselves
    python saas_coverage_monitor.py
"""

from datetime import date, datetime

import edgar

# ─────────────────────────────────────────────────────────────
# COVERAGE UNIVERSE
# cash_tags / debt_tags: the XBRL balance-sheet tags that make up cash and
# debt for EV. Companies tag these differently, so each one is listed and
# the values used are printed in the report.
#
# retention: hand-entered from earnings releases. NRR (net revenue retention)
# and a renewal rate measure different things, so `kind` keeps them apart and
# only NRR goes into the universe average.
# ─────────────────────────────────────────────────────────────

THESIS_AS_OF = "2026-04-01"

COVERAGE = [
    {
        "ticker": "HUBS", "name": "HubSpot", "cik": 1404655,
        "cash_tags": ["CashAndCashEquivalentsAtCarryingValue", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
        "debt_tags": ["ConvertibleNotesPayableCurrent", "ConvertibleLongTermNotesPayable"],
        "retention": {"kind": "NRR", "value": 105, "period": "2025-12-31"},
        "view": "BUY", "conviction": 4,
        "thesis": "AI-native CRM leader in SMB upgrade cycle. Breeze AI agents embedded platform-wide. "
                  "Key Q1 question: does RPO inflect as usage-based pricing ramps?",
        "bull": "289K customers, Breeze AI shipping, FY26 guide $3.69-3.70B (+18%)",
        "bear": "NRR drifted 110% to 105%. Salesforce Agentforce competition intensifying",
    },
    {
        "ticker": "CRM", "name": "Salesforce", "cik": 1108524,
        "cash_tags": ["CashAndCashEquivalentsAtCarryingValue", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
        "debt_tags": ["LongTermDebt", "LongTermDebtCurrent"],
        "retention": {"kind": "not disclosed", "value": None, "period": None,
                      "note": "Salesforce reports revenue attrition, not NRR"},
        "view": "HOLD", "conviction": 2,
        "thesis": "Agentforce is credible: $900M+ pipeline, 5K+ deals. Bull case requires "
                  "consumption revenue to show up in FY26 numbers.",
        "bull": "Agentforce + Data Cloud flywheel. FCF margin 33% = exceptional cash at scale",
        "bear": "Only 9% growth on $37.9B base. Agentforce revenue not yet in reported metrics",
    },
    {
        "ticker": "NOW", "name": "ServiceNow", "cik": 1373715,
        "cash_tags": ["CashAndCashEquivalentsAtCarryingValue", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
        "debt_tags": ["LongTermDebt", "CommercialPaper"],
        "retention": {"kind": "renewal rate", "value": 99, "period": "2025-12-31"},
        "view": "BUY", "conviction": 4,
        "thesis": "Best enterprise AI monetization in SaaS. Now Assist 150%+ QoQ. "
                  "cRPO $10.3B gives unmatched forward revenue visibility.",
        "bull": "Now Assist ACV growing 150%+ QoQ, cRPO $10.3B, 99% renewal rate",
        "bear": "Multiple expensive at 13x. Any growth decel compresses hard",
    },
    {
        "ticker": "DDOG", "name": "Datadog", "cik": 1561550,
        "cash_tags": ["CashAndCashEquivalentsAtCarryingValue", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
        "debt_tags": ["ConvertibleNotesPayableCurrent", "ConvertibleLongTermNotesPayable"],
        "retention": {"kind": "NRR", "value": 120, "period": "2025-12-31"},
        "view": "BUY", "conviction": 3,
        "thesis": "Picks-and-shovels on AI infrastructure. Every AI workload needs "
                  "monitoring, and Datadog dominates that layer. NRR 120% = strongest expansion engine.",
        "bull": "NRR 120%, AI Observability = new TAM, 26% growth accelerating with AI infra spend",
        "bear": "Hyperscalers might build in-house observability. LLM cost optimization risk",
    },
    {
        "ticker": "SNOW", "name": "Snowflake", "cik": 1640147,
        "cash_tags": ["CashAndCashEquivalentsAtCarryingValue", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
        "debt_tags": ["ConvertibleDebtCurrent", "ConvertibleDebtNoncurrent"],
        "retention": {"kind": "NRR", "value": 131, "period": "2026-01-31"},
        "view": "WATCH", "conviction": 2,
        "thesis": "Best NRR (131%) and fastest growth (29%) in the universe, but CEO transition "
                  "risk and Apache Iceberg interoperability might erode the proprietary moat.",
        "bull": "NRR 131%. Cortex AI + Snowpark moving up the value chain",
        "bear": "CEO transition. Iceberg reduces lock-in. Lowest gross margin (70%) in universe",
    },
    {
        "ticker": "ADBE", "name": "Adobe", "cik": 796343,
        "cash_tags": ["CashCashEquivalentsAndShortTermInvestments"],
        "debt_tags": ["LongTermDebt", "DebtCurrent"],
        "retention": {"kind": "not disclosed", "value": None, "period": None,
                      "note": "Adobe does not report NRR"},
        "view": "HOLD", "conviction": 2,
        "thesis": "The paradox: best FCF margin (43%) and gross margin (88%) in the universe, "
                  "but faces structural risk from AI image generation commoditizing creative work.",
        "bull": "FCF 43%, Firefly 16B+ images, AI-influenced ARR >$5B, gross margin 88%",
        "bear": "Midjourney/DALL-E commoditizing from below. Figma blocked. Only 11% growth",
    },
]


def fmt_pct(x, signed=False, nd=1):
    if x is None:
        return "n/a"
    return f"{x:+.{nd}f}%" if signed else f"{x:.{nd}f}%"


def run():
    today = date.today()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    W = 96
    line = "-" * W
    rows = ["=" * W, "SAAS COVERAGE MONITOR   HUBS / CRM / NOW / DDOG / SNOW / ADBE",
            f"Generated {now_str}", "=" * W]
    stale = []

    data = {}
    for co in COVERAGE:
        t = co["ticker"]
        q = edgar.get_quote(t)
        try:
            f = edgar.fundamentals(co["cik"], co["cash_tags"], co["debt_tags"])
        except Exception as e:
            f = {"error": str(e)}
        try:
            n = edgar.next_report_estimate(co["cik"])
        except Exception as e:
            n = {"error": str(e)}
        data[t] = (q, f, n)
        if "period_end" in f and edgar.days_old(f["period_end"]) > edgar.STALE_FILING_DAYS:
            stale.append(f"{t} fundamentals: period ended {f['period_end']}, a newer 10-Q should exist")
        r = co["retention"]
        if r["period"] and edgar.days_old(r["period"]) > edgar.STALE_NOTE_DAYS:
            stale.append(f"{t} {r['kind']} {r['value']}%: hand-entered for period ending {r['period']}")
    if edgar.days_old(THESIS_AS_OF) > edgar.STALE_NOTE_DAYS:
        stale.append(f"Theses and views: written {THESIS_AS_OF}, {edgar.days_old(THESIS_AS_OF)} days ago")

    if stale:
        rows += ["", "!" * W, " STALE: these inputs are more than a quarter old. Update them before using the report.", "!" * W]
        rows += [f"  * {s}" for s in stale]

    # 1. Prices
    rows += ["", line, " PRICES   Yahoo Finance, day change = last close vs prior close", line,
             f"  {'TICKER':<7}{'NAME':<12}{'PRICE':>10}{'DAY':>9}{'52W LOW':>10}{'52W HIGH':>10}{'FROM HIGH':>11}  VIEW"]
    for co in COVERAGE:
        q = data[co["ticker"]][0]
        if "error" in q:
            rows.append(f"  {co['ticker']:<7}{co['name']:<12}  price unavailable: {q['error']}")
            continue
        rows.append(f"  {co['ticker']:<7}{co['name']:<12}{q['price']:>10,.2f}{fmt_pct(q['change_pct'], True, 2):>9}"
                    f"{q['52w_low']:>10,.0f}{q['52w_high']:>10,.0f}{fmt_pct(q['from_high'], True):>11}  {co['view']}")

    # 2. Fundamentals + live valuation
    rows += ["", line,
             " FUNDAMENTALS AND VALUATION   SEC XBRL from each company's latest 10-Q or 10-K, priced live", line,
             f"  {'TICKER':<7}{'PERIOD END':<12}{'LTM REV':>9}{'Q YOY':>8}{'GM':>7}{'FCF %':>7}{'R40':>5}"
             f"{'EV $B':>8}{'EV/LTM':>8}{'EV/NTM*':>9}  RETENTION"]
    vals = {}
    for co in COVERAGE:
        t = co["ticker"]
        q, f, _ = data[t]
        r = co["retention"]
        ret = f"{r['kind']} {r['value']}%" if r["value"] else f"{r['kind']}"
        if "error" in f:
            rows.append(f"  {t:<7}EDGAR unavailable: {f['error']}")
            continue
        ev = None
        if "price" in q and f["diluted_shares"]:
            ev = q["price"] * f["diluted_shares"] + f["debt"] - f["cash"]
        ntm = f["ltm_rev"] * (1 + f["q_rev_growth"] / 100) if f["q_rev_growth"] is not None else None
        r40 = (f["q_rev_growth"] or 0) + (f["fcf_margin"] or 0)
        vals[t] = {"ev_ltm": ev / f["ltm_rev"] if ev else None, "ev_ntm": ev / ntm if ev and ntm else None, **f, "r40": r40}
        rows.append(
            f"  {t:<7}{f['period_end']:<12}{f['ltm_rev'] / 1e9:>8.2f}B{fmt_pct(f['q_rev_growth']):>8}"
            f"{fmt_pct(f['gross_margin'], nd=0):>7}{fmt_pct(f['fcf_margin'], nd=0):>7}{r40:>5.0f}"
            f"{(ev or 0) / 1e9:>8.1f}{vals[t]['ev_ltm'] or 0:>7.1f}x{vals[t]['ev_ntm'] or 0:>8.1f}x  {ret}")
    rows += [
        "",
        "  Q YOY   latest quarter revenue vs the same quarter a year earlier",
        "  FCF %   LTM operating cash flow minus capex and capitalized software, over LTM revenue",
        "  R40     Rule of 40 = Q YOY growth + FCF margin",
        "  EV      live price x diluted weighted shares (latest quarter) + debt - cash and current investments",
        "  NTM*    estimated as LTM revenue x (1 + Q YOY). A growth extrapolation, not consensus or guidance",
        "",
        "  Balance-sheet tags used for EV:",
    ]
    for t, v in vals.items():
        rows.append(f"    {t:<5} cash: {', '.join(v['cash_tags']) or 'none'}   debt: {', '.join(v['debt_tags']) or 'none reported'}")

    # 3. Universe averages
    nrr = [co["retention"]["value"] for co in COVERAGE if co["retention"]["kind"] == "NRR"]
    v = list(vals.values())
    avg = lambda k: sum(x[k] for x in v if x[k] is not None) / max(1, sum(1 for x in v if x[k] is not None))
    rows += ["", line, " UNIVERSE AVERAGES (simple, equal-weighted)", line,
             f"  Q YOY revenue growth  {avg('q_rev_growth'):.1f}%",
             f"  Gross margin          {avg('gross_margin'):.0f}%",
             f"  FCF margin            {avg('fcf_margin'):.1f}%",
             f"  EV / LTM revenue      {avg('ev_ltm'):.1f}x",
             f"  Rule of 40            {avg('r40'):.0f}",
             f"  NRR                   {sum(nrr) / len(nrr):.0f}%  (NRR reporters only: "
             f"{', '.join(co['ticker'] for co in COVERAGE if co['retention']['kind'] == 'NRR')}. "
             "ServiceNow's renewal rate is a different metric and is left out)"]

    # 4. Thesis tracker
    rows += ["", line, f" THESIS TRACKER   written {THESIS_AS_OF}, figures in the text are as of then", line]
    for co in COVERAGE:
        rows += ["", f"  {co['ticker']} {co['name']}  [{co['view']}]  conviction {co['conviction']}/5",
                 f"    Thesis  {co['thesis']}", f"    Bull    {co['bull']}", f"    Bear    {co['bear']}"]

    # 5. Reporting calendar from filing cadence
    rows += ["", line, " NEXT REPORTS   estimated from EDGAR filing cadence, confirm on the IR page", line,
             f"  {'TICKER':<7}{'LAST FILING':<22}{'PERIOD':<12}{'NEXT (EST.)':<13}"]
    for co in COVERAGE:
        n = data[co["ticker"]][2]
        if "error" in n:
            rows.append(f"  {co['ticker']:<7}unavailable: {n['error']}")
            continue
        flag = "  (estimate passed, filing due any day)" if date.fromisoformat(n["next_est"]) < today else ""
        rows.append(f"  {co['ticker']:<7}{n['last_form'] + ' ' + n['last_filed']:<22}{n['last_period']:<12}{n['next_est']:<13}{flag}")

    rows += ["", "=" * W, "Sources: Yahoo Finance chart API (prices), SEC EDGAR companyfacts and submissions APIs (fundamentals, filings).",
             "=" * W]
    report = "\n".join(rows)
    print(report)
    fname = f"saas_report_{datetime.now().strftime('%Y%m%d_%H%M')}.txt"
    with open(fname, "w") as fh:
        fh.write(report)
    print(f"\nSaved {fname}")
    return report


if __name__ == "__main__":
    run()
