"""Rebuild a local, read-only research index from saved arb.sh responses."""
import argparse
import json
import re
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ("arbitrage_ideas", "best_funding_pairs", "best_price_gaps")
VERSION = 1
ID = re.compile(r"^\d{8}T\d{6}Z(?:_[0-9a-f]{8})?$")

def numeric(value, unit):
    """Return percentage POINTS, USD, or None; never impute zero."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Boolean is not a numeric observation")
    s = str(value).strip().replace("−", "-").replace(",", "")
    if unit == "pct":
        match = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)%\s*(?:/8h)?", s)
        if not match:
            raise ValueError(f"Unexpected percentage: {value!r}")
        return float(match[1])
    match = re.fullmatch(r"([+-]?)\$?([+-]?\d+(?:\.\d+)?)([kKmMbB]?)", s)
    if not match:
        raise ValueError(f"Unexpected USD: {value!r}")
    return (-1 if match[1] == "-" else 1) * float(match[2]) * {"": 1, "k": 1e3, "m": 1e6, "b": 1e9}[match[3].lower()]

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def unpack(obj):
    if "error" in obj:
        raise ValueError("JSON-RPC error")
    result = obj["result"]
    if result.get("isError"):
        raise ValueError("MCP tool error")
    structured = result.get("structuredContent")
    if isinstance(structured, dict) and "facts" in structured:
        return structured
    for item in result.get("content", []):
        if item.get("type") == "text":
            parsed = json.loads(item["text"])
            if isinstance(parsed, dict) and "facts" in parsed:
                return parsed
    raise ValueError("No recognized market payload")

SCHEMA = """
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE captures (
 capture_id TEXT PRIMARY KEY, started_utc TEXT NOT NULL,
 state TEXT NOT NULL, access TEXT, status_json TEXT
);
CREATE TABLE responses (
 capture_id TEXT NOT NULL REFERENCES captures, tool TEXT NOT NULL,
 asof_utc TEXT, size_usd REAL, scope TEXT, facts_json TEXT NOT NULL,
 note TEXT, raw_path TEXT NOT NULL, PRIMARY KEY(capture_id, tool)
);
CREATE TABLE observations (
 capture_id TEXT NOT NULL, tool TEXT NOT NULL, section TEXT NOT NULL,
 rank INTEGER NOT NULL, asset TEXT NOT NULL, long_venue TEXT NOT NULL,
 short_venue TEXT NOT NULL, kind TEXT NOT NULL, funding_pct_8h REAL,
 price_gap_pct REAL, avg_gap_7d_pct REAL, funding_paid_pct REAL,
 days_covered INTEGER, funding_net_7d_usd REAL, convergence_whatif_usd REAL,
 oi_usd REAL, provider_flag INTEGER, missing_reason TEXT, row_json TEXT NOT NULL,
 PRIMARY KEY(capture_id,tool,section,rank),
 FOREIGN KEY(capture_id,tool) REFERENCES responses(capture_id,tool)
);
CREATE INDEX observation_pair ON observations(asset,long_venue,short_venue,capture_id);
CREATE TABLE issues (capture_id TEXT NOT NULL, tool TEXT, detail TEXT NOT NULL);
CREATE VIEW ranked_candidates AS
SELECT DISTINCT o.capture_id, r.asof_utc, o.asset, o.long_venue, o.short_venue, r.size_usd
FROM observations o JOIN responses r USING(capture_id,tool);
"""

def rows(payload, tool):
    f = payload["facts"]
    if tool == "arbitrage_ideas":
        for i, row in enumerate(f["ideas"], 1):
            yield "ideas", i, row, row["type"]
        return
    if tool == "best_funding_pairs":
        for section in ("pairs", "best_after_costs"):
            for i, row in enumerate(f[section], 1):
                yield section, i, row, "funding"
        expected = ["Asset", "Long", "Short", "Spread /8h", "Paid, before costs"]
        kind = "funding"
        keys = ("asset","long","short","spread_now","funding_paid_before_costs","after_costs")
        main = "pairs"
    else:
        for i, row in enumerate(f["gaps"], 1):
            yield "gaps", i, row, "price spread"
        if isinstance(f.get("widest_now"), dict):
            yield "widest_now", 1, f["widest_now"], "price spread"
        expected = ["Asset", "Cheaper on", "Dearer on", "Gap", "Avg 7d"]
        kind = "price spread"
        keys = ("asset","cheap","dear","gap","avg_7d","would_leave_after_costs")
        main = "gaps"
    table = payload.get("table")
    if not table:
        return
    head = table["head"]
    last_prefix = "After costs" if kind == "funding" else "What-if"
    if len(head) != 6 or head[:5] != expected or not head[5].startswith(last_prefix):
        raise ValueError(f"Unknown table headings: {head}")
    # Preserve the full ranked table; its rows may overlap the detailed facts.
    for i, row in enumerate(table["rows"], 1):
        if len(row) != len(keys):
            raise ValueError("Unexpected table row length")
        yield "table", i, dict(zip(keys, row)), kind

def observation(cid, tool, section, rank, row, kind):
    if kind not in ("funding", "price spread"):
        raise ValueError(f"Unknown strategy type: {kind}")
    long = row.get("long", row.get("cheap"))
    short = row.get("short", row.get("dear"))
    asset = row["asset"]
    if not all(isinstance(x, str) and x.strip() for x in (asset,long,short)):
        raise ValueError("Missing candidate identity")
    def pct(*names):
        return numeric(next((row[n] for n in names if n in row), None), "pct")
    def usd(*names):
        return numeric(next((row[n] for n in names if n in row), None), "usd")
    flag = row.get("pays_after_costs") if kind == "funding" else row.get("would_pay")
    return (cid, tool, section, rank, asset, long, short, kind,
            pct("funding_now","spread_now"), pct("price_gap_now","gap"),
            pct("avg_7d"), pct("funding_paid_before_costs"), row.get("days_covered"),
            usd("after_costs") if kind == "funding" else None,
            usd("would_leave_after_costs") if kind == "price spread" else None,
            usd("thinner_leg_oi","smaller_leg_oi_usd"),
            flag, row.get("why_no_net", row.get("why_no_figure")),
            json.dumps(row, ensure_ascii=False))

def ingest(conn, raw):
    for folder in sorted(raw.iterdir()):
        if not folder.is_dir() or not ID.fullmatch(folder.name):
            continue
        cid = folder.name
        status_path = folder / "capture_status.json"
        # New collector writes status last. Skip in-progress folders; an old
        # interrupted folder without status is visible as an issue, not a trade.
        if status_path.exists():
            try:
                status = read_json(status_path)
                state = "complete" if status.get("complete") else "partial"
            except (OSError, ValueError) as exc:
                conn.execute("INSERT INTO issues VALUES (?,?,?)",(cid,None,str(exc)))
                continue
        elif "_" in cid:
            conn.execute("INSERT INTO issues VALUES (?,?,?)",(cid,None,"No final status; pending or interrupted"))
            continue
        else:
            status = {}
            state = "legacy_unverified"
        started = status.get("started_at") or datetime.strptime(cid[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).isoformat()
        conn.execute("INSERT INTO captures VALUES (?,?,?,?,?)",(cid,started,state,status.get("access"),json.dumps(status)))
        for tool in TOOLS:
            path = folder / (tool + ".json")
            try:
                payload = unpack(read_json(path))
                f = payload["facts"]
                size = numeric(payload.get("size_usd", f.get("size_usd",f.get("position_each_leg"))),"usd")
                asof = payload.get("asof")
                if asof is not None:
                    dt = datetime.fromisoformat(asof.replace("Z","+00:00"))
                    if dt.tzinfo is None:
                        raise ValueError("Source timestamp has no timezone")
                    asof = dt.astimezone(timezone.utc).isoformat()
                values = [observation(cid, tool, *r) for r in rows(payload, tool)]
                conn.execute("SAVEPOINT response")
                try:
                    conn.execute("INSERT INTO responses VALUES (?,?,?,?,?,?,?,?)",(cid,tool,asof,size,f.get("scope"),json.dumps(f,ensure_ascii=False),payload.get("note"),str(path.relative_to(raw))))
                    conn.executemany("INSERT INTO observations VALUES (" + ",".join(["?"]*19) + ")",values)
                except Exception:
                    conn.execute("ROLLBACK TO response")
                    raise
                finally:
                    conn.execute("RELEASE response")
            except (OSError, ValueError, KeyError, TypeError, sqlite3.IntegrityError) as exc:
                conn.execute("INSERT INTO issues VALUES (?,?,?)",(cid,tool,str(exc)))
    conn.execute("INSERT INTO metadata VALUES (?,?)",("schema_version",str(VERSION)))

def rebuild(raw, db):
    if not raw.is_dir():
        raise FileNotFoundError(raw)
    db.parent.mkdir(parents=True,exist_ok=True)
    # Build independently then replace; never modify raw files or request budget.
    with tempfile.TemporaryDirectory(dir=db.parent) as tmp:
        target = Path(tmp)/"index.sqlite3"
        with closing(sqlite3.connect(target)) as conn, conn:
            conn.execute("PRAGMA foreign_keys=ON")
            conn.executescript(SCHEMA)
            ingest(conn,raw)
            counts = {t:conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                      for t in ("captures","responses","observations","ranked_candidates","issues")}
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("Index integrity check failed")
        target.replace(db)
    return counts

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ROOT/"data"/"raw")
    parser.add_argument("--db", type=Path, default=ROOT/"data"/"research.sqlite3")
    args = parser.parse_args()
    if args.db.resolve() == (ROOT/"data"/"request_budget.sqlite3").resolve() or args.db.resolve().is_relative_to(args.raw.resolve()):
        parser.error("Output must not be the request budget or inside the raw data directory")
    counts = rebuild(args.raw,args.db)
    print("INDEX:",args.db)
    for name,value in counts.items():
        print(f"{name}: {value}")
    print("Observations include overlapping source sections, not trades.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
