"""Read-only intensive research dashboard. No exchange requests."""
import json
import math
import sqlite3
import time
import zlib
from contextlib import closing
from pathlib import Path

HTML = Path(__file__).with_name("venue_dashboard.html")
SIZES = (100,250,500,1000,5000,10000)
DIRECTIONS = ("binance_long","hl_long")
HOURS = (1,6,24)
MAX_CONTIGUOUS_MS = 30000

def finite(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)

def percentile(values,p):
    a=sorted(x for x in values if finite(x))
    if not a:
        return None
    pos=(len(a)-1)*p
    lo=int(pos)
    return a[lo]+(a[min(lo+1,len(a)-1)]-a[lo])*(pos-lo)

def summarize(values):
    a=[x for x in values if finite(x)]
    return {"n":len(a),"min":min(a) if a else None,"p05":percentile(a,.05),
            "median":percentile(a,.5),"p95":percentile(a,.95),"max":max(a) if a else None}

def funding_events(rows, cutoff, end):
    # Repeated history is not repeated cash flow. Keep most recently received
    # version, flag differing rates; do not sum or convert to account PnL.
    events={}
    invalid=0
    for row in rows:
        try:
            envelope=json.loads(zlib.decompress(row["envelope_zlib"]))
            payload=envelope["payload"]
            if not isinstance(payload,list):
                raise ValueError("Expected list")
            for event in payload:
                try:
                    stamp=int(event["fundingTime" if row["venue"]=="binance" else "time"])
                    rate=float(event["fundingRate"])
                    if not math.isfinite(rate):
                        raise ValueError("Nonfinite funding")
                    if not cutoff<=stamp<=end:
                        continue
                    key=(row["venue"],stamp)
                    old=events.get(key)
                    conflict=bool(old and (old["revised"] or old["rate_pct"]!=100*rate))
                    events[key]={"venue":row["venue"],"event_ms":stamp,"rate_pct":100*rate,
                                 "received_ms":row["received_ms"],"revised":conflict}
                except (TypeError,ValueError,KeyError,OverflowError):
                    invalid+=1
        except (ValueError,TypeError,KeyError,zlib.error):
            invalid+=1
    return sorted(events.values(),key=lambda x:(x["event_ms"],x["venue"])),invalid

def analyze(rows,size,direction):
    points=[]
    depth={s:{"entry":0,"roundtrip":0} for s in SIZES}
    qualities={}
    changes=[]
    prev=None
    gaps=[]
    for row in rows:
        t=row["observed_ms"]
        if points:
            gaps.append(t-points[-1]["t"])
        q=row["quality"]
        qualities[q]=qualities.get(q,0)+1
        m=json.loads(row["metrics_json"])
        b,h=m.get("binance",{}),m.get("hyperliquid",{})
        point={"t":t,"quality":q,"skew":row["source_skew_ms"],"receive_skew":row["receive_skew_ms"],
               "binance_age":b.get("age_ms"),"hl_age":h.get("age_ms"),
               "entry":None,"exit":None,"cost":None}
        if q=="fresh":
            for s in m.get("depth_scenarios",[]):
                if s.get("direction")!=direction or s.get("nominal_reference") not in depth:
                    continue
                k=s["nominal_reference"]
                e,x,c=(s.get(f) for f in ("entry_gap_pct_reference","exit_gap_pct_reference","immediate_roundtrip_pct_reference"))
                depth[k]["entry"]+=int(finite(e))
                depth[k]["roundtrip"]+=int(finite(e) and finite(x) and finite(c))
                if k==size:
                    point.update(entry=e if finite(e) else None,exit=x if finite(x) else None,cost=-c if finite(c) else None)
        if prev and t-prev["t"]<=MAX_CONTIGUOUS_MS and finite(prev["exit"]) and finite(point["exit"]):
            changes.append(point["exit"]-prev["exit"])
        prev=point
        points.append(point)
    fresh=qualities.get("fresh",0)
    return {"points":points,"qualities":qualities,"fresh":fresh,"total":len(points),
            "depth":[{"size":s,**d,"denominator":fresh} for s,d in depth.items()],
            "entry_stats":summarize(p["entry"] for p in points),
            "exit_stats":summarize(p["exit"] for p in points),
            "cost_stats":summarize(p["cost"] for p in points),
            "exit_change_stats":summarize(changes),
            "max_observed_gap_ms":max(gaps) if gaps else None,
            "gaps_over_30s":sum(g>MAX_CONTIGUOUS_MS for g in gaps)}

def snapshot(db,params,now_ms=None):
    now=int(time.time()*1000) if now_ms is None else now_ms
    asset=params.get("asset",["SAGA"])[0].upper()
    direction=params.get("direction",["binance_long"])[0]
    size=int(params.get("size",["250"])[0])
    hours=int(params.get("hours",["1"])[0])
    if not asset.isascii() or not asset.isalnum() or len(asset)>20 or direction not in DIRECTIONS or size not in SIZES or hours not in HOURS:
        raise ValueError("Filtro inválido")
    cutoff=now-hours*3600000
    with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True,timeout=5)) as conn, conn:
        conn.row_factory=sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        assets=[r[0] for r in conn.execute("SELECT DISTINCT asset FROM pairs ORDER BY asset")]
        rows=list(conn.execute("SELECT observed_ms,quality,source_skew_ms,receive_skew_ms,metrics_json FROM pairs WHERE asset=? AND observed_ms BETWEEN ? AND ? ORDER BY observed_ms,cycle",(asset,cutoff,now)))
        data=analyze(rows,size,direction)
        # Queries every 30 min normally; include one preceding 48h of requests
        # to retain older history after restarts. Bounded 72h receipt window.
        funding=list(conn.execute("SELECT venue,received_ms,envelope_zlib FROM requests WHERE kind='funding' AND asset=? AND ok=1 AND received_ms BETWEEN ? AND ? ORDER BY received_ms,id",(asset,now-72*3600000,now)))
        events,invalid=funding_events(funding,now-48*3600000,now)
        latest=conn.execute("SELECT max(observed_ms) FROM pairs WHERE asset=?",(asset,)).fetchone()[0]
    files=[db,Path(str(db)+"-wal"),Path(str(db)+"-shm")]
    data.update(assets=assets,asset=asset,direction=direction,size=size,hours=hours,now_ms=now,
                start_ms=cutoff,latest_ms=latest,funding=events,funding_invalid=invalid,
                funding_requests=len(funding),storage_bytes=sum(p.stat().st_size for p in files if p.exists()))
    return data
