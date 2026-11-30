#!/usr/bin/env python3
"""Offline regression for MIPE authoritative-route arbitration."""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "partener-eu" / "ingest" / "normalize_mipe_health.py"
spec = importlib.util.spec_from_file_location("normalize_mipe_health", MODULE_PATH)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

NOW = dt.datetime(2026, 8, 16, 15, 10, tzinfo=dt.timezone.utc)


def degraded_hosted_state() -> dict:
    return {
        "status": "DEGRADED_LAST_KNOWN_GOOD_PRESERVED",
        "lastRun": {
            "observedAt": "2026-08-16T15:01:24+00:00",
            "status": "DEGRADED_LAST_KNOWN_GOOD_PRESERVED",
            "roots": [{"target": module.PDDS_PRIORITY_SEED, "ok": False, "transport": "direct-canonical", "error": "Network is unreachable"}],
            "transportMode": "primary-direct-unavailable",
            "sourceAvailable": False,
        },
        "items": [{"id": "mysmis-1", "url": "https://reporting.mysmis2021.gov.ro/example", "title": "MySMIS direct evidence", "verification": "CANONICAL_OFFICIAL_FETCH", "retrievalTransport": "direct-canonical"}],
        "runs": [],
    }


def fresh_ro_corpus() -> dict:
    return {
        "schemaVersion": 3,
        "source": "MIPE",
        "status": "PASS",
        "lastRun": {
            "observedAt": "2026-08-16T14:08:25+00:00",
            "sourceAvailable": True,
            "collectorVersion": "3.0",
            "transport": "playwright-edge-direct-romania-v3",
            "acceptedPages": 1,
            "roots": [{"root": module.PDDS_PRIORITY_SEED, "ok": True, "status": 200, "finalUrl": module.PDDS_PRIORITY_SEED}],
        },
        "pages": [{
            "id": "mipe-page-1",
            "url": "https://mfe.gov.ro/ghiduri_peos/apel-test/",
            "title": "Apel test",
            "programme": "PEO",
            "pageClass": "CALL_OR_GUIDE",
            "kind": "GUIDE_PUBLISHED",
            "summary": "Ghid oficial MIPE",
            "textPreview": "Text oficial suficient pentru verificarea provenienței.",
            "observedAt": "2026-08-16T14:08:25+00:00",
            "retrievalTransport": "playwright-edge-direct-romania-v3",
            "verification": "CANONICAL_OFFICIAL_FETCH",
            "documents": [],
            "contentHash": "a" * 64,
        }],
    }


def test_fresh_ro_direct_route_wins_over_hosted_egress_failure() -> None:
    state, changed = module.normalize_state(degraded_hosted_state(), fresh_ro_corpus(), reference_time=NOW)
    assert changed is True
    assert state["status"] == "OK"
    assert state["canonicalRoute"] == "romaniaWindows"
    assert state["routeHealth"]["romaniaWindows"]["status"] == "PASS"
    assert state["routeHealth"]["githubHosted"]["status"] == "DEGRADED"
    assert state["lastRun"]["prioritySeedAvailable"] is True
    assert state["lastRun"]["primaryOfficialRootAvailable"] is True
    assert state["lastRun"]["sourceHealth"] == "PRIMARY_SOURCES_AVAILABLE_VIA_ROMANIA_DIRECT"
    by_url = {row["url"]: row for row in state["items"]}
    assert "https://mfe.gov.ro/ghiduri_peos/apel-test/" in by_url
    assert by_url["https://mfe.gov.ro/ghiduri_peos/apel-test/"]["retrievalTransport"].startswith("direct")
    assert "https://reporting.mysmis2021.gov.ro/example" in by_url


def test_stale_ro_corpus_does_not_mask_hosted_failure() -> None:
    corpus = fresh_ro_corpus()
    corpus["lastRun"]["observedAt"] = "2026-08-16T08:00:00+00:00"
    state, _ = module.normalize_state(degraded_hosted_state(), corpus, reference_time=NOW)
    assert state["status"] == "DEGRADED_LAST_KNOWN_GOOD_PRESERVED"
    assert state.get("canonicalRoute") is None


def test_untrusted_ro_page_fails_closed() -> None:
    corpus = fresh_ro_corpus()
    corpus["pages"][0]["url"] = "https://example.com/fake"
    assert module.fresh_authoritative_romania_corpus(corpus, reference_time=NOW) is False


def test_current_observations_are_not_historical_or_raw_counts() -> None:
    for count in (0, None, "1", True, -1):
        corpus = fresh_ro_corpus()
        corpus["lastRun"]["acceptedPages"] = count
        state = degraded_hosted_state()
        state["lastRun"]["currentVerifiedCount"] = 0
        old_items = list(state["items"])
        state, _ = module.normalize_state(state, corpus, reference_time=NOW)
        assert state["status"] == "DEGRADED_LAST_KNOWN_GOOD_PRESERVED", count
        assert state["lastRun"]["currentVerifiedCount"] == 0, count
        assert state["items"] == old_items, count
        assert state.get("canonicalRoute") is None, count

    corpus = fresh_ro_corpus()
    corpus["lastRun"]["acceptedPages"] = 0
    corpus["pages"][0]["observedAt"] = "2026-08-15T14:08:25+00:00"
    state, _ = module.normalize_state(degraded_hosted_state(), corpus, reference_time=NOW)
    assert state["status"] == "DEGRADED_LAST_KNOWN_GOOD_PRESERVED"
    assert state.get("canonicalRoute") is None
    # Even a positive raw counter cannot replace missing current page evidence.
    corpus["lastRun"]["acceptedPages"] = 1
    state, _ = module.normalize_state(degraded_hosted_state(), corpus, reference_time=NOW)
    assert state.get("canonicalRoute") is None

    corpus = fresh_ro_corpus()
    corpus["pages"].append(dict(corpus["pages"][0], url="https://mfe.gov.ro/second/"))
    # Two distinct observed URLs cannot be justified by one raw acceptance.
    state, _ = module.normalize_state(degraded_hosted_state(), corpus, reference_time=NOW)
    assert state.get("canonicalRoute") is None

    corpus = fresh_ro_corpus()
    corpus["lastRun"]["acceptedPages"] = 3
    corpus["pages"].append(dict(corpus["pages"][0]))
    corpus["pages"].append(dict(corpus["pages"][0], url="https://mfe.gov.ro/old/", observedAt="2026-08-15T14:08:25+00:00"))
    state, _ = module.normalize_state(degraded_hosted_state(), corpus, reference_time=NOW)
    assert state["status"] == "OK"
    assert state["lastRun"]["currentVerifiedCount"] == 1
    assert next(row for row in state["items"] if row["url"] == "https://mfe.gov.ro/old/")["observedAt"] == "2026-08-15T14:08:25+00:00"


def test_retention_and_output_counts_over_legacy_limit() -> None:
    projector_path = ROOT / "partener-eu" / "ingest" / "project_mipe_v3_corpus.py"
    projector_spec = importlib.util.spec_from_file_location("project_mipe_v3_corpus", projector_path)
    assert projector_spec and projector_spec.loader
    projector = importlib.util.module_from_spec(projector_spec)
    projector_spec.loader.exec_module(projector)

    old_items = [
        {"id": f"old-{i}", "url": f"https://mfe.gov.ro/old-{i}/",
         "observedAt": "2026-08-15T14:08:25+00:00",
         "verification": "CANONICAL_OFFICIAL_FETCH", "retrievalTransport": "direct-canonical"}
        for i in range(300)
    ]
    corpus = fresh_ro_corpus()
    corpus["source"] = "MIPE"
    fresh_url = corpus["pages"][0]["url"]
    projected, meta = projector.build_projection(corpus, {"items": old_items, "runs": []})
    assert len(projected["items"]) == meta["itemCount"] == 301
    assert {row["url"] for row in projected["items"]} == {row["url"] for row in old_items} | {fresh_url}
    assert projected["items"][:300] == old_items
    serialized = projector.render_feed(projected, meta)
    feed_items = json.loads(serialized.split("window.PARTENER_DATA.mipeNews=", 1)[1].rstrip(";\n"))
    assert feed_items == projected["items"]
    replay, replay_meta = projector.build_projection(corpus, projected)
    assert replay == projected and replay_meta == meta

    hosted = degraded_hosted_state()
    hosted["items"] = old_items
    state, changed = module.normalize_state(hosted, corpus, reference_time=NOW)
    assert changed
    assert len(state["items"]) == state["lastRun"]["publishedItemCount"] == 301
    assert state["lastRun"]["currentVerifiedCount"] == 1
    assert state["items"][:300] == old_items
    assert fresh_url in {row["url"] for row in state["items"]}


def test_projector_rejects_unproven_current_observations() -> None:
    projector_path = ROOT / "partener-eu" / "ingest" / "project_mipe_v3_corpus.py"
    projector_spec = importlib.util.spec_from_file_location("project_mipe_v3_corpus", projector_path)
    assert projector_spec and projector_spec.loader
    projector = importlib.util.module_from_spec(projector_spec)
    projector_spec.loader.exec_module(projector)

    old_items = [{"url": "https://mfe.gov.ro/old/", "observedAt": "2026-08-15T14:08:25+00:00"}]
    previous = {"items": old_items, "runs": []}
    invalid_cases = (
        ("false", 1, True), (1, 1, True), (None, 1, True),
        (True, None, True), (True, "1", True), (True, True, True),
        (True, -1, True), (True, 1.5, True), (True, 0, True),
        (True, 1, False), (False, 1, True),
    )
    for available, accepted, current in invalid_cases:
        corpus = fresh_ro_corpus()
        corpus["source"] = "MIPE"
        corpus["lastRun"].update(sourceAvailable=available, acceptedPages=accepted)
        if not current:
            corpus["pages"][0]["observedAt"] = old_items[0]["observedAt"]
        try:
            projector.build_projection(corpus, previous)
        except ValueError:
            pass
        else:
            raise AssertionError((available, accepted, current))
        assert previous == {"items": [{"url": "https://mfe.gov.ro/old/", "observedAt": "2026-08-15T14:08:25+00:00"}], "runs": []}

    for available, expected in ((True, "OK_NO_NEW_RELEVANT_ITEMS"),
                                (False, "SOURCE_UNAVAILABLE_LAST_KNOWN_GOOD_PRESERVED")):
        corpus = fresh_ro_corpus()
        corpus["source"] = "MIPE"
        corpus["lastRun"].update(sourceAvailable=available, acceptedPages=0)
        corpus["lastRun"]["roots"][0]["ok"] = available
        corpus["pages"][0]["observedAt"] = old_items[0]["observedAt"]
        state, meta = projector.build_projection(corpus, previous)
        assert state["status"] == meta["status"] == expected
        assert state["lastRun"]["parsedRelevantCount"] == state["lastRun"]["currentVerifiedCount"] == 0
        assert state["lastRun"]["publishedItemCount"] == meta["itemCount"] == 1
        assert state["items"] == old_items

    corpus = fresh_ro_corpus()
    corpus["source"] = "MIPE"
    corpus["lastRun"]["acceptedPages"] = 3
    corpus["pages"].append(dict(corpus["pages"][0]))
    state, meta = projector.build_projection(corpus, previous)
    assert state["status"] == "OK"
    assert state["lastRun"]["parsedRelevantCount"] == 3
    assert state["lastRun"]["currentVerifiedCount"] == 1
    assert state["lastRun"]["publishedItemCount"] == meta["itemCount"] == 2
    assert projector.build_projection(corpus, state) == (state, meta)


def test_observation_timestamps_fail_closed_without_relabeling() -> None:
    path = ROOT / "partener-eu" / "ingest" / "project_mipe_v3_corpus.py"
    spec = importlib.util.spec_from_file_location("project_mipe_v3_corpus", path)
    assert spec and spec.loader
    projector = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(projector)

    invalid = (None, "bad", "2026-08-16", "2026-08-16T14:08:25")
    for target in ("run", "page"):
        for value in invalid:
            corpus = fresh_ro_corpus()
            corpus["source"] = "MIPE"
            corpus["generatedAt"] = corpus["lastRun"]["observedAt"]
            if target == "run":
                corpus["lastRun"]["observedAt"] = value
            else:
                # A valid current page must not launder a missing historical timestamp.
                corpus["pages"].append(dict(corpus["pages"][0], url="https://mfe.gov.ro/invalid/", observedAt=value))
            previous = degraded_hosted_state()
            before = json.dumps(previous, sort_keys=True)
            assert not module.fresh_authoritative_romania_corpus(corpus, reference_time=NOW)
            try:
                projector.build_projection(corpus, previous)
            except ValueError:
                pass
            else:
                raise AssertionError((target, value))
            assert json.dumps(previous, sort_keys=True) == before

    corpus = fresh_ro_corpus()
    corpus["source"] = "MIPE"
    corpus["pages"].append(dict(corpus["pages"][0], url="https://mfe.gov.ro/future/", observedAt="2026-08-16T14:08:26+00:00"))
    assert not module.fresh_authoritative_romania_corpus(corpus, reference_time=NOW)
    try:
        projector.build_projection(corpus, degraded_hosted_state())
    except ValueError:
        pass
    else:
        raise AssertionError("page after run admitted")

    corpus = fresh_ro_corpus()
    corpus["source"] = "MIPE"
    equivalent = "2026-08-16T17:08:25+03:00"
    corpus["pages"][0]["observedAt"] = equivalent
    previous = {"items": [], "runs": []}
    state, meta = projector.build_projection(corpus, previous)
    assert state["lastRun"]["currentVerifiedCount"] == 1
    assert state["items"][0]["observedAt"] == equivalent
    assert projector.build_projection(corpus, state) == (state, meta)
    normalized, _ = module.normalize_state(degraded_hosted_state(), corpus, reference_time=NOW)
    assert normalized["lastRun"]["currentVerifiedCount"] == 1
    assert next(row for row in normalized["items"] if row["url"] == corpus["pages"][0]["url"])["observedAt"] == equivalent


def test_reconciliation_preserves_newer_per_url_evidence() -> None:
    corpus = fresh_ro_corpus()
    historical = dict(corpus["pages"][0], url="https://mfe.gov.ro/shared/",
                      observedAt="2026-08-15T14:08:25+00:00", contentHash="b" * 64)
    corpus["pages"].append(historical)
    state = degraded_hosted_state()
    newer = dict(state["items"][0], url=historical["url"],
                 observedAt="2026-08-16T14:30:00+00:00", contentHash="c" * 64)
    state["items"].append(newer)
    normalized, changed = module.normalize_state(state, corpus, reference_time=NOW)
    assert changed
    by_url = {row["url"]: row for row in normalized["items"]}
    assert by_url[historical["url"]] == newer
    assert normalized["lastRun"]["currentVerifiedCount"] == 1
    assert normalized["lastRun"]["publishedItemCount"] == len(by_url) == 3

    # A genuinely newer observation of the same URL is still admitted.
    corpus["pages"][1]["observedAt"] = corpus["lastRun"]["observedAt"]
    corpus["lastRun"]["acceptedPages"] = 2
    state = degraded_hosted_state()
    state["items"].append(dict(newer, observedAt="2026-08-16T13:00:00+00:00"))
    normalized, changed = module.normalize_state(state, corpus, reference_time=NOW)
    assert changed
    by_url = {row["url"]: row for row in normalized["items"]}
    assert by_url[historical["url"]]["contentHash"] == historical["contentHash"]
    assert normalized["lastRun"]["currentVerifiedCount"] == 2


def test_current_url_regression_and_same_instant_conflict_fail_closed() -> None:
    path = ROOT / "partener-eu" / "ingest" / "project_mipe_v3_corpus.py"
    spec = importlib.util.spec_from_file_location("project_mipe_v3_corpus", path)
    assert spec and spec.loader
    projector = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(projector)

    for previous_time, previous_hash in (
        ("2026-08-16T14:30:00+00:00", "a" * 64),
        ("2026-08-16T17:08:25+03:00", "b" * 64),
        ("2026-08-16T14:08:25+00:00", None),
    ):
        corpus = fresh_ro_corpus()
        corpus["source"] = "MIPE"
        previous = degraded_hosted_state()
        prior = dict(previous["items"][0], url=corpus["pages"][0]["url"],
                     observedAt=previous_time, contentHash=previous_hash)
        previous["items"].append(prior)
        before = json.dumps(previous, sort_keys=True)
        try:
            projector.build_projection(corpus, previous)
        except ValueError:
            pass
        else:
            raise AssertionError((previous_time, previous_hash))
        assert json.dumps(previous, sort_keys=True) == before
        state, _ = module.normalize_state(previous, corpus, reference_time=NOW)
        assert state["status"] == "DEGRADED_LAST_KNOWN_GOOD_PRESERVED"
        assert state.get("canonicalRoute") is None
        assert state["items"][-1] == prior

    # Duplicate observations within one batch must not resolve by list order.
    corpus = fresh_ro_corpus()
    corpus["source"] = "MIPE"
    corpus["lastRun"]["acceptedPages"] = 2
    corpus["pages"].append(dict(corpus["pages"][0], contentHash="b" * 64))
    for pages in (corpus["pages"], list(reversed(corpus["pages"]))):
        corpus["pages"] = pages
        previous = degraded_hosted_state()
        try:
            projector.build_projection(corpus, previous)
        except ValueError:
            pass
        else:
            raise AssertionError("conflicting duplicate admitted")
        normalized, _ = module.normalize_state(previous, corpus, reference_time=NOW)
        assert normalized.get("canonicalRoute") is None

    # An equal timestamp and equal hash is idempotent even across UTC offsets.
    corpus = fresh_ro_corpus()
    corpus["source"] = "MIPE"
    previous = degraded_hosted_state()
    prior = dict(previous["items"][0], url=corpus["pages"][0]["url"],
                 observedAt="2026-08-16T17:08:25+03:00", contentHash="a" * 64)
    previous["items"].append(prior)
    projected, meta = projector.build_projection(corpus, previous)
    assert projected["items"][-1] == prior
    assert projector.build_projection(corpus, projected) == (projected, meta)
    normalized, _ = module.normalize_state(previous, corpus, reference_time=NOW)
    assert normalized["status"] == "OK"
    assert normalized["items"][-1] == prior
    assert normalized["lastRun"]["currentVerifiedCount"] == 1


def test_root_success_requires_explicit_boolean() -> None:
    for value in ("false", "true", 1, 0, None, [], {}, False):
        corpus = fresh_ro_corpus()
        corpus["lastRun"]["roots"][0]["ok"] = value
        assert not module.fresh_authoritative_romania_corpus(corpus, reference_time=NOW), value
        normalized, _ = module.normalize_state(degraded_hosted_state(), corpus, reference_time=NOW)
        assert normalized.get("canonicalRoute") is None, value
        assert normalized["status"] == "DEGRADED_LAST_KNOWN_GOOD_PRESERVED", value

        hosted = degraded_hosted_state()
        hosted["lastRun"]["roots"][0]["ok"] = value
        normalized, _ = module.normalize_state(hosted, reference_time=NOW)
        assert normalized["lastRun"]["prioritySeedAvailable"] is False, value
        assert normalized["lastRun"]["primaryOfficialRootAvailable"] is False, value

    for malformed in (None, {}, "roots", [], [None], [{"ok": "false"}]):
        corpus = fresh_ro_corpus()
        corpus["lastRun"]["roots"] = malformed
        assert not module.fresh_authoritative_romania_corpus(corpus, reference_time=NOW), malformed

    corpus = fresh_ro_corpus()
    corpus["lastRun"]["roots"].append({"ok": "false", "root": "https://mfe.gov.ro/other/"})
    assert not module.fresh_authoritative_romania_corpus(corpus, reference_time=NOW)
    corpus["lastRun"]["roots"][1]["ok"] = False
    normalized, changed = module.normalize_state(degraded_hosted_state(), corpus, reference_time=NOW)
    assert changed and normalized["status"] == "OK"
    assert normalized["lastRun"]["roots"][1]["ok"] is False
    assert normalized["lastRun"]["roots"][1]["verification"] is None


def test_direct_projector_root_evidence_is_fail_closed() -> None:
    projector_path = ROOT / "partener-eu" / "ingest" / "project_mipe_v3_corpus.py"
    projector_spec = importlib.util.spec_from_file_location("project_mipe_v3_corpus", projector_path)
    assert projector_spec and projector_spec.loader
    projector = importlib.util.module_from_spec(projector_spec)
    projector_spec.loader.exec_module(projector)

    for roots in (None, {}, "roots", [], [None], [{}], [{"ok": "false"}],
                  [{"ok": "true"}], [{"ok": 1}], [{"ok": False}],
                  [{"ok": True}, {"ok": "false"}]):
        corpus = fresh_ro_corpus()
        corpus["source"] = "MIPE"
        corpus["lastRun"]["roots"] = roots
        previous = degraded_hosted_state()
        before = json.dumps(previous, sort_keys=True)
        corpus_before = json.dumps(corpus, sort_keys=True)
        try:
            projector.build_projection(corpus, previous)
        except ValueError:
            pass
        else:
            raise AssertionError(roots)
        assert json.dumps(previous, sort_keys=True) == before
        assert json.dumps(corpus, sort_keys=True) == corpus_before

    corpus = fresh_ro_corpus()
    corpus["source"] = "MIPE"
    corpus["lastRun"]["roots"].append({"ok": False, "root": "https://mfe.gov.ro/other/"})
    state, meta = projector.build_projection(corpus, degraded_hosted_state())
    assert state["lastRun"]["directSuccessCount"] == 1
    assert state["status"] == meta["status"] == "OK"
    assert projector.build_projection(corpus, state) == (state, meta)

    # A failed run must not claim a successful root, even with no fresh page.
    corpus["lastRun"].update(sourceAvailable=False, acceptedPages=0)
    corpus["pages"][0]["observedAt"] = "2026-08-15T14:08:25+00:00"
    try:
        projector.build_projection(corpus, state)
    except ValueError:
        pass
    else:
        raise AssertionError("unavailable source with successful root")
    corpus["lastRun"]["roots"][0]["ok"] = False
    retained, retained_meta = projector.build_projection(corpus, state)
    assert retained["status"] == retained_meta["status"] == "SOURCE_UNAVAILABLE_LAST_KNOWN_GOOD_PRESERVED"
    assert retained["items"] == state["items"]
    assert retained["lastRun"]["currentVerifiedCount"] == 0
    assert retained["lastRun"]["directSuccessCount"] == 0


def test_sha256_syntax_is_required_for_admitted_evidence() -> None:
    path = ROOT / "partener-eu" / "ingest" / "project_mipe_v3_corpus.py"
    spec = importlib.util.spec_from_file_location("project_mipe_v3_corpus", path)
    assert spec and spec.loader
    projector = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(projector)

    invalid = ("g" * 64, "a" * 63, "a" * 65, "A" * 64, "a" * 64 + "\n",
               10 ** 63, False, [], {})
    for target in ("current", "historical", "document"):
        values = invalid + (None, "") if target != "document" else invalid
        for value in values:
            corpus = fresh_ro_corpus()
            corpus["source"] = "MIPE"
            if target == "current":
                corpus["pages"][0]["contentHash"] = value
            elif target == "historical":
                corpus["pages"].append(dict(corpus["pages"][0],
                    url="https://mfe.gov.ro/old/", observedAt="2026-08-15T14:08:25+00:00",
                    contentHash=value))
            else:
                corpus["documents"] = [{"url": "https://mfe.gov.ro/guide.pdf", "sha256": value}]
            previous = degraded_hosted_state()
            before = json.dumps(previous, sort_keys=True)
            corpus_before = json.dumps(corpus, sort_keys=True)
            assert not module.fresh_authoritative_romania_corpus(corpus, reference_time=NOW), (target, value)
            # normalize_state intentionally updates hosted health metadata in
            # place. Its rejection contract preserves evidence, not all health
            # fields. Use an independent fixture for the pure projector.
            hosted = json.loads(before)
            hosted["lastRun"]["currentVerifiedCount"] = 0
            normalized, _ = module.normalize_state(hosted, corpus, reference_time=NOW)
            assert normalized.get("canonicalRoute") is None
            assert normalized["status"] == "DEGRADED_LAST_KNOWN_GOOD_PRESERVED"
            assert normalized["lastRun"]["sourceAvailable"] is False
            assert normalized["lastRun"]["currentVerifiedCount"] == 0
            assert normalized["items"] == previous["items"]
            assert json.dumps(corpus, sort_keys=True) == corpus_before
            try:
                projector.build_projection(corpus, previous)
            except ValueError:
                pass
            else:
                raise AssertionError((target, value))
            assert json.dumps(previous, sort_keys=True) == before
            assert json.dumps(corpus, sort_keys=True) == corpus_before

    corpus = fresh_ro_corpus()
    corpus["source"] = "MIPE"
    corpus["documents"] = [
        {"url": "https://mfe.gov.ro/guide.pdf", "sha256": "0123456789abcdef" * 4},
        {"url": "https://mfe.gov.ro/discovery.pdf", "sha256": None},
    ]
    assert module.fresh_authoritative_romania_corpus(corpus, reference_time=NOW)
    state, meta = projector.build_projection(corpus, degraded_hosted_state())
    assert projector.build_projection(corpus, state) == (state, meta)


def test_successful_root_requires_official_http_evidence_and_source_identity() -> None:
    path = ROOT / "partener-eu" / "ingest" / "project_mipe_v3_corpus.py"
    spec = importlib.util.spec_from_file_location("project_mipe_v3_corpus", path)
    assert spec and spec.loader
    projector = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(projector)

    cases = (
        ("source", None), ("source", "OTHER"),
        ("root", None), ("root", "https://example.com/"),
        ("root", "https://mfe.gov.ro.example.com/"),
        ("finalUrl", None), ("finalUrl", "https://example.com/"),
        ("finalUrl", "https://mfe.gov.ro.example.com/"),
        ("status", None), ("status", 0), ("status", 403),
        ("status", 302), ("status", "200"), ("status", True),
    )
    for field, value in cases:
        corpus = fresh_ro_corpus()
        if field == "source":
            corpus[field] = value
        else:
            corpus["lastRun"]["roots"][0][field] = value
        original = json.dumps(corpus, sort_keys=True)
        prior = degraded_hosted_state()
        prior_before = json.dumps(prior, sort_keys=True)
        assert not module.fresh_authoritative_romania_corpus(corpus, reference_time=NOW), (field, value)
        normalized, _ = module.normalize_state(degraded_hosted_state(), corpus, reference_time=NOW)
        assert normalized.get("canonicalRoute") is None
        assert normalized["status"] == "DEGRADED_LAST_KNOWN_GOOD_PRESERVED"
        assert normalized["items"] == prior["items"]
        try:
            projector.build_projection(corpus, prior)
        except ValueError:
            pass
        else:
            raise AssertionError((field, value))
        assert json.dumps(prior, sort_keys=True) == prior_before
        assert json.dumps(corpus, sort_keys=True) == original

    corpus = fresh_ro_corpus()
    state, meta = projector.build_projection(corpus, degraded_hosted_state())
    assert state["lastRun"]["directSuccessCount"] == 1
    assert projector.build_projection(corpus, state) == (state, meta)
    normalized, changed = module.normalize_state(degraded_hosted_state(), corpus, reference_time=NOW)
    assert changed and normalized["status"] == "OK"


def main() -> int:
    test_successful_root_requires_official_http_evidence_and_source_identity()
    test_sha256_syntax_is_required_for_admitted_evidence()
    test_root_success_requires_explicit_boolean()
    test_direct_projector_root_evidence_is_fail_closed()
    test_current_url_regression_and_same_instant_conflict_fail_closed()
    test_reconciliation_preserves_newer_per_url_evidence()
    test_observation_timestamps_fail_closed_without_relabeling()
    test_projector_rejects_unproven_current_observations()
    test_fresh_ro_direct_route_wins_over_hosted_egress_failure()
    test_stale_ro_corpus_does_not_mask_hosted_failure()
    test_untrusted_ro_page_fails_closed()
    test_current_observations_are_not_historical_or_raw_counts()
    test_retention_and_output_counts_over_legacy_limit()
    print("MIPE route arbitration regression: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
