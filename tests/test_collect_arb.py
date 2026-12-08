import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import collect_arb as c

class CollectorTests(unittest.TestCase):
    def test_json(self):
        self.assertEqual(c.decode_response('{"id":1,"result":{}}', "application/json", 1)["id"], 1)
    def test_sse(self):
        self.assertEqual(c.decode_response('data: {"id":2,"result":{}}\n\n', "text/event-stream", 2)["id"], 2)
    def test_custom_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "budget.db"
            c.reserve(db, 1)
            with self.assertRaises(RuntimeError):
                c.reserve(db, 1)
            db.unlink()  # Must work even on Windows after a rejected reservation.

    def test_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "budget.db"
            for _ in range(c.LIMIT):
                c.reserve(db)
            with self.assertRaises(RuntimeError):
                c.reserve(db)

if __name__ == "__main__":
    unittest.main()
