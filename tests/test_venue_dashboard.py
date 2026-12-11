import sys,json,sqlite3,tempfile,zlib,unittest
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import venue_dashboard as v
import watch_venues as w

class VenueDashboardTests(unittest.TestCase):
    def test_gap_and_quality(self):
        def row(t,q,e,x):
            m={"depth_scenarios":[{"nominal_reference":250,"direction":"binance_long",
                 "entry_gap_pct_reference":e,"exit_gap_pct_reference":x,
                 "immediate_roundtrip_pct_reference":e-x}]}
            return dict(observed_ms=t,quality=q,source_skew_ms=2,receive_skew_ms=2,metrics_json=json.dumps(m))
        d=v.analyze([row(0,"fresh",1,2),row(10000,"fresh",1,3),row(20000,"stale",9,10),
                     row(30000,"fresh",1,4),row(70000,"fresh",1,5)],250,"binance_long")
        self.assertEqual(d["fresh"],4)
        self.assertEqual(d["exit_change_stats"]["n"],1)
        self.assertEqual(d["exit_change_stats"]["max"],1)
        self.assertEqual(d["gaps_over_30s"],1)
        self.assertIsNone(d["points"][2]["entry"])
        self.assertEqual(d["depth"][1]["roundtrip"],4)

    def test_funding_dedup_and_revision(self):
        def row(venue,rate,received):
            key="fundingTime" if venue=="binance" else "time"
            return dict(venue=venue,received_ms=received,envelope_zlib=zlib.compress(json.dumps({"payload":[{key:100,"fundingRate":rate}]}).encode()))
        events,invalid=v.funding_events([row("binance",".001",200),row("binance",".002",300),row("hyperliquid",".001",300)],0,500)
        self.assertEqual(len(events),2)
        self.assertEqual(events[0]["rate_pct"],.2)
        self.assertTrue(events[0]["revised"])
        self.assertEqual(invalid,0)

    def test_empty_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"venue.db"
            with closing(sqlite3.connect(db)) as conn:
                conn.executescript(w.SCHEMA)
            d=v.snapshot(db,{},now_ms=200000000)
            self.assertEqual(d["total"],0)
            self.assertIsNone(d["entry_stats"]["median"])
            with self.assertRaises(ValueError):
                v.snapshot(db,{"hours":["999"]})
