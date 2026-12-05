#!/usr/bin/env python3
"""Offline regression tests for the resilient MIPE ingestion adapter."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "partener-eu" / "ingest" / "mipe_resilient_ingest.py"
INDEX_MODULE_PATH = ROOT / "partener-eu" / "ingest" / "intelligence_index.py"

spec = importlib.util.spec_from_file_location("mipe_resilient_ingest", MODULE_PATH)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

index_spec = importlib.util.spec_from_file_location("partener_intelligence_index", INDEX_MODULE_PATH)
assert index_spec and index_spec.loader
index_module = importlib.util.module_from_spec(index_spec)
index_spec.loader.exec_module(index_module)

monitor_spec = importlib.util.spec_from_file_location(
    "p10_monitor_integrity", ROOT / "partener-eu" / "ops" / "p10_monitor_integrity.py"
)
assert monitor_spec and monitor_spec.loader
monitor_module = importlib.util.module_from_spec(monitor_spec)
monitor_spec.loader.exec_module(monitor_module)


def test_canonical_policy() -> None:
    assert module.canonicalize("https://mfe.gov.ro/ghiduri_peos/?utm_source=test") == "https://mfe.gov.ro/ghiduri_peos/"
    assert module.canonicalize("https://oportunitati-ue.gov.ro/example") == "https://oportunitati-ue.gov.ro/example"
    assert module.canonicalize("https://example.com/fake-mipe") is None
    assert not module.is_official("https://news.example/mfe.gov.ro")


def test_reader_contract() -> None:
    sample = b"""Title: PEO - S-a lansat apelul pentru tineri NEET\nURL Source: https://mfe.gov.ro/peo-apel-neet/\nPublished Time: 2026-08-12\nMarkdown Content:\n# PEO - S-a lansat apelul pentru tineri NEET\nApelul este deschis in MySMIS pana la 30 septembrie 2026. Bugetul este de 20 milioane euro.\n[Descarca ghidul](https://mfe.gov.ro/wp-content/uploads/2026/08/ghid.pdf)\n"""
    parsed = module.parse_reader(sample, "https://mfe.gov.ro/peo-apel-neet/")
    assert parsed
    assert parsed["canonical"] == "https://mfe.gov.ro/peo-apel-neet/"
    assert "tineri NEET" in parsed["title"]
    assert parsed["links"]
    assert module.classify_kind(parsed["title"], parsed["body"]) == "CALL_OPENED"
    docs = module.document_links(parsed["links"], parsed["canonical"])
    assert docs and docs[0]["url"].endswith("ghid.pdf")


def test_fail_closed_reader() -> None:
    hostile = b"""Title: Fake\nURL Source: https://example.com/not-official\nMarkdown Content:\nPretins apel MIPE.\n"""
    assert module.parse_reader(hostile, "https://mfe.gov.ro/fake/") is None
    assert module.fetch_document("https://example.com/not-official")[0] is None


def test_classification_is_conservative() -> None:
    assert module.classify_kind("Consultare publică pentru ghid", "") == "CONSULTATION_OPENED"
    assert module.classify_kind("Corrigendum nr. 2", "") == "GUIDE_MODIFIED"
    assert module.classify_kind("Comunicat general", "Ministerul prezintă bilanțul.") == "OFFICIAL_UPDATE"


def test_source_incident_isolation_keeps_direct_mysmis_usable() -> None:
    """A legacy MIPE transport incident must not poison a healthy direct MySMIS authority.

    The aggregate MIPE publication corpus and the direct MySMIS call registry are
    independent evidence channels. The former may remain fail-closed/LKG while
    current T1 MySMIS evidence remains eligible for reconciliation. This is the
    core dependency-isolation guarantee used by the Funding Intelligence plane.
    """
    legacy_mipe = {
        "id": "MIPE_CORPUS",
        "tier": "T1",
        "status": "DEGRADED_LAST_KNOWN_GOOD_PRESERVED",
        "sourceAvailable": False,
        "freshness": {"status": "CURRENT"},
        "materialFactUse": True,
        "dependencyScopes": ["MIPE_MANAGED_PROGRAMMES"],
        "lastKnownGoodPreserved": True,
        "resolutionTaskRequired": False,
        "contract": {"status": "PASS"},
    }
    direct_mysmis = {
        "id": "SRC-MYSMIS-CALLS",
        "tier": "T1",
        "status": "PASS",
        "freshness": {"status": "CURRENT"},
        "materialFactUse": True,
        "dependencyScopes": ["2021-2027"],
        "lastKnownGoodPreserved": True,
        "resolutionTaskRequired": False,
        "contract": {"status": "PASS"},
    }

    legacy_gate = index_module.dependency_gate(legacy_mipe)
    mysmis_gate = index_module.dependency_gate(direct_mysmis)

    assert legacy_gate["availability"] == "UNAVAILABLE_LAST_KNOWN_GOOD"
    assert legacy_gate["materialFactGate"] == "BLOCKED_SOURCE_DEPENDENCIES"
    assert legacy_gate["blocksUnrelatedSources"] is False
    assert mysmis_gate["availability"] == "AVAILABLE"
    assert mysmis_gate["materialFactGate"] == "RECONCILIATION_REQUIRED"
    assert mysmis_gate["blockingReasons"] == []
    assert mysmis_gate["blocksUnrelatedSources"] is False
    assert mysmis_gate["publishMaterialFacts"] is False


def test_mipe_monitor_projection_fails_closed() -> None:
    project = monitor_module.mipe_monitor_projection
    # Replay the fields of the 2026-11-28 22:17:48 UTC degraded ledger.
    degraded = "DEGRADED_LAST_KNOWN_GOOD_PRESERVED"
    state = {"status": degraded, "lastRun": {
        "status": degraded, "lastKnownGoodPreserved": True,
    }}
    assert project(state) == {
        "status": degraded, "source_available": False,
        "last_known_good_preserved": True, "health": "DEGRADED_FAIL_CLOSED",
    }
    for status in ("OK", "OK_NO_NEW_RELEVANT_ITEMS"):
        for available in (False, None, "true", 1):
            assert project({"status": status, "lastRun": {
                "status": status, "sourceAvailable": available,
            }})["health"] == "DEGRADED_FAIL_CLOSED"
        assert project({"status": status, "lastRun": {
            "status": status, "sourceAvailable": True,
        }})["health"] == "PASS"
    for status in (degraded, "SOURCE_UNAVAILABLE_LAST_KNOWN_GOOD_PRESERVED", "UNKNOWN", "FAIL"):
        assert project({"status": status, "lastRun": {
            "status": status, "sourceAvailable": True,
        }})["health"] == "DEGRADED_FAIL_CLOSED"
    assert project({"status": "OK", "lastRun": {
        "status": degraded, "sourceAvailable": True,
    }})["health"] == "DEGRADED_FAIL_CLOSED"
    for malformed in (None, [], {"lastRun": []}, {"status": ["OK"]}):
        assert project(malformed)["health"] == "DEGRADED_FAIL_CLOSED"
    assert project({"status": degraded, "lastRun": {
        "status": degraded, "lastKnownGoodPreserved": "true",
    }})["last_known_good_preserved"] is False



def test_hosted_write_cannot_erase_or_relabel_nas_lkg() -> None:
    import copy
    import json
    import runpy
    import sys
    import tempfile
    from types import SimpleNamespace
    from unittest.mock import patch

    # Load the actual direct-only adapter with an isolated base/writer.
    with tempfile.TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "mipe_state.json"
        writes = []
        fake = SimpleNamespace(STATE_PATH=state_path, write_outputs=writes.append,
                               search_discovery=lambda: ([], []), make_item=lambda *_: (None, {}))
        with patch.dict(sys.modules, {"mipe_resilient_ingest": fake}):
            runpy.run_path(str(MODULE_PATH.with_name("mipe_direct_only_ingest.py")))
        nas = {"id": "nas-1", "url": "https://mfe.gov.ro/peo/",
               "retrievalTransport": "playwright-chromium-direct-romania-v3",
               "verification": "CANONICAL_OFFICIAL_FETCH",
               "observedAt": "2026-11-03T20:33:50+00:00", "contentHash": "a" * 64}
        direct = dict(nas, id="hosted-1", url="https://mfe.gov.ro/pdds/",
                      retrievalTransport="direct-canonical")
        original = {"items": [nas, direct]}
        state_path.write_text(json.dumps(original), encoding="utf-8")
        before = state_path.read_bytes()
        for proposed in ([direct], [dict(nas, observedAt="2026-11-29T00:00:00+00:00"), direct],
                         [dict(nas, retrievalTransport="direct-canonical"), direct],
                         [dict(nas, contentHash="b" * 64), direct], [nas, nas, direct]):
            try:
                fake.write_outputs({"items": proposed})
            except RuntimeError as exc:
                assert "MIPE_NAS_LKG_WRITE_BLOCKED" in str(exc)
            else:
                raise AssertionError("hosted writer accepted a changed NAS row")
            assert not writes and state_path.read_bytes() == before
        fake.write_outputs(copy.deepcopy(original))
        assert writes == [original]
        writes.clear()
        state_path.write_text(json.dumps({"items": [direct]}), encoding="utf-8")
        fake.write_outputs({"items": [direct]})
        assert writes == [{"items": [direct]}]
        # The protection gate must not widen the existing admission predicate.
        assert not fake.previous_item_useful(nas)
        assert not fake.previous_item_useful(dict(nas, retrievalTransport="relay"))
        assert fake.previous_item_useful(direct)
        state_path.write_text("{", encoding="utf-8")
        writes.clear()
        try:
            fake.write_outputs({"items": [direct]})
        except json.JSONDecodeError:
            pass
        else:
            raise AssertionError("unreadable previous state accepted")
        assert not writes


def test_hosted_persistence_workflow_transaction() -> None:
    """Replay the actual workflow shell block against a disposable bare remote."""
    import os
    import subprocess
    import tempfile
    import textwrap

    workflow = ROOT / '.github/workflows/partener-eu-mipe-ingest.yml'
    marker = '      - name: Persist verified feed, source registry and Consultant evidence\n'
    step = workflow.read_text(encoding='utf-8').split(marker, 1)[1]
    script = textwrap.dedent(step.split('        run: |\n', 1)[1].split('\n      - name:', 1)[0])
    paths = (
        'partener-eu/web/index.html', 'partener-eu/web/mipe-news.js',
        'partener-eu/web/mysmis-registry.js', 'partener-eu/ingest/state/mipe_state.json',
        'partener-eu/ingest/state/mipe_source_registry.json',
        'partener-eu/ingest/state/mipe_known_canonical_seeds.json',
        'partener-eu/ingest/state/intelligence_index.json',
    )
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        remote = root / 'remote.git'
        env = dict(os.environ, GIT_AUTHOR_NAME='Fixture', GIT_AUTHOR_EMAIL='fixture@example.invalid',
                   GIT_COMMITTER_NAME='Fixture', GIT_COMMITTER_EMAIL='fixture@example.invalid',
                   GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)

        def run(args, cwd=root, **extra):
            return subprocess.run(args, cwd=cwd, env={**env, **extra}, text=True,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)

        def git(cwd, *args):
            result = run(['git', *args], cwd)
            assert result.returncode == 0, result.stdout
            return result.stdout.strip()

        git(root, 'init', '--bare', '--initial-branch=main', str(remote))
        git(root, 'clone', str(remote), 'seed')
        seed = root / 'seed'
        for path in paths:
            target = seed / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text('original\n', encoding='utf-8')
        (seed / paths[0]).write_text('<script src="mipe-news.js?v=old"></script>\n', encoding='utf-8')
        (seed / paths[3]).write_text('{"lastRun":{"observedAt":"2026-11-29T10:00:00Z"}}\n', encoding='utf-8')
        # Stub only the index compiler, not the transaction under test.
        (seed / 'partener-eu/ingest/intelligence_index.py').write_text(
            'from pathlib import Path\nPath("partener-eu/ingest/state/intelligence_index.json").write_text("recompiled\\n")\n',
            encoding='utf-8')
        git(seed, 'add', '.'); git(seed, 'commit', '-m', 'fixture'); git(seed, 'push', 'origin', 'main')
        for scenario in ('normal', 'wrong_event', 'advanced_main', 'race_after_fetch'):
            git(root, 'clone', str(remote), scenario)
            clone = root / scenario
            git(seed, 'pull', '--ff-only')
            original = git(clone, 'rev-parse', 'HEAD')
            (clone / paths[1]).write_text('hosted:' + scenario, encoding='utf-8')
            if scenario == 'advanced_main':
                (seed / paths[1]).write_text('NAS:before', encoding='utf-8')
                git(seed, 'add', paths[1]); git(seed, 'commit', '-m', 'NAS before guard'); git(seed, 'push', 'origin', 'main')
            if scenario == 'race_after_fetch':
                # Publish an independent NAS commit after the script has
                # fetched/checked main but before its own push.
                import shlex
                q = shlex.quote
                hook = clone / '.git/hooks/pre-push'
                hook.write_text('#!/bin/sh\nset -eu\n'
                    + f'printf NAS:race > {q(str(seed / paths[1]))}\n'
                    + f'git -C {q(str(seed))} add {q(paths[1])}\n'
                    + f'git -C {q(str(seed))} commit -m "NAS race"\n'
                    + f'git -C {q(str(seed))} push origin main\n', encoding='utf-8')
                hook.chmod(0o755)
            # Isolate the workflow's fixed scratch path; all other shell bytes
            # are identical to the checked-in step.
            isolated_script = script.replace('/tmp/mipe_asset_version.txt', str(root / 'version.txt'))
            result = run(['bash', '-c', isolated_script], clone,
                         GITHUB_SHA='0' * 40 if scenario == 'wrong_event' else original)
            remote_head = git(root, '--git-dir=' + str(remote), 'rev-parse', 'main')
            actual = git(root, '--git-dir=' + str(remote), 'show', 'main:' + paths[1])
            if scenario == 'normal':
                assert result.returncode == 0 and actual == 'hosted:normal' and remote_head != original, result.stdout
            elif scenario == 'wrong_event':
                assert result.returncode != 0 and remote_head == original and 'checkout differs' in result.stdout, result.stdout
            elif scenario == 'advanced_main':
                assert result.returncode != 0 and actual == 'NAS:before' and 'main advanced' in result.stdout, result.stdout
            else:
                assert result.returncode != 0 and actual == 'NAS:race' and 'push rejected' in result.stdout, result.stdout
        print('MIPE hosted persistence workflow transaction: 4/4 PASS')


def main() -> int:
    test_canonical_policy()
    test_reader_contract()
    test_fail_closed_reader()
    test_classification_is_conservative()
    test_source_incident_isolation_keeps_direct_mysmis_usable()
    test_mipe_monitor_projection_fails_closed()
    test_hosted_write_cannot_erase_or_relabel_nas_lkg()
    test_hosted_persistence_workflow_transaction()
    print("MIPE resilient ingestion regression: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
