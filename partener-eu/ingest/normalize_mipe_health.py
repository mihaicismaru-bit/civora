#!/usr/bin/env python3
"""Normalize MIPE ingestion health after a direct-only hosted run.

A GitHub-hosted route outage must not overwrite a newer, independently verified
Romanian direct crawl. The richer Windows v3 corpus is authoritative when it is
fresh, PASS, fetched directly from mfe.gov.ro, and its provenance contract is
intact. Hosted-route failure is still retained as route-specific health evidence.

If no fresh Romanian direct corpus exists, the original fail-closed behavior is
preserved: unavailable primary MIPE roots keep the public projection DEGRADED and
last-known-good facts remain blocked from automatic promotion.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
STATE_PATH = ROOT / "partener-eu" / "ingest" / "state" / "mipe_state.json"
CORPUS_PATH = ROOT / "partener-eu" / "ingest" / "state" / "mipe_ro_corpus.json"
WEB_PATH = ROOT / "partener-eu" / "web" / "mipe-news.js"
PDDS_PRIORITY_SEED = "https://mfe.gov.ro/pdds/despre-program-programare/"
ROMANIA_CORPUS_MAX_AGE_HOURS = 4.0


def is_direct_success(row: dict) -> bool:
    return isinstance(row, dict) and row.get("ok") is True and str(row.get("transport") or "").startswith("direct")


def parse_time(value: Any) -> dt.datetime | None:
    """Parse an explicit timezone-aware observation without inventing UTC."""
    if not isinstance(value, str) or "T" not in value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return None
        return parsed.astimezone(dt.timezone.utc)
    except (ValueError, OverflowError):
        return None


def fresh_authoritative_romania_corpus(
    corpus: dict,
    *,
    reference_time: dt.datetime | None = None,
    max_age_hours: float = ROMANIA_CORPUS_MAX_AGE_HOURS,
) -> bool:
    """Return True only for fresh, direct, provenance-safe Windows v3 evidence."""
    run = corpus.get("lastRun") or {}
    if corpus.get("schemaVersion") != 3 or corpus.get("source") != "MIPE" or corpus.get("status") != "PASS":
        return False
    if run.get("collectorVersion") != "3.0" or run.get("sourceAvailable") is not True:
        return False
    roots = run.get("roots")
    if not isinstance(roots, list) or not roots:
        return False
    if any(not isinstance(row, dict) or type(row.get("ok")) is not bool for row in roots):
        return False
    for root in roots:
        if root["ok"] is not True:
            continue
        target = root.get("root") or root.get("target")
        final = root.get("finalUrl")
        status = root.get("status")
        if (
            not isinstance(target, str) or not target.startswith("https://mfe.gov.ro/")
            or not isinstance(final, str) or not final.startswith("https://mfe.gov.ro/")
            or type(status) is not int or not 200 <= status < 300
        ):
            return False
    if not any(row["ok"] is True for row in roots):
        return False

    observed = parse_time(run.get("observedAt"))
    now = reference_time or dt.datetime.now(dt.timezone.utc)
    if observed is None or observed > now + dt.timedelta(minutes=5):
        return False
    if (now - observed).total_seconds() > max_age_hours * 3600:
        return False

    pages = corpus.get("pages") or []
    if not pages:
        return False
    for page in pages:
        url = str(page.get("url") or "")
        if not url.startswith("https://mfe.gov.ro/"):
            return False
        if page.get("verification") != "CANONICAL_OFFICIAL_FETCH":
            return False
        if not page.get("textPreview"):
            return False
        digest = page.get("contentHash")
        if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            return False
        page_observed = parse_time(page.get("observedAt"))
        if page_observed is None or page_observed > observed:
            return False
    for doc in corpus.get("documents") or []:
        digest = doc.get("sha256")
        if digest is None or digest == "":
            continue
        if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            return False
        if not str(doc.get("url") or "").startswith("https://mfe.gov.ro/"):
            return False
    return True


def project_romania_items(corpus: dict) -> list[dict]:
    """Build the backwards-compatible MIPE item view from authoritative pages.

    The compatibility projection uses a `direct-` transport prefix because older
    validators use that prefix as a publication-boundary guard. The original
    transport is retained separately and the factual verification marker remains
    CANONICAL_OFFICIAL_FETCH.
    """
    items: list[dict] = []
    for page in corpus.get("pages") or []:
        original_transport = str(page.get("retrievalTransport") or corpus.get("lastRun", {}).get("transport") or "")
        items.append({
            "id": page.get("id"),
            "title": page.get("title") or page.get("url"),
            "url": page.get("url"),
            "date": "",
            "dateLabel": "Observat direct",
            "dateConfidence": "OBSERVED_ONLY",
            "summary": page.get("summary") or "",
            "textPreview": page.get("textPreview") or "",
            "pageClass": page.get("pageClass") or "OFFICIAL_UPDATE",
            "tag": page.get("programme") or "MIPE",
            "kind": page.get("kind") or "OFFICIAL_UPDATE",
            "tier": "T1",
            "source": "MIPE",
            "observedAt": page.get("observedAt"),
            "retrievalTransport": "direct-playwright-edge-romania-v3",
            "sourceRetrievalTransport": original_transport,
            "verification": "CANONICAL_OFFICIAL_FETCH",
            "documents": page.get("documents") or [],
            "contentHash": page.get("contentHash"),
        })
    return items


def reconcile_with_romania_corpus(
    state: dict,
    corpus: dict | None,
    *,
    reference_time: dt.datetime | None = None,
) -> tuple[dict, bool]:
    """Prefer a fresher authoritative Romanian direct route over hosted failure."""
    if not corpus or not fresh_authoritative_romania_corpus(corpus, reference_time=reference_time):
        return state, False

    hosted_run = dict(state.get("lastRun") or {})
    hosted_roots = hosted_run.get("roots") or []
    hosted_primary_ok = any(is_direct_success(row) for row in hosted_roots)
    hosted_priority_ok = any(
        is_direct_success(row) and row.get("target") == PDDS_PRIORITY_SEED
        for row in hosted_roots
    )
    if hosted_primary_ok and hosted_priority_ok:
        return state, False

    corpus_run = dict(corpus.get("lastRun") or {})
    # The corpus contains historical LKG pages as well as current observations.
    # A healthy root/attempt is not proof of any newly verified page. Count
    # distinct URLs observed in this run; the crawler's raw accepted counter
    # may include duplicate URLs but must not contradict that evidence.
    observed = parse_time(corpus_run.get("observedAt"))
    current_urls = {
        page["url"]
        for page in corpus.get("pages") or []
        if observed is not None and parse_time(page.get("observedAt")) == observed
    }
    accepted = corpus_run.get("acceptedPages")
    if type(accepted) is not int or accepted < len(current_urls) or not current_urls:
        # Keep the hosted fail-closed/LKG state. Do not arbitrate a canonical
        # evidence success on zero, missing, malformed or contradictory counts.
        return state, False

    merged: dict[str, dict] = {}
    for item in state.get("items") or []:
        if item.get("verification") != "CANONICAL_OFFICIAL_FETCH":
            continue
        transport = str(item.get("retrievalTransport") or "")
        if transport.startswith("direct") and item.get("url"):
            merged[str(item["url"])] = item
    for item in project_romania_items(corpus):
        if item.get("url"):
            url = str(item["url"])
            existing = merged.get(url)
            previous_observed = parse_time(existing.get("observedAt")) if existing else None
            candidate_observed = parse_time(item.get("observedAt"))
            # A fresh corpus can contain older LKG for this URL. A current
            # observation elsewhere does not authorize downgrading that item.
            if previous_observed is not None and (
                candidate_observed is None or candidate_observed < previous_observed
            ):
                if candidate_observed == observed:
                    # Do not count a rejected current observation as verified.
                    return state, False
                continue
            if previous_observed is not None and candidate_observed == previous_observed:
                # Equal instants (including different UTC offsets) are replay
                # only if the evidence digest agrees. Never pick a winner by
                # input order, or rewrite an already verified observation.
                previous_hash = existing.get("contentHash")
                if not previous_hash or previous_hash != item.get("contentHash"):
                    return state, False
                continue
            merged[url] = item

    roots = []
    for row in corpus_run.get("roots") or []:
        roots.append({
            "target": row.get("root") or row.get("target"),
            "ok": row["ok"],
            "transport": "direct-playwright-edge-romania-v3",
            "verification": "CANONICAL_OFFICIAL_FETCH" if row["ok"] is True else None,
            "finalUrl": row.get("finalUrl"),
            "status": row.get("status"),
            "error": row.get("error"),
        })

    canonical_run = {
        **corpus_run,
        "roots": roots,
        "status": "OK",
        "sourceAvailable": True,
        "transport": "direct-playwright-edge-romania-v3",
        "transportMode": "direct-romania-authoritative",
        "prioritySeed": PDDS_PRIORITY_SEED,
        "prioritySeedAvailable": any(
            row.get("ok") and row.get("target") == PDDS_PRIORITY_SEED for row in roots
        ),
        "primaryOfficialRootAvailable": any(row.get("ok") for row in roots),
        "sourceHealth": "PRIMARY_SOURCES_AVAILABLE_VIA_ROMANIA_DIRECT",
        "lastKnownGoodPreserved": False,
        "currentVerifiedCount": len(current_urls),
        "publishedItemCount": len(merged),
        "routeHealth": {
            "romaniaWindows": {
                "status": "PASS",
                "observedAt": corpus_run.get("observedAt"),
                "sourceAvailable": True,
                "transport": corpus_run.get("transport"),
            },
            "githubHosted": {
                "status": "PASS" if hosted_primary_ok and hosted_priority_ok else "DEGRADED",
                "observedAt": hosted_run.get("observedAt"),
                "sourceAvailable": bool(hosted_primary_ok),
                "prioritySeedAvailable": bool(hosted_priority_ok),
                "transportMode": hosted_run.get("transportMode"),
                "sourceHealth": hosted_run.get("sourceHealth"),
            },
        },
        "healthArbitration": "fresh authoritative Romanian direct evidence supersedes unavailable GitHub-hosted route for canonical source health",
    }

    state["status"] = "OK"
    state["lastRun"] = canonical_run
    # Preserve every reconciled identity; counts and serialized output must agree.
    state["items"] = list(merged.values())
    state["canonicalRoute"] = "romaniaWindows"
    state["routeHealth"] = canonical_run["routeHealth"]
    return state, True


def normalize_state(
    state: dict,
    corpus: dict | None = None,
    *,
    reference_time: dt.datetime | None = None,
) -> tuple[dict, bool]:
    run = state.get("lastRun") or {}
    roots = run.get("roots") or []
    items = state.get("items") or []

    priority_rows = [row for row in roots if isinstance(row, dict) and row.get("target") == PDDS_PRIORITY_SEED]
    priority_ok = any(is_direct_success(row) for row in priority_rows)
    primary_root_ok = any(is_direct_success(row) for row in roots)

    run["prioritySeed"] = PDDS_PRIORITY_SEED
    run["prioritySeedAvailable"] = priority_ok
    run["primaryOfficialRootAvailable"] = primary_root_ok

    previous_status = str(run.get("status") or state.get("status") or "")
    normalized_status = previous_status

    if not priority_ok or not primary_root_ok:
        normalized_status = (
            "DEGRADED_LAST_KNOWN_GOOD_PRESERVED"
            if items
            else "SOURCE_UNAVAILABLE_LAST_KNOWN_GOOD_PRESERVED"
        )
        run["sourceHealth"] = (
            "PDDS_PRIORITY_SEED_UNAVAILABLE"
            if not priority_ok
            else "PRIMARY_MIPE_ROOTS_UNAVAILABLE"
        )
        run["healthNormalizationReason"] = (
            "A direct success on an ancillary/previous candidate does not make "
            "the GitHub-hosted MIPE route healthy while the explicit PDDS "
            "priority seed or primary discovery roots are unavailable."
        )
        if not primary_root_ok:
            run["transportMode"] = "primary-direct-unavailable"
    else:
        run["sourceHealth"] = "PRIMARY_SOURCES_AVAILABLE"
        run.pop("healthNormalizationReason", None)

    changed = normalized_status != previous_status
    run["status"] = normalized_status
    state["status"] = normalized_status
    state["lastRun"] = run

    runs = state.get("runs") or []
    if runs and runs[-1].get("observedAt") == run.get("observedAt"):
        runs[-1] = dict(run)
        state["runs"] = runs

    state, arbitrated = reconcile_with_romania_corpus(
        state,
        corpus,
        reference_time=reference_time,
    )
    return state, changed or arbitrated


def write_feed(state: dict) -> None:
    run = state.get("lastRun") or {}
    payload = {
        "status": state.get("status"),
        "asOf": run.get("observedAt"),
        "source": "MIPE official web properties",
        "roots": run.get("roots", []),
        "searchTransports": run.get("searchTransports", []),
        "itemCount": len(state.get("items", [])),
        "currentVerifiedCount": run.get("currentVerifiedCount", 0),
        "transportMode": run.get("transportMode", "unavailable"),
        "lastKnownGoodPreserved": run.get("lastKnownGoodPreserved", False),
        "prioritySeed": run.get("prioritySeed"),
        "prioritySeedAvailable": run.get("prioritySeedAvailable"),
        "primaryOfficialRootAvailable": run.get("primaryOfficialRootAvailable"),
        "sourceHealth": run.get("sourceHealth"),
        "canonicalRoute": state.get("canonicalRoute"),
        "routeHealth": state.get("routeHealth") or run.get("routeHealth"),
        "collectorVersion": run.get("collectorVersion"),
    }
    text = "window.PARTENER_DATA=window.PARTENER_DATA||{};\n"
    text += "window.PARTENER_DATA.mipeIngestion=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n"
    text += "window.PARTENER_DATA.mipeNews=" + json.dumps(state.get("items", []), ensure_ascii=False, separators=(",", ":")) + ";\n"
    WEB_PATH.write_text(text, encoding="utf-8")


def main() -> int:
    state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    try:
        corpus = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    except Exception:
        corpus = None
    state, changed = normalize_state(state, corpus)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_feed(state)
    run = state.get("lastRun") or {}
    print(json.dumps({
        "status": state.get("status"),
        "prioritySeedAvailable": run.get("prioritySeedAvailable"),
        "primaryOfficialRootAvailable": run.get("primaryOfficialRootAvailable"),
        "lastKnownGoodPreserved": run.get("lastKnownGoodPreserved"),
        "currentVerifiedCount": run.get("currentVerifiedCount"),
        "publishedItemCount": run.get("publishedItemCount"),
        "canonicalRoute": state.get("canonicalRoute"),
        "routeHealth": state.get("routeHealth"),
        "normalized": changed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
