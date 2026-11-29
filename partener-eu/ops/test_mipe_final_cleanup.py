#!/usr/bin/env python3
"""Fail-closed architecture contract for the consolidated PARTENER.EU MIPE cleanup."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

ABSENT = (
    ".github/workflows/partener-eu-mipe-access-bridge.yml",
    ".github/workflows/partener-eu-mipe-ro-runner.yml",
    "partener-eu/ingest/mipe_browser_ingest.py",
    "partener-eu/ingest/mipe_browser_ingest_v2.py",
    "partener-eu/ingest/state/mipe_ro_trigger.txt",
    "partener-eu/ingest/mipe_ingest.py",
    "partener-eu/ingest/mipe_ingest_ipv4.py",
    "partener-eu/ingest/mipe_known_seed_ingest.py",
    "partener-eu/ingest/mipe_pdds_ingest.py",
    "partener-eu/ops/fix_mipe_decision_extraction.py",
    "partener-eu/ops/fix_mipe_dual_reporting.py",
    "partener-eu/ops/fix_mipe_content_quality.py",
    "partener-eu/ops/fix_mipe_dual_relay.py",
    "partener-eu/ops/fix_mipe_first_party_relay.py",
    "partener-eu/ops/fix_mipe_resilient_classifier.py",
    "partener-eu/ops/fix_mipe_resilient_runtime.py",
)

DELETED_FIXERS = tuple(Path(path).name for path in ABSENT if "/fix_mipe_" in path)
MATERIALIZED_RESILIENT_SHA256 = "ad82649456a2aced555ffd43ae768ab275e4b02fb6a32acd6e152097280e500b"


def text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_engine_persistence_transaction(engine: str) -> None:
    """Execute the actual API persistence block against a deterministic fake remote."""
    import io
    import os
    import subprocess
    import textwrap
    import urllib.error
    import urllib.request
    from unittest.mock import patch

    step = engine.split("      - name: Persist corpus and PARTENER products through GitHub API", 1)[1]
    source = textwrap.dedent(step.split("python - <<'PY'\n", 1)[1].split("\n          PY", 1)[0])
    program = compile(source, "<engine-persistence-workflow>", "exec")

    for scenario in ("unchanged", "advanced", "race"):
        requests = []
        remote = {"head": "newer" if scenario == "advanced" else "base"}

        def fake_open(request, timeout=60):
            method = request.get_method()
            url = request.full_url
            body = json.loads(request.data) if request.data else None
            requests.append((method, url, body))
            if url.endswith("/git/ref/heads/main") and method == "GET":
                payload = {"object": {"sha": remote["head"]}}
            elif url.endswith("/git/commits/base") and method == "GET":
                payload = {"tree": {"sha": "base-tree"}}
            elif url.endswith("/git/blobs") and method == "POST":
                payload = {"sha": "blob"}
            elif url.endswith("/git/trees") and method == "POST":
                assert body["base_tree"] == "base-tree"
                payload = {"sha": "new-tree"}
            elif url.endswith("/git/commits") and method == "POST":
                assert body["parents"] == ["base"]
                payload = {"sha": "candidate"}
            elif url.endswith("/git/refs/heads/main") and method == "PATCH":
                assert body == {"sha": "candidate", "force": False}
                if scenario == "race":
                    remote["head"] = "newer"
                    raise urllib.error.HTTPError(url, 422, "non-fast-forward", {}, None)
                remote["head"] = "candidate"
                payload = {"object": {"sha": "candidate"}}
            else:
                raise AssertionError((method, url))
            return io.BytesIO(json.dumps(payload).encode())

        failure = None
        with patch.dict(os.environ, {"GH_TOKEN": "fixture", "GH_REPOSITORY": "fixture/repo"}), \
                patch.object(Path, "read_bytes", return_value=b"staged"), \
                patch.object(subprocess, "check_output", return_value="base\n") as checkout, \
                patch.object(urllib.request, "urlopen", side_effect=fake_open):
            try:
                exec(program, {})
            except (RuntimeError, urllib.error.HTTPError) as exc:
                failure = exc
        checkout.assert_called_once_with(["git", "rev-parse", "HEAD"], text=True)
        if scenario == "unchanged":
            assert failure is None and remote["head"] == "candidate"
        elif scenario == "advanced":
            assert isinstance(failure, RuntimeError) and "MIPE_ENGINE_STALE_STAGE_BLOCKED" in str(failure)
            assert len(requests) == 1 and remote["head"] == "newer"
        else:
            assert isinstance(failure, urllib.error.HTTPError) and failure.code == 422
            assert remote["head"] == "newer"
            assert sum(method == "PATCH" for method, _, _ in requests) == 1
        assert sum(method == "GET" and url.endswith("/git/ref/heads/main") for method, url, _ in requests) == 1
    print("MIPE Engine API persistence transaction: 3/3 PASS")


def test_engine_handoff_observation(engine: str) -> None:
    """Execute the actual handoff step without network or repository writes."""
    import os
    import tempfile
    import textwrap
    from unittest.mock import patch

    step = engine.split("      - name: Verify handoff hash, provenance and persistence intent", 1)[1]
    source = textwrap.dedent(step.split("python - <<'PY'\n", 1)[1].split("\n          PY", 1)[0])
    program = compile(source, "<engine-handoff-workflow>", "exec")

    def corpus(observed):
        return {"schemaVersion": 3, "source": "MIPE", "lastRun": {
            "collectorVersion": "3.0", "transport": "playwright-chromium-direct-romania-v3",
            "sourceAvailable": True, "observedAt": observed}, "pages": []}

    older, current, newer = "2026-11-02T10:00:00Z", "2026-11-03T10:00:00Z", "2026-11-04T10:00:00Z"
    cases = (
        (newer, newer, True, "workflow_run", "", False, None),
        (older, older, True, "workflow_run", "", False, "NONADVANCING_OBSERVATION"),
        (current, current, True, "workflow_run", "", False, "NONADVANCING_OBSERVATION"),
        (older, older, True, "workflow_dispatch", "false", False, None),
        (newer, newer, "false", "workflow_run", "", False, "PERSIST_INTENT_INVALID"),
        (newer, older, True, "workflow_run", "", False, "OBSERVATION_MISMATCH"),
        (newer, newer, True, "workflow_run", "", True, "BASELINE_UNVERIFIED"),
        ("2026-11-04T10:00:00", "2026-11-04T10:00:00", True, "workflow_run", "", False, "OBSERVATION_INVALID"),
        (newer, newer, False, "workflow_dispatch", "true", False, None),
        (newer, newer, False, "workflow_dispatch", "", False, "PERSIST_INTENT_INVALID"),
    )
    for observed, manifest_observed, intent, event, manual, corrupt, expected in cases:
        with tempfile.TemporaryDirectory() as tmp:
            previous = Path.cwd()
            try:
                os.chdir(tmp)
                handoff = Path("_mipe_handoff")
                handoff.mkdir()
                baseline = Path("partener-eu/ingest/state/mipe_ro_corpus.json")
                baseline.parent.mkdir(parents=True)
                baseline_raw = json.dumps(corpus(current)).encode()
                baseline.write_bytes(baseline_raw)
                baseline.with_name("mipe_engine_v3_checkpoint.json").write_text(json.dumps({
                    "schema": "PARTENER_MIPE_ENGINE_V3_CHECKPOINT_V1", "status": "PASS",
                    "corpusSha256": "bad" if corrupt else hashlib.sha256(baseline_raw).hexdigest()}))
                raw = json.dumps(corpus(observed)).encode()
                (handoff / "mipe_ro_corpus.json").write_bytes(raw)
                (handoff / "mipe_ro_acquisition_manifest.json").write_text(json.dumps({
                    "schema": "PARTENER_MIPE_ACQUISITION_HANDOFF_V1", "acquisitionRunId": "123",
                    "corpusSha256": hashlib.sha256(raw).hexdigest(), "observedAt": manifest_observed,
                    "persistRequested": intent, "acquisitionCommit": "fixture"}))
                with patch.dict(os.environ, {"SOURCE_RUN_ID": "123", "EVENT_NAME": event,
                                             "MANUAL_PERSIST": manual, "GITHUB_OUTPUT": "output"}):
                    try:
                        exec(program, {})
                    except ValueError as exc:
                        assert expected and expected in str(exc), (expected, str(exc))
                        assert baseline.read_bytes() == baseline_raw
                        assert not Path("output").exists()
                    else:
                        assert expected is None, expected
                        assert baseline.read_bytes() == raw
                        persist = manual == "true" if event == "workflow_dispatch" else intent
                        assert f"persist={'true' if persist else 'false'}" in Path("output").read_text()
            finally:
                os.chdir(previous)
    print(f"MIPE Engine handoff observation/persistence gate: {len(cases)}/{len(cases)} PASS")


def main() -> int:
    for path in ABSENT:
        assert not (ROOT / path).exists(), f"retired MIPE path reappeared: {path}"

    validation = text(".github/workflows/partener-eu-validation.yml")
    dual_relay = text(".github/workflows/partener-eu-mipe-dual-relay.yml")
    dual_cache = text(".github/workflows/partener-eu-mipe-dual-cache.yml")
    transport_scout = text(".github/workflows/partener-eu-mipe-transport-scout.yml")
    transport_runtime = text("partener-eu/ingest/mipe_transport_scout.py")
    pages_diagnostic = text(".github/workflows/partener-eu-pages-diagnostic.yml")
    scheduler = text(".github/workflows/partener-eu-mipe-ro-v3-scheduler.yml")
    acquisition = text(".github/workflows/partener-eu-mipe-ro-crawl-v3.yml")
    engine = text(".github/workflows/partener-eu-mipe-engine-v3.yml")
    pages = text(".github/workflows/partener-eu-pages.yml")
    crawler = text("partener-eu/ingest/mipe_windows_crawl_v3.py")
    projector = text("partener-eu/ingest/project_mipe_v3_corpus.py")
    hosted_direct = text(".github/workflows/partener-eu-mipe-ingest.yml")

    for fixer in DELETED_FIXERS:
        assert fixer not in validation, f"runtime fixer still invoked by validation: {fixer}"
        assert fixer not in dual_relay, f"runtime fixer still invoked by dual relay: {fixer}"
    assert "partener-eu/ingest/mipe_resilient_ingest.py" not in validation
    assert "Validate immutable diagnostic runtime" in dual_relay

    assert "cron: '11 */3 * * *'" not in scheduler
    assert "workflow_dispatch:" in scheduler
    assert "15 * * * *" in acquisition  # hourly full crawl owner (2026-11-04)
    assert "cron: '7 * * * *'" not in dual_cache
    assert "workflow_dispatch:" in dual_cache

    # Diagnostic push validation must never have an autonomous repository writer.
    # Explicit workflow_dispatch remains available for bounded operator recovery.
    for diagnostic in (dual_cache, transport_scout, pages_diagnostic):
        assert "permissions:\n  contents: read" in diagnostic
        assert "if: github.event_name == 'workflow_dispatch'" in diagnostic
        assert diagnostic.count("contents: write") == 1
        assert "[skip ci]" in diagnostic
    assert "partener-mipe-dual-cache" in dual_cache
    assert "partener-mipe-transport-matrix" in transport_scout
    assert "partener-pages-diagnostic" in pages_diagnostic

    # Evidence stays UTF-8 on disk, while console JSON remains locale-safe for
    # historical replay tooling and mixed runner environments.
    assert 'OUT.write_text(json.dumps(payload, ensure_ascii=False' in transport_runtime
    assert 'print(json.dumps(payload, ensure_ascii=True, indent=2))' in transport_runtime

    # Preserve all static acquisition-boundary assertions formerly owned by the
    # standalone crawler QA workflow, so consolidation cannot reduce coverage.
    for token in (
        'schemaVersion": 3',
        'playwright-edge-direct-romania-v3',
        'MAX_DOCUMENTS',
        'extract_pdf',
        'parse_docx',
        'CALL_LIFECYCLE_EVENT',
        'RESULTS_PUBLISHED',
        'CONTRACTING_UPDATE',
        'textPreview',
        'CANONICAL_OFFICIAL_FETCH',
    ):
        assert token in crawler, token

    assert "runs-on: [self-hosted, Linux, X64, romania-nas]" in acquisition
    assert "MIPE_HEADLESS: '1'" in acquisition
    assert "MIPE_BROWSER_RECYCLE_PAGES: '15'" in acquisition
    assert "MIPE_MAX_BROWSER_RESTARTS: '5'" in acquisition
    assert "MIPE_DOC_EXTRACT_TIMEOUT_SECONDS: '20'" in acquisition
    assert "MIPE_DOC_EXTRACT_MEMORY_MB: '384'" in acquisition
    assert "fetch-depth: 1" in acquisition
    assert "pages='30'; depth='3'; persist='false'" in acquisition
    assert "MIPE_RUNTIME_SECONDS=600" in acquisition
    assert "MIPE_MAX_DOCUMENTS=20" in acquisition
    assert "MIPE_MAX_DOC_BYTES=8000000" in acquisition
    assert "MIPE_DOC_EXTRACT_TIMEOUT_SECONDS=8" in acquisition
    assert "MIPE_DOC_EXTRACT_MEMORY_MB=256" in acquisition
    assert "MIPE_RETRIEVAL_TRANSPORT: 'playwright-chromium-direct-romania-v3'" in acquisition
    assert "permissions:\n  contents: read" in acquisition
    assert "MIPE_ACQUISITION_ONLY: '1'" in acquisition
    assert "PARTENER_MIPE_ACQUISITION_HANDOFF_V1" in acquisition
    assert "mipe-ro-acquisition-v3" in acquisition
    assert "MIPE_STATE_BEFORE_SHA" in acquisition and "MIPE_FEED_BEFORE_SHA" in acquisition
    for forbidden in (
        "build_mipe_canonical_calls.py",
        "build_decision_products.py",
        "build_call_lifecycle.py",
        "intelligence_index.py",
        "Refresh MIPE Romanian corpus, targeted deep dossiers and lifecycle",
    ):
        assert forbidden not in acquisition, f"SURFACEMC crossed processing boundary: {forbidden}"
    assert "contents: write" not in acquisition

    for recovery_token in (
        "BROWSER_RECYCLE_PAGES",
        "MAX_BROWSER_RESTARTS",
        "BROWSER RECYCLE",
        "BROWSER RECOVERY",
        "browserRestarts",
        "plannedBrowserRecycles",
        "DOC_EXTRACT_WORKER",
        "DOC_EXTRACT_TIMEOUT_SECONDS",
        "DOC_EXTRACT_MEMORY_MB",
        "HASH_ONLY_EXTRACTION_TIMEOUT",
        "connection closed while reading from the driver",
    ):
        assert recovery_token in crawler, recovery_token

    worker = text("partener-eu/ingest/mipe_document_extract_worker.py")
    assert "Resource-isolated PDF/DOCX" in worker
    assert "PdfReader" in worker
    assert "parse_docx" in worker

    guard = 'if os.getenv("MIPE_ACQUISITION_ONLY", "").strip().lower() in {"1", "true", "yes"}:'
    assert crawler.count(guard) == 1
    assert crawler.index(guard) > crawler.index("CORPUS_PATH.write_text")
    assert crawler.index(guard) < crawler.index('prior_items = {i.get("url")')

    assert "- 'PARTENER.EU MIPE Romania NAS Crawl v3'" in engine
    assert "actions/download-artifact@v4" in engine
    assert "PARTENER_MIPE_ACQUISITION_HANDOFF_V1" in engine
    assert "corpusSha256" in engine
    assert "project_mipe_v3_corpus.py" in engine
    assert "PARTENER_MIPE_ENGINE_V3_CHECKPOINT_V1" in engine
    assert "actions: read" in engine and "contents: write" in engine
    test_engine_persistence_transaction(engine)
    test_engine_handoff_observation(engine)
    for required in (
        "build_mipe_canonical_calls.py",
        "build_decision_products.py",
        "build_call_lifecycle.py",
        "intelligence_index.py",
    ):
        assert required in engine, f"PARTENER engine missing processor: {required}"

    assert "PARTENER.EU MIPE Engine v3" in pages
    assert "- 'PARTENER.EU MIPE Romania NAS Crawl v3'" not in pages
    assert "def build_projection(" in projector
    assert "CANONICAL_OFFICIAL_FETCH" in projector
    assert "replay" in projector.lower()

    # The GitHub-hosted canonical route remains direct-only and fail-closed.
    assert "mipe_direct_only_ingest.py" in hosted_direct
    assert "CANONICAL_OFFICIAL_FETCH" in hosted_direct
    assert "forbidden_transport_markers = ('relay', 'jina-reader', 'translate')" in hosted_direct
    assert "transport.startswith('direct')" in hosted_direct

    resilient_path = ROOT / "partener-eu/ingest/mipe_resilient_ingest.py"
    resilient_sha = hashlib.sha256(resilient_path.read_bytes()).hexdigest()
    assert resilient_sha == MATERIALIZED_RESILIENT_SHA256, (
        "immutable resilient runtime drifted", resilient_sha, MATERIALIZED_RESILIENT_SHA256
    )

    audit_path = ROOT / "partener-eu/ops/mipe_legacy_audit.json"
    audit_summary = None
    if audit_path.exists():
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
        rows = {row["file"]: row for row in audit.get("candidates", [])}
        for path in ABSENT:
            row = rows.get(path)
            if row is None:
                continue
            assert row.get("status") == "ABSENT", (path, row.get("status"))
            assert row.get("strongCallerCount") == 0, (path, row.get("strongCallerCount"))
        audit_summary = audit.get("summary")

    print(json.dumps({
        "status": "PASS",
        "contract": "PARTENER_MIPE_FINAL_CLEANUP_V1",
        "retiredPaths": len(ABSENT),
        "materializedResilientSha256": resilient_sha,
        "surfacemcAcquisitionOnly": True,
        "partenerEngineOwnsProcessing": True,
        "hostedCanonicalDirectOnly": True,
        "diagnosticPushWriters": False,
        "transportScoutLocaleSafe": True,
        "auditSummary": audit_summary,
    }, ensure_ascii=False, indent=2))
    print("PARTENER.EU MIPE final cleanup contract: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
