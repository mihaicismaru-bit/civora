#!/usr/bin/env python3
"""Regression tests for structured AFIR live-funds extraction."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / "partener-eu" / "ingest" / "build_afir_live_funds.py"
AFIR_INGEST = ROOT / "partener-eu" / "ingest" / "afir_ingest.py"

# Five-row fixture mirrors the live AFIR counter shape observed on 2026-09-24.
# It is a parser regression fixture only; it is not an authority/freshness
# substitute for the canonical AFIR fetch performed by the ingestion workflow.
FIXTURE = """<!doctype html><html><body>
<table>
<tr><th>Intervenția</th><th>Sector</th><th>Alocare sesiune/sector</th><th>Dată și oră lansare sesiune</th>
<th>Dată și oră închidere sesiune</th><th>Plafon depunere proiecte</th><th>Valoarea proiectelor depuse</th>
<th>Număr proiecte depuse</th><th>Fonduri disponibile</th></tr>
<tr><td colspan="9">Investiții în fermele de mici dimensiuni</td></tr>
<tr><td>DR-14</td><td><strong>Componenta LEGUMICULTURĂ</strong></td><td>30.000.000,00 EUR</td>
<td>01.09.2026 09:00:00</td><td>31.10.2026 15:59:59</td><td>45.000.000,00 EUR</td>
<td>283.310</td><td>6</td><td>44.716.690,00 EUR</td></tr>
<tr><td>DR-14</td><td>Componenta SECTOR ZOOTEHNIC</td><td>30.000.000,00 EUR</td>
<td>01.09.2026 09:00:00</td><td>31.10.2026 15:59:59</td><td>45.000.000,00 EUR</td>
<td>92.500</td><td>2</td><td>44.907.500,00 EUR</td></tr>
<tr><td>DR-14</td><td>Componenta ACHIZIȚII SIMPLE (INDIFERENT DE SECTOR)</td><td>18.000.000,00 EUR</td>
<td>01.09.2026 09:00:00</td><td>31.10.2026 15:59:59</td><td>27.000.000,00 EUR</td>
<td>8.166.102</td><td>173</td><td>18.833.898,00 EUR</td></tr>
<tr><td>DR-14</td><td>Componenta ALTE SECTOARE (PENTRU TOATE PROIECTELE CARE NU ÎNDEPLINESC CONDIȚIILE ÎNCADRĂRII ÎN CELELALTE COMPONENTE)</td><td>30.000.000,00 EUR</td>
<td>01.09.2026 09:00:00</td><td>31.10.2026 15:59:59</td><td>45.000.000,00 EUR</td>
<td>1.340.216</td><td>27</td><td>43.659.784,00 EUR</td></tr>
<tr><td>DR-18</td><td>Investiții în floricultură, plante medicinale și aromatice</td><td>5.000.000,00 EUR</td>
<td>01.09.2026 09:00:00</td><td>31.10.2026 15:59:59</td><td>7.500.000,00 EUR</td>
<td>190.863</td><td>2</td><td>7.309.137,00 EUR</td></tr>
</table></body></html>"""


EXHAUSTED_FIXTURE = """<!doctype html><html><body>
<table>
<tr><th>Intervenția</th><th>Sector</th><th>Alocare sesiune/sector</th><th>Dată și oră lansare sesiune</th>
<th>Dată și oră închidere sesiune</th><th>Plafon depunere proiecte</th><th>Valoarea proiectelor depuse</th>
<th>Număr proiecte depuse</th><th>Fonduri disponibile</th></tr>
<tr><td>DR-14</td><td>Componenta ACHIZIȚII SIMPLE (INDIFERENT DE SECTOR)</td><td>18.000.000,00 EUR</td>
<td>01.09.2026 09:00:00</td><td>06.10.2026 00:00:00</td><td>27.000.000,00 EUR</td>
<td>35.010.497</td><td>753</td><td>FONDURI EPUIZATE</td></tr>
</table></body></html>"""

def load_builder_module():
    sys.path.insert(0, str(BUILDER.parent))
    spec = importlib.util.spec_from_file_location("partener_afir_live_funds_builder", BUILDER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_ingest_module():
    spec = importlib.util.spec_from_file_location("partener_afir_ingest", AFIR_INGEST)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_hidden_counter_evidence() -> None:
    """A hidden official-looking row must never satisfy live counter authority."""
    builder = load_builder_module()
    raw = FIXTURE.encode("utf-8")
    expected = builder.parse_rows(builder.parse_table(raw))
    assert len(expected) == 5
    # An extra convincing DR row in a server-hidden table, table row or
    # descendant must not duplicate a component or overwrite public facts.
    forged = EXHAUSTED_FIXTURE.encode("utf-8")
    for opening, closing in (
        ('<div hidden>', '</div>'),
        ('<div inert>', '</div>'),
        ('<div aria-hidden="true">', '</div>'),
        ('<div class="d-none">', '</div>'),
        ('<div class="visually-hidden">', '</div>'),
        ('<div style="display:none">', '</div>'),
        ('<div style="visibility:hidden">', '</div>'),
        ('<div style="visibility:collapse">', '</div>'),
        ('<div style="content-visibility:hidden">', '</div>'),
        ('<div style="opacity:0">', '</div>'),
        ('<div style="opacity:0.0">', '</div>'),
        ('<div style="display:none" style="display:block">', '</div>'),
    ):
        disguised = (opening.encode() + forged + closing.encode() + raw)
        rows = builder.parse_rows(builder.parse_table(disguised))
        assert rows == expected, opening
        # Hidden-only proof cannot satisfy the dynamic hash-reconciliation
        # fallback even when the endpoint is an HTTP 200 HTML page.
        fake_corpus = {"items": [{
            "url": "https://www.afir.ro/finantare/contor-fonduri-disponibile/",
            "sha256": "0" * 64,
            "observedAt": "2026-11-16T00:00:00+00:00",
        }]}
        original = builder.load_source_bytes
        try:
            builder.load_source_bytes = lambda _url, _fixture: (
                opening.encode() + forged + closing.encode(),
                "text/html; charset=utf-8", 200
            )
            snapshot = builder.build_snapshot(fake_corpus, None)
        finally:
            builder.load_source_bytes = original
        assert snapshot["policy"]["publishableDedicatedSnapshot"] is False
        assert snapshot["policy"]["callStatusInferenceAllowed"] is False
        assert snapshot["rows"] == []

    row = ('<tr><td>DR-14</td><td>Componenta LEGUMICULTURĂ</td>'
           '<td>30.000.000,00 EUR</td><td>01.09.2026 09:00:00</td>'
           '<td>31.10.2026 15:59:59</td><td>45.000.000,00 EUR</td>'
           '<td>283.310</td><td>6</td><td>44.716.690,00 EUR</td></tr>')
    for marker in (' hidden', ' aria-hidden="true"', ' class="d-none"',
                   ' style="opacity:0"', ' style="content-visibility:hidden"'):
        augmented = FIXTURE.replace('</table>', '<tr' + marker + row[3:] + '</table>')
        rows = builder.parse_rows(builder.parse_table(augmented.encode("utf-8")))
        assert rows == expected, marker
    # Hidden text inside a visible material value must not contaminate it.
    augmented = FIXTURE.replace(
        '<td>44.716.690,00 EUR</td>',
        '<td><span aria-hidden="true">0 EUR</span>44.716.690,00 EUR</td>',
    )
    rows = builder.parse_rows(builder.parse_table(augmented.encode("utf-8")))
    assert rows == expected


def main() -> int:
    fixture_bytes = FIXTURE.encode("utf-8")
    fingerprint = hashlib.sha256(fixture_bytes).hexdigest()
    corpus = {
        "schemaVersion": 2,
        "source": "AFIR",
        "generatedAt": "2026-09-24T07:30:00+00:00",
        "items": [
            {
                "url": "https://www.afir.ro/finantare/contor-fonduri-disponibile/",
                "title": "Contor fonduri disponibile",
                "sha256": fingerprint,
                "observedAt": "2026-09-24T07:30:00+00:00",
                "materialChangeCandidate": True,
            }
        ],
    }
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        corpus_path = tmp / "corpus.json"
        fixture_path = tmp / "counter.html"
        output_path = tmp / "snapshot.json"
        corpus_path.write_text(json.dumps(corpus, ensure_ascii=False), encoding="utf-8")
        fixture_path.write_text(FIXTURE, encoding="utf-8")
        command = [
            sys.executable, str(BUILDER),
            "--corpus", str(corpus_path),
            "--output", str(output_path),
            "--html-fixture", str(fixture_path),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)
        first = output_path.read_bytes()
        payload = json.loads(first)
        subprocess.run(command, check=True, capture_output=True, text=True)
        assert first == output_path.read_bytes(), "snapshot must be byte-deterministic for identical evidence"

        drifted = dict(corpus)
        drifted["items"] = [dict(corpus["items"][0], sha256="0" * 64)]
        corpus_path.write_text(json.dumps(drifted, ensure_ascii=False), encoding="utf-8")
        drift = subprocess.run(command, check=False, capture_output=True, text=True)
        drift_report = json.loads(drift.stdout)
        assert drift.returncode == 2
        assert drift_report["attemptStatus"] == "DEGRADED_SOURCE_DRIFT"
        assert drift_report["lastKnownGoodPreserved"] is True
        assert output_path.read_bytes() == first, "source drift must preserve accepted LKG"

        invalid_html = b"<html><body>No structured counter</body></html>"
        invalid_corpus = dict(corpus)
        invalid_corpus["items"] = [dict(corpus["items"][0], sha256=hashlib.sha256(invalid_html).hexdigest())]
        corpus_path.write_text(json.dumps(invalid_corpus), encoding="utf-8")
        fixture_path.write_bytes(invalid_html)
        failed_parse = subprocess.run(command, check=False, capture_output=True, text=True)
        assert failed_parse.returncode == 2
        assert json.loads(failed_parse.stdout)["attemptStatus"] == "FAIL_PARSE"
        assert output_path.read_bytes() == first, "parse failure must preserve accepted LKG"
        # A partial recognized DR component or malformed amount/count is not
        # an acceptable smaller counter: reject the entire candidate and keep LKG.
        malformed_candidates = (
            FIXTURE.replace("<td>283.310</td>", "<td>1.2.3</td>", 1),
            FIXTURE.replace("<td>283.310</td>", "<td>NaN</td>", 1),
            FIXTURE.replace("<td>283.310</td>", "<td>1E3</td>", 1),
            FIXTURE.replace("<td>283.310</td>", "<td>-1</td>", 1),
            FIXTURE.replace("<td>6</td>", "<td>1x2</td>", 1),
            FIXTURE.replace("<td>6</td>", "<td>-1</td>", 1),
            FIXTURE.replace("<td>6</td>", "<td>1,5</td>", 1),
            FIXTURE.replace("<td>6</td>", "", 1),
            FIXTURE.replace("<strong>Componenta LEGUMICULTURĂ</strong>", "", 1),
            FIXTURE.replace("<td>6</td>", "<td>6</td><td>unexpected</td>", 1),
            FIXTURE.replace("31.10.2026 15:59:59", "31.08.2026 15:59:59", 1),
            FIXTURE.replace("31.10.2026 15:59:59", "01.09.2026 09:00:00", 1),
            FIXTURE.replace("01.09.2026 09:00:00", "29.03.2026 03:30:00", 1),
            FIXTURE.replace("31.10.2026 15:59:59", "25.10.2026 03:30:00", 1),
        )
        for malformed in malformed_candidates:
            assert malformed != FIXTURE
            raw = malformed.encode("utf-8")
            fixture_path.write_bytes(raw)
            malformed_corpus = dict(corpus, items=[
                dict(corpus["items"][0], sha256=hashlib.sha256(raw).hexdigest())
            ])
            corpus_path.write_text(json.dumps(malformed_corpus), encoding="utf-8")
            attempt = subprocess.run(command, check=False, capture_output=True, text=True)
            assert attempt.returncode == 2, attempt.stdout + attempt.stderr
            assert json.loads(attempt.stdout)["attemptStatus"] == "FAIL_PARSE"
            assert output_path.read_bytes() == first

        fixture_path.write_bytes(fixture_bytes)

        # The real AFIR counter mutates while submissions arrive. A second
        # canonical production fetch may therefore have a different byte hash
        # from the corpus observation only seconds earlier. If that exact live
        # response is HTTP 200 HTML and the structured DR table still parses,
        # the dedicated snapshot may reconcile the race transparently. Static
        # fixture drift above remains fail-closed.
        builder = load_builder_module()
        original_load_source_bytes = builder.load_source_bytes
        try:
            builder.load_source_bytes = lambda _url, _fixture: (
                fixture_bytes,
                "text/html; charset=utf-8",
                200,
            )
            live_reconciled = builder.build_snapshot(drifted, None)
        finally:
            builder.load_source_bytes = original_load_source_bytes
        assert live_reconciled["status"] == "PASS"
        assert live_reconciled["sourceFingerprintMatchesCorpus"] is False
        assert live_reconciled["sourceFingerprintReconciledFromCanonicalLiveFetch"] is True
        assert live_reconciled["policy"]["publishableDedicatedSnapshot"] is True
        assert (
            live_reconciled["policy"]["dynamicCounterReconciliation"]
            == "exact-canonical-live-fetch-with-valid-structured-rows"
        )
        assert live_reconciled["provenance"]["corpusObservedAt"] == corpus["items"][0]["observedAt"]
        assert live_reconciled["sourceObservedAt"] != corpus["items"][0]["observedAt"]

        # A matching URL suffix or matching payload hash cannot establish
        # authority. Exercise the real transport adapter, not its mock.
        official_url = corpus["items"][0]["url"]
        for url in (
            "https://example.invalid/finantare/contor-fonduri-disponibile/",
            "https://www.afir.ro.example.invalid/finantare/contor-fonduri-disponibile/",
            "http://www.afir.ro/finantare/contor-fonduri-disponibile/",
            official_url + "?copy=1",
        ):
            hostile = dict(corpus, items=[dict(corpus["items"][0], url=url)])
            try:
                builder.build_snapshot(hostile, fixture_path)
            except ValueError:
                pass
            else:
                raise AssertionError("noncanonical counter admitted: " + url)
        duplicate = dict(corpus, items=corpus["items"] * 2)
        try:
            builder.find_counter_item(duplicate)
        except ValueError:
            pass
        else:
            raise AssertionError("ambiguous counter identity admitted")

        original_fetch = builder.fetch
        response = dict(ok=True, url=official_url, status=200,
                        content_type="text/html; charset=utf-8", data=fixture_bytes)
        try:
            builder.fetch = lambda _url: response
            assert builder.build_snapshot(corpus)["status"] == "PASS"
            for changes in (
                {"url": "https://example.invalid/finantare/contor-fonduri-disponibile/"},
                {"url": "https://www.afir.ro/other-page/"},
                {"url": None},
                {"status": 206},
                {"content_type": "application/octet-stream"},
            ):
                builder.fetch = lambda _url: dict(response, **changes)
                try:
                    builder.build_snapshot(corpus)
                except builder.SourceTransportError:
                    pass
                else:
                    raise AssertionError("unverified live response admitted: " + str(changes))
        finally:
            builder.fetch = original_fetch

        # Re-establish a validated PASS snapshot, then reproduce the production
        # TLS/transport outage. The LKG must remain byte-identical and the
        # builder must return the workflow's accepted fail-closed exit code 2.
        corpus_path.write_text(json.dumps(corpus, ensure_ascii=False), encoding="utf-8")
        subprocess.run(command, check=True, capture_output=True, text=True)
        lkg_bytes = output_path.read_bytes()
        builder = load_builder_module()
        original_fetch = builder.fetch
        try:
            builder.fetch = lambda _url: {
                "ok": False,
                "status": None,
                "error": "URLError: <urlopen error _ssl.c:983: The handshake operation timed out>",
            }
            transport_status = builder.run(corpus_path, output_path, None)
            assert transport_status == 2
            assert output_path.read_bytes() == lkg_bytes, "transport outage must preserve LKG byte-for-byte"
            preserved = json.loads(output_path.read_text(encoding="utf-8"))
            assert preserved["status"] == "PASS"
            assert preserved["policy"]["publishableDedicatedSnapshot"] is True

            builder.fetch = lambda _url: dict(
                ok=True, url="https://example.invalid/finantare/contor-fonduri-disponibile/",
                status=200, content_type="text/html", data=fixture_bytes,
            )
            assert builder.run(corpus_path, output_path, None) == 2
            assert output_path.read_bytes() == lkg_bytes, "redirect rejection must preserve LKG"
            builder.fetch = lambda _url: {"ok": False, "error": "simulated outage"}

            corrupted = json.loads(lkg_bytes)
            corrupted["rows"][0]["availableFundsEur"] = "999.00"
            output_path.write_text(json.dumps(corrupted), encoding="utf-8")
            corrupt_bytes = output_path.read_bytes()
            assert builder.valid_last_known_good(output_path, corpus["items"][0]["url"]) is None
            assert builder.run(corpus_path, output_path, None) == 1
            assert output_path.read_bytes() == corrupt_bytes

            corrupted = json.loads(lkg_bytes)
            corrupted["summary"]["rowCount"] += 1
            output_path.write_text(json.dumps(corrupted), encoding="utf-8")
            assert builder.valid_last_known_good(output_path, corpus["items"][0]["url"]) is None

            # The row digest does not cover the separately persisted summary.
            # A tampered aggregate must not survive as validated LKG.
            for field in ("sessionAllocationTotalEur", "submissionCeilingTotalEur",
                          "submittedPublicValueTotalEur", "availableFundsTotalEur",
                          "submittedProjectCount"):
                corrupted = json.loads(lkg_bytes)
                corrupted["summary"][field] = "999.00"
                output_path.write_text(json.dumps(corrupted), encoding="utf-8")
                bad_bytes = output_path.read_bytes()
                assert builder.valid_last_known_good(output_path, official_url) is None, field
                assert builder.run(corpus_path, output_path, None) == 1, field
                assert output_path.read_bytes() == bad_bytes, field

            # A recomputed digest cannot legitimize contradictory session dates or status.
            for field, value in (
                ("closesAtLocal", "01.08.2026 09:00:00"),
                ("opensAtIso", "2026-09-01T09:00:00+02:00"),
                ("availableFundsStatus", "EXHAUSTED"),
                ("availableFundsStatus", "UNKNOWN"),
                ("availableFundsStatus", "OPEN"),
            ):
                corrupted = json.loads(lkg_bytes)
                corrupted["rows"][0][field] = value
                digest = builder.canonical_digest(corrupted["rows"])
                corrupted["snapshotFingerprint"] = corrupted["provenance"]["snapshotFingerprint"] = digest
                output_path.write_text(json.dumps(corrupted), encoding="utf-8")
                bad_bytes = output_path.read_bytes()
                assert builder.valid_last_known_good(output_path, official_url) is None, field
                assert builder.run(corpus_path, output_path, None) == 1, field
                assert output_path.read_bytes() == bad_bytes, field

            for local, iso in (("29.03.2026 03:30:00", "2026-03-29T03:30:00+02:00"),
                               ("25.10.2026 03:30:00", "2026-10-25T03:30:00+03:00")):
                corrupted = json.loads(lkg_bytes)
                corrupted["rows"][0].update(opensAtLocal=local, opensAtIso=iso)
                # Keep chronology valid so rejection specifically exercises DST ambiguity.
                corrupted["rows"][0].update(closesAtLocal="31.10.2026 15:59:59",
                                            closesAtIso="2026-10-31T15:59:59+02:00")
                digest = builder.canonical_digest(corrupted["rows"])
                corrupted["snapshotFingerprint"] = corrupted["provenance"]["snapshotFingerprint"] = digest
                output_path.write_text(json.dumps(corrupted), encoding="utf-8")
                bad_bytes = output_path.read_bytes()
                assert builder.valid_last_known_good(output_path, official_url) is None, local
                assert builder.run(corpus_path, output_path, None) == 1, local
                assert output_path.read_bytes() == bad_bytes, local
            for local, iso in (("29.03.2026 02:59:59", "2026-03-29T02:59:59+02:00"),
                               ("29.03.2026 04:00:00", "2026-03-29T04:00:00+03:00"),
                               ("25.10.2026 02:59:59", "2026-10-25T02:59:59+03:00"),
                               ("25.10.2026 04:00:00", "2026-10-25T04:00:00+02:00")):
                assert builder.parse_local_datetime(local) == (local, iso)

            # With no LKG there is still no invented snapshot.
            output_path.unlink()
            no_lkg_status = builder.run(corpus_path, output_path, None)
            assert no_lkg_status == 2
            assert not output_path.exists()
        finally:
            builder.fetch = original_fetch

        corpus_path.write_text(json.dumps(drifted), encoding="utf-8")
        rejected = subprocess.run(command, check=False, capture_output=True, text=True)
        assert rejected.returncode == 2
        rejected_payload = json.loads(output_path.read_bytes())
        assert rejected_payload["status"] == "DEGRADED_SOURCE_DRIFT"
        assert rejected_payload["policy"]["publishableDedicatedSnapshot"] is False
        corpus_path.write_text(json.dumps(corpus), encoding="utf-8")
        subprocess.run(command, check=True, capture_output=True, text=True)
        assert output_path.read_bytes() == first

    assert payload["status"] == "PASS"
    assert payload["sourceFingerprintMatchesCorpus"] is True
    assert payload["policy"]["publishableDedicatedSnapshot"] is True
    assert payload["policy"]["autoPromoteIntoDossierBudget"] is False
    assert payload["policy"]["callStatusInferenceAllowed"] is False
    assert payload["summary"]["rowCount"] == 5
    assert payload["summary"]["interventions"] == ["DR-14", "DR-18"]
    assert payload["summary"]["sessionAllocationTotalEur"] == "113000000.00"
    assert payload["summary"]["submissionCeilingTotalEur"] == "169500000.00"
    assert payload["summary"]["submittedPublicValueTotalEur"] == "10072991.00"
    assert payload["summary"]["availableFundsTotalEur"] == "159427009.00"
    assert payload["summary"]["submittedProjectCount"] == 210

    builder = load_builder_module()
    exhausted_rows = builder.parse_rows(builder.parse_table(EXHAUSTED_FIXTURE.encode("utf-8")))
    assert len(exhausted_rows) == 1
    exhausted = exhausted_rows[0]
    assert exhausted["interventionCode"] == "DR-14"
    assert exhausted["closesAtLocal"] == "06.10.2026 00:00:00"
    assert exhausted["submittedPublicValueEur"] == "35010497.00"
    assert exhausted["submittedProjectCount"] == 753
    assert exhausted["availableFundsEur"] == "0.00"
    assert exhausted["availableFundsStatus"] == "EXHAUSTED"
    assert builder.parse_available_funds("FONDURI EPUIZATE") == ("0.00", "EXHAUSTED")
    assert builder.parse_available_funds("1.234,56 EUR") == ("1234.56", "REPORTED")
    try:
        builder.parse_eur("FONDURI EPUIZATE")
    except ValueError:
        pass
    else:
        raise AssertionError("generic EUR parser must remain strict for semantic status markers")

    for marker in ("-", "–", "—", "N/A", "N/D"):
        assert builder.parse_eur(marker) is None
    assert builder.parse_eur("1.234,56 EUR") == "1234.56"
    assert builder.decimal_total([{"amount": "1.00"}, {"amount": None}], "amount") is None
    assert builder.decimal_total([{"amount": "1.00"}, {"amount": "2.50"}], "amount") == "3.50"

    test_hidden_counter_evidence()
    ingest = load_ingest_module()
    normalized = ingest.norm(
        "https://www.afir.ro/api/file?filename=Anunț Cerere DR-12 – Investiții.pdf&download=1"
    )
    assert normalized is not None
    assert " " not in normalized
    assert "ț" not in normalized and "–" not in normalized
    assert "filename=Anun%C8%9B%20Cerere%20DR-12%20%E2%80%93%20Investi%C8%9Bii.pdf" in normalized
    assert normalized.endswith("&download=1")
    assert ingest.norm(
        "https://www.afir.ro/umbraco/surface/authentication/login?redirectUrl=/api/file"
    ) is None
    assert "https://www.afir.ro/comunicate/" in ingest.SEEDS
    assert "https://www.afir.ro/finantare/" not in ingest.SEEDS

    dr14 = [row for row in payload["rows"] if row["interventionCode"] == "DR-14"]
    assert len(dr14) == 4
    assert dr14[0]["opensAtIso"].endswith("+03:00")
    assert {row["availableFundsEur"] for row in dr14} == {
        "44716690.00",
        "44907500.00",
        "18833898.00",
        "43659784.00",
    }
    assert {row["availableFundsStatus"] for row in dr14} == {"REPORTED"}

    print("AFIR live-funds structured snapshot + current five-row counter + transport fail-closed regression PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
