import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import watch_venues as w

class WatchVenueTests(unittest.TestCase):
    def books(self):
        b={"ok":True,"received_ms":1200,"latency_ms":200,"payload":{"bids":[["99","100"]],"asks":[["100","100"]],"T":1000}}
        h={"ok":True,"received_ms":1250,"latency_ms":250,"payload":{"levels":[[{"px":"102","sz":"100"}],[{"px":"103","sz":"100"}]],"time":1000}}
        return b,h

    def test_depth_walk(self):
        self.assertEqual(w.vwap([(101,2),(100,1)],2,True),100.5)
        self.assertEqual(w.vwap([(100,1),(101,2)],2,False),101)
        self.assertIsNone(w.vwap([(100,1)],2,True))

    def test_same_quantity_and_roundtrip(self):
        quality,_,_,m=w.pair_metrics(*self.books())
        self.assertEqual(quality,"fresh")
        a=m["depth_scenarios"][0]
        self.assertAlmostEqual(a["base_quantity_unrounded"],100/99.5)
        self.assertAlmostEqual(a["entry_gap_pct_reference"],200/99.5)
        self.assertAlmostEqual(a["immediate_roundtrip_pct_reference"],-200/99.5)
        self.assertIsNone(m["depth_scenarios"][-1]["entry_gap_pct_reference"])

    def test_stale_skew_and_missing(self):
        b,h=self.books()
        h["payload"]["time"]=-2000
        self.assertEqual(w.pair_metrics(b,h)[0],"stale_or_clock_mismatch")
        h["payload"]["time"]=100
        b["payload"]["T"]=1150
        self.assertEqual(w.pair_metrics(b,h)[0],"unsynchronized")
        h["payload"].pop("time")
        self.assertEqual(w.pair_metrics(b,h)[0],"missing_source_time")

    def test_cooldown(self):
        self.assertIsNone(w.cooldown([{"ok":False,"http_status":418}]))
        self.assertEqual(w.cooldown([{"ok":False,"http_status":429,"retry_after":"120"}]),120)
        self.assertEqual(w.cooldown([{"ok":False,"http_status":520}]),15)
        self.assertEqual(w.cooldown([{"ok":True}]),0)
