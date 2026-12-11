import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import probe_venues as p

class VenueProbeTests(unittest.TestCase):
    def test_contract_filter(self):
        row={"symbol":"BTCUSDT","baseAsset":"BTC","quoteAsset":"USDT","marginAsset":"USDT","contractType":"PERPETUAL","status":"TRADING"}
        meta={"ok":True,"payload":{"symbols":[row]}}
        self.assertEqual(p.binance_contract(meta,"BTC"),row)
        row["status"]="BREAK"
        self.assertIsNone(p.binance_contract(meta,"BTC"))
        self.assertIsNone(p.binance_contract({"ok":False},"BTC"))

    def test_hl_contract(self):
        meta={"ok":True,"payload":[{"universe":[{"name":"BTC"},{"name":"ETH","isDelisted":True}]},[{"funding":"0.01"},{}]]}
        self.assertEqual(p.hl_contract(meta,"BTC")["context"]["funding"],"0.01")
        self.assertIsNone(p.hl_contract(meta,"ETH"))

    def test_book(self):
        response={"ok":True,"received_ms":1100,"latency_ms":20,"payload":{"bids":[["99","2"]],"asks":[["100","3"]],"T":1000}}
        row=p.book_summary(response,"binance")
        self.assertTrue(row["ok"])
        self.assertEqual(row["age_ms"],100)
        self.assertEqual(row["ask_depth_quote"],300)
        response["payload"]["asks"]=[["98","1"]]
        self.assertFalse(p.book_summary(response,"binance")["ok"])

    def test_hl_book_and_funding_intervals(self):
        response={"ok":True,"received_ms":1100,"latency_ms":20,"payload":{"levels":[[{"px":"99","sz":"2"}],[{"px":"100","sz":"3"}]],"time":1000}}
        self.assertEqual(p.book_summary(response,"hyperliquid")["bid"],99)
        history={"ok":True,"payload":[{"time":3600000,"fundingRate":"0.001"},{"time":7200000,"fundingRate":"-0.002"}]}
        self.assertEqual(p.funding_summary(history,"hyperliquid")["observed_intervals_hours"],[1.0])
        self.assertFalse(p.funding_summary({"ok":True,"payload":{}},"hyperliquid")["ok"])
