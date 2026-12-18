# finance-tools

## Quantitative pricing and risk projects

New projects with archived real data, reproducible reports, and numerical validation.

- [Options pricing and hedge sensitivities](strats/reports/options-pricing/README.md) uses real Cboe SPXW quotes for implied volatility, Greeks, smile validation, and local hedge sizing.
- [Treasury curve and bond risk](strats/reports/treasury-risk/README.md) uses official rate history and actual Treasury notes for valuation, DV01, key-rate risk, and historical-shock repricing.

[Run both projects and inspect methodology](strats/README.md). They are self-contained under `strats/`. The SaaS scripts below are separate and share nothing with them.

---

## SaaS coverage scripts

Three scripts that track a six-company SaaS universe (HUBS, CRM, NOW, DDOG, SNOW, ADBE) from free public sources. No API keys. They share one data layer, [`edgar.py`](edgar.py).

```bash
pip install requests
export SEC_USER_AGENT="Your Name your@email.com"   # SEC asks every client to identify itself
python saas_coverage_monitor.py
python saas_sec_monitor.py --days 14
python market_macro_monitor.py
```

### What is live and what is typed in

| Field | Source | How fresh |
|---|---|---|
| Price, day change, 52-week range | Yahoo Finance chart API | every run |
| LTM revenue, quarterly YoY growth, gross margin, FCF margin | SEC XBRL companyfacts, latest 10-Q or 10-K | every run, dated by period end |
| Diluted shares, cash, debt | SEC XBRL, same filing | every run |
| EV / LTM revenue, EV / NTM revenue | computed from the two rows above | every run |
| Retention metric (NRR or renewal rate) | typed in from earnings releases | has an `as_of` period |
| Thesis, bull, bear, view | written by me | has an `as_of` date |

Anything typed in carries a date. If a period end is more than a quarter old, the report opens with a STALE banner listing each stale input. On 2026-12-18 the banner flags the retention metrics (periods ending Dec 2025 and Jan 2026) and the theses (written 2026-04-01).

### What changed in December 2026, and why

The April version had fundamentals and multiples typed in from Q4 2025 releases next to live prices. By December that meant a live HubSpot price 60% below its 52-week high sitting next to an April multiple of 9.0x EV/NTM revenue. Repriced live on 2026-12-18 from the September 10-Q, HubSpot is at 1.9x EV/LTM and 1.6x EV/NTM.

| Fix | Before | After |
|---|---|---|
| Fundamentals | hardcoded from Q4 2025 | pulled from each company's latest 10-Q or 10-K on every run |
| EV / NTM revenue | typed in (HUBS 9.0x) | live price x diluted shares + debt - cash, over NTM revenue |
| Day change | `chartPreviousClose` with a 5-day window, which is the close before the window, so it was a five-day move | last daily close vs the one before it |
| ServiceNow retention | 99% renewal rate averaged with Datadog's 120% NRR | labeled by kind, and only NRR goes into the average. Salesforce and Adobe don't report NRR, so they show "not disclosed" instead of a number |
| Earnings calendar | Q1 2026 dates typed in | estimated from each company's 10-Q/10-K filing cadence |
| SEC monitor | Datadog under CIK 1659166, which is not Datadog | CIK 1561550, shared with the coverage monitor so they can't drift |

NTM revenue is an estimate, LTM revenue x (1 + latest quarter YoY growth). It is a growth extrapolation, not consensus or guidance, and the report says so. Consensus isn't available free.

### Validation

- Each company's cash and debt come from an explicit list of XBRL tags, and the report prints every tag and value it used. Generic tags missed Snowflake's convertible notes. Mapping `ConvertibleDebtCurrent` and `ConvertibleDebtNoncurrent` picked up $885M and $5,387M at the October 31, 2026 balance sheet.
- Only balance-sheet values dated exactly at the latest period end count, so a note that was repaid years ago can't leak into EV.
- 10-Q cash flows are year to date, so LTM is built as last fiscal year + current YTD - prior-year YTD. Q4 revenue, which a 10-K doesn't report, is the full year minus the nine-month YTD.

### `saas_coverage_monitor.py`
Prices, fundamentals and live multiples, universe averages, the thesis tracker, and estimated next report dates. Saves a timestamped `.txt`.

### `saas_sec_monitor.py`
New 10-Q, 10-K, and 8-K filings in the lookback window, each with a direct link to the filing on EDGAR.

### `market_macro_monitor.py`
Index and VIX levels with day change, the 10Y and 2Y Treasury yields and their spread from Treasury's daily par curve, effective fed funds from FRED, and the universe's next report estimates. Every number prints with its date.

---

## `momentum_backtest.py`: a methods demo, not a strategy

The classic 12-1 momentum sort (Jegadeesh and Titman, 1993): rank stocks by their prior 12-month return skipping the last month, long the top decile, short the bottom decile, rebalance monthly.

```bash
pip install pandas numpy matplotlib yfinance
python momentum_backtest.py
```

Results from the original run (April 2026, five years of monthly data ending then):

| Series | Annualized return | Sharpe |
|---|---:|---:|
| Long-only momentum | +23.8% | 0.88 |
| S&P 500 buy and hold | +12.3% | 0.54 |
| Long-short spread vs benchmark | -12.0% | |

Read this as a test of the mechanics only. The universe is 50 large caps picked from today's S&P 500, so stocks that left the index over the window are missing (survivorship and look-ahead bias). Five years of monthly data is about 60 observations, and the long-short spread came out negative. A real test needs point-in-time index membership and a longer sample. The [portfolio-optimization](https://github.com/jessieyang22/portfolio-optimization) repo does the walk-forward version.

---

*Jessica Yang · University of Florida, Statistics, Economics, and Math · Class of 2029*
*[linkedin.com/in/jessica-l-yang](https://www.linkedin.com/in/jessica-l-yang/)*
