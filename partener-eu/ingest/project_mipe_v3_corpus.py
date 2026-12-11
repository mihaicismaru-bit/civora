#!/usr/bin/env python3
"""Project a raw Romanian MIPE v3 acquisition corpus into PARTENER runtime state.

SURFACEMC/Windows acquisition owns only the official corpus. This module belongs
to the PARTENER engine boundary: it converts that immutable handoff into the
legacy-compatible MIPE state/feed consumed by downstream canonicalization and
product code. Replay of the same observedAt is idempotent.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CORPUS_PATH = ROOT / "partener-eu/ingest/state/mipe_ro_corpus.json"
STATE_PATH = ROOT / "partener-eu/ingest/state/mipe_state.json"
FEED_PATH = ROOT / "partener-eu/web/mipe-news.js"


def load_json(path: Path, fallback: dict[str, Any]) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else fallback
    except Exception:
        return fallback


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


def validate_corpus(corpus: dict[str, Any]) -> None:
    if corpus.get("schemaVersion") != 3:
        raise ValueError("MIPE v3 corpus schemaVersion must be 3")
    if corpus.get("source") != "MIPE":
        raise ValueError("MIPE v3 corpus source must be MIPE")
    run = corpus.get("lastRun") or {}
    if run.get("collectorVersion") != "3.0":
        raise ValueError("MIPE v3 collectorVersion must be 3.0")
    for page in corpus.get("pages") or []:
        url = str(page.get("url") or "")
        if not url.startswith("https://mfe.gov.ro/"):
            raise ValueError(f"non-official MIPE page rejected: {url}")
        if page.get("verification") != "CANONICAL_OFFICIAL_FETCH":
            raise ValueError(f"unverified MIPE page rejected: {url}")
        if not page.get("textPreview"):
            raise ValueError(f"MIPE page without textPreview rejected: {url}")
        digest = page.get("contentHash")
        if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise ValueError(f"invalid MIPE page hash: {url}")
    for doc in corpus.get("documents") or []:
        digest = doc.get("sha256")
        if digest is None or digest == "":
            continue
        url = str(doc.get("url") or "")
        if not url.startswith("https://mfe.gov.ro/"):
            raise ValueError(f"non-official MIPE document rejected: {url}")
        if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise ValueError(f"invalid MIPE document hash: {url}")


def item_from_page(page: dict[str, Any], observed_at: str) -> dict[str, Any]:
    return {
        "id": page.get("id"),
        "title": page.get("title"),
        "url": page.get("url"),
        "date": "",
        "dateLabel": "Observat direct",
        "dateConfidence": "OBSERVED_ONLY",
        "summary": page.get("summary"),
        "textPreview": page.get("textPreview"),
        "pageClass": page.get("pageClass"),
        "tag": page.get("programme"),
        "kind": page.get("kind"),
        "tier": "T1",
        "source": "MIPE",
        "observedAt": observed_at,
        "retrievalTransport": page.get("retrievalTransport") or "playwright-edge-direct-romania-v3",
        "verification": page.get("verification") or "CANONICAL_OFFICIAL_FETCH",
        "documents": page.get("documents") or [],
        "contentHash": page.get("contentHash"),
    }


def build_projection(corpus: dict[str, Any], previous_state: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    validate_corpus(corpus)
    run = dict(corpus.get("lastRun") or {})
    observed_at = run.get("observedAt")
    observed = parse_time(observed_at)
    if observed is None:
        raise ValueError("MIPE v3 run requires timezone-aware observedAt")
    # A replay of an older v3 handoff cannot replace newer v3 run health,
    # even when its URLs are disjoint or the older run found no new pages.
    # A newer hosted attempt is a different route and is not this watermark.
    previous_run = previous_state.get("lastRun") or {}
    if previous_run.get("collectorVersion") == "3.0":
        previous_observed = parse_time(previous_run.get("observedAt"))
        if previous_observed is None or observed < previous_observed:
            raise ValueError("MIPE v3 handoff would regress or cannot establish run chronology")
    for page in corpus.get("pages") or []:
        page_observed = parse_time(page.get("observedAt"))
        if page_observed is None or page_observed > observed:
            raise ValueError("MIPE page requires valid observedAt no later than its run")

    # The crawler counts raw accepted page observations before it canonicalizes
    # the corpus by URL. The legacy state kept that raw counter while its items
    # dictionary was URL-deduplicated. Preserve both semantics exactly.
    fresh_pages = [
        page for page in (corpus.get("pages") or [])
        if parse_time(page.get("observedAt")) == observed
    ]
    source_available = run.get("sourceAvailable")
    if type(source_available) is not bool:
        raise ValueError("MIPE sourceAvailable must be a boolean")
    roots = run.get("roots")
    if not isinstance(roots, list) or any(
        not isinstance(root, dict) or type(root.get("ok")) is not bool
        for root in roots
    ):
        raise ValueError("MIPE root evidence must contain explicit boolean ok values")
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
            raise ValueError("MIPE successful root requires official target, final URL and HTTP 2xx")
    direct_success_count = sum(1 for root in roots if root["ok"] is True)
    if source_available != (direct_success_count > 0):
        raise ValueError("MIPE sourceAvailable contradicts root evidence")
    reported_accepted = run.get("acceptedPages")
    if type(reported_accepted) is not int or reported_accepted < 0:
        raise ValueError("MIPE acceptedPages must be a nonnegative integer")
    fresh_urls = {page["url"] for page in fresh_pages}
    if reported_accepted < len(fresh_urls):
        raise ValueError(
            f"MIPE acceptedPages lower than unique fresh pages: {reported_accepted} < {len(fresh_urls)}"
        )
    if reported_accepted and not fresh_urls:
        raise ValueError("MIPE acceptedPages positive without current page evidence")
    if not source_available and (reported_accepted or fresh_urls):
        raise ValueError("MIPE unavailable source cannot admit current page evidence")

    prior_items = {
        item.get("url"): item
        for item in (previous_state.get("items") or [])
        if item.get("url")
    }
    for page in fresh_pages:
        url = page["url"]
        existing = prior_items.get(url)
        previous_observed = parse_time(existing.get("observedAt")) if existing else None
        if previous_observed is not None and observed < previous_observed:
            raise ValueError(f"MIPE current observation would regress evidence: {url}")
        if previous_observed is not None and observed == previous_observed:
            previous_hash = existing.get("contentHash")
            if not previous_hash or previous_hash != page.get("contentHash"):
                raise ValueError(f"MIPE conflicting same-time evidence: {url}")
            # Identical observation: retain the original record and provenance.
            continue
        prior_items[url] = item_from_page(page, page["observedAt"])
    # Evidence retention is not a presentation limit. Never silently evict LKG
    # or newly acquired identities from this legacy-compatible state/feed.
    items = list(prior_items.values())

    if source_available and fresh_urls:
        status = "OK"
    elif source_available:
        status = "OK_NO_NEW_RELEVANT_ITEMS"
    else:
        status = "SOURCE_UNAVAILABLE_LAST_KNOWN_GOOD_PRESERVED"

    previous_runs = [
        row for row in (previous_state.get("runs") or [])
        if str(row.get("observedAt") or "") != observed_at
    ]
    state_run = {
        "observedAt": observed_at,
        "roots": run.get("roots") or [],
        "sourceAvailable": source_available,
        "candidateCount": int(run.get("pagesVisited") or 0),
        "parsedRelevantCount": reported_accepted,
        "currentVerifiedCount": len(fresh_urls),
        "publishedItemCount": len(items),
        "documentCount": int(run.get("documentsObserved") or 0),
        "transport": run.get("transport") or "playwright-edge-direct-romania-v3",
        "runtimeSeconds": run.get("runtimeSeconds"),
        "deadlineReached": bool(run.get("deadlineReached")),
        "status": status,
        "directSuccessCount": direct_success_count,
        "collectorVersion": "3.0",
        "frontierVersion": int(run.get("frontierVersion") or corpus.get("frontierVersion") or 1),
        "frontierPersisted": int(run.get("frontierPersisted") or len(corpus.get("frontier") or [])),
        "resumedFrontier": int(run.get("resumedFrontier") or 0),
    }
    state = {
        "status": status,
        "lastRun": state_run,
        "items": items,
        "runs": previous_runs[-39:] + [run],
    }
    meta = {
        "status": status,
        "asOf": observed_at,
        "source": "MIPE official web properties",
        "roots": run.get("roots") or [],
        "itemCount": len(items),
        "transport": state_run["transport"],
        "sourceAvailable": source_available,
        "collectorVersion": "3.0",
        "frontierVersion": state_run["frontierVersion"],
        "frontierPersisted": state_run["frontierPersisted"],
        "corpusPages": len(corpus.get("pages") or []),
        "corpusDocuments": len(corpus.get("documents") or []),
    }
    return state, meta


def render_feed(state: dict[str, Any], meta: dict[str, Any]) -> str:
    return (
        "window.PARTENER_DATA=window.PARTENER_DATA||{};\n"
        + "window.PARTENER_DATA.mipeIngestion="
        + json.dumps(meta, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
        + "window.PARTENER_DATA.mipeNews="
        + json.dumps(state.get("items") or [], ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )


def main() -> int:
    corpus = load_json(CORPUS_PATH, {})
    previous_state = load_json(STATE_PATH, {"items": [], "runs": []})
    state, meta = build_projection(corpus, previous_state)
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    FEED_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    FEED_PATH.write_text(render_feed(state, meta), encoding="utf-8")
    print(json.dumps({
        "status": state["status"],
        "observedAt": state["lastRun"]["observedAt"],
        "acceptedPages": state["lastRun"]["parsedRelevantCount"],
        "freshUniquePages": state["lastRun"]["currentVerifiedCount"],
        "items": len(state.get("items") or []),
        "corpusPages": meta["corpusPages"],
        "corpusDocuments": meta["corpusDocuments"],
    }, ensure_ascii=False, indent=2))
    return 0 if state["lastRun"]["sourceAvailable"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
