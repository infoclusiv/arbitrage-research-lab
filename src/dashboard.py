"""Local read-only dashboard for the research index; no exchange or MCP calls."""
import argparse
import venue_dashboard as vd
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "src" / "dashboard.html"

def query(conn, sql, args=()):
    return [dict(r) for r in conn.execute(sql, args)]

def connect(db):
    conn = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON")
    return conn

# Deduplicate within a single tool and capture, prefer detailed rows.
# Never merge differently timed responses from different tools.
RANKED = """
WITH ranked AS (
 SELECT o.*,r.asof_utc,r.size_usd,c.started_utc,
 ROW_NUMBER() OVER (
 PARTITION BY o.capture_id,o.tool,o.asset,o.long_venue,o.short_venue,o.kind
 ORDER BY CASE o.section WHEN 'table' THEN 1 ELSE 0 END,o.rank,o.section
 ) AS rn
 FROM observations o JOIN responses r USING(capture_id,tool)
 JOIN captures c USING(capture_id)
)
"""

def snapshot(db):
    with closing(connect(db)) as conn, conn:
        conn.execute("BEGIN")
        counts = {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                  for t in ("captures","responses","observations","issues")}
        counts["candidate_capture_records"] = conn.execute("""
        SELECT count(*) FROM (SELECT DISTINCT o.capture_id,asset,long_venue,short_venue,r.size_usd
        FROM observations o JOIN responses r USING(capture_id,tool))""").fetchone()[0]
        states = query(conn,"SELECT state,count(*) AS n FROM captures GROUP BY state")
        captures = query(conn,"""SELECT c.capture_id,c.started_utc,c.state,c.access,
            (SELECT count(*) FROM responses r WHERE r.capture_id=c.capture_id) AS responses
            FROM captures c ORDER BY started_utc DESC LIMIT 100""")
        latest = captures[0] if captures else None
        facts, candidates = [], []
        if latest:
            for r in query(conn,"SELECT tool,asof_utc,size_usd,scope,facts_json FROM responses WHERE capture_id=?",(latest["capture_id"],)):
                f = json.loads(r.pop("facts_json"))
                r["facts"] = {k:f[k] for k in ("pairs_found","with_after_cost_figure","pay_after_costs","lost_after_costs","would_pay_after_costs","would_pay_if_reversed","would_lose_after_costs","no_after_cost_figure","funding_found","price_found") if k in f}
                facts.append(r)
            candidates = query(conn,RANKED+"""SELECT tool,section,rank,asset,long_venue,short_venue,kind,
            funding_pct_8h,price_gap_pct,avg_gap_7d_pct,funding_net_7d_usd,
            convergence_whatif_usd,oi_usd,asof_utc,size_usd
            FROM ranked WHERE capture_id=? AND rn=1 ORDER BY tool,section,rank""",(latest["capture_id"],))
        issues = query(conn,"SELECT * FROM issues ORDER BY capture_id DESC LIMIT 30")
        assets = query(conn,"""SELECT asset,count(*) AS n FROM (
        SELECT DISTINCT capture_id,asset FROM observations) GROUP BY asset ORDER BY n DESC,asset LIMIT 15""")
        return {"counts":counts,"states":states,"captures":captures,"latest":latest,"facts":facts,
                "candidates":candidates,"issues":issues,"assets":assets,
                "index_modified_utc":datetime.fromtimestamp(db.stat().st_mtime,timezone.utc).isoformat()}

def history(db, params):
    keys = ("asset","long_venue","short_venue","tool","kind")
    values = []
    for k in keys:
        v = params.get(k,[""])[0]
        if not v or len(v)>120:
            raise ValueError("Invalid candidate identity")
        values.append(v)
    with closing(connect(db)) as conn:
        return query(conn,RANKED+"""SELECT capture_id,started_utc,asof_utc,size_usd,section,
        funding_pct_8h,price_gap_pct,avg_gap_7d_pct,funding_net_7d_usd,convergence_whatif_usd
        FROM ranked WHERE rn=1 AND asset=? AND long_venue=? AND short_venue=? AND tool=? AND kind=?
        ORDER BY started_utc DESC LIMIT 500""",values)

def handler(db, venue_db=None):
    venue_db = venue_db or ROOT / 'data' / 'venue_books.sqlite3'
    class Handler(BaseHTTPRequestHandler):
        def send(self,status,body,mime):
            self.send_response(status)
            self.send_header("Content-Type",mime)
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def api(self,status,obj):
            self.send(status,json.dumps(obj,ensure_ascii=False).encode(),"application/json; charset=utf-8")
        def do_GET(self):
            p=urlsplit(self.path)
            try:
                if p.path=="/":
                    self.send(200,HTML.read_bytes(),"text/html; charset=utf-8")
                elif p.path=="/venues":
                    self.send(200,vd.HTML.read_bytes(),"text/html; charset=utf-8")
                elif p.path=="/api/venues":
                    self.api(200,vd.snapshot(venue_db,parse_qs(p.query)))
                elif p.path=="/api/snapshot":
                    self.api(200,snapshot(db))
                elif p.path=="/api/history":
                    self.api(200,history(db,parse_qs(p.query)))
                else:
                    self.api(404,{"error":"Not found"})
            except ValueError as exc:
                self.api(400,{"error":str(exc)})
            except (sqlite3.Error,OSError):
                self.api(503,{"error":"Índice no disponible. Comprueba el servicio de normalización."})
    return Handler

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,default=ROOT/"data"/"research.sqlite3")
    p.add_argument("--venue-db",type=Path,default=ROOT/"data"/"venue_books.sqlite3")
    p.add_argument("--port",type=int,default=8765)
    a=p.parse_args()
    # Local access only. No authentication or TLS provided.
    with ThreadingHTTPServer(("127.0.0.1",a.port),handler(a.db,a.venue_db)) as server:
        print(f"Dashboard: http://127.0.0.1:{a.port}",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__=="__main__":
    main()
