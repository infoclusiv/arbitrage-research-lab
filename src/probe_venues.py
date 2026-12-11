"""Public, read-only diagnostic for Binance USD-M and Hyperliquid main perps."""
import argparse
import json
import math
import time
import urllib.request
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
BINANCE = "https://fapi.binance.com"
HL = "https://api.hyperliquid.xyz/info"
DEFAULT_ASSETS = ("BTC", "ETH", "SAGA", "WLFI")

def utc_ms():
    return time.time_ns() // 1000000

def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")

def request(out, name, url, params=None, post=False):
    headers = {"Accept": "application/json", "User-Agent": "ArbitrageResearchLab/0.4"}
    body = None
    if post:
        headers["Content-Type"] = "application/json"
        body = json.dumps(params).encode()
    elif params:
        url += "?" + urllib.parse.urlencode(params)
    started = utc_ms()
    monotonic = time.monotonic()
    result = {"name": name, "url": url, "parameters": params, "started_ms": started}
    try:
        req = urllib.request.Request(url, data=body, headers=headers, method="POST" if post else "GET")
        with urllib.request.urlopen(req, timeout=15) as response:
            result["http_status"] = response.status
            result["payload"] = json.loads(response.read())
        result["ok"] = True
    except Exception as exc:
        result["ok"] = False
        result["error"] = str(exc)
    finally:
        result["received_ms"] = utc_ms()
        result["latency_ms"] = round((time.monotonic()-monotonic)*1000, 2)
        save(out / (name + ".json"), result)
    return result

def binance_contract(meta, asset):
    if not meta.get("ok"):
        return None
    for row in meta["payload"]["symbols"]:
        if (row.get("symbol") == asset+"USDT" and row.get("baseAsset")==asset
                and row.get("quoteAsset")=="USDT" and row.get("marginAsset")=="USDT"
                and row.get("contractType")=="PERPETUAL" and row.get("status")=="TRADING"):
            return row
    return None

def hl_contract(meta, asset):
    if not meta.get("ok"):
        return None
    universe, ctx = meta["payload"]
    for i, row in enumerate(universe["universe"]):
        if row.get("name")==asset and not row.get("isDelisted", False):
            return {"metadata": row, "context": ctx[i]}
    return None

def levels(rows, hl=False):
    result = []
    for row in rows:
        p,q = (row["px"],row["sz"]) if hl else row[:2]
        p,q = float(p),float(q)
        if not math.isfinite(p) or not math.isfinite(q) or p<=0 or q<=0:
            raise ValueError("Invalid price or quantity")
        result.append((p,q))
    return result

def book_summary(response, venue):
    if not response.get("ok"):
        return {"ok":False,"error":response.get("error","unavailable")}
    try:
        p = response["payload"]
        if venue=="binance":
            bids,asks=levels(p["bids"]),levels(p["asks"])
            stamp=p.get("T") or p.get("E")
        else:
            bids,asks=levels(p["levels"][0],True),levels(p["levels"][1],True)
            stamp=p.get("time")
        if not bids or not asks:
            raise ValueError("Empty book")
        bid,ask=max(x[0] for x in bids),min(x[0] for x in asks)
        if bid>=ask:
            raise ValueError("Crossed or locked book")
        received=response["received_ms"]
        return {"ok":True,"bid":bid,"ask":ask,"bid_levels":len(bids),"ask_levels":len(asks),
                "bid_depth_quote":sum(p*q for p,q in bids),
                "ask_depth_quote":sum(p*q for p,q in asks),
                "book_ms":stamp,"received_ms":received,
                "age_ms":received-stamp if stamp is not None else None,
                "latency_ms":response["latency_ms"]}
    except (ValueError,TypeError,KeyError,IndexError) as exc:
        return {"ok":False,"error":str(exc)}

def funding_summary(response,venue):
    if not response.get("ok"):
        return {"ok":False,"error":response.get("error","unavailable")}
    try:
        rows=response["payload"]
        if not isinstance(rows,list):
            raise ValueError("Expected funding history list")
        time_key="fundingTime" if venue=="binance" else "time"
        stamps=sorted({int(r[time_key]) for r in rows})
        for row in rows:
            if not math.isfinite(float(row["fundingRate"])):
                raise ValueError("Nonfinite funding rate")
        gaps=[round((b-a)/3600000,4) for a,b in zip(stamps,stamps[1:])]
        return {"ok":True,"rows":len(rows),"unique_times":len(stamps),
                "first_ms":stamps[0] if stamps else None,"last_ms":stamps[-1] if stamps else None,
                "observed_intervals_hours":sorted(set(gaps))}
    except (ValueError,TypeError,KeyError) as exc:
        return {"ok":False,"error":str(exc)}

def run(assets):
    out=ROOT/"data"/"venue_diagnostic"/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid4().hex[:8])
    out.mkdir(parents=True)
    report={"started_ms":utc_ms(),"assets":{},"warning":"Read-only observations; instrument equivalence, USD/USDT/USDC conversion, fees and execution not verified."}
    with ThreadPoolExecutor(max_workers=2) as pool:
        b=pool.submit(request,out,"binance_meta",BINANCE+"/fapi/v1/exchangeInfo")
        h=pool.submit(request,out,"hl_meta",HL,{"type":"metaAndAssetCtxs"},True)
        bm,hm=b.result(),h.result()
        report["metadata"]={"binance":bm["ok"],"hyperliquid":hm["ok"]}
        report["metadata_errors"]={k:v.get("error") for k,v in (("binance",bm),("hyperliquid",hm)) if not v["ok"]}
        end=utc_ms()
        start=end-48*3600000
        for asset in assets:
            bc,hc=binance_contract(bm,asset),hl_contract(hm,asset)
            entry={"binance_contract":bool(bc),"hyperliquid_contract":bool(hc)}
            report["assets"][asset]=entry
            print(asset, "Binance:",bool(bc),"Hyperliquid:",bool(hc),flush=True)
            if not (bc and hc):
                entry["status"]="metadata_unavailable" if not (bm["ok"] and hm["ok"]) else "not_listed_on_both"
                continue
            bs=pool.submit(request,out,asset+"_binance_book",BINANCE+"/fapi/v1/depth",{"symbol":bc["symbol"],"limit":20})
            hs=pool.submit(request,out,asset+"_hl_book",HL,{"type":"l2Book","coin":asset},True)
            bb,hb=book_summary(bs.result(),"binance"),book_summary(hs.result(),"hyperliquid")
            entry["books"]={"binance":bb,"hyperliquid":hb}
            if bb["ok"] and hb["ok"]:
                entry["receive_skew_ms"]=abs(bb["received_ms"]-hb["received_ms"])
                entry["source_skew_ms"]=abs(bb["book_ms"]-hb["book_ms"]) if bb["book_ms"] is not None and hb["book_ms"] is not None else None
            bp=pool.submit(request,out,asset+"_binance_mark",BINANCE+"/fapi/v1/premiumIndex",{"symbol":bc["symbol"]})
            bf=pool.submit(request,out,asset+"_binance_funding",BINANCE+"/fapi/v1/fundingRate",{"symbol":bc["symbol"],"startTime":start,"endTime":end,"limit":1000})
            entry["binance_mark_received"]=bp.result()["ok"]
            br=bf.result()
            hr=request(out,asset+"_hl_funding",HL,{"type":"fundingHistory","coin":asset,"startTime":start,"endTime":end},True)
            entry["funding"]={"binance":funding_summary(br,"binance"),"hyperliquid":funding_summary(hr,"hyperliquid")}
            entry["status"]="books_received" if bb["ok"] and hb["ok"] else "book_error"
            print(json.dumps(entry,ensure_ascii=False),flush=True)
            time.sleep(1)
    report["finished_ms"]=utc_ms()
    save(out/"report.json",report)
    print("REPORT:",out/"report.json",flush=True)
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets",nargs="+",default=DEFAULT_ASSETS)
    args=parser.parse_args()
    assets=list(dict.fromkeys(a.upper() for a in args.assets))
    if len(assets)>8 or any(not a.isascii() or not a.isalnum() or len(a)>20 for a in assets):
        parser.error("Specify at most 8 simple asset symbols")
    report=run(assets)
    return 0 if any(e.get("status")=="books_received" for e in report["assets"].values()) else 1

if __name__=="__main__":
    raise SystemExit(main())
