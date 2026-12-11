# Phase 3 — local dashboard

Ubuntu validation of phase 2: 15/15 tests, 16 indexed captures (14 complete, 1 partial, 1 legacy unverified), 47 responses, 954 observations, 525 records in the original candidate view, 1 expected missing response from HTTP 520; SQLite integrity ok. Counts are not trades. The new dashboard counts candidate appearances by distinct capture, asset, ordered venues and nominal size; its count can differ from the previous view because the latter also groups by source timestamp. Asset recurrence counts distinct captures, not rows.

Install from the existing Ubuntu checkout:
```bash
git pull --ff-only
python3 -m unittest discover -s tests -v
mkdir -p ~/.config/systemd/user
cp deploy/systemd/arbitrage-index.service deploy/systemd/arbitrage-index.timer deploy/systemd/arbitrage-dashboard.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user start arbitrage-index.service
systemctl --user enable --now arbitrage-index.timer arbitrage-dashboard.service
```

Open http://127.0.0.1:8765 on the mini PC. Loopback only, no authentication/TLS. Do not expose publicly. No new dependencies or API calls. The collector service is unchanged. The timer rebuilds the derived database approximately every five minutes after the previous run completes. It does not backfill missing data or run while the machine is off. Existing linger allows user services after logout/boot. The browser refreshes every minute, not a market feed. As the archive grows, replace full rebuild with incremental indexing. Do not manually run concurrent rebuilds while timer is active.

Dashboard reads SQLite in read-only mode. Latest capture may be partial. Displays tool-specific observations, historical estimates and hypothetical convergence separately, with source timestamp and size. Within a tool/capture/pair prefer detailed rows over table duplicates; do not combine different tools as simultaneous quotes. History is sparse, limited to 500 observations; no implied data between samples. Status shows indexed timestamps, not a live systemd health check. No trade execution, no profitability claim, no raw secret exposure. Candidate identity is ticker and ordered venue only, not verified instrument identity.

Check:
```bash
systemctl --user status arbitrage-index.timer arbitrage-dashboard.service --no-pager
journalctl --user -u arbitrage-index.service -n 20 --no-pager
curl -fsS http://127.0.0.1:8765/api/snapshot | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["counts"]); print(d["latest"])'
```
Next: map actual instruments and obtain synchronized executable quotes and settled funding directly from venues. Test a small set of crypto pairs first rather than treating RWA/synthetic tickers as fungible. Tests and service startup pending Ubuntu validation.
