"""Exercise the client with no network, no model and no third-party packages."""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))

import chart
import replay
import verify


class OfflineTests(unittest.TestCase):
    def test_measurements_and_chart(self):
        with contextlib.redirect_stdout(io.StringIO()):
            verify.main()
        svg = chart.chart()
        ElementTree.fromstring(svg)
        self.assertEqual(svg, (ROOT / "assets/throughput.svg").read_text(encoding="utf-8"))

    def test_preview_never_connects(self):
        for tag in ("A6", "M1", "M2", "M3"):
            with patch("sys.argv", ["replay", tag]), contextlib.redirect_stdout(io.StringIO()), \
                    patch("http.client.HTTPConnection", side_effect=AssertionError("network")):
                replay.main()

    def test_refuse_busy_or_unexpected_sessions(self):
        state = dict(model=replay.MODEL, loaded=True, context={"native": 1048576},
                     activity={"in_flight": 0}, last_timings=None)
        replay.assert_ready(state, 1048576, None)
        for change in (dict(model="other"), dict(loaded=False), dict(context={"native": 262144}),
                       dict(activity={"in_flight": 1}), dict(last_timings={"cache_n": 100})):
            with self.assertRaises(RuntimeError):
                replay.assert_ready({**state, **change}, 1048576, None)

    def test_streamed_answer_and_usage(self):
        with patch("http.client.HTTPConnection") as connect:
            conn = connect.return_value
            response = conn.getresponse.return_value
            response.status = 200
            response.__iter__.return_value = [
                b": comment\n", b'data: {"choices":[{"delta":{"content":"value"}}]}\n',
                b'data: {"choices":[],"usage":{"completion_tokens":1}}\n', b'data: [DONE]\n']
            answer, _, _, usage = replay.complete([dict(role="user", content="example")], 12)
            self.assertEqual((answer, usage["completion_tokens"]), ("value", 1))
            self.assertEqual(connect.call_args.args, ("127.0.0.1", 18212))
            body = json.loads(conn.request.call_args.args[2])
            self.assertEqual((body["seed"], body["max_completion_tokens"]), (42, 12))
            conn.close.assert_called_once()

    def test_partial_stream_is_rejected(self):
        with patch("http.client.HTTPConnection") as connect:
            response = connect.return_value.getresponse.return_value
            response.status = 200
            response.__iter__.return_value = [b'data: {"choices":[{"delta":{"content":"x"}}]}\n']
            with self.assertRaises(RuntimeError):
                replay.complete([], 1)

    def test_duplicate_answer_does_not_score(self):
        data = {"0000132": {"units": "9062"}}
        answer = "0000132: 9062\n0000132: 9000"
        result = replay.score("raw-b", answer, "Find 0000132", {}, data)
        self.assertEqual(result, "fields 0/1")


if __name__ == "__main__":
    unittest.main()
