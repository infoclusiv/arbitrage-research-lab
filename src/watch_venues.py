"""Continuous public order-book research capture. No orders, no keys."""
import argparse
import json
import math
import sqlite3
import time
import urllib.request
import urllib.error
import urllib.parse
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from uuid import uuid4

from probe_venues import ROOT, BINANCE, HL, DEFAULT_ASSETS, utc_ms, levels, book_summary, binance_contract, hl_contract, funding_summary

SIZES = (100,250,500,1000,5000,10000)
MAX_AGE_MS = 2000
MAX_SKEW_MS = 1000
SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
 id INTEGER PRIMARY KEY, session TEXT NOT NULL, cycle TEXT NOT NULL,
 asset TEXT, venue TEXT NOT NULL, kind TEXT NOT NULL,
 started_ms INTEGER NOT NULL, received_ms INTEGER NOT NULL,
 ok INTEGER NOT NULL, http_status INTEGER, error TEXT,
 envelope_zlib BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS request_lookup ON requests(kind,asset,venue,received_ms);
CREATE TABLE IF NOT EXISTS pairs (
 cycle TEXT NOT NULL, asset TEXT NOT NULL, observed_ms INTEGER NOT NULL,
 binance_id INTEGER NOT NULL REFERENCES requests(id),
 hl_id INTEGER NOT NULL REFERENCES requests(id),
 quality TEXT NOT NULL, source_skew_ms INTEGER, receive_skew_ms INTEGER,
 metrics_json TEXT NOT NULL, PRIMARY KEY(cycle,asset)
);
CREATE INDEX IF NOT EXISTS pair_time ON pairs(asset,observed_ms);
"""

def request(venue,kind,asset=None,now=None):
    if venue=="binance":
        path,params={
            "meta":("/fapi/v1/exchangeInfo",{}),
            "book":("/fapi/v1/depth",{"symbol":str(asset)+"USDT","limit":20}),
            "funding":("/fapi/v1/fundingRate",{"symbol":str(asset)+"USDT","startTime":(now or 0)-48*3600000,"endTime":now,"limit":1000})
        }[kind]
        url=BINANCE+path+("?" + urllib.parse.urlencode(params) if params else "")
        data=None
    else:
        url=HL
        params={"meta":{"type":"metaAndAssetCtxs"},
                "book":{"type":"l2Book","coin":asset},
                "funding":{"type":"fundingHistory","coin":asset,"startTime":(now or 0)-48*3600000,"endTime":now}}[kind]
        data=json.dumps(params).encode()
    req=urllib.request.Request(url,data=data,headers={"Accept":"application/json","Content-Type":"application/json","User-Agent":"ArbitrageResearchLab/0.5"},method="POST" if data is not None else "GET")
    out={"venue":venue,"kind":kind,"asset":asset,"url":url,"parameters":params,"started_ms":utc_ms(),"ok":False}
    clock=time.monotonic()
    try:
        with urllib.request.urlopen(req,timeout=8) as r:
            out["http_status"]=r.status
            out["payload"]=json.loads(r.read())
        out["ok"]=True
    except urllib.error.HTTPError as e:
        out["http_status"]=e.code
        out["retry_after"]=e.headers.get("Retry-After") if e.headers else None
        out["error"]=str(e)
        e.close()
    except (OSError,ValueError,TimeoutError) as e:
        out["error"]=str(e)
    finally:
        out["received_ms"]=utc_ms()
        out["latency_ms"]=round((time.monotonic()-clock)*1000,2)
    return out

def cooldown(rows):
    wait=0
    for r in rows:
        status=r.get("http_status")
        if status in (418,401,403,451):
            return None
        if status==429:
            wait=max(wait,60)
            raw=r.get("retry_after")
            if raw:
                try:
                    wait=max(wait,float(raw))
                except ValueError:
                    try:
                        wait=max(wait,(parsedate_to_datetime(raw)-datetime.now(timezone.utc)).total_seconds())
                    except (ValueError,TypeError,OverflowError):
                        pass
        elif not r["ok"]:
            wait=max(wait,15)
    return wait

def vwap(book,qty,buy):
    """Walk visible levels for the SAME base quantity; reject incomplete fills."""
    if qty<=0 or not math.isfinite(qty):
        raise ValueError("Invalid quantity")
    remaining=qty
    total=0.0
    for price,size in sorted(book,key=lambda x:x[0],reverse=not buy):
        take=min(remaining,size)
        total+=take*price
        remaining-=take
        if remaining<=qty*1e-12:
            return total/qty
    return None

def pair_metrics(b,h):
    bs,hs=book_summary(b,"binance"),book_summary(h,"hyperliquid")
    result={"binance":bs,"hyperliquid":hs,"depth_scenarios":[]}
    receive=abs(b["received_ms"]-h["received_ms"])
    if not bs["ok"] or not hs["ok"]:
        return "book_error",None,receive,result
    stamps=bs["book_ms"],hs["book_ms"]
    if any(x is None for x in stamps):
        return "missing_source_time",None,receive,result
    skew=abs(stamps[0]-stamps[1])
    # Age measured at the later receipt: both books must still be fresh.
    at=max(b["received_ms"],h["received_ms"])
    ages=[at-x for x in stamps]
    if any(x<0 or x>MAX_AGE_MS for x in ages):
        return "stale_or_clock_mismatch",skew,receive,result
    if skew>MAX_SKEW_MS or receive>MAX_SKEW_MS:
        return "unsynchronized",skew,receive,result
    bp,hp=b["payload"],h["payload"]
    bb,ba=levels(bp["bids"]),levels(bp["asks"])
    hb,ha=levels(hp["levels"][0],True),levels(hp["levels"][1],True)
    ref=(bs["bid"]+bs["ask"])/2
    for size in SIZES:
        q=size/ref
        prices={"binance_buy":vwap(ba,q,True),"binance_sell":vwap(bb,q,False),
                "hl_buy":vwap(ha,q,True),"hl_sell":vwap(hb,q,False)}
        for label,long_buy,short_sell,long_sell,short_buy in (
            ("binance_long", "binance_buy","hl_sell","binance_sell","hl_buy"),
            ("hl_long","hl_buy","binance_sell","hl_sell","binance_buy")):
            a,c,d,e=[prices[k] for k in (long_buy,short_sell,long_sell,short_buy)]
            entry=None if a is None or c is None else 100*(c-a)/ref
            exit_gap=None if d is None or e is None else 100*(e-d)/ref
            result["depth_scenarios"].append({"nominal_reference":size,"base_quantity_unrounded":q,
                "direction":label,"prices":prices,"entry_gap_pct_reference":entry,
                "exit_gap_pct_reference":exit_gap,
                "immediate_roundtrip_pct_reference":None if entry is None or exit_gap is None else entry-exit_gap})
    return "fresh",skew,receive,result

def insert_request(conn,session,cycle,r):
    blob=zlib.compress(json.dumps(r,ensure_ascii=False,separators=(",",":")).encode(),6)
    return conn.execute("""INSERT INTO requests(session,cycle,asset,venue,kind,started_ms,received_ms,ok,http_status,error,envelope_zlib)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(session,cycle,r.get("asset"),r["venue"],r["kind"],r["started_ms"],r["received_ms"],r["ok"],r.get("http_status"),r.get("error"),blob)).lastrowid

def run(db,assets,interval,watch):
    db.parent.mkdir(parents=True,exist_ok=True)
    session=uuid4().hex
    with closing(sqlite3.connect(db,timeout=15)) as conn, ThreadPoolExecutor(max_workers=2) as pool:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(SCHEMA)
        def both(kind,asset=None,now=None):
            a=pool.submit(request,"binance",kind,asset,now)
            b=pool.submit(request,"hyperliquid",kind,asset,now)
            return a.result(),b.result()
        def record(cycle,rows):
            with conn:
                return [insert_request(conn,session,cycle,r) for r in rows]
        next_meta=next_funding=0
        active=[]
        while True:
            start=time.monotonic()
            cycle=uuid4().hex
            wait=0
            fresh=total=0
            if start>=next_meta:
                bm,hm=both("meta")
                record(cycle,(bm,hm))
                wait=cooldown((bm,hm))
                if wait is None:
                    print("STOP: provider access denied or banned",flush=True)
                    return 2
                if bm["ok"] and hm["ok"]:
                    active=[a for a in assets if binance_contract(bm,a) and hl_contract(hm,a)]
                    next_meta=start+6*3600
                    print("CONTRACTS:",",".join(active),flush=True)
                    if not active:
                        return 2
                else:
                    active=[]
                    next_meta=start+max(60,wait)
            if not wait and active:
                for asset in active:
                    b,h=both("book",asset)
                    w=cooldown((b,h))
                    quality,skew,receive,metrics=pair_metrics(b,h)
                    with conn:
                        bid,hid=[insert_request(conn,session,cycle,r) for r in (b,h)]
                        conn.execute("INSERT INTO pairs VALUES(?,?,?,?,?,?,?,?,?)",(cycle,asset,max(b["received_ms"],h["received_ms"]),bid,hid,quality,skew,receive,json.dumps(metrics,separators=(",",":"))))
                    fresh+=quality=="fresh"
                    total+=1
                    if w is None:
                        print("STOP: provider access denied or banned",flush=True)
                        return 2
                    if w:
                        wait=max(wait,w)
                        break
                # Funding history is deliberately infrequent and kept separately.
                if not wait and start>=next_funding:
                    end=utc_ms()
                    for asset in active:
                        rows=both("funding",asset,end)
                        record(cycle,rows)
                        print("FUNDING",asset,json.dumps([funding_summary(r,r["venue"]) for r in rows]),flush=True)
                        w=cooldown(rows)
                        if w is None:
                            print("STOP: provider access denied or banned",flush=True)
                            return 2
                        if w:
                            wait=max(wait,w)
                            break
                    next_funding=start+(60 if wait else 1800)
            print(datetime.now().astimezone().isoformat(timespec="seconds"),f"BOOKS {fresh}/{total} fresh; cooldown={wait}s",flush=True)
            if not watch:
                return 0 if fresh==len(active) and active and not wait else 1
            time.sleep(max(interval-(time.monotonic()-start),wait,0.1))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--assets",nargs="+",default=DEFAULT_ASSETS)
    p.add_argument("--interval",type=int,default=10)
    p.add_argument("--watch",action="store_true")
    p.add_argument("--db",type=Path,default=ROOT/"data"/"venue_books.sqlite3")
    a=p.parse_args()
    assets=list(dict.fromkeys(x.upper() for x in a.assets))
    if not 1<=len(assets)<=4 or any(not x.isascii() or not x.isalnum() or len(x)>20 for x in assets) or a.interval<10:
        p.error("1–4 simple symbols; interval at least 10 seconds")
    if a.db.resolve() in ((ROOT/"data"/"research.sqlite3").resolve(),(ROOT/"data"/"request_budget.sqlite3").resolve()):
        p.error("Use a separate venue database")
    try:
        return run(a.db,assets,a.interval,a.watch)
    except KeyboardInterrupt:
        return 130

if __name__=="__main__":
    raise SystemExit(main())
