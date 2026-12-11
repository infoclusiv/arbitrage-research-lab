import sys
import tempfile
import unittest
import sqlite3
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import normalize_arb as n
import dashboard as d

class DashboardTests(unittest.TestCase):
    def test_empty_and_readonly(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"index.db"
            with closing(sqlite3.connect(db)) as conn:
                conn.executescript(n.SCHEMA)
            self.assertEqual(d.snapshot(db)["counts"]["captures"],0)
            self.assertIsNone(d.snapshot(db)["latest"])
            with closing(d.connect(db)) as conn:
                with self.assertRaises(sqlite3.OperationalError):
                    conn.execute("DELETE FROM captures")

    def test_dedup_and_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"index.db"
            with closing(sqlite3.connect(db)) as conn, conn:
                conn.executescript(n.SCHEMA)
                conn.execute("INSERT INTO captures VALUES (?,?,?,?,?)",("id","2026-12-11T01:50:40+00:00","complete","key","{}"))
                for tool in ("best_funding_pairs","arbitrage_ideas"):
                    conn.execute("INSERT INTO responses VALUES (?,?,?,?,?,?,?,?)",("id",tool,"2026-12-11T01:50:40+00:00",10000,"scope","{}",None,"raw"))
                    for section in ("pairs","table"):
                        row={"asset":"BTC","long":"A","short":"B","spread_now":"0.1% /8h","after_costs":"$3"}
                        conn.execute("INSERT INTO observations VALUES ("+",".join("?" for _ in range(19))+")",n.observation("id",tool,section,1,row,"funding"))
            snap=d.snapshot(db)
            self.assertEqual(snap["counts"]["observations"],4)
            self.assertEqual(snap["counts"]["candidate_capture_records"],1)
            self.assertEqual(len(snap["candidates"]),2)
            self.assertTrue(all(r["section"]=="pairs" for r in snap["candidates"]))
            params={k:[v] for k,v in dict(asset="BTC",long_venue="A",short_venue="B",tool="best_funding_pairs",kind="funding").items()}
            self.assertEqual(len(d.history(db,params)),1)
            with self.assertRaises(ValueError):
                d.history(db,{})
