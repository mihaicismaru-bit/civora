"""Hermetic sequential replay for the MFF health ledger; no network or publication."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('mff_probe', Path(__file__).resolve().parents[1] / 'ingest' / 'mff_2028_probe.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
SRC = dict(id='SRC-TEST', url='https://fed.mai.gov.ro/test/', tier='T1', **{'class': 'romania_sectoral_preparation'}, stage='ROMANIA_PREPARATION')
T0, T1, T2, T3, T4 = [f'2026-11-{n:02d}T00:00:00Z' for n in range(25, 30)]
A, B = 'a' * 64, 'b' * 64


class LedgerReplay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name) / 'state.json'
        self.reg = Path(tmp.name) / 'registry.json'
        self.reg.write_text(json.dumps({'sources': [SRC]}))
        self.addCleanup(patch.stopall)
        patch.object(probe, 'REG', self.reg).start()
        patch.object(probe, 'STATE', self.state).start()

    def step(self, stamp, digest=None):
        result = dict(ok=True, semantic_sha256=digest) if digest else None
        with patch.object(probe, 'now', return_value=stamp), patch.object(probe, 'fetch', return_value=result, side_effect=None if result else OSError('synthetic 403')), contextlib.redirect_stdout(io.StringIO()):
            probe.main()
        out = json.loads(self.state.read_text())
        row = out['sources'][0]
        self.assertEqual(out['summary']['review_required'], int(row['review_required']))
        for flag in ('auto_promote_legislative_stage', 'open_call_authorized', 'publish_authorized'):
            self.assertIs(row[flag], False)
        return row

    def test_change_repeat_failure_recovery(self):
        self.assertFalse(self.step(T0, A)['review_required'])
        changed = self.step(T1, B)
        self.assertTrue(changed['semantic_hash_changed'])
        repeat = self.step(T2, B)
        self.assertFalse(repeat['semantic_hash_changed'])
        self.assertTrue(repeat['review_required'])
        failed = self.step(T3)
        self.assertEqual(failed['health'], 'FAIL')
        self.assertNotIn('semantic_sha256', failed)
        self.assertEqual(failed['last_known_semantic_sha256'], B)
        self.assertEqual(failed['last_known_observed_at'], T2)
        self.assertEqual(failed['review_pending_since'], T1)
        recovered = self.step(T4, A)
        self.assertTrue(recovered['semantic_hash_changed'])
        self.assertTrue(recovered['review_required'])
        self.assertEqual(recovered['review_pending_since'], T1)

    def test_failure_then_changed(self):
        self.step(T0, A)
        failed = self.step(T1)
        self.assertFalse(failed['review_required'])
        self.assertEqual(failed['last_known_semantic_sha256'], A)
        self.assertTrue(self.step(T2, B)['review_required'])

    def test_legacy_pending(self):
        self.state.write_text(json.dumps({'observed_at': T0, 'sources': [dict(SRC, ok=True, health='PASS', semantic_sha256=A, review_required=True)]}))
        row = self.step(T1, A)
        self.assertTrue(row['review_required'])
        self.assertEqual(row['review_pending_since'], T0)

    def test_initial_failure(self):
        row = self.step(T0)
        self.assertIsNone(row['last_known_semantic_sha256'])
        self.assertIsNone(row['last_known_observed_at'])
        self.assertFalse(self.step(T1, A)['review_required'])

    def test_identity_change_preserves_file(self):
        self.step(T0, A)
        before = self.state.read_bytes()
        self.reg.write_text(json.dumps({'sources': [dict(SRC, url=SRC['url'] + 'other')]}))
        with self.assertRaises(ValueError):
            self.step(T1, B)
        self.assertEqual(self.state.read_bytes(), before)

    def test_invalid_prior_digest_preserves_file(self):
        self.state.write_text(json.dumps({'observed_at': T0, 'sources': [dict(SRC, ok=True, health='PASS', semantic_sha256='bad')]}))
        before = self.state.read_bytes()
        with self.assertRaises(ValueError):
            self.step(T1, A)
        self.assertEqual(self.state.read_bytes(), before)

    def test_invalid_json_preserves_file(self):
        self.state.write_text('{')
        with self.assertRaises(ValueError):
            self.step(T1, A)
        self.assertEqual(self.state.read_text(), '{')

    def test_duplicate_prior_preserves_file(self):
        self.state.write_text(json.dumps({'observed_at': T0, 'sources': [SRC, SRC]}))
        before = self.state.read_bytes()
        with self.assertRaises(ValueError):
            self.step(T1, A)
        self.assertEqual(self.state.read_bytes(), before)


    def assert_registry_blocked(self, sources):
        before = self.state.read_bytes() if self.state.exists() else None
        self.reg.write_text(json.dumps({'sources': sources}))
        with patch.object(probe, 'fetch') as fetch:
            with self.assertRaises(ValueError):
                probe.main()
            fetch.assert_not_called()
        self.assertEqual(self.state.read_bytes() if self.state.exists() else None, before)

    def test_duplicate_current_blocked_before_fetch(self):
        self.step(T0, A)
        self.assert_registry_blocked([SRC, SRC])

    def test_removed_pending_source_preserved(self):
        self.step(T0, A)
        self.step(T1, B)
        self.assert_registry_blocked([dict(SRC, id='SRC-NEW')])

    def test_removed_quiet_source_preserved(self):
        self.step(T0, A)
        self.assert_registry_blocked([dict(SRC, id='SRC-NEW')])

    def test_empty_registry_blocked_on_first_run(self):
        self.assert_registry_blocked([])

    def test_new_source_allowed_without_losing_pending(self):
        self.step(T0, A)
        self.step(T1, B)
        self.reg.write_text(json.dumps({'sources': [SRC, dict(SRC, id='SRC-NEW')]}))
        self.assertTrue(self.step(T2, B)['review_required'])
        rows = json.loads(self.state.read_text())['sources']
        self.assertEqual(len(rows), 2)
        self.assertFalse(rows[1]['review_required'])



class ResponseAdmission(unittest.TestCase):
    def response(self, raw=b'<html>Official document</html>', status=200, ctype='text/html', final_url=SRC['url'], declared=None):
        from unittest.mock import MagicMock
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = status
        response.geturl.return_value = final_url
        response.headers = {'content-type': ctype}
        if declared is not None:
            response.headers['content-length'] = declared
        response.read.side_effect = lambda limit: raw[:limit]
        return response

    def acquire(self, **kwargs):
        with patch.object(probe.urllib.request, 'urlopen', return_value=self.response(**kwargs)):
            return probe.fetch(SRC['url'])

    def test_complete_html_has_raw_digest(self):
        import hashlib
        raw = b'<html>Official document</html>'
        result = self.acquire(raw=raw, declared=str(len(raw)))
        self.assertTrue(result['ok'])
        self.assertEqual(result['raw_sha256'], hashlib.sha256(raw).hexdigest())

    def test_incomplete_or_untrusted_response_rejected(self):
        for kwargs in (
            {'status': 206}, {'status': 204}, {'ctype': 'application/json'},
            {'raw': b''}, {'raw': b'<script>hidden</script>'},
            {'declared': '999'}, {'declared': 'invalid'},
            {'final_url': 'https://other.example/test/'},
            {'final_url': SRC['url'].replace('https:', 'http:')},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.acquire(**kwargs)

    def test_same_origin_document_substitution_rejected(self):
        for final_url in (
            'https://fed.mai.gov.ro/',
            'https://fed.mai.gov.ro/login',
            SRC['url'] + '?error=1',
        ):
            with self.subTest(final_url=final_url), self.assertRaises(ValueError):
                self.acquire(final_url=final_url)

    def test_same_origin_substitution_preserves_lkg(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            reg, state = Path(d) / 'reg.json', Path(d) / 'state.json'
            reg.write_text(json.dumps({'sources': [SRC]}))
            with patch.object(probe, 'REG', reg), patch.object(probe, 'STATE', state), contextlib.redirect_stdout(io.StringIO()):
                for final_url, raw in (
                    (SRC['url'], b'<html>A</html>'),
                    (SRC['url'], b'<html>B</html>'),
                    ('https://fed.mai.gov.ro/', b'<html>Home</html>'),
                ):
                    with patch.object(probe.urllib.request, 'urlopen', return_value=self.response(raw=raw, final_url=final_url)):
                        probe.main()
            row = json.loads(state.read_text())['sources'][0]
            self.assertEqual(row['health'], 'FAIL')
            self.assertEqual(row['last_known_semantic_sha256'], hashlib.sha256(b'B').hexdigest())
            self.assertTrue(row['review_required'])
            self.assertFalse(row['open_call_authorized'])

    def test_oversize_response_rejected_not_silently_truncated(self):
        with patch.object(probe, 'MAX_RESPONSE_BYTES', 16):
            with self.assertRaises(ValueError):
                self.acquire(raw=b'<html>Official document</html>')

    def test_known_http_200_interstitials_rejected(self):
        for title in ('Access denied', 'Just a moment...', 'Verify you are human',
                      'Attention required!', 'Bot verification', 'Sign in to continue',
                      'Service unavailable', 'Page not found', 'Forbidden', 'Error 503',
                      'Access&nbsp;denied'):
            with self.subTest(title=title), self.assertRaises(ValueError):
                self.acquire(raw=f'<html><title>{title}</title><body>Official-looking navigation and text</body></html>'.encode())

    def test_non_identity_content_encoding_rejected(self):
        for encoding in ('gzip', 'br', 'deflate', 'identity, gzip'):
            response = self.response()
            response.headers['content-encoding'] = encoding
            with self.subTest(encoding=encoding), patch.object(probe.urllib.request, 'urlopen', return_value=response), self.assertRaises(ValueError):
                probe.fetch(SRC['url'])

    def test_official_document_mentions_error_without_error_title(self):
        for encoding in (None, 'identity', ' IDENTITY '):
            response = self.response(raw=b'<html><title>EU budget 2028-2034</title><body>Access denied is discussed in the report.</body></html>')
            if encoding is not None:
                response.headers['content-encoding'] = encoding
            with self.subTest(encoding=encoding), patch.object(probe.urllib.request, 'urlopen', return_value=response):
                self.assertTrue(probe.fetch(SRC['url'])['ok'])

    def test_soft_error_and_encoded_body_preserve_lkg(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            reg, state = Path(d) / 'reg.json', Path(d) / 'state.json'
            reg.write_text(json.dumps({'sources': [SRC]}))
            with patch.object(probe, 'REG', reg), patch.object(probe, 'STATE', state), contextlib.redirect_stdout(io.StringIO()):
                for raw, encoding in (
                    (b'<html>A</html>', None), (b'<html>B</html>', None),
                    (b'<html><title>Just a moment...</title></html>', None),
                    (b'<html>C</html>', 'gzip'),
                ):
                    response = self.response(raw=raw)
                    if encoding is not None:
                        response.headers['content-encoding'] = encoding
                    with patch.object(probe.urllib.request, 'urlopen', return_value=response):
                        probe.main()
            row = json.loads(state.read_text())['sources'][0]
            self.assertEqual(row['health'], 'FAIL')
            self.assertEqual(row['last_known_semantic_sha256'], hashlib.sha256(b'B').hexdigest())
            self.assertTrue(row['review_required'])
            self.assertFalse(row['open_call_authorized'])


if __name__ == '__main__':
    unittest.main()
