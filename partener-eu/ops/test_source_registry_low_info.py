#!/usr/bin/env python3
"""Regression guard for low-information HTML in the verified source registry."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "partener-eu" / "ingest" / "source_registry_probe.py"
spec = importlib.util.spec_from_file_location("source_registry_probe", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(module)


def check(raw_size: int, content_type: str, semantic_text: str, expected_ok: bool, expected_issue):
    ok, issue, chars = module.classify_content_quality(raw_size, content_type, semantic_text.encode("utf-8"))
    assert ok is expected_ok, (raw_size, content_type, chars, ok, expected_ok)
    assert issue == expected_issue, (issue, expected_issue)


check(12_000, "text/html", "x" * 101, False, "LOW_INFORMATION_HTML_SHELL")
check(120_000, "text/html; charset=UTF-8", "conținut oficial " * 700, True, None)
check(2_000, "text/html", "pagină scurtă legitimă", True, None)
check(12_000, "application/pdf", "x" * 50, True, None)

old = {
    "semantic_sha256": "shell-hash",
    "semantic_bytes": 101,
    "bytes": 12_000,
}
original_task_dir = module.TASK_DIR
try:
    import tempfile
    import json
    with tempfile.TemporaryDirectory() as td:
        module.TASK_DIR = Path(td)
        (module.TASK_DIR / "SRC-TEST.json").write_text(json.dumps({
            "current_semantic_sha256": "shell-hash",
            "previous_semantic_sha256": "good-hash",
        }), encoding="utf-8")
        assert module.task_baseline_hash("SRC-TEST", old) == "good-hash"
finally:
    module.TASK_DIR = original_task_dir

print("PASS source registry low-information regression")


# Durable reconciliation ledger: a repeated candidate is not a reviewed baseline.
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    original = (module.REGISTRY, module.STATE, module.TASK_DIR,
                module.REVIEWED_BASELINES, module.fetch_source)
    try:
        module.REGISTRY = root / "registry.json"
        module.STATE = root / "state.json"
        module.TASK_DIR = root / "tasks"
        module.REVIEWED_BASELINES = root / "reviewed.json"
        module.TASK_DIR.mkdir()
        source = {"id": "SRC-TEST", "tier": "T1", "class": "official", "url": "https://example.invalid/", "material_fact_use": True}
        module.REGISTRY.write_text(json.dumps({"sources": [source]}), encoding="utf-8")
        a, b, c = "a" * 64, "b" * 64, "c" * 64
        task_path = module.TASK_DIR / "SRC-TEST.json"
        module.STATE.write_text(json.dumps({"sources": [{"id": source["id"], "semantic_sha256": a, "semantic_chars": 500, "bytes": 8000}]}), encoding="utf-8")

        def observe(digest, quality=True, error=False):
            def fetch(_):
                if error:
                    raise OSError("synthetic failed transport")
                return {"ok": True, "semantic_sha256": digest, "semantic_chars": 500,
                        "bytes": 8000, "content_quality_ok": quality}
            module.fetch_source = fetch
            module.main()
            state = json.loads(module.STATE.read_text(encoding="utf-8"))
            row = state["sources"][0]
            assert state["summary"]["resolution_tasks_required"] == int(row["resolution_task_required"])
            return row

        row = observe(a)
        assert row["health"] == "PASS" and not row["resolution_task_required"]
        assert not row["semantic_hash_changed"] and row["publish_material_fact_update"] is False

        row = observe(b)
        assert row["semantic_hash_changed"] and row["resolution_task_required"]
        task = json.loads(task_path.read_text(encoding="utf-8"))
        first = task["first_observed_at"]
        task["candidate_semantic_sha256"] = b
        task["audit_fixture"] = "preserve"
        task_path.write_text(json.dumps(task), encoding="utf-8")

        row = observe(b)
        assert not row["semantic_hash_changed"] and row["resolution_task_required"]
        assert row["publish_material_fact_update"] is False
        assert row["last_known_semantic_sha256"] == a
        row = observe(c)
        assert row["semantic_hash_changed"] and row["resolution_task_required"]
        task = json.loads(task_path.read_text(encoding="utf-8"))
        assert task["previous_semantic_sha256"] == a
        assert task["current_semantic_sha256"] == task["candidate_semantic_sha256"] == c
        assert task["first_observed_at"] == first and task["audit_fixture"] == "preserve"
        snapshot = task_path.read_bytes()
        for row in (observe(None, error=True), observe(b, quality=False)):
            assert row["resolution_task_required"] and row["publish_material_fact_update"] is False
            assert row["health"] != "PASS" and row["last_known_semantic_sha256"] == a
        assert task_path.read_bytes() == snapshot
        row = observe(a)
        assert row["resolution_task_state"] == "REVERSION_REVIEW_REQUIRED"
        assert row["resolution_task_required"] and task_path.read_bytes() == snapshot

        # Missing durable ledger after a previously pending observation fails closed.
        task_path.unlink()
        row = observe(c)
        assert row["resolution_task_required"] and row["publish_material_fact_update"] is False
        assert row["resolution_task_state"] == "INVALID" and not task_path.exists()
        task_path.write_bytes(snapshot)

        # An inconsistent or malformed task remains visible and is never overwritten.
        task_path.write_text("{", encoding="utf-8")
        row = observe(c)
        assert row["resolution_task_required"] and row["publish_material_fact_update"] is False
        assert row["resolution_task_state"] == "INVALID" and task_path.read_text() == "{"
        for patch in ({"source_id": "wrong"}, {"candidate_semantic_sha256": b},
                      {"previous_semantic_sha256": None}, {"publish_authorized": True}):
            task_path.write_text(json.dumps({**task, **patch}), encoding="utf-8")
            assert module.pending_resolution_task(source["id"]) == ("INVALID", None)

        # A legacy automatic reversion is not a reviewed raw receipt, even
        # when its digests and flags appear consistent.
        legacy = {**task, "status": "RESOLVED_REVERTED_TO_BASELINE",
                  "material_fact_action": "NONE", "publish_authorized": False,
                  "automatic_material_fact_update_allowed": False}
        for patch in ({}, {"previous_semantic_sha256": None},
                      {"previous_semantic_sha256": "bad"},
                      {"baseline_semantic_sha256": b},
                      {"automatic_material_fact_update_allowed": True}):
            task_path.write_text(json.dumps({**legacy, **patch}), encoding="utf-8")
            legacy_bytes = task_path.read_bytes()
            assert module.pending_resolution_task(source["id"]) == ("INVALID", None)
            for row in (observe(a), observe(c), observe(None, error=True)):
                assert row["resolution_task_required"] and row["publish_material_fact_update"] is False
                assert row["resolution_task_state"] == "INVALID"
            assert task_path.read_bytes() == legacy_bytes

        # The obsolete writer must not create another unreviewed closure.
        task_path.write_bytes(snapshot)
        assert module.close_reverted_resolution_task(source, a, a, module.utc_now()) is False
        assert task_path.read_bytes() == snapshot

        # Explicitly reviewed exact non-material acceptance is the existing release gate.
        task.update(status="RESOLVED_NON_MATERIAL_CHANGE", resolved_semantic_sha256=c,
                    material_fact_action="NONE", publish_authorized=False)
        task_path.write_text(json.dumps(task), encoding="utf-8")
        assert module.pending_resolution_task(source["id"]) == ("INVALID", None)
        module.REVIEWED_BASELINES.write_text(json.dumps({"baselines": {source["id"]: {
            "accepted_semantic_sha256": c, "decision": "RESOLVED_NON_MATERIAL_CHANGE",
            "material_fact_action": "NONE", "publish_authorized": False}}}), encoding="utf-8")
        row = observe(c)
        assert not row["resolution_task_required"] and not row["semantic_hash_changed"]
        assert row["publish_material_fact_update"] is False
        task_path.unlink()
        assert module.pending_resolution_task(source["id"]) == ("NONE", None)
    finally:
        (module.REGISTRY, module.STATE, module.TASK_DIR,
         module.REVIEWED_BASELINES, module.fetch_source) = original

print("PASS durable source-resolution ledger regression")


# Exercise the exact production retry guard against real Git history. Do not
# mutate the checkout under test; the temporary repository represents main.
import os
import subprocess
import textwrap

workflow = (ROOT / ".github/workflows/partener-eu-source-registry.yml").read_text(encoding="utf-8")
guard_start = "            # BEGIN source-registry optimistic persistence guard"
guard_end = "            # END source-registry optimistic persistence guard"
assert workflow.count(guard_start) == workflow.count(guard_end) == 1
guard = textwrap.dedent(workflow.split(guard_start, 1)[1].split(guard_end, 1)[0])
assert workflow.index('ACQUISITION_HEAD="$(git rev-parse HEAD)"') < workflow.index("for attempt in 1 2 3 4 5; do")
assert workflow.index("git fetch origin main", workflow.index("for attempt in 1 2 3 4 5; do")) < workflow.index(guard_start) < workflow.index("git reset --hard origin/main")

with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True, stderr=subprocess.STDOUT).strip()

    def put(path, content):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    git("init", "-q")
    git("config", "user.email", "test@example.invalid")
    git("config", "user.name", "test")
    protected = [
        ".github/workflows/partener-eu-source-registry.yml",
        "partener-eu/ingest/source_registry.json",
        "partener-eu/ingest/source_registry_probe.py",
        "partener-eu/ingest/data_plane_contract.json",
        "partener-eu/ingest/intelligence_index.py",
        "partener-eu/ingest/state/source_registry_health.json",
        "partener-eu/validation/accepted-source-baselines.json",
        "partener-eu/validation/resolution-tasks/SRC-TEST.json",
    ]
    for path in protected:
        put(path, "old")
    put("unrelated.txt", "old")
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")

    def check_guard(expected):
        before = git("rev-parse", "HEAD")
        receipt = (root / protected[-1]).read_bytes()
        result = subprocess.run(["bash", "-c", guard], cwd=root,
                                env={**os.environ, "ACQUISITION_HEAD": base},
                                capture_output=True, text=True)
        assert result.returncode == expected, (expected, result.returncode, result.stderr)
        assert git("rev-parse", "HEAD") == before
        assert (root / protected[-1]).read_bytes() == receipt

    git("update-ref", "refs/remotes/origin/main", base)
    check_guard(0)
    for path in ["unrelated.txt", *protected]:
        git("reset", "--hard", base)
        put(path, "new")
        git("add", ".")
        git("commit", "-qm", "concurrent change")
        git("update-ref", "refs/remotes/origin/main", git("rev-parse", "HEAD"))
        check_guard(0 if path == "unrelated.txt" else 1)

    # A new task that was absent at acquisition is also protected.
    git("reset", "--hard", base)
    put("partener-eu/validation/resolution-tasks/SRC-NEW.json", "new")
    git("add", ".")
    git("commit", "-qm", "new task")
    git("update-ref", "refs/remotes/origin/main", git("rev-parse", "HEAD"))
    check_guard(1)

    # Divergent/non-ancestor history must never admit a stale snapshot.
    git("checkout", "--orphan", "rewritten")
    git("commit", "--allow-empty", "-qm", "rewritten main")
    git("update-ref", "refs/remotes/origin/main", git("rev-parse", "HEAD"))
    check_guard(1)

print("PASS source registry optimistic persistence regression")


# Replay the exact workflow copy boundaries in an isolated workspace. A
# partially copied task ledger must never advance to index rebuild/push.
import os
import subprocess
import tempfile
import textwrap

copy_workflow = (ROOT / ".github/workflows/partener-eu-source-registry.yml").read_text(encoding="utf-8")
copy_cases = [
    ("snapshot", "normal"), ("snapshot", "missing"),
    ("snapshot", "partial_error"), ("snapshot", "partial_success"),
    ("restore", "normal"), ("restore", "partial_error"),
    ("restore", "partial_success"), ("restore", "extra"),
]
for phase, mode in copy_cases:
    marker = f"source-resolution {phase} copy guard"
    block = textwrap.dedent(copy_workflow.split(f"# BEGIN {marker}\n", 1)[1]
                           .split(f"# END {marker}", 1)[0])
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        tasks = root / "partener-eu/validation/resolution-tasks"
        snap = root / "snapshot"
        source = tasks if phase == "snapshot" else snap
        dest = snap if phase == "snapshot" else tasks
        if mode != "missing":
            source.mkdir(parents=True)
            for name in ("A.json", "B.json"):
                (source / name).write_text("new " + name, encoding="utf-8")
        if phase == "restore":
            dest.mkdir(parents=True)
            (dest / "A.json").write_text("old A", encoding="utf-8")
            (dest / "B.json").write_text("old B", encoding="utf-8")
            if mode == "extra":
                (dest / "C.json").write_text("unexpected", encoding="utf-8")
        block = block.replace("/tmp/source-resolution-tasks", str(snap))
        fault = ""
        if mode.startswith("partial"):
            # Inject a partial copy, including a false-success return code.
            exit_code = 1 if mode == "partial_error" else 0
            fault = 'cp() { command cp "$2/A.json" "$3/A.json"; return ' + str(exit_code) + '; }\n'
        result = subprocess.run(
            ["bash", "-c", "set -euo pipefail\n" + fault + block + "\ntouch reached-next-step"],
            cwd=root, capture_output=True, text=True,
        )
        expected_ok = mode == "normal"
        assert (result.returncode == 0) == expected_ok, (phase, mode, result.stderr, result.stdout)
        assert (root / "reached-next-step").exists() == expected_ok, (phase, mode)
        if expected_ok:
            assert {p.name: p.read_bytes() for p in source.iterdir()} == {
                p.name: p.read_bytes() for p in dest.iterdir()
            }, (phase, mode)

print("PASS source-resolution copy integrity regression (8 scenarios)")


# Synthetic replay patterned on the 2026-11-30 census: 60 registered
# sources, 20 OPEN tasks, only two flagged and one pending source unavailable.
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    original = (module.REGISTRY, module.STATE, module.TASK_DIR,
                module.REVIEWED_BASELINES, module.fetch_source)
    try:
        module.REGISTRY = root / "registry.json"
        module.STATE = root / "state.json"
        module.TASK_DIR = root / "tasks"
        module.REVIEWED_BASELINES = root / "reviewed.json"
        module.TASK_DIR.mkdir()
        sources = [
            {"id": f"SRC-REPLAY-{i:02}", "tier": "T1", "class": "official",
             "url": f"https://example.invalid/{i}", "material_fact_use": True}
            for i in range(60)
        ]
        module.REGISTRY.write_text(json.dumps({"sources": sources}), encoding="utf-8")
        old_rows, expected = [], {}
        for i, src in enumerate(sources):
            sid = src["id"]
            baseline, candidate = f"{i + 1:064x}", f"{i + 101:064x}"
            failed = i == 19
            row = {"id": sid, "resolution_task_required": i < 2,
                   "semantic_chars": 500, "bytes": 8000, "health": "FAIL" if failed else "PASS"}
            if failed:
                row["last_known_semantic_sha256"] = candidate
                row["consecutive_failures"] = 3
            else:
                row["semantic_sha256"] = candidate
            old_rows.append(row)
            if i < 20:
                module.write_resolution_task(src, baseline, candidate, "2026-11-29T00:00:00Z")
                expected[sid] = (baseline, candidate)
        module.STATE.write_text(json.dumps({"sources": old_rows}), encoding="utf-8")
        failed_id = sources[19]["id"]
        failed_task = module.TASK_DIR / f"{failed_id}.json"
        failed_bytes = failed_task.read_bytes()

        def fetch_snapshot(src):
            i = int(src["id"].rsplit("-", 1)[1])
            if i == 19:
                raise OSError("synthetic transport unavailable")
            return {"ok": True, "semantic_sha256": f"{i + 101:064x}",
                    "semantic_chars": 500, "bytes": 8000, "content_quality_ok": True}

        module.fetch_source = fetch_snapshot
        for _ in range(2):
            module.main()
            projected = json.loads(module.STATE.read_text(encoding="utf-8"))
            assert projected["summary"]["total"] == 60
            assert projected["summary"]["resolution_tasks_required"] == 20
            assert projected["summary"]["fail"] == 1
            rows = {r["id"]: r for r in projected["sources"]}
            assert {sid for sid, row in rows.items() if row["resolution_task_required"]} == set(expected)
            assert all(row["publish_material_fact_update"] is False for row in rows.values())
            assert rows[failed_id]["health"] == "FAIL"
            assert rows[failed_id]["last_known_semantic_sha256"] == expected[failed_id][0]
            assert failed_task.read_bytes() == failed_bytes
            for sid, hashes in expected.items():
                assert module.pending_resolution_task(sid) == ("OPEN", hashes)
                if sid != failed_id:
                    assert rows[sid]["last_known_semantic_sha256"] == hashes[0]
                    assert rows[sid]["semantic_hash_changed"] is False
            assert len(list(module.TASK_DIR.glob("*.json"))) == 20
    finally:
        (module.REGISTRY, module.STATE, module.TASK_DIR,
         module.REVIEWED_BASELINES, module.fetch_source) = original

print("PASS source-resolution census-shaped replay (60 sources, 20 OPEN, repeated and failed transport)")
