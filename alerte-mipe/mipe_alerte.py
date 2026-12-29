#!/usr/bin/env python3
"""Alerte MIPE: colector zilnic, mic, pentru calendarul de apeluri MFE.

Citește https://mfe.gov.ro/calendar-apeluri-de-proiecte/ (o singură cerere,
~1,5 MB), extrage lista de apeluri pe care pagina o are deja ca JSON
(`var RAW = [...]`), o compară cu rularea anterioară și trimite o alertă
doar când apare ceva nou sau se schimbă ceva important.

Rulează din România (mfe.gov.ro blochează IP-urile de cloud, inclusiv GitHub),
de exemplu pe NAS, o dată pe zi, într-un container cu limită de memorie.
Doar biblioteca standard Python 3.9+, fără browser.

Variabile de mediu:
  GH_TOKEN        token GitHub fine-grained (Contents + Issues: read/write,
                  doar pe repo-ul de mai jos). Fără el: doar scrie local.
  GH_REPO         implicit mihaicismaru-bit/civora
  PROGRAME        regex pe numele programului (implicit PEO + PIDS)
  STATE_DIR       unde ține starea locală (implicit folderul scriptului/state)
  NTFY_TOPIC      opțional: trimite și o notificare push prin ntfy.sh
  DRY_RUN=1       nu publică nimic, doar afișează alerta
  SOURCE_FILE     opțional: citește HTML-ul dintr-un fișier (pentru teste)
"""
from __future__ import annotations

import base64
import datetime as dt
import html as html_mod
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

URL = "https://mfe.gov.ro/calendar-apeluri-de-proiecte/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
GH_REPO = os.environ.get("GH_REPO", "mihaicismaru-bit/civora")
GH_TOKEN = os.environ.get("GH_TOKEN", "").strip()
if not GH_TOKEN.startswith(("github_pat_", "ghp_")):  # gol sau text de umplere
    GH_TOKEN = ""
PROGRAME = re.compile(os.environ.get(
    "PROGRAME", r"Educa(ț|t)ie (ș|s)i Ocupare|Incluziune (ș|s)i Demnitate"), re.I)
PRIORITATE = re.compile(os.environ.get(
    "PRIORITATE", r"(ș|s)coli pentru viitor"), re.I)
PAGE_PATH = "partener-eu/web/calendar-apeluri/index.html"   # pagina publică partener.eu
STATE_DIR = Path(os.environ.get("STATE_DIR", Path(__file__).resolve().parent / "state"))
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
DRY_RUN = os.environ.get("DRY_RUN") == "1"
SNAPSHOT_PATH = "alerte-mipe/data/apeluri.json"   # în repo
SOON_DAYS = 7
FIELDS = ("nr_apel", "program", "denumire_apel", "stare_apel", "start_date", "end_date",
          "data_start_raw", "data_end_raw", "buget_total_euro", "buget_ue_euro",
          "tip_apel", "zona_geografica", "obiectiv_specific", "sursa_fond",
          "beneficiari_eligibili")
WATCHED = {"stare_apel": "stare", "start_date": "deschidere", "end_date": "închidere",
           "buget_total_euro": "buget total", "denumire_apel": "denumire"}
SHORT = {"Program Educație și Ocupare": "PEO",
         "Program Incluziune și Demnitate Socială": "PIDS"}
GUIDE_TYPES = {"PEO": "ghiduri_peos", "PIDS": "ghiduri_pids"}
# Fondul pentru Modernizare (MTI): nu apare în calendarul MFE, deci urmărim comunicatele
MTI_BASE = "https://www.mt.ro"
MTI_URL = MTI_BASE + "/spatiul-media/comunicate-de-presa/fm-comunicate"
MTI_PRIORITATE = re.compile(os.environ.get(
    "MTI_PRIORITATE", r"e-?DRIVE|e-?MOVE|emisii zero|vehicul|autocar|autobuz|flot"), re.I)


# ---------------------------------------------------------------- colectare
def http(url: str, *, data: bytes | None = None, headers: dict | None = None,
         method: str | None = None, timeout: int = 60) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def extract_raw(html: str) -> list[dict]:
    """Găsește `var RAW = [...]` și îl parsează ca JSON."""
    i = html.find("var RAW = ")
    if i < 0:
        raise ValueError("pagina nu mai conține `var RAW` (structura s-a schimbat sau e o pagină de verificare)")
    rows, _ = json.JSONDecoder().raw_decode(html, i + len("var RAW = "))
    if not isinstance(rows, list) or len(rows) < 100:
        raise ValueError(f"listă de apeluri suspect de mică: {len(rows) if isinstance(rows, list) else type(rows)}")
    return rows


def fetch_calls() -> list[dict]:
    if os.environ.get("SOURCE_FILE"):
        return extract_raw(Path(os.environ["SOURCE_FILE"]).read_text(encoding="utf-8"))
    code, body = http(URL, headers={"Accept": "text/html", "Accept-Language": "ro-RO,ro;q=0.9"}, timeout=90)
    if code != 200:
        raise RuntimeError(f"mfe.gov.ro a răspuns {code}")
    return extract_raw(body.decode("utf-8", "replace"))


def key(r: dict) -> str:
    return f"{r.get('program', '')}|{r.get('nr_apel', '')}"


def slim(r: dict) -> dict:
    return {f: r.get(f) for f in FIELDS}


# ---------------------------------------------------------------- comparare
def diff(prev: dict[str, dict], cur: dict[str, dict], notified: dict, today: dt.date):
    new, changed, opening, closing = [], [], [], []
    for k, r in cur.items():
        old = prev.get(k)
        if old is None:
            new.append(r)
            continue
        ch = [(lbl, old.get(f), r.get(f)) for f, lbl in WATCHED.items() if (old.get(f) or None) != (r.get(f) or None)]
        if ch:
            changed.append((r, ch))
    for k, r in cur.items():
        start, end = _date(r.get("start_date")), _date(r.get("end_date"))
        if start and today <= start <= today + dt.timedelta(days=SOON_DAYS) and notified.get(k + "|open") != r.get("start_date"):
            opening.append(r)
            notified[k + "|open"] = r.get("start_date")
        if end and start and start <= today <= end <= today + dt.timedelta(days=SOON_DAYS) and notified.get(k + "|close") != r.get("end_date"):
            closing.append(r)
            notified[k + "|close"] = r.get("end_date")
    return new, changed, opening, closing


def _date(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


# ---------------------------------------------------------------- ghiduri
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def guide_link(r: dict) -> str | None:
    """Caută ghidul în API-ul WordPress al MFE (o cerere, doar pentru apelurile din alertă)."""
    if os.environ.get("SOURCE_FILE"):
        return None
    short = SHORT.get(r.get("program", ""))
    words = [w for w in _norm(r.get("denumire_apel", "")).split() if len(w) > 3][:6]
    if not words:
        return None
    base = "https://mfe.gov.ro/wp-json/wp/v2/"
    path = f"{GUIDE_TYPES[short]}?per_page=1&_fields=link&search=" if short in GUIDE_TYPES else "search?per_page=1&search="
    try:
        code, body = http(base + path + urllib.parse.quote(" ".join(words)), headers={"Accept": "application/json"}, timeout=20)
        items = json.loads(body) if code == 200 else []
        if items:
            return items[0].get("link") or items[0].get("url")
    except Exception:
        pass
    return None


# ---------------------------------------------------------------- alertă
def fmt_money(v) -> str:
    try:
        return f"{float(v):,.0f} €".replace(",", ".")
    except (TypeError, ValueError):
        return "—"


def line(r: dict, extra: str = "") -> str:
    prog = SHORT.get(r.get("program", ""), r.get("program", ""))
    g = guide_link(r)
    link = f" · [ghid]({g})" if g else ""
    return (f"- **{prog} #{r.get('nr_apel')}** {r.get('denumire_apel', '').strip()}  \n"
            f"  {r.get('start_date')} → {r.get('end_date')} · {r.get('stare_apel')} · "
            f"{fmt_money(r.get('buget_total_euro'))} · {r.get('tip_apel') or ''}{extra}{link}")


def is_prio(r: dict) -> bool:
    return bool(PRIORITATE.search(r.get("denumire_apel") or ""))


def build_alert(new, changed, opening, closing) -> str:
    groups = [new, changed, opening, closing]
    prio = [[x for x in g if is_prio(x[0] if isinstance(x, tuple) else x)] for g in groups]
    rest = [[x for x in g if not is_prio(x[0] if isinstance(x, tuple) else x)] for g in groups]
    p = _sections(*prio)
    r = _sections(*rest)
    if p:
        p = "## PRIORITAR\n\n" + p
        return p + ("\n\n## Alte apeluri PEO/PIDS\n\n" + r if r else "")
    return r


def _sections(new, changed, opening, closing) -> str:
    out = []
    if new:
        out += [f"### Apeluri noi în calendar ({len(new)})", *[line(r) for r in new], ""]
    if changed:
        out.append(f"### Apeluri modificate ({len(changed)})")
        for r, ch in changed:
            what = "; ".join(f"{lbl}: {a or '—'} → {b or '—'}" for lbl, a, b in ch)
            out.append(line(r, f"  \n  _{what}_"))
        out.append("")
    if opening:
        out += [f"### Se deschid în următoarele {SOON_DAYS} zile ({len(opening)})", *[line(r) for r in opening], ""]
    if closing:
        out += [f"### Se închid în următoarele {SOON_DAYS} zile ({len(closing)})", *[line(r) for r in closing], ""]
    return "\n".join(out).strip()


def build_baseline(cur: dict[str, dict], today: dt.date) -> str:
    rows = sorted(cur.values(), key=lambda r: (r.get("start_date") or ""))
    open_ = [r for r in rows if (_date(r.get("start_date")) or today) <= today <= (_date(r.get("end_date")) or dt.date.min)]
    soon = [r for r in rows if (_date(r.get("start_date")) or dt.date.min) > today]
    prio = [r for r in rows if is_prio(r)]
    out = ["Prima rulare: de acum primești alerte doar pentru schimbări.", "",
           f"## PRIORITAR ({len(prio)})", *[line(r) for r in prio], "",
           f"### Deschise acum ({len(open_)})", *[line(r) for r in open_], "",
           f"### Programate să se deschidă ({len(soon)})", *[line(r) for r in soon]]
    return "\n".join(out)


# ---------------------------------------------------------------- GitHub
def gh(method: str, path: str, payload: dict | None = None):
    code, body = http(f"https://api.github.com/repos/{GH_REPO}/{path}", method=method,
                      data=json.dumps(payload).encode() if payload is not None else None,
                      headers={"Authorization": f"Bearer {GH_TOKEN}", "Accept": "application/vnd.github+json",
                               "Content-Type": "application/json", "X-GitHub-Api-Version": "2022-11-28"})
    if code >= 300 and code != 404:
        raise RuntimeError(f"GitHub {method} {path}: {code} {body[:300]!r}")
    return code, (json.loads(body) if body else {})


def publish_snapshot(cur: dict[str, dict], observed_at: str):
    content = json.dumps({"source": URL, "observedAt": observed_at, "count": len(cur),
                          "calls": sorted(cur.values(), key=key)}, ensure_ascii=False, indent=1)
    code, meta = gh("GET", f"contents/{SNAPSHOT_PATH}?ref=main")
    payload = {"message": f"Alerte MIPE: calendar {observed_at[:10]} ({len(cur)} apeluri)",
               "content": base64.b64encode(content.encode()).decode(), "branch": "main"}
    if code == 200:
        payload["sha"] = meta["sha"]
    gh("PUT", f"contents/{SNAPSHOT_PATH}", payload)


def put_file(path: str, content: str, message: str):
    code, meta = gh("GET", f"contents/{path}?ref=main")
    payload = {"message": message, "content": base64.b64encode(content.encode()).decode(), "branch": "main"}
    if code == 200:
        payload["sha"] = meta["sha"]
    gh("PUT", f"contents/{path}", payload)


def send(title: str, body: str, labels=("alerta-mipe",), source: str = URL):
    print(f"\n=== {title} ===\n{body}\n")
    if DRY_RUN or not GH_TOKEN:
        if not GH_TOKEN:
            print("(fără GH_TOKEN: alerta nu a fost publicată)")
        if DRY_RUN:
            return
    if GH_TOKEN:
        gh("POST", "issues", {"title": title, "body": body + f"\n\n---\nSursa: {source}", "labels": list(labels)})
    if NTFY_TOPIC:
        http(f"https://ntfy.sh/{NTFY_TOPIC}", data=title.encode(), method="POST",
             headers={"Title": "Alerte MIPE", "Click": f"https://github.com/{GH_REPO}/issues?q=label%3Aalerta-mipe"})


# ---------------------------------------------------------------- pagina partener.eu
def _esc(v) -> str:
    import html as _h
    return _h.escape(str(v if v is not None else ""))


def _ro_date(s) -> str:
    d = _date(s)
    return d.strftime("%d.%m.%Y") if d else "—"


def build_page(rows: list[dict], today: dt.date) -> tuple[str, str]:
    """Pagină statică: apeluri deschise și programate din calendarul oficial MFE."""
    import hashlib
    def state_of(r):
        s, e = _date(r.get("start_date")), _date(r.get("end_date"))
        if s and e and s <= today <= e:
            return "open"
        if s and s > today:
            return "soon"
        return None
    sel = [r for r in rows if state_of(r)]
    sel.sort(key=lambda r: (r.get("program") or "", r.get("start_date") or "", r.get("denumire_apel") or ""))
    sig = hashlib.sha256(json.dumps([[r.get(f) for f in ("program", "nr_apel", "denumire_apel", "stare_apel", "start_date", "end_date", "buget_total_euro")] + [state_of(r)] for r in sel], ensure_ascii=False).encode()).hexdigest()

    def row(r):
        est = r.get("stare_apel") != "VALIDAT"
        badge = '<span class="b est">estimativ</span>' if est else '<span class="b ok">confirmat</span>'
        prio = ' class="prio"' if PRIORITATE.search(r.get("denumire_apel") or "") else ""
        return (f"<tr{prio}><td>{_esc(r.get('denumire_apel','').strip())}"
                f"<div class=m>{_esc(r.get('tip_apel') or '')}{' · ' + _esc(r.get('zona_geografica')) if r.get('zona_geografica') else ''}</div></td>"
                f"<td class=n>{_ro_date(r.get('start_date'))}</td><td class=n>{_ro_date(r.get('end_date'))}</td>"
                f"<td class=n>{_esc(fmt_money(r.get('buget_total_euro')))}</td><td>{badge}</td></tr>")

    def block(kind, title):
        items = [r for r in sel if state_of(r) == kind]
        out = [f'<h2 id="{kind}">{title} <span class=c>{len(items)}</span></h2>']
        prog = None
        for r in items:
            if r.get("program") != prog:
                if prog is not None:
                    out.append("</tbody></table></div>")
                prog = r.get("program")
                out.append(f'<h3>{_esc(prog)}</h3><div class=tw><table><thead><tr><th>Apel</th><th>Deschidere</th>'
                           f'<th>Închidere</th><th>Buget total</th><th>Dată</th></tr></thead><tbody>')
            out.append(row(r))
        if prog is not None:
            out.append("</tbody></table></div>")
        return "\n".join(out)

    n_open = sum(1 for r in sel if state_of(r) == "open")
    n_soon = len(sel) - n_open
    html = f"""<!DOCTYPE html>
<html lang="ro"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Calendarul apelurilor de finanțare MFE: deschise și programate · PARTENER.EU</title>
<meta name="description" content="{n_open} apeluri deschise și {n_soon} programate în programele europene gestionate de MFE, din calendarul oficial, actualizat zilnic.">
<link rel="canonical" href="https://partener.eu/calendar-apeluri/">
<style>
:root{{--ink:#14202b;--mut:#5b6875;--line:#e3e7eb;--acc:#0b5cad;--bg:#fff;--soft:#f5f7f9}}
*{{box-sizing:border-box}}body{{margin:0;font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink);background:var(--bg)}}
header{{border-bottom:1px solid var(--line)}}header .w{{display:flex;align-items:center;gap:24px;flex-wrap:wrap}}
.brand{{font-weight:800;color:var(--ink);text-decoration:none;display:flex;align-items:center;gap:8px}}.brand span{{color:var(--acc)}}
nav a{{color:var(--mut);text-decoration:none;margin-right:16px;font-size:15px}}nav a:hover{{color:var(--acc)}}
.w{{max-width:1080px;margin:0 auto;padding:16px 20px}}h1{{font-size:30px;line-height:1.2;margin:28px 0 8px}}
.lead{{color:var(--mut);max-width:720px;margin:0 0 8px}}.src{{font-size:14px;color:var(--mut)}}.src a{{color:var(--acc)}}
.jump a{{display:inline-block;margin:12px 12px 0 0;padding:6px 12px;border:1px solid var(--line);border-radius:6px;text-decoration:none;color:var(--ink)}}
h2{{font-size:22px;margin:40px 0 4px}}h3{{font-size:16px;margin:24px 0 8px;color:var(--mut)}}.c{{color:var(--mut);font-weight:400}}
.tw{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;font-size:15px}}th{{text-align:left;font-size:13px;color:var(--mut);font-weight:600;border-bottom:1px solid var(--line);padding:6px 8px}}
td{{border-bottom:1px solid var(--line);padding:8px;vertical-align:top}}td.n{{white-space:nowrap;font-variant-numeric:tabular-nums}}
.m{{font-size:13px;color:var(--mut)}}tr.prio td{{background:#fff8e6}}
.b{{font-size:12px;padding:2px 6px;border-radius:4px;white-space:nowrap}}.ok{{background:#e6f4ea;color:#1e6b34}}.est{{background:var(--soft);color:var(--mut)}}
footer{{border-top:1px solid var(--line);margin-top:48px;color:var(--mut);font-size:14px}}
</style></head><body>
<header><div class=w><a class=brand href="/"><img src="/brand-mark-v1.svg" alt="" width="26" height="26">PARTENER<span>.EU</span></a>
<nav><a href="/calendar-apeluri/">Calendar apeluri</a><a href="/finantari/">Finanțări</a><a href="/dosare/">Dosare</a></nav></div></header>
<main class=w>
<h1>Calendarul apelurilor de finanțare</h1>
<p class=lead>{n_open} apeluri sunt deschise acum și {n_soon} sunt programate în programele europene 2021–2027 gestionate de Ministerul Investițiilor și Proiectelor Europene.</p>
<p class=src>Sursa: <a href="https://mfe.gov.ro/calendar-apeluri-de-proiecte/" rel="noopener">calendarul oficial de apeluri MFE</a>, generat din MySMIS. Datele marcate „estimativ” sunt pentru apeluri încă în configurare în MySMIS. Verificăm calendarul zilnic; pagina a fost actualizată la {today:%d.%m.%Y}. Înainte de depunere, verifică ghidul solicitantului pe site-ul autorității de management.</p>
<div class=jump><a href="#open">Deschise acum ({n_open})</a><a href="#soon">Programate ({n_soon})</a></div>
{block("open", "Deschise acum")}
{block("soon", "Programate")}
</main>
<footer><div class=w>PARTENER.EU · informații preluate din surse oficiale · <a href="/">acasă</a></div></footer>
</body></html>
"""
    return html, sig


# ---------------------------------------------------------------- main
# ---------------------------------------------------------------- comunicate MTI (FM)
def parse_mti(html: str) -> list[tuple[str, str]]:
    """(url, titlu) pentru fiecare comunicat din lista MTI, în ordinea de pe pagină."""
    out, seen = [], set()
    for href, alt in re.findall(
            r'<a href="(/spatiul-media/comunicate-de-presa/fm-comunicate/[^"?#]+)">\s*<img[^>]*alt="([^"]*)"', html):
        if href not in seen:
            seen.add(href)
            out.append((MTI_BASE + href, html_mod.unescape(alt).strip()))
    return out


def check_mti(state: dict, today: dt.date):
    """Alertă pentru comunicatele FM noi. Erorile nu opresc alertele MFE."""
    try:
        if os.environ.get("MTI_SOURCE_FILE"):
            page = Path(os.environ["MTI_SOURCE_FILE"]).read_text(encoding="utf-8")
        else:
            code, raw = http(MTI_URL)
            if code != 200:
                raise RuntimeError(f"HTTP {code}")
            page = raw.decode("utf-8", "replace")
        items = parse_mti(page)
        if not items:
            raise RuntimeError("nu am găsit comunicate (s-a schimbat pagina?)")
    except Exception as e:
        print(f"Comunicate MTI necitite: {e}", file=sys.stderr)
        return
    state["mtiItems"] = [list(x) for x in items[:15]]
    seen = state.get("mtiSeen")
    urls = [u for u, _ in items]
    state["mtiSeen"] = (urls + [u for u in (seen or []) if u not in urls])[:200]
    if seen is None:  # prima rulare: doar memorăm, fără alertă
        print(f"MTI: {len(items)} comunicate memorate (prima rulare).")
        return
    new = [(u, t) for u, t in items if u not in seen]
    if not new:
        print("MTI: niciun comunicat nou.")
        return
    state.setdefault("siteLog", [])[:0] = [{"date": today.isoformat(), "text": f"Fondul pentru Modernizare: {t}", "url": u}
                                           for u, t in new]
    prio = [x for x in new if MTI_PRIORITATE.search(x[1])]
    rest = [x for x in new if x not in prio]
    body = ""
    if prio:
        body += "## PRIORITAR (e-DRIVE, e-MOVE, vehicule)\n" + "".join(f"- [{t}]({u})\n" for u, t in prio)
    if rest:
        body += ("\n" if body else "") + "## Alte comunicate FM\n" + "".join(f"- [{t}]({u})\n" for u, t in rest)
    tag = "[PRIORITAR] " if prio else ""
    send(f"{tag}Fondul pentru Modernizare {today:%d.%m.%Y}: {len(new)} comunicate noi", body,
         labels=("alerta-mipe", "fm-mti"), source=MTI_URL)


SITE_NOU_URL = os.environ.get(
    "SITE_NOU_URL", "https://raw.githubusercontent.com/mihaicismaru-bit/civora/main/alerte-mipe/site_nou.py")


def load_site_nou():
    """Generatorul de site stă lângă colector; pe NAS îl aducem din repo la fiecare rulare."""
    here = Path(__file__).resolve().parent
    if not os.environ.get("SITE_NOU_LOCAL"):
        try:
            code, raw = http(SITE_NOU_URL)
            if code == 200 and b"def build_site" in raw:
                (here / "site_nou.py").write_bytes(raw)
        except Exception as e:
            print(f"site_nou.py nu a putut fi actualizat: {e}", file=sys.stderr)
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))
    import site_nou
    return site_nou


SITE_PREFIX = "partener-eu/web/"
SITE_FLAG = "alerte-mipe/PUBLICA_SITE_NOU"


def site_log(state: dict, rows: list[dict], today: dt.date):
    """Jurnalul paginii Noutăți: apeluri noi și modificări în tot calendarul (nu doar PEO/PIDS)."""
    site_nou = load_site_nou()
    cur = {key(r): slim(r) for r in rows}
    prev = state.get("siteCalls")
    log = state.setdefault("siteLog", [])
    if prev is not None:
        new, changed, _, _ = diff(prev, cur, {}, today)
        entries = [{"date": today.isoformat(), "url": "/" + site_nou.call_path(r),
                    "text": f"Apel nou {site_nou.short(r.get('program'))}: {(r.get('denumire_apel') or '').strip()}"} for r in new]
        for r, ch in changed:
            what = "; ".join(f"{lbl}: {a or '—'} → {b or '—'}" for lbl, a, b in ch if lbl != "denumire")
            if what:
                entries.append({"date": today.isoformat(), "url": "/" + site_nou.call_path(r),
                                "text": f"{site_nou.short(r.get('program'))}: {(r.get('denumire_apel') or '').strip()} ({what})"})
        log[:0] = entries
    del log[300:]
    state["siteCalls"] = cur


def publish_site(state: dict, rows: list[dict], today: dt.date):
    """Tot site-ul într-un singur commit pe main (git trees API). Doar dacă există SITE_FLAG pe main."""
    site_nou = load_site_nou()
    files = site_nou.build_site(rows, today, [tuple(x) for x in state.get("mtiItems", [])],
                                state.get("siteLog", []), PRIORITATE)
    paths = {SITE_PREFIX + k for k in files}
    # fișele apelurilor care nu mai sunt deschise/programate se șterg (citim ce există acum pe main)
    code, listing = gh("GET", f"contents/{SITE_PREFIX}apel?ref=main")
    existing = {f"{SITE_PREFIX}apel/{x['name']}/index.html" for x in listing if x.get("type") == "dir"} if code == 200 else set()
    gone = sorted(p for p in existing | set(state.get("sitePaths", [])) if p not in paths)
    _, ref = gh("GET", "git/ref/heads/main")
    base = ref["object"]["sha"]
    _, commit = gh("GET", f"git/commits/{base}")
    tree = [{"path": SITE_PREFIX + k, "mode": "100644", "type": "blob", "content": v} for k, v in files.items()]
    tree += [{"path": p, "mode": "100644", "type": "blob", "sha": None} for p in gone]
    _, new_tree = gh("POST", "git/trees", {"base_tree": commit["tree"]["sha"], "tree": tree})
    if new_tree["sha"] == commit["tree"]["sha"]:
        print("Site: nicio schimbare.")
    else:
        _, c = gh("POST", "git/commits", {"message": f"partener.eu: site actualizat din calendarul MFE {today:%d.%m.%Y}",
                                          "tree": new_tree["sha"], "parents": [base]})
        code, updated = gh("PATCH", "git/refs/heads/main", {"sha": c["sha"]})
        if code != 200 or updated.get("object", {}).get("sha") != c["sha"]:
            raise RuntimeError(f"Actualizarea referinței main nu a fost confirmată (HTTP {code})")
        print(f"Site: {len(files)} fișiere publicate, {len(gone)} șterse.")
    state["sitePaths"] = sorted(paths)


def main() -> int:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state_file = STATE_DIR / "state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    today = dt.date.fromisoformat(os.environ["TODAY"]) if os.environ.get("TODAY") else dt.date.today()
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

    try:
        rows = fetch_calls()
    except Exception as e:  # alarmă de eroare, cel mult o dată la 3 zile
        print(f"EROARE colectare: {e}", file=sys.stderr)
        last = _date(state.get("lastErrorAlert"))
        if not last or (today - last).days >= 3:
            send("Alerte MIPE: colectorul nu poate citi calendarul",
                 f"Eroare: `{e}`\n\nUltima citire reușită: {state.get('lastSuccess', 'niciodată')}.",
                 labels=("alerta-mipe", "eroare"))
            state["lastErrorAlert"] = today.isoformat()
            state_file.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        return 1

    cur = {key(r): slim(r) for r in rows if PROGRAME.search(r.get("program") or "")}
    prev = state.get("calls")
    notified = state.get("notified", {})

    if prev is None and not GH_TOKEN and not DRY_RUN:
        # fără token nu salvăm starea, ca prima rulare reală să trimită lista inițială
        print(build_baseline(cur, today))
        print(f"OK (test, fără token): {len(rows)} apeluri în calendar, {len(cur)} urmărite.")
        return 0
    if prev is None:
        diff({}, cur, notified, today)  # marchează „se deschide/închide curând” ca deja anunțate
        send(f"Alerte MIPE: {len(cur)} apeluri urmărite (prima rulare)", build_baseline(cur, today))
    else:
        new, changed, opening, closing = diff(prev, cur, notified, today)
        body = build_alert(new, changed, opening, closing)
        if body:
            n = len(new) + len(changed) + len(opening) + len(closing)
            tag = "[PRIORITAR] " if body.startswith("## PRIORITAR") else ""
            send(f"{tag}Alerte MIPE {today:%d.%m.%Y}: {len(new)} noi, {len(changed)} modificate, "
                 f"{len(opening)} se deschid, {len(closing)} se închid", body)
            print(f"{n} elemente în alertă")
        else:
            print("Nicio schimbare.")

    check_mti(state, today)
    try:
        site_log(state, rows, today)
    except Exception as e:  # site-ul nu trebuie să blocheze alertele
        print(f"Jurnal site necompletat: {e}", file=sys.stderr)
    if os.environ.get("SITE_OUT"):  # previzualizare locală: scrie site-ul într-un dosar
        site_nou = load_site_nou()
        for k, v in site_nou.build_site(rows, today, [tuple(x) for x in state.get("mtiItems", [])],
                                        state.get("siteLog", []), PRIORITATE).items():
            f = Path(os.environ["SITE_OUT"]) / k
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(v, encoding="utf-8")
    site_failed = False
    site_enabled = False
    if GH_TOKEN and not DRY_RUN:
        publish_snapshot(cur, now)
        try:
            if gh("GET", f"contents/{SITE_FLAG}?ref=main")[0] == 200:
                site_enabled = True
                publish_site(state, rows, today)
            else:
                # pagina se publică doar după aprobare: fișierul-steag există pe main
                if gh("GET", "contents/alerte-mipe/PUBLICA_PAGINA?ref=main")[0] != 200:
                    raise RuntimeError("publicarea paginii nu e încă aprobată (lipsește alerte-mipe/PUBLICA_PAGINA)")
                html, sig = build_page(rows, today)
                prev_sig = state.get("pageSignature")
                # republicăm când se schimbă datele sau o dată pe săptămână (data verificării)
                if sig != prev_sig or (today - (_date(state.get("pageDate")) or dt.date.min)).days >= 7:
                    put_file(PAGE_PATH, html, f"partener.eu: calendar apeluri MFE {today:%d.%m.%Y}")
                    state["pageSignature"], state["pageDate"] = sig, today.isoformat()
        except Exception as e:
            site_failed = site_enabled
            print(f"Publicare PARTENER.EU neconfirmată ({type(e).__name__}).", file=sys.stderr)
    state.update({"calls": cur, "notified": notified, "lastSuccess": now, "lastErrorAlert": None})
    state_file.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    if site_failed:
        return 2  # colectarea și deduplicarea alertelor au fost salvate separat
    print(f"OK: {len(rows)} apeluri în calendar, {len(cur)} urmărite.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
