# Phase 2 — research index

Validated user-supplied diagnostic: 3 authenticated captures, 9 market responses. Structured content and text JSON agree in all 9. Source asof and nominal size available; default scope at least one DEX leg; size 10000 USD per leg. Free listings are truncated. Facts contain 12 main rows plus 3 historical winners for funding, 12 main rows plus widest_now for prices; table contains 15 main rows, including 3 not present in detailed main facts. Preserve both, not additive. Ideas contain 6–8 rows in these samples.

Run from Ubuntu:
```bash
python3 -m unittest discover -s tests -v
python3 src/normalize_arb.py
sqlite3 -header -column data/research.sqlite3 "SELECT state,count(*) AS n FROM captures GROUP BY state;"
sqlite3 -header -column data/research.sqlite3 "SELECT tool,count(*) AS n FROM responses GROUP BY tool;"
sqlite3 -header -column data/research.sqlite3 "SELECT * FROM issues LIMIT 20;"
```

The index is a reproducible rebuild, not a second collector. No API calls. The raw archive remains the source of truth. It builds a temporary SQLite file and atomically replaces the derived index. New-format capture directories without final status are skipped and recorded as issues; rerun later. Legacy directories are flagged unverified; partial responses are ingested individually. Missing/malformed files produce issues. Do not interpret observation counts as independent opportunities or trades: overlapping source sections are preserved. ranked_candidates deduplicates matching asset/ordered venues per capture, asof and nominal size, not verified contracts. No identity resolution across exchanges or inferred observations when a pair is absent. Percent columns are percentage points, not decimal fractions. Missing values are NULL; table-only records lack detailed flags and OI. Keep historical funding net separate from hypothetical convergence net. Do not add them: overlapping costs, time horizons and unverified execution.

Next: coverage dashboard, contract mapping and direct exchange quotes/settled funding. Investigate documented filters kind=all, cls=crypto, asset, venue, venue_b and sort=lost_most in a controlled experiment; do not change the current campaign's request scope silently. Funding history/backtest availability depends on account tier. No claims of realized or simulated profitability.

## Migration
2026-12-10 Colombia: Windows backup SHA256 verified, 15 directories/89 files restored on Ubuntu; SQLite integrity ok; 11 collector tests passed on Python 3.12.3. systemd user service enabled with linger; first complete keyed capture at 2026-12-11T01:50:40Z, 16 folders total. GNOME AC automatic sleep set to nothing. Service configuration local, secret outside git. Campaign start 2026-12-10 20:50 Colombia; no automatic end after seven days.
