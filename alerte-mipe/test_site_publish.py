"""Offline PARTENER.EU site publication regression tests."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import mipe_alerte as app


class SitePublication(unittest.TestCase):
    def simulate(self, result, expected):
        site = Mock()
        site.build_site.return_value = {"index.html": "test"}
        api = Mock(side_effect=[
            (200, {}), (200, []), (200, {"object": {"sha": "base"}}),
            (200, {"tree": {"sha": "old"}}), (201, {"sha": "tree"}),
            (201, {"sha": "target"}), result,
        ])
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {}, clear=True), patch.multiple(
            app, STATE_DIR=Path(folder), GH_TOKEN="offline", DRY_RUN=False,
            fetch_calls=Mock(return_value=[]), check_mti=Mock(), site_log=Mock(),
            load_site_nou=Mock(return_value=site), gh=api, send=Mock(), publish_snapshot=Mock()
        ):
            state = Path(folder) / "state.json"
            state.write_text(json.dumps({"calls": {}, "sitePaths": ["partener-eu/web/apel/old/index.html"]}))
            self.assertEqual(app.main(), expected)
            app.send.assert_not_called()
            app.publish_snapshot.assert_called_once()
            self.assertEqual(api.call_count, 7)
            self.assertEqual(api.call_args.args[0], "PATCH")
            saved = json.loads(state.read_text())
            self.assertIn("lastSuccess", saved)
            self.assertEqual(saved["sitePaths"], ["partener-eu/web/apel/old/index.html"] if expected else ["partener-eu/web/index.html"])

    def test_missing_ref(self):
        self.simulate((404, {}), 2)

    def test_wrong_sha(self):
        self.simulate((200, {"object": {"sha": "base"}}), 2)

    def test_conflict(self):
        self.simulate(RuntimeError("conflict"), 2)

    def test_confirmed(self):
        self.simulate((200, {"object": {"sha": "target"}}), 0)


if __name__ == "__main__":
    unittest.main()
