# Phase 6 — intensive dashboard

Phase 5 validated on Ubuntu: 25/25 unit tests, successful one-shot, user service enabled and active, 12 initial fresh pair observations (3 each BTC, ETH, SAGA, WLFI). Database 120K plus 432K WAL/SHM in initial check. Do not delete WAL/SHM. Long-run stability not yet established.

New page at http://127.0.0.1:8765/venues, link from general dashboard. Only the dashboard service must restart after updating. No new exchange calls, dependencies or collector changes. Read-only SQLite queries, selected asset/direction/size and trailing 1/6/24h of books, refresh 30s. Plots show raw sampled data and break across invalid samples or gaps >30s. Stats retain all samples in selected window. Funding: trailing 48h events, dedup by exact venue and timestamp for selected asset, latest received version and changed-rate flag. No assumption of event completeness, no account ledger, no funding PnL. Depth availability denominator is fresh observations, not attempted orders. Changes in exit gap are consecutive valid sample changes in percentage points, not maximum adverse excursion of trades. Nominal size recalculates base quantity every snapshot. Native quote units, no FX/fees/rounding. Disk reports DB + sidecars. No simulation or strategy recommendation. UI and tests pending Ubuntu validation.

Run:
```bash
git pull --ff-only
python3 -m unittest discover -s tests -v
systemctl --user restart arbitrage-dashboard.service
systemctl --user status arbitrage-dashboard.service --no-pager
curl -fsS 'http://127.0.0.1:8765/api/venues?asset=SAGA&size=250&hours=1&direction=binance_long' | python3 -c 'import sys,json; d=json.load(sys.stdin); print({k:d[k] for k in ("asset","total","fresh","entry_stats","exit_stats","cost_stats","gaps_over_30s","storage_bytes")}); print("funding events:",len(d["funding"]))'
```
Next: contract quantity constraints, quote conversion, fee assumptions, mark-price capture and event validation, fixed-quantity replay and loss-tail analysis. Monitor resource use as archive grows.
