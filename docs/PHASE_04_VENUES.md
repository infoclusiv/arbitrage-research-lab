# Phase 4 — direct market data diagnostic

Phase 3 validated in Ubuntu: 17 tests passed, index timer and dashboard running, dashboard screenshot shows 16 captures, 47 responses, 954 overlapping observations, 525 candidate records and one expected missing response from the earlier HTTP 520. No trades or validated PnL.

## Initial experiment
Run `python3 src/probe_venues.py` from the Ubuntu checkout after tests. No keys, orders, MCP calls, or third-party packages. One-shot read-only diagnostic. Existing collector and index services remain unchanged. Default BTC and ETH are liquidity controls; SAGA and WLFI are experimental candidates, listing status must be checked live. A missing listing is not an error to bypass. If a provider rejects access, do not circumvent it.

Binance USD-M: exchangeInfo, depth (20 levels), premiumIndex, fundingRate (last 48h). Hyperliquid main perp universe: metaAndAssetCtxs, l2Book, fundingHistory (48h). Books requested concurrently per asset, not guaranteed simultaneous. Store request parameters, source timestamps when available, receipt timestamp, latency and raw payloads in data/venue_diagnostic/. report.json summarizes availability, depth in native quote units, funding intervals and skew. No API secrets needed. Source age relies on a synchronized local clock; negative age is retained as evidence of clock mismatch. Raw history rates are fractions, not percentage points; historical intervals are observed, not assumed fixed. Public funding history is not an account settlement ledger.

Sources:
- https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Exchange-Information
- https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Order-Book
- https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History
- https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint
- https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals

Limits: no actual contract equivalence certification, collateral/quote currency conversion, trading eligibility, size rounding, fees, execution or spread PnL. Binance USDT and Hyperliquid USD pricing/USDC collateral must be modeled explicitly. Never treat USDT, USDC and USD as identical without an explicit assumption. Need real response inspection and clock sync before continuous monitoring. Snapshot depth is not a guaranteed fill. Expand MEXC later. Unit tests use synthetic data; live validation pending.
