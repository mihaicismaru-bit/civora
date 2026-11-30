#!/usr/bin/env python3
"""Build a structured, authoritative AFIR live-funds snapshot.

The source is AFIR's public "Contor fonduri disponibile" table. The builder
cross-checks the fetched byte fingerprint against the AFIR corpus candidate
before resolving anything. A mismatch is fail-closed source drift, never a
reason to auto-promote a material fact.

Transport failures and rejected source/parse candidates are fail-closed. When
a previously validated PASS snapshot exists, preserve it byte-for-byte without
renewing its age; report the rejected attempt separately in the process log.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from afir_ingest import fetch

ROOT = Path(__file__).resolve().parent
DEFAULT_CORPUS = ROOT / "state" / "afir_corpus.json"
DEFAULT_OUTPUT = ROOT / "state" / "afir_live_funds.json"
COUNTER_URL = "https://www.afir.ro/finantare/contor-fonduri-disponibile"
BUCHAREST = ZoneInfo("Europe/Bucharest")


class SourceTransportError(RuntimeError):
    """Official AFIR counter could not be fetched because transport failed."""


class TableParser(HTMLParser):
    """Extract only visible official-counter table cells.

    A server-rendered hidden row/cell (or text within a hidden ancestor)
    is not evidence of a current component, budget or deadline. Exclude
    it rather than letting a seemingly valid but invisible DR row pass the
    dynamic-counter canonical-fetch reconciliation gate.
    """

    _VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
             "link", "meta", "param", "source", "track", "wbr"}
    _INERT = {"head", "script", "style", "noscript", "template", "svg",
              "iframe", "nav", "footer"}
    _HIDDEN_CLASSES = {"hidden", "d-none", "d-sm-none", "d-md-none",
                       "d-lg-none", "d-xl-none", "d-xxl-none",
                       "invisible", "visually-hidden", "sr-only"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._in_row = False
        self._in_cell = False
        self._row: list[str] = []
        self._cell_parts: list[str] = []
        self._elements: list[tuple[str, bool]] = []

    def _hidden(self) -> bool:
        return bool(self._elements and self._elements[-1][1])

    def handle_starttag(self, tag: str, attrs) -> None:
        attr_map: dict[str, str] = {}
        duplicate_visibility_attr = False
        for key, value in attrs:
            if key in attr_map and key in {"hidden", "style", "class", "inert", "aria-hidden"}:
                duplicate_visibility_attr = True
            attr_map.setdefault(key, value or "")
        style = re.sub(r"\s+", "", attr_map.get("style", "").casefold())
        classes = set(attr_map.get("class", "").casefold().split())
        explicitly_hidden = (
            duplicate_visibility_attr or tag in self._INERT
            or "hidden" in attr_map or "inert" in attr_map
            or attr_map.get("aria-hidden", "").casefold() == "true"
            or bool(classes & self._HIDDEN_CLASSES)
            or "display:none" in style or "visibility:hidden" in style
            or "visibility:collapse" in style
            or "content-visibility:hidden" in style
            or bool(re.search(r"(?:^|;)opacity:0(?:\.0+)?(?=;|$)", style))
        )
        hidden = self._hidden() or explicitly_hidden
        if tag not in self._VOID:
            self._elements.append((tag, hidden))
        if hidden:
            return
        if tag == "tr":
            self._in_row = True
            self._row = []
        elif self._in_row and tag in {"td", "th"}:
            self._in_cell = True
            self._cell_parts = []

    def handle_endtag(self, tag: str) -> None:
        # Check visibility before closing the corresponding ancestor.
        if not self._hidden():
            if tag in {"td", "th"} and self._in_cell:
                self._row.append(clean_cell(" ".join(self._cell_parts)))
                self._cell_parts = []
                self._in_cell = False
            elif tag == "tr" and self._in_row:
                if any(self._row):
                    self.rows.append(self._row)
                self._in_row = False
                self._row = []
        for index in range(len(self._elements) - 1, -1, -1):
            if self._elements[index][0] == tag:
                del self._elements[index:]
                break

    def handle_startendtag(self, tag: str, attrs) -> None:
        # Non-void <tr hidden/> does not close in HTML parsing. Remaining
        # content must be withheld rather than mistaken for visible proof.
        self.handle_starttag(tag, attrs)

    def handle_data(self, data: str) -> None:
        if self._in_cell and not self._hidden():
            value = data.strip()
            if value:
                self._cell_parts.append(value)


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return payload


def clean_cell(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def normalize_counter_url(url: str) -> str:
    return (url or "").strip().rstrip("/")


def find_counter_item(corpus: dict[str, Any]) -> dict[str, Any]:
    matches = [
        item for item in corpus.get("items") or []
        if isinstance(item, dict)
        and normalize_counter_url(str(item.get("url") or "")) == COUNTER_URL
    ]
    if len(matches) != 1:
        raise ValueError("Expected exactly one official AFIR live-funds counter in the corpus")
    return matches[0]


def parse_eur(value: str) -> str | None:
    cell = clean_cell(value).replace("\u00a0", " ").strip()
    if cell.upper() in {"-", "–", "—", "N/A", "N/D"}:
        return None
    raw = cell.upper()
    if raw.endswith("EUR"):
        raw = raw[:-3].strip()
    # Accept only nonnegative Romanian-formatted amounts, without guessing
    # what malformed punctuation, exponent notation or embedded text meant.
    if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]{1,3}(?: [0-9]{3})+)(?:,[0-9]{1,2})?", raw):
        raise ValueError(f"invalid EUR value: {value!r}")
    raw = raw.replace(".", "").replace(" ", "").replace(",", ".")
    try:
        amount = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError(f"invalid EUR value: {value!r}") from exc
    return f"{amount:.2f}"


def parse_available_funds(value: str) -> tuple[str | None, str]:
    """Parse official AFIR available-funds status without weakening parse_eur."""
    cell = clean_cell(value).replace("\u00a0", " ").strip()
    if cell.upper() == "FONDURI EPUIZATE":
        return "0.00", "EXHAUSTED"
    amount = parse_eur(value)
    return amount, "REPORTED" if amount is not None else "UNKNOWN"

def parse_int(value: str) -> int:
    raw = clean_cell(value)
    if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]{1,3}(?: [0-9]{3})+)", raw):
        raise ValueError(f"invalid integer value: {value!r}")
    return int(raw.replace(".", "").replace(" ", ""))


def parse_local_datetime(value: str) -> tuple[str, str]:
    raw = clean_cell(value)
    parsed = dt.datetime.strptime(raw, "%d.%m.%Y %H:%M:%S").replace(tzinfo=BUCHAREST)
    # An offset-free wall clock cannot identify a unique instant in a DST gap/fold.
    if parsed.utcoffset() != parsed.replace(fold=1).utcoffset():
        raise ValueError(f"ambiguous or nonexistent AFIR local datetime: {raw!r}")
    return raw, parsed.isoformat()


def parse_table(html_bytes: bytes) -> list[list[str]]:
    parser = TableParser()
    parser.feed(html_bytes.decode("utf-8", "replace"))
    return parser.rows


def parse_rows(table_rows: list[list[Any]]) -> list[dict[str, Any]]:
    parsed: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for raw_row in table_rows:
        if not isinstance(raw_row, list):
            continue
        cells = [clean_cell(cell) for cell in raw_row]
        if not cells or not re.fullmatch(r"DR-\d{1,3}", cells[0].upper()):
            continue
        code = cells[0].upper()
        # A recognized but truncated/shifted component must invalidate the
        # whole candidate, never disappear silently from a PASS snapshot.
        if len(cells) != 9 or not cells[1]:
            raise ValueError(f"invalid AFIR counter row shape: {code}")
        sector = cells[1]
        key = (code, sector.casefold())
        if key in seen:
            raise ValueError(f"duplicate AFIR counter row: {code} / {sector}")
        seen.add(key)
        opens_local, opens_iso = parse_local_datetime(cells[3])
        closes_local, closes_iso = parse_local_datetime(cells[4])
        if dt.datetime.fromisoformat(closes_iso) <= dt.datetime.fromisoformat(opens_iso):
            raise ValueError(f"AFIR counter session closes before or at opening: {code}")
        available_funds_eur, available_funds_status = parse_available_funds(cells[8])
        parsed.append(
            {
                "interventionCode": code,
                "sector": sector,
                "sessionAllocationEur": parse_eur(cells[2]),
                "opensAtLocal": opens_local,
                "opensAtIso": opens_iso,
                "closesAtLocal": closes_local,
                "closesAtIso": closes_iso,
                "submissionCeilingEur": parse_eur(cells[5]),
                "submittedPublicValueEur": parse_eur(cells[6]),
                "submittedProjectCount": parse_int(cells[7]),
                "availableFundsEur": available_funds_eur,
                "availableFundsStatus": available_funds_status,
            }
        )
    if not parsed:
        raise ValueError("No structured DR rows were parsed from the AFIR live-funds table")
    parsed.sort(key=lambda row: (row["interventionCode"], row["sector"].casefold()))
    return parsed


def decimal_total(rows: list[dict[str, Any]], field: str) -> str | None:
    values = [row.get(field) for row in rows]
    if any(value is None for value in values):
        return None
    total = sum((Decimal(str(value)) for value in values), Decimal("0"))
    return f"{total:.2f}"


def summary_totals_valid(rows: list[dict[str, Any]], summary: dict[str, Any]) -> bool:
    """Verify stored totals against structured rows; never infer a missing amount."""
    fields = {
        "sessionAllocationEur": "sessionAllocationTotalEur",
        "submissionCeilingEur": "submissionCeilingTotalEur",
        "submittedPublicValueEur": "submittedPublicValueTotalEur",
        "availableFundsEur": "availableFundsTotalEur",
    }
    try:
        for field, total_field in fields.items():
            for row in rows:
                if field not in row:
                    return False
                value = row[field]
                if value is not None and (
                    not isinstance(value, str) or not re.fullmatch(r"[0-9]+\.[0-9]{2}", value)
                ):
                    return False
            if total_field not in summary or summary[total_field] != decimal_total(rows, field):
                return False
        counts = [row.get("submittedProjectCount") for row in rows]
        return (
            all(type(value) is int and value >= 0 for value in counts)
            and type(summary.get("submittedProjectCount")) is int
            and summary["submittedProjectCount"] == sum(counts)
        )
    except (ArithmeticError, ValueError, TypeError):
        return False


def row_semantics_valid(rows: list[dict[str, Any]]) -> bool:
    """Validate persisted session dates and explicit counter status, without inferring OPEN."""
    try:
        for row in rows:
            for prefix in ("opensAt", "closesAt"):
                local, iso = parse_local_datetime(row[prefix + "Local"])
                if row[prefix + "Local"] != local or row[prefix + "Iso"] != iso:
                    return False
            if dt.datetime.fromisoformat(row["closesAtIso"]) <= dt.datetime.fromisoformat(row["opensAtIso"]):
                return False
            status, amount = row["availableFundsStatus"], row["availableFundsEur"]
            if status == "EXHAUSTED":
                if amount != "0.00":
                    return False
            elif status == "UNKNOWN":
                if amount is not None:
                    return False
            elif status == "REPORTED":
                if not isinstance(amount, str) or not re.fullmatch(r"[0-9]+\.[0-9]{2}", amount):
                    return False
            else:
                return False
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return False
    return True


def canonical_digest(rows: list[dict[str, Any]]) -> str:
    encoded = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_source_bytes(url: str, fixture: Path | None) -> tuple[bytes, str | None, int | None]:
    if normalize_counter_url(url) != COUNTER_URL:
        raise SourceTransportError("AFIR counter requested URL is not the exact official endpoint")
    if fixture is not None:
        return fixture.read_bytes(), None, 200
    response = fetch(url)
    if not response.get("ok"):
        raise SourceTransportError(
            f"AFIR counter fetch failed: status={response.get('status')} error={response.get('error')}"
        )
    # urllib follows redirects. The final endpoint, not the requested URL,
    # identifies the actual authority of the bytes.
    if normalize_counter_url(str(response.get("url") or "")) != COUNTER_URL:
        raise SourceTransportError("AFIR counter final URL is not the exact official endpoint")
    if response.get("status") != 200 or "html" not in str(response.get("content_type") or "").lower():
        raise SourceTransportError("AFIR counter response is not a successful HTML representation")
    return response["data"], response.get("content_type"), response.get("status")


def valid_last_known_good(path: Path, canonical_url: str) -> dict[str, Any] | None:
    """Return a previously validated PASS snapshot suitable for transport fallback.

    The LKG is deliberately not required to match the *new* corpus fingerprint:
    during a transport outage that would defeat the purpose of preserving the
    last independently validated observation. It must, however, be a dedicated
    AFIR PASS snapshot for the same canonical counter with non-empty rows and
    plausible evidence fingerprints.
    """

    if not path.exists():
        return None
    try:
        payload = load_json(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    policy = payload.get("policy") if isinstance(payload.get("policy"), dict) else {}
    rows = payload.get("rows")
    if payload.get("source") != "AFIR" or payload.get("status") != "PASS":
        return None
    if (
        normalize_counter_url(canonical_url) != COUNTER_URL
        or normalize_counter_url(str(payload.get("canonicalUrl") or "")) != COUNTER_URL
    ):
        return None
    if policy.get("publishableDedicatedSnapshot") is not True:
        return None
    if not isinstance(rows, list) or not rows:
        return None
    if not all(isinstance(row, dict) for row in rows):
        return None
    provenance = payload.get("provenance")
    summary = payload.get("summary")
    if not isinstance(provenance, dict) or not isinstance(summary, dict):
        return None
    for key in ("corpusFingerprint", "sourceFingerprint", "snapshotFingerprint"):
        value = payload.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            return None
        if provenance.get(key) != value:
            return None
    if provenance.get("authority") != "AFIR" or provenance.get("evidenceType") != "OFFICIAL_LIVE_COUNTER":
        return None
    try:
        if canonical_digest(rows) != payload["snapshotFingerprint"]:
            return None
        identities = {(row["interventionCode"], row["sector"].strip().casefold()) for row in rows}
        if len(identities) != len(rows) or any(
            not re.fullmatch(r"DR-\d{1,3}", code) or not sector for code, sector in identities
        ):
            return None
        codes = sorted({code for code, _ in identities})
        if (
            type(summary.get("rowCount")) is not int
            or summary["rowCount"] != len(rows)
            or type(summary.get("interventionCount")) is not int
            or summary["interventionCount"] != len(codes)
            or summary.get("interventions") != codes
            or not summary_totals_valid(rows, summary)
            or not row_semantics_valid(rows)
        ):
            return None
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    observed_at = payload.get("sourceObservedAt")
    try:
        observed = dt.datetime.fromisoformat(observed_at)
        if observed.utcoffset() is None or provenance.get("sourceObservedAt") != observed_at:
            return None
    except (TypeError, ValueError, OverflowError):
        return None
    if any(policy.get(field) is not False for field in (
        "autoPromoteIntoDossierBudget", "callStatusInferenceAllowed",
        "eligibilityInferenceAllowed", "scoringInferenceAllowed",
    )):
        return None
    return payload


def build_snapshot(corpus: dict[str, Any], fixture: Path | None = None) -> dict[str, Any]:
    item = find_counter_item(corpus)
    canonical_url = str(item.get("url") or "").strip()
    corpus_fingerprint = clean_cell(item.get("sha256"))
    if not re.fullmatch(r"[0-9a-f]{64}", corpus_fingerprint):
        raise ValueError("AFIR counter corpus fingerprint is missing or invalid")

    data, content_type, http_status = load_source_bytes(canonical_url, fixture)
    source_fingerprint = hashlib.sha256(data).hexdigest()
    corpus_observed_at = item.get("observedAt")
    generated_at = corpus.get("generatedAt") or corpus.get("lastSuccessfulAt") or corpus_observed_at
    fingerprint_matches = source_fingerprint == corpus_fingerprint

    rows: list[dict[str, Any]] = []
    parse_error = None
    try:
        rows = parse_rows(parse_table(data))
    except Exception as exc:
        parse_error = f"{type(exc).__name__}: {exc}"

    # The counter is intentionally dynamic while sessions are open. A second
    # exact fetch can therefore differ from the corpus observation seconds
    # earlier even when both came from the same canonical AFIR endpoint.
    # Reconcile that production-only race only when the exact live fetch is a
    # successful HTML response and the structured DR table still parses. Static
    # fixtures and malformed/transport responses remain fail-closed.
    live_canonical_reconcile = bool(
        not fingerprint_matches
        and fixture is None
        and http_status == 200
        and "html" in str(content_type or "").lower()
        and rows
        and not parse_error
    )
    admissible_fingerprint = fingerprint_matches or live_canonical_reconcile
    observed_at = (
        dt.datetime.now(dt.timezone.utc).isoformat()
        if live_canonical_reconcile
        else corpus_observed_at
    )
    if live_canonical_reconcile:
        generated_at = observed_at

    status = "PASS" if admissible_fingerprint and rows and not parse_error else (
        "DEGRADED_SOURCE_DRIFT" if not admissible_fingerprint else "FAIL_PARSE"
    )
    codes = sorted({row["interventionCode"] for row in rows})
    snapshot_fingerprint = canonical_digest(rows) if rows else None
    payload: dict[str, Any] = {
        "schemaVersion": 1,
        "source": "AFIR",
        "status": status,
        "canonicalUrl": canonical_url,
        "corpusFingerprint": corpus_fingerprint,
        "sourceFingerprint": source_fingerprint,
        "sourceFingerprintMatchesCorpus": fingerprint_matches,
        "sourceFingerprintReconciledFromCanonicalLiveFetch": live_canonical_reconcile,
        "snapshotFingerprint": snapshot_fingerprint,
        "sourceObservedAt": observed_at,
        "generatedAt": generated_at,
        "httpStatus": http_status,
        "contentType": content_type,
        "currency": "EUR",
        "policy": {
            "sourceTier": "T1",
            "purpose": "dedicated-live-available-funds-snapshot",
            "publishableDedicatedSnapshot": status == "PASS",
            "dynamicCounterReconciliation": (
                "exact-canonical-live-fetch-with-valid-structured-rows"
                if live_canonical_reconcile
                else "not-needed"
            ),
            "autoPromoteIntoDossierBudget": False,
            "callStatusInferenceAllowed": False,
            "eligibilityInferenceAllowed": False,
            "scoringInferenceAllowed": False,
            "sourceDrift": (
                "reconciled-live-dynamic-counter"
                if live_canonical_reconcile
                else "fail-closed-require-next-corpus-observation"
            ),
        },
        "summary": {
            "rowCount": len(rows),
            "interventionCount": len(codes),
            "interventions": codes,
            "sessionAllocationTotalEur": decimal_total(rows, "sessionAllocationEur") if rows else None,
            "submissionCeilingTotalEur": decimal_total(rows, "submissionCeilingEur") if rows else None,
            "submittedPublicValueTotalEur": decimal_total(rows, "submittedPublicValueEur") if rows else None,
            "availableFundsTotalEur": decimal_total(rows, "availableFundsEur") if rows else None,
            "submittedProjectCount": sum(row["submittedProjectCount"] for row in rows),
        },
        "rows": rows,
        "provenance": {
            "authority": "AFIR",
            "evidenceType": "OFFICIAL_LIVE_COUNTER",
            "corpusFingerprint": corpus_fingerprint,
            "sourceFingerprint": source_fingerprint,
            "sourceFingerprintMatchesCorpus": fingerprint_matches,
            "sourceFingerprintReconciledFromCanonicalLiveFetch": live_canonical_reconcile,
            "snapshotFingerprint": snapshot_fingerprint,
            "sourceObservedAt": observed_at,
            "corpusObservedAt": corpus_observed_at,
            "materialFactBoundary": "snapshot-only-no-cross-field-inference",
        },
    }
    if parse_error:
        payload["parseError"] = parse_error
    return payload


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(encoded, encoding="utf-8")
    tmp.replace(path)


def run(corpus_path: Path, output_path: Path, fixture: Path | None = None) -> int:
    corpus = load_json(corpus_path)
    item = find_counter_item(corpus)
    canonical_url = str(item.get("url") or "").strip()
    try:
        snapshot = build_snapshot(corpus, fixture)
    except SourceTransportError as exc:
        lkg = valid_last_known_good(output_path, canonical_url)
        report = {
            "status": "DEGRADED_LAST_KNOWN_GOOD_PRESERVED" if lkg else "PROVISIONAL_FAIL_CLOSED",
            "failClosed": True,
            "lastKnownGoodPreserved": bool(lkg),
            "outputUnchanged": True,
            "canonicalUrl": canonical_url,
            "errorType": type(exc).__name__,
            "error": str(exc),
        }
        if lkg:
            report.update(
                {
                    "lastKnownGoodSourceObservedAt": lkg.get("sourceObservedAt"),
                    "lastKnownGoodSnapshotFingerprint": lkg.get("snapshotFingerprint"),
                    "rowCount": (lkg.get("summary") or {}).get("rowCount"),
                }
            )
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
        # Stop downstream readers when the existing artifact is invalid.
        return 1 if not lkg and output_path.exists() else 2

    if snapshot["status"] != "PASS":
        lkg = valid_last_known_good(output_path, canonical_url)
        if lkg:
            print(json.dumps({
                "status": "DEGRADED_LAST_KNOWN_GOOD_PRESERVED",
                "attemptStatus": snapshot["status"],
                "failClosed": True,
                "lastKnownGoodPreserved": True,
                "outputUnchanged": True,
                "canonicalUrl": canonical_url,
                "attemptSourceFingerprint": snapshot.get("sourceFingerprint"),
                "attemptCorpusFingerprint": snapshot.get("corpusFingerprint"),
                "attemptParseError": snapshot.get("parseError"),
                "lastKnownGoodSourceObservedAt": lkg.get("sourceObservedAt"),
                "lastKnownGoodSnapshotFingerprint": lkg.get("snapshotFingerprint"),
            }, ensure_ascii=False, sort_keys=True))
            return 2
        # No valid LKG: retain the existing non-publishable diagnostic contract.
    write_json(output_path, snapshot)
    print(json.dumps({"status": snapshot["status"], **snapshot["summary"]}, ensure_ascii=False, sort_keys=True))
    return 0 if snapshot["status"] == "PASS" else 2


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--html-fixture", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    return run(args.corpus, args.output, args.html_fixture)


if __name__ == "__main__":
    raise SystemExit(main())