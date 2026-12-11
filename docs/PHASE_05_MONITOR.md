# Phase 5 — intensive public book monitoring

Phase 4 validation: Ubuntu 21/21 tests passed, NTP synchronized. BTC, ETH, SAGA, WLFI available on both venues; all book and 48h funding history requests succeeded. Observed source skew 336–481 ms. BTC/ETH Binance funding interval 8h, SAGA/WLFI 4h, Hyperliquid 1h in sample. SAGA top-of-book indicative Binance-long gap 1.1589% (0.01222/0.01208-1); not verified trade.

New monitor: default four fixed symbols every 10 seconds, two venues concurrently per asset, sequential assets. Approx 24 book requests/minute/venue (weight 2 each documented); actual count lower when slow; other clients share IP limits. No catch-up bursts. Metadata refresh every 6 hours; 48h funding histories every 30 min with overlap; raw duplicates retained. Funding endpoints can return missing or revised data; later normalize by actual event identity, never sum repeated history. The monitoring universe remains fixed even if arb.sh rankings change. No expansion to additional venues yet.

SQLite venue_books.sqlite3 is separate from derived research.sqlite3. Raw request envelopes compressed zlib; pairs link request IDs, include invalid observations and quality codes. Fresh gate: both source timestamps present, age at latest receipt <=2000ms and nonnegative, source and receipt skew <=1000ms. Thresholds provisional; old snapshots retained but not used to compute depth metrics. Native quote units; both directions, equal base quantity from Binance midpoint reference, hypothetical six sizes. No contract lot/tick rounding, currency conversion, fees, partial fills, order execution, verified collateral, or PnL. A depth scenario is not a fill. Immediate roundtrip is an instantaneous visible-book price-cost diagnostic only. Funding raw history does not equal actual account payments. No mark-price time series yet. No automatic reconnection on denied/banned status; 429 waits at least 60s and respects Retry-After; other request failures wait at least 15s. The service does not restart normal nonzero exits. Disk use must be monitored before expanding. Clock and raw request timing must remain synchronized.

Run a one-shot in Ubuntu before enabling the service:
```bash
python3 -m unittest discover -s tests -v
python3 src/watch_venues.py
sqlite3 -header -column data/venue_books.sqlite3 "SELECT asset,quality,count(*) FROM pairs GROUP BY asset,quality;"
```
Then copy deploy/systemd/arbitrage-venues.service to ~/.config/systemd/user/, daemon-reload, enable --now. Never run two instances against same API concurrently. Existing services unchanged. Public sources: Binance USD-M order book docs and Hyperliquid rate limits/info endpoint docs. No credentials or orders. Tests use synthetic fixtures, real monitor validation pending. Next: coverage report, contract quantity filters and FX, funding event normalization and fees, then paper trading.
