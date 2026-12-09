"""Exercise the MCP stdio entry point with deterministic, offline timings."""

import io
import json
import unittest
from unittest.mock import patch

import server


class GeoReadinessTimingTest(unittest.TestCase):
    def audit_score(self, headers_ms, body_ms):
        now_ms = 0
        sample_reads = []
        html = b'<link rel="canonical"><script type="application/ld+json"></script>'

        class Response:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def read(self, length):
                nonlocal now_ms
                sample_reads.append(length)
                now_ms += body_ms
                return html

        def open_url(request, *, timeout):
            nonlocal now_ms
            if request.get_method() == "GET":
                now_ms += headers_ms
            return Response()

        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "check_url_geo_readiness",
                "arguments": {"url": "https://example.com"},
            },
        }
        output = io.StringIO()
        with (
            patch.object(server.urllib.request, "urlopen", side_effect=open_url) as urlopen,
            patch.object(server.time, "perf_counter", side_effect=lambda: now_ms / 1000),
            patch.object(server.sys, "stdin", io.StringIO(json.dumps(request) + "\n")),
            patch.object(server.sys, "stdout", output),
        ):
            server.main()

        self.assertEqual(sample_reads, [120000])
        self.assertEqual(
            [(call.args[0].get_method(), call.args[0].full_url) for call in urlopen.call_args_list],
            [("GET", "https://example.com"), ("HEAD", "https://example.com/llms.txt")],
        )
        response = json.loads(output.getvalue())
        self.assertEqual(response["id"], 1)
        self.assertFalse(response["result"]["isError"])
        return response["result"]["content"][0]["text"]

    def test_slow_html_does_not_reduce_score_if_headers_arrive_quickly(self):
        result = self.audit_score(headers_ms=100, body_ms=1000)
        self.assertIn("example.com: 100/100", result)
        self.assertIn("Time to response headers: 100 ms (TTFB proxy;", result)

    def test_slow_response_headers_still_reduce_score(self):
        result = self.audit_score(headers_ms=900, body_ms=0)
        self.assertIn("example.com: 70/100", result)
        self.assertIn("Time to response headers: 900 ms (TTFB proxy;", result)


if __name__ == "__main__":
    unittest.main()
