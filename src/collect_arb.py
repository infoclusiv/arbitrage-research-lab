"""Read-only arb.sh MCP collector, with optional authenticated watch mode."""
import argparse
import getpass
import os
import time
from contextlib import closing
import json
import sqlite3
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

URL = "https://arb.sh/mcp"
ROOT = Path(__file__).resolve().parents[1]
TARGETS = ("arbitrage_ideas", "best_funding_pairs", "best_price_gaps")
# Conservative local rolling 24h budget, including protocol requests.
LIMIT = 48
KEY_LIMIT = 450

def reserve(db, limit=LIMIT):
    now = datetime.now(timezone.utc).timestamp()
    with closing(sqlite3.connect(db, timeout=15)) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS requests (ts REAL NOT NULL)")
        conn.execute("BEGIN IMMEDIATE")
        count = conn.execute("SELECT count(*) FROM requests WHERE ts > ?", (now - 86400,)).fetchone()[0]
        if count >= limit:
            raise RuntimeError("Local rolling request budget exhausted")
        conn.execute("INSERT INTO requests VALUES (?)", (now,))

def decode_response(raw, content_type, request_id):
    if not raw.strip():
        if request_id is None:
            return {}
        raise ValueError("Empty RPC response")
    if "text/event-stream" in content_type:
        messages = []
        for block in raw.replace("\r\n", "\n").split("\n\n"):
            data = "\n".join(line[5:].lstrip() for line in block.splitlines() if line.startswith("data:"))
            if data:
                messages.append(json.loads(data))
        return next(m for m in messages if m.get("id") == request_id)
    return json.loads(raw)

def collect(api_key=""):
    data = ROOT / "data"
    data.mkdir(exist_ok=True)
    out = data / "raw" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex[:8])
    out.mkdir(parents=True)
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-03-26", "User-Agent": "ArbitrageResearchLab/0.1"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    def save(name, obj):
        (out / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    def call(method, params=None, request_id=None, filename=None):
        payload = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        if request_id is not None:
            payload["id"] = request_id
        reserve(data / "request_budget.sqlite3", KEY_LIMIT if api_key else LIMIT)
        req = urllib.request.Request(URL, data=json.dumps(payload).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=45) as response:
            session = response.headers.get("Mcp-Session-Id")
            if session:
                headers["Mcp-Session-Id"] = session
            raw = response.read().decode("utf-8")
            obj = decode_response(raw, response.headers.get("Content-Type", ""), request_id)
        if filename:
            save(filename, obj)
        if "error" in obj or obj.get("result", {}).get("isError"):
            raise RuntimeError("RPC/tool error; inspect saved response")
        if request_id is not None and (obj.get("id") != request_id or "result" not in obj):
            raise ValueError("Invalid RPC response")
        return obj
    status = {"started_at": datetime.now(timezone.utc).isoformat(), "complete": False, "access": "key" if api_key else "anonymous", "tools": {}}
    try:
        init = call("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "arbitrage-research-lab", "version": "0.1.0"}}, 1, "initialize.json")
        headers["MCP-Protocol-Version"] = init["result"]["protocolVersion"]
        call("notifications/initialized")
        listing = call("tools/list", {}, 2, "tools_list.json")
        tools = {t["name"]: t for t in listing["result"]["tools"]}
        for idx, name in enumerate(TARGETS, 3):
            if name not in tools or tools[name].get("inputSchema", {}).get("required"):
                status["tools"][name] = "unavailable_or_requires_arguments"
                continue
            call("tools/call", {"name": name, "arguments": {}}, idx, name + ".json")
            status["tools"][name] = "received"
            print("RECEIVED", name)
        status["complete"] = all(status["tools"].get(t) == "received" for t in TARGETS)
    except Exception as exc:
        detail = str(exc)
        if api_key:
            detail = detail.replace(api_key, "[REDACTED]")
        status["error"] = detail
        print("FAILED:", detail)
    finally:
        status["finished_at"] = datetime.now(timezone.utc).isoformat()
        save("capture_status.json", status)
        print("FILES:", out)
    return 0 if status["complete"] else 1

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key-prompt", action="store_true", help="Read key without echo; never save it")
    parser.add_argument("--watch", action="store_true", help="Repeat captures until Ctrl+C or failure")
    args = parser.parse_args()
    api_key = (getpass.getpass("arb.sh key (hidden): ") if args.key_prompt else os.environ.get("ARB_API_KEY", "")).strip()
    if args.key_prompt and not api_key:
        parser.error("No key entered")
    if api_key and not api_key.startswith("arb_"):
        parser.error("Expected arb.sh key beginning with arb_")
    delay = 20 * 60 if api_key else 180 * 60
    print("ACCESS:", "key" if api_key else "anonymous", flush=True)
    try:
        while True:
            result = collect(api_key)
            if result or not args.watch:
                return result
            print(f"Next capture in {delay // 60} minutes. Ctrl+C to stop.", flush=True)
            time.sleep(delay)
    except KeyboardInterrupt:
        print("Stopped by user.")
        return 130

if __name__ == "__main__":
    raise SystemExit(main())
