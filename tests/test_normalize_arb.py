import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import normalize_arb as n

class NormalizeTests(unittest.TestCase):
    def test_units(self):
        self.assertEqual(n.numeric("−0.0092% /8h","pct"),-0.0092)
        self.assertEqual(n.numeric("-$548","usd"),-548)
        self.assertEqual(n.numeric("$1.7M","usd"),1700000)
        self.assertIsNone(n.numeric(None,"usd"))
        with self.assertRaises(ValueError):
            n.numeric("unknown","usd")

    def test_structured_and_text(self):
        p={"facts":{}}
        self.assertEqual(n.unpack({"result":{"structuredContent":p}}),p)
        self.assertEqual(n.unpack({"result":{"content":[{"type":"text","text":json.dumps(p)}]}}),p)
        with self.assertRaises(ValueError):
            n.unpack({"result":{"isError":True}})

    def test_hybrid_fields_not_pnl(self):
        row={"asset":"ZEC","long":"A","short":"B","funding_now":"−0.0092% /8h","price_gap_now":"0.138%","would_leave_after_costs":"$11"}
        val=n.observation("id","arbitrage_ideas","ideas",1,row,"price spread")
        self.assertEqual(val[8],-0.0092)
        self.assertIsNone(val[13])
        self.assertEqual(val[14],11)

    def test_rebuild_partial_legacy_and_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            raw=root/"raw"
            a=raw/"20261208T172945Z"
            a.mkdir(parents=True)
            b=raw/"20261211T015040Z_54486e2f"
            b.mkdir()
            (b/"capture_status.json").write_text(json.dumps({"complete":False}))
            (raw/"20261211T020000Z_aaaaaaaa").mkdir()
            payload={"size_usd":10000,"asof":"2026-12-11T01:50:40.522Z","facts":{"pairs":[],"best_after_costs":[]},
                "table":{"head":["Asset","Long","Short","Spread /8h","Paid, before costs","After costs $10k"],
                "rows":[["BTC","A","B","+0.1% /8h","0.5%",None]]}}
            for folder in (a,b):
                (folder/"best_funding_pairs.json").write_text(json.dumps({"result":{"structuredContent":payload}}))
            db=root/"research.sqlite3"
            for _ in range(2):
                counts=n.rebuild(raw,db)
                self.assertEqual(counts,{"captures":2,"responses":2,"observations":2,"ranked_candidates":2,"issues":5})
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM observations WHERE funding_net_7d_usd IS NULL").fetchone()[0],2)
                self.assertEqual(conn.execute("SELECT count(*) FROM captures WHERE state='legacy_unverified'").fetchone()[0],1)

if __name__=="__main__":
    unittest.main()
