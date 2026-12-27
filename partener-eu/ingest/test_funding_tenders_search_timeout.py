"""Offline regression tests for EC Search acquisition (no network)."""
import hashlib
import unittest
from unittest.mock import MagicMock

import funding_tenders_fetch as ft


class SearchTimeoutTest(unittest.TestCase):
    def request(self, delay, endpoint=ft.SEARCH_ENDPOINT, text="***", page=1, raw=b"{}"):
        opener = MagicMock()
        response = MagicMock(status=200)
        response.__enter__.return_value = response
        response.headers = {"Content-Type": "application/json"}
        response.geturl.return_value = endpoint
        response.read.return_value = raw

        def open_once(req, timeout):
            if delay > timeout:
                raise TimeoutError("simulated slow response")
            return response

        opener.open.side_effect = open_once
        try:
            return ft._safe_json_post(endpoint, text=text, page_size=5, page_number=page,
                                      parts={"query": ft.default_query()}, opener=opener)
        finally:
            opener.open.assert_called_once()

    def test_slow_catalogue_keeps_evidence(self):
        payload, raw, receipt = self.request(45)
        self.assertEqual(payload, {})
        self.assertEqual(receipt["sha256"], hashlib.sha256(raw).hexdigest())

    def test_timeout_still_fails_closed(self):
        with self.assertRaises(TimeoutError):
            self.request(61)

    def test_other_queries_keep_short_budget(self):
        for options in ({"endpoint": ft.FACET_ENDPOINT}, {"text": "TOPIC"}, {"page": 2}):
            with self.subTest(options=options), self.assertRaises(TimeoutError):
                self.request(31, **options)

    def test_invalid_json_still_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid UTF-8 JSON"):
            self.request(10, raw=b"not-json")


if __name__ == "__main__":
    unittest.main()
