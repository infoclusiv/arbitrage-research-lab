import sys
import tempfile
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError, URLError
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

    def test_http_520_is_retryable(self):
        result = c.failure_policy(HTTPError(c.URL, 520, "unknown", {}, None), 1200)
        self.assertTrue(result.retryable)
        self.assertEqual(c.next_delay(result, 1, 1200), 60)
        self.assertEqual(c.next_delay(result, 2, 1200), 120)

    def test_429_honors_retry_after(self):
        result = c.failure_policy(HTTPError(c.URL, 429, "limited", {"Retry-After": "7200"}, None), 1200)
        self.assertGreaterEqual(c.next_delay(result, 1, 1200), 7200)

    def test_auth_failure_is_fatal(self):
        for code in (401, 403):
            self.assertFalse(c.failure_policy(HTTPError(c.URL, code, "denied", {}, None), 1200).retryable)

    def test_network_retry(self):
        self.assertTrue(c.failure_policy(URLError("offline"), 1200).retryable)

    def test_budget_backoff(self):
        result = c.failure_policy(c.BudgetExhausted("limit"), 1200)
        self.assertGreaterEqual(c.next_delay(result, 1, 1200), 1200)

    def test_watch_recovers_and_resets_backoff(self):
        capture = Mock(side_effect=[c.CaptureResult(1, True), c.CaptureResult(1, True), c.CaptureResult(0), c.CaptureResult(1, True), c.CaptureResult(1)])
        sleep = Mock()
        self.assertEqual(c.watch_loop("arb_test", True, 1200, capture, sleep), 1)
        self.assertEqual([x.args[0] for x in sleep.call_args_list], [60, 120, 1200, 60])
        self.assertEqual(capture.call_count, 5)

    def test_one_shot_does_not_retry(self):
        capture = Mock(return_value=c.CaptureResult(1, True))
        sleep = Mock()
        self.assertEqual(c.watch_loop("", False, 1200, capture, sleep), 1)
        sleep.assert_not_called()
        capture.assert_called_once()

    def test_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "budget.db"
            for _ in range(c.LIMIT):
                c.reserve(db)
            with self.assertRaises(RuntimeError):
                c.reserve(db)

if __name__ == "__main__":
    unittest.main()
