# Contrato de datos (MVP)

Cada captura guarda initialize.json, tools_list.json y respuestas de herramientas en data/raw/<UTC-id>/. Los archivos de mercado originales conservan el objeto JSON-RPC completo; el contenido interno puede ser JSON serializado en result.content[].text. No interpretar summary como fuente numérica principal. Registrar fallos por separado y no considerar una captura completa si faltan herramientas.

## Normalización posterior
- source, received_at_utc, exchange_timestamp_utc (nullable), tool, request_args, schema_version, raw_path.
- asset, long_venue, short_venue, instrument_ids, contract_type, settlement_currency, multiplier.
- size_usd, price_gap_now, current_funding_rate, rate_period, funding_settled, next_settlement.
- bid/ask, depth, order book timestamps, estimated/actual execution costs, fee schedule, open interest.
- outcome_status, missing_reason, quote_age, selection_rule_version.

Conservar unidades originales y valores ausentes. Distinguir porcentajes de fracciones, tasas normalizadas de tasas realmente liquidadas y estadísticas agregadas de filas retornadas. No inferir cobertura completa de un ranking. No publicar datos brutos ni secretos. La normalización se implementará después de inspeccionar esquemas y respuestas completas.
