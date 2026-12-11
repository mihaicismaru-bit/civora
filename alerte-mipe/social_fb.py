#!/usr/bin/env python3
"""Pagina de Facebook „Partener European”: postări și reel-uri generate automat din datele partener.eu.

Rulează zilnic în GitHub Actions, după colectorul de pe NAS (care publică partener-eu/web/data/apeluri.json).
Nu folosește AI: textele vin din șabloane fixe, deci nu consumă usage și nu inventează nimic.

Moduri:
  * PROPUNERE (implicit): scrie postările în out/postari.md, randează reelul (lunea sau REEL=1)
    și deschide un issue „fb-propunere” cu textele, gata de copiat. Nu publică nimic.
  * PUBLICARE: doar dacă există fișierul-steag alerte-mipe/PUBLICA_FACEBOOK în repo ȘI secretele
    FB_PAGE_ID și FB_PAGE_TOKEN. Atunci postările și reelul merg direct pe pagină (Graph API).

Siguranțe: cel mult MAX_POSTS postări pe zi, niciun apel postat de două ori pentru același motiv
(alerte-mipe/social/state.json), date mai vechi de 2 zile = nu se postează nimic, orice eroare = issue.

Variabile: GH_TOKEN, GH_REPO, FB_PAGE_ID, FB_PAGE_TOKEN, FB_API (implicit v26.0), MAX_POSTS (2),
REEL (1 = forțează reelul azi), TODAY (pentru teste), DRY_RUN (1 = fără issue/publicare/stare).
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "partener-eu/web/data/apeluri.json"
STATE = ROOT / "alerte-mipe/social/state.json"
FLAG = ROOT / "alerte-mipe/PUBLICA_FACEBOOK"
OUT = ROOT / "out"
WEB = ROOT / "partener-eu/web"

GH_REPO = os.environ.get("GH_REPO", "mihaicismaru-bit/civora")
GH_TOKEN = os.environ.get("GH_TOKEN", "").strip()
FB_PAGE_ID = os.environ.get("FB_PAGE_ID", "").strip()   # opțional: dacă lipsește, îl luăm din token
FB_PAGE_NAME = os.environ.get("FB_PAGE_NAME", "Partener European")
FB_PAGE_USERNAME = "partenereuropean"  # facebook.com/partenereuropean
FB_PAGE_TOKEN = os.environ.get("FB_PAGE_TOKEN", "").strip()
FB_API = os.environ.get("FB_API", "v26.0")
MAX_POSTS = int(os.environ.get("MAX_POSTS", "2"))
DRY_RUN = os.environ.get("DRY_RUN") == "1"
CLOSE_DAYS = 7      # „se închide curând”
OPEN_DAYS = 3       # „se deschide curând”
ZILE = ["luni", "marți", "miercuri", "joi", "vineri", "sâmbătă", "duminică"]
LUNI = ["ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august",
        "septembrie", "octombrie", "noiembrie", "decembrie"]
SHORT = {"Program Educație și Ocupare": "PEO", "Program Incluziune și Demnitate Socială": "PIDS"}


# ------------------------------------------------------------------ utilitare
def d(s) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def zi(x: dt.date) -> str:
    return f"{ZILE[x.weekday()]}, {x.day} {LUNI[x.month - 1]}"


def eur(v) -> str:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return ""
    if v >= 1_000_000:
        return f"{v / 1_000_000:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " milioane €"
    return f"{v:,.0f} €".replace(",", ".")


def prog(r: dict) -> str:
    p = r.get("program") or ""
    return SHORT.get(p) or re.sub(r"^Program(ul)?\s+", "", p)


def tag(r: dict) -> str:
    """#PEO, #PIDS, #RegionalCentru...; pentru restul programelor, niciun hashtag (ar ieși prea lung)."""
    p = prog(r)
    if p in SHORT.values():
        return "#" + p
    m = re.match(r"Regional\s+(.+)", p)
    if m:
        a = unicodedata.normalize("NFKD", m.group(1)).encode("ascii", "ignore").decode()
        return "#Regional" + re.sub(r"[^A-Za-z0-9]", "", a.title())
    return ""


def title(r: dict) -> str:
    return re.sub(r"\s+", " ", (r.get("denumire_apel") or "").strip())


def cut(s: str, n: int) -> str:
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0].rstrip(" ,-–:") + "…"


def key(r: dict) -> str:
    return f"{r.get('program')}|{r.get('nr_apel')}"


def status(r: dict, today: dt.date) -> str | None:
    s, e = d(r.get("start_date")), d(r.get("end_date"))
    if s and e and s <= today <= e:
        return "open"
    if s and s > today:
        return "soon"
    return None


# ------------------------------------------------------------------ alegerea subiectelor
def candidates(calls: list[dict], st: dict, today: dt.date) -> list[dict]:
    """Grupuri de apeluri de postat azi, în ordinea importanței. Fiecare grup = o postare."""
    done = st.setdefault("done", {})
    first_run = "seen" not in st
    seen = set(st.get("seen", []))
    groups: dict[tuple, list[dict]] = {}
    for r in calls:
        k, s = key(r), status(r, today)
        start, end = d(r.get("start_date")), d(r.get("end_date"))
        if s == "open" and end and 1 <= (end - today).days <= CLOSE_DAYS and f"close|{k}|{end}" not in done:
            groups.setdefault(("close", r.get("program"), end), []).append(r)
        elif (s == "soon" and start and (start - today).days <= OPEN_DAYS and r.get("stare_apel") == "VALIDAT"
              and f"open|{k}|{start}" not in done):
            groups.setdefault(("open", r.get("program"), start), []).append(r)
        elif not first_run and k not in seen and s and f"new|{k}" not in done:
            groups.setdefault(("new", r.get("program"), start), []).append(r)
    st["seen"] = sorted(seen | {key(r) for r in calls})
    order = {"close": 0, "open": 1, "new": 2}
    out = [{"kind": g[0], "date": g[2], "calls": sorted(v, key=lambda r: -(r.get("buget_total_euro") or 0))}
           for g, v in groups.items()]
    out.sort(key=lambda g: (not any(r.get("prioritar") for r in g["calls"]), order[g["kind"]],
                            -sum(r.get("buget_total_euro") or 0 for r in g["calls"])))
    return out


def done_keys(g: dict) -> list[str]:
    if g["kind"] == "close":
        return [f"close|{key(r)}|{r.get('end_date')}" for r in g["calls"]]
    if g["kind"] == "open":
        return [f"open|{key(r)}|{r.get('start_date')}" for r in g["calls"]]
    return [f"new|{key(r)}" for r in g["calls"]]


# ------------------------------------------------------------------ texte (șabloane fixe)
def post_text(g: dict, today: dt.date) -> tuple[str, str]:
    """(mesaj, link). Linkul e fișa primului apel; Facebook face previzualizarea din el."""
    cs, when = g["calls"], g["date"]
    r0 = cs[0]
    p = r0.get("program") or ""
    many = len(cs) > 1
    lines = []
    if g["kind"] == "close":
        left = (when - today).days
        hint = "mâine" if left == 1 else zi(when)
        lines.append(f"⏰ Se închide{'' if not many else ''} {hint}: " +
                     (f"{len(cs)} apeluri din {p}" if many else title(r0)))
        if left > 1:
            lines.append(f"\nTermen: {when:%d.%m.%Y}. Dacă dosarul e aproape gata, acum e momentul să-l depuneți în MySMIS.")
        else:
            lines.append("\nUltima zi întreagă pentru depunerea în MySMIS.")
    elif g["kind"] == "open":
        lines.append(f"📅 Se deschide {zi(when)}: " + (f"{len(cs)} apeluri din {p}" if many else title(r0)))
        if not many:
            lines.append(f"\n{p}. Depunere până la {d(r0.get('end_date')):%d.%m.%Y}." if d(r0.get("end_date")) else f"\n{p}.")
    else:
        lines.append("🆕 " + (f"{len(cs)} apeluri noi în calendarul MFE: {p}" if many else f"Apel nou în calendarul MFE: {title(r0)}"))
        if not many:
            s, e = d(r0.get("start_date")), d(r0.get("end_date"))
            per = (f"deschis până la {e:%d.%m.%Y}" if status(r0, today) == "open" and e
                   else f"deschidere estimată {s:%d.%m.%Y}" if s else "")
            lines.append(f"\n{p}{'. ' + per[0].upper() + per[1:] if per else ''}.")
            if r0.get("stare_apel") != "VALIDAT":
                lines.append("Datele sunt orientative: apelul e încă în pregătire în MySMIS.")
    if many:
        lines.append("")
        for r in cs[:5]:
            b = eur(r.get("buget_total_euro"))
            lines.append(f"• {title(r)} (nr. {r.get('nr_apel')}){': ' + b if b else ''}")
        if len(cs) > 5:
            lines.append(f"• și încă {len(cs) - 5}")
    else:
        b = eur(r0.get("buget_total_euro"))
        if b:
            lines.append(f"Buget: {b}.")
    lines.append(f"\nFișa apelului, cu termene și buget: {r0['url']}")
    lines.append(f"\n#fonduriEuropene {tag(r0)} #partenereu".replace("  ", " "))
    return "\n".join(lines).replace("\n\n\n", "\n\n"), r0["url"]



# ------------------------------------------------------------------ card de știre (model editorial, ca Vâlcea Clar)
KIND = {"close": ("SE ÎNCHIDE CURÂND", "#9f2a1f"), "open": ("SE DESCHIDE", "#3d4a57"), "new": ("APEL NOU", "#0b5d63")}


def _fonts_css() -> str:
    f = (WEB / "fonts").as_uri()
    return (f"@font-face{{font-family:Inter;font-weight:100 900;src:url({f}/inter-latin-wght-normal.woff2)}}"
            f"@font-face{{font-family:Inter;font-weight:100 900;src:url({f}/inter-latin-ext-wght-normal.woff2);unicode-range:U+0100-02FF}}"
            f"@font-face{{font-family:S4;font-weight:200 900;src:url({f}/source-serif-4-latin-wght-normal.woff2)}}"
            f"@font-face{{font-family:S4;font-weight:200 900;src:url({f}/source-serif-4-latin-ext-wght-normal.woff2);unicode-range:U+0100-02FF}}")


def _kicker(g: dict, today: dt.date) -> str:
    when = g["date"]
    if g["kind"] == "close":
        return "Se închide mâine" if (when - today).days == 1 else f"Se închide {zi(when)}"
    if g["kind"] == "open":
        return f"Se deschide {zi(when)}"
    return "Nou în calendarul MFE"


def distinct(titles: list[str]) -> list[str]:
    """Taie începutul comun al titlurilor dintr-un grup, ca să rămână partea care le deosebește."""
    ws = [t.split() for t in titles]
    n = 0
    while all(len(w) > n + 2 for w in ws) and len({w[n] for w in ws}) == 1:
        n += 1
    out = [" ".join(w[n:]).lstrip("-–: ") for w in ws]
    return [o[:1].upper() + o[1:] for o in out]


def card_html(g: dict, today: dt.date) -> str:
    """Card 1080×1080: antet cu sigla și rubrica, titlu mare serif, fapte cheie, subsol cu site-ul."""
    e = html.escape
    cs, r0 = g["calls"], g["calls"][0]
    cat, col = KIND[g["kind"]]
    many = len(cs) > 1
    head = (f"{len(cs)} apeluri din {prog(r0)}" if many else cut(title(r0), 120))
    size = 82 if len(head) <= 45 else 70 if len(head) <= 70 else 58 if len(head) <= 100 else 50
    if many:
        names = distinct([title(r) for r in cs[:4]])
        body = "".join(f'<li><span>{e(cut(n, 70))}</span><b>{e(eur(r.get("buget_total_euro")) or "—")}</b></li>'
                       for n, r in zip(names, cs[:4]))
        body = f"<ul class=ls>{body}</ul>"
    else:
        rows = [("Buget", eur(r0.get("buget_total_euro")) or "—"), ("Program", prog(r0)),
                ("Apel nr.", str(r0.get("nr_apel"))),
                ("Termen" if status(r0, today) == "open" else "Deschidere",
                 (d(r0.get("end_date")) if status(r0, today) == "open" else d(r0.get("start_date"))).strftime("%d.%m.%Y")
                 if (d(r0.get("end_date")) and d(r0.get("start_date"))) else "—")]
        body = "".join(f"<div class=row><span>{e(a)}</span><b>{e(b)}</b></div>" for a, b in rows)
        if r0.get("stare_apel") != "VALIDAT":
            body += "<p class=note>Date orientative: apelul e încă în pregătire în MySMIS.</p>"
    mark = (WEB / "brand-mark-v2.svg").as_uri()
    return f"""<!DOCTYPE html><html><head><meta charset=utf-8><style>{_fonts_css()}
*{{box-sizing:border-box}}body{{margin:0;width:1080px;height:1080px;background:#f4f3ee;font-family:Inter;color:#15202b;
position:relative;overflow:hidden}}.w{{position:absolute;inset:64px 72px;display:flex;flex-direction:column}}
.hd{{display:flex;align-items:center;justify-content:space-between;padding-bottom:22px;border-bottom:2px solid #15202b}}
.lg{{display:flex;align-items:center;gap:14px}}.lg img{{width:58px}}.lg b{{font:650 36px S4}}.lg b i{{font-style:normal;color:#0b5d63}}
.cat{{font:800 22px Inter;letter-spacing:.12em;color:{col}}}.tick{{width:72px;height:7px;background:{col};margin:0}}
.k{{font:700 34px Inter;color:{col};margin:44px 0 18px}}h1{{font:650 {size}px/1.08 S4;margin:0 0 48px;letter-spacing:-.01em}}
.row{{display:flex;justify-content:space-between;border-top:1.5px solid #cfd5d9;padding:22px 0;font-size:32px}}
.row span{{color:#56616c}}.row b{{font-weight:700;text-align:right;max-width:62%}}
.ls{{list-style:none;margin:0;padding:0}}.ls li{{display:flex;justify-content:space-between;gap:30px;border-top:1.5px solid #cfd5d9;
padding:22px 0;font-size:33px;line-height:1.3}}.ls b{{white-space:nowrap}}
.note{{font-size:26px;color:#56616c;margin:18px 0 0}}
.ft{{margin-top:auto;display:flex;justify-content:space-between;align-items:center;border-top:2px solid #15202b;padding-top:22px;
font-size:28px;color:#56616c}}.ft b{{color:#0b5d63;font:700 32px Inter}}
</style></head><body><div class=w>
<div class=hd><div class=lg><img src="{mark}"><b>Partener<i>.eu</i></b></div><div class=cat>{cat}</div></div>
<div class=tick></div><p class=k>{e(_kicker(g, today))}</p><h1>{e(head)}</h1>{body}
<div class=ft><span>Fișa apelului, cu termene și buget</span><b>partener.eu</b></div>
</div></body></html>"""


def render_png(page_html: str, path: Path, w: int = 1080, h: int = 1080) -> Path:
    from playwright.sync_api import sync_playwright
    OUT.mkdir(exist_ok=True)
    src = path.with_suffix(".html")
    src.write_text(page_html, encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": w, "height": h})
        pg.goto(src.as_uri())
        pg.evaluate("document.fonts.ready")
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(path))
        b.close()
    return path


# ------------------------------------------------------------------ reel (Playwright + ffmpeg)
def reel_calls(calls: list[dict], today: dt.date) -> list[dict]:
    """3 apeluri pentru reel: întâi cele care se închid în 10 zile, apoi cele mai mari deschise/în curând."""
    open_ = [r for r in calls if status(r, today) == "open"]
    closing = sorted([r for r in open_ if (d(r["end_date"]) - today).days <= 10],
                     key=lambda r: -(r.get("buget_total_euro") or 0))
    rest = sorted([r for r in calls if status(r, today) and r not in closing and r.get("stare_apel") == "VALIDAT"],
                  key=lambda r: -(r.get("buget_total_euro") or 0))
    return (closing + rest)[:3]


def reel_html(cs: list[dict], today: dt.date) -> tuple[str, int]:
    font = (WEB / "fonts").as_uri()
    mark = (WEB / "brand-mark-v2.svg").as_uri()
    e = html.escape
    cards = []
    for i, r in enumerate(cs):
        st, end, start = status(r, today), d(r.get("end_date")), d(r.get("start_date"))
        if st == "open" and (end - today).days <= 10:
            lab, cls = f"Se închide {zi(end)}", "u"
        elif st == "open":
            lab, cls = f"Deschis până la {end:%d.%m.%Y}", "o"
        else:
            lab, cls = f"Se deschide {zi(start)}", "o"
        b = eur(r.get("buget_total_euro")) or "—"
        cards.append(f'<div class="sc c{i}"><div class=hd><div class=lg><img src="{mark}"><b>Partener<i>.eu</i></b></div>'
                     f'<div class=cat>APEL {i + 1} DIN {len(cs)}</div></div><div class=tick></div>'
                     f'<span class="tag {cls}">{e(lab)}</span><h2>{e(cut(title(r), 110))}</h2>'
                     f'<div class=row><span>Buget</span><b>{e(b)}</b></div>'
                     f'<div class=row><span>Program</span><b>{e(prog(r))}</b></div>'
                     f'<div class=row><span>Apel nr.</span><b>{e(str(r.get("nr_apel")))}</b></div></div>')
    n = len(cs)
    dur = 4 + 5 * n + 3
    delays = "".join(f".c{i}{{animation:show 5s {4.3 + 5 * i}s forwards}}" for i in range(n))
    return f"""<!DOCTYPE html><html><head><meta charset=utf-8><style>
@font-face{{font-family:Inter;font-weight:100 900;src:url({font}/inter-latin-wght-normal.woff2)}}
@font-face{{font-family:Inter;font-weight:100 900;src:url({font}/inter-latin-ext-wght-normal.woff2);unicode-range:U+0100-02FF}}
@font-face{{font-family:S4;font-weight:200 900;src:url({font}/source-serif-4-latin-wght-normal.woff2)}}
@font-face{{font-family:S4;font-weight:200 900;src:url({font}/source-serif-4-latin-ext-wght-normal.woff2);unicode-range:U+0100-02FF}}
*{{box-sizing:border-box}}body{{margin:0;width:1080px;height:1920px;overflow:hidden;font-family:Inter;color:#15202b;background:#f4f3ee}}
.sc{{position:absolute;inset:0;padding:150px 90px;opacity:0;display:flex;flex-direction:column;justify-content:center}}
.bar{{position:absolute;top:0;left:0;height:14px;background:#0b5d63;animation:grow {dur}s linear forwards}}
@keyframes grow{{from{{width:0}}to{{width:100%}}}}
@keyframes show{{0%{{opacity:0;transform:translateY(40px)}}8%,92%{{opacity:1;transform:none}}100%{{opacity:0}}}}
@keyframes show2{{0%{{opacity:0}}15%,100%{{opacity:1}}}}
.s1{{animation:show 4s .3s forwards;background:#0b5d63;color:#fff}}{delays}
.end{{animation:show2 3s {4.3 + 5 * n}s forwards;background:#15202b;color:#fff;align-items:center;text-align:center}}
.k{{font:600 46px Inter;color:#c8962e;margin:0 0 30px}}h1{{font:650 104px/1.04 S4;margin:0}}h2{{font:650 76px/1.1 S4;margin:0 0 40px}}
.tag{{display:inline-block;font:700 44px Inter;padding:16px 26px;border-radius:10px;margin-bottom:44px;align-self:flex-start}}
.u{{background:#fbecea;color:#9f2a1f}}.o{{background:#eef1f4;color:#3d4a57}}
.row{{display:flex;justify-content:space-between;border-top:2px solid #dfe3e7;padding:26px 0;font-size:46px}}.row b{{font-weight:700}}.row span{{color:#56616c}}
.lock{{display:flex;align-items:center;gap:30px;justify-content:center}}.lock img{{width:150px}}.lock b{{font:650 100px S4}}.lock span{{color:#7fc7c9}}
.cta{{font-size:50px;margin-top:60px;color:#c9d1d8;line-height:1.4}}
.hd{{position:absolute;top:120px;left:90px;right:90px;display:flex;align-items:center;justify-content:space-between;padding-bottom:26px;border-bottom:3px solid #15202b}}
.hd .lg{{display:flex;align-items:center;gap:18px}}.hd img{{width:80px}}.hd b{{font:650 50px S4}}.hd b i{{font-style:normal;color:#0b5d63}}
.cat{{font:800 30px Inter;letter-spacing:.12em;color:#56616c}}.tick{{position:absolute;top:248px;left:90px;width:100px;height:9px;background:#9f2a1f}}
</style></head><body><div class=bar></div>
<div class="sc s1"><p class=k>FONDURI EUROPENE · {today:%d.%m.%Y}</p><h1>{n} apeluri de urmărit săptămâna aceasta</h1></div>
{''.join(cards)}
<div class="sc end"><div class=lock><img src="{mark}"><b>Partener<span>.eu</span></b></div>
<p class=cta>Toate apelurile deschise,<br>verificate zilnic din sursa oficială.<br>Link în descriere.</p></div>
</body></html>""", dur


def render_reel(cs: list[dict], today: dt.date) -> Path:
    from playwright.sync_api import sync_playwright  # doar în zilele cu reel
    page_html, dur = reel_html(cs, today)
    OUT.mkdir(exist_ok=True)
    src = OUT / "reel.html"
    src.write_text(page_html, encoding="utf-8")
    vid = OUT / "vid"
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1080, "height": 1920}, record_video_dir=str(vid),
                            record_video_size={"width": 1080, "height": 1920})
        pg = ctx.new_page()
        pg.goto(src.as_uri())
        pg.wait_for_timeout(int((dur + 1) * 1000))
        ctx.close()
        b.close()
    webm = next(vid.glob("*.webm"))
    mp4 = OUT / "reel.mp4"
    # H.264 + pistă audio AAC silențioasă (Facebook cere audio AAC); muzica se poate adăuga din aplicație
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "0.4", "-i", str(webm),
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", str(dur),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30", "-crf", "20",
                    "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(mp4)], check=True)
    return mp4


def reel_text(cs: list[dict], today: dt.date) -> str:
    lines = [f"Apeluri de fonduri europene de urmărit săptămâna aceasta ({today:%d.%m.%Y}):", ""]
    for r in cs:
        b = eur(r.get("buget_total_euro"))
        lines.append(f"• {title(r)} ({prog(r)}, nr. {r.get('nr_apel')}){': ' + b if b else ''}")
    lines += ["", "Toate apelurile deschise, cu termene și bugete: https://partener.eu/", "", "#fonduriEuropene #partenereu"]
    return "\n".join(lines)


# ------------------------------------------------------------------ GitHub și Facebook
def http(method: str, url: str, data: bytes | None = None, headers: dict | None = None, timeout=120):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        return e.code, {"error": body[:500]}


def gh(method: str, path: str, payload: dict | None = None):
    return http(method, f"https://api.github.com/repos/{GH_REPO}/{path}",
                json.dumps(payload).encode() if payload is not None else None,
                {"Authorization": f"Bearer {GH_TOKEN}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"})


def issue(title_: str, body: str, labels: list[str]):
    if DRY_RUN or not GH_TOKEN:
        print(f"[issue] {title_}\n{body}")
        return None
    code, r = gh("POST", "issues", {"title": title_, "body": body, "labels": labels})
    if code >= 300:
        raise RuntimeError(f"GitHub issue: {code} {r}")
    return r.get("html_url")


def fb(path: str, fields: dict) -> dict:
    code, r = http("POST", f"https://graph.facebook.com/{FB_API}/{path}",
                   urllib.parse.urlencode({**fields, "access_token": FB_PAGE_TOKEN}).encode(),
                   {"Content-Type": "application/x-www-form-urlencoded"})
    if code >= 300 or "error" in r:
        raise RuntimeError(f"Facebook {path}: {code} {str(r)[:300]}")
    return r


def fb_photo(png: Path, caption: str) -> str:
    """Postare cu imagine (cardul) și textul cu linkul, ca la Vâlcea Clar."""
    boundary = "----partenereu" + os.urandom(8).hex()
    parts = []
    for k, v in {"message": caption, "published": "true", "access_token": FB_PAGE_TOKEN}.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="source"; filename="card.png"\r\n'
                 f'Content-Type: image/png\r\n\r\n'.encode() + png.read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    code, r = http("POST", f"https://graph.facebook.com/{FB_API}/{FB_PAGE_ID}/photos", b"".join(parts),
                   {"Content-Type": f"multipart/form-data; boundary={boundary}"}, timeout=300)
    if code >= 300 or "error" in r:
        raise RuntimeError(f"Facebook photos: {code} {str(r)[:300]}")
    return r.get("post_id") or r.get("id", "")


def fb_post(message: str, link: str) -> str:
    return fb(f"{FB_PAGE_ID}/feed", {"message": message, "link": link}).get("id", "")


def fb_reel(mp4: Path, description: str) -> str:
    vid = fb(f"{FB_PAGE_ID}/video_reels", {"upload_phase": "start"})["video_id"]
    data = mp4.read_bytes()
    code, r = http("POST", f"https://rupload.facebook.com/video-upload/{FB_API}/{vid}", data,
                   {"Authorization": f"OAuth {FB_PAGE_TOKEN}", "offset": "0", "file_size": str(len(data)),
                    "Content-Type": "application/octet-stream"}, timeout=600)
    if code >= 300 or not r.get("success"):
        raise RuntimeError(f"Facebook upload reel: {code} {str(r)[:300]}")
    fb(f"{FB_PAGE_ID}/video_reels", {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                                     "description": description})
    return vid


def fb_get(path: str, fields: str) -> dict:
    code, r = http("GET", f"https://graph.facebook.com/{FB_API}/{path}?" +
                   urllib.parse.urlencode({"fields": fields, "access_token": FB_PAGE_TOKEN}))
    if code >= 300 or "error" in r:
        raise RuntimeError(f"Facebook GET {path}: {code} {str(r)[:300]}")
    return r


def check_page():
    """Folosim tokenul paginii Partener European. Dacă secretul e un token de utilizator (admin al paginii),
    derivăm tokenul paginii din /me/accounts; altă pagină sau alt cont = nu publicăm nimic."""
    global FB_PAGE_ID, FB_PAGE_TOKEN
    me = fb_get("me", "id,name")
    print(f"Secretul aparține: {me.get('name')}")
    if FB_PAGE_NAME.lower() not in (me.get("name") or "").lower():
        acc = fb_get("me/accounts", "id,name,username,link,access_token").get("data", [])
        want = FB_PAGE_NAME.lower()
        # Contul are mai multe pagini cu numele „Partener European”: alegem după ID sau după adresa
        # facebook.com/partenereuropean; dacă rămân mai multe la fel, nu ghicim.
        page = next((a for a in acc if FB_PAGE_ID and str(a.get("id")) == FB_PAGE_ID), None)
        if not page and not FB_PAGE_ID:
            page = next((a for a in acc if (a.get("username") or "").lower() == FB_PAGE_USERNAME
                         or f"/{FB_PAGE_USERNAME}/" in (a.get("link") or "").lower().rstrip("/") + "/"), None)
            same = [a for a in acc if want in (a.get("name") or "").lower()]
            if not page and len(same) == 1:
                page = same[0]
            if not page and len(same) > 1:
                ids = ", ".join(f"{a.get('id')} ({a.get('username') or a.get('link') or '-'})" for a in same)
                raise RuntimeError(f"tokenul vede {len(same)} pagini numite {FB_PAGE_NAME} ({ids}) și niciuna nu e "
                                   f"facebook.com/{FB_PAGE_USERNAME}; setează FB_PAGE_ID; nu public nimic")
        if not page:
            seen = ", ".join(a.get("name") or "?" for a in acc) or "niciuna"
            raise RuntimeError(f"tokenul lui {me.get('name')} nu are acces la pagina {FB_PAGE_NAME} "
                               f"(pagini permise acestui token: {seen}). La Generate Access Token bifează și pagina "
                               f"{FB_PAGE_NAME}; nu public nimic")
        FB_PAGE_TOKEN = page["access_token"]
        me = {"id": page["id"], "name": page["name"]}
        print("Tokenul paginii a fost derivat din tokenul de utilizator.")
    elif not FB_PAGE_ID:
        info = fb_get("me", "username,link")
        if (info.get("username") or "").lower() != FB_PAGE_USERNAME and f"/{FB_PAGE_USERNAME}/" not in (info.get("link") or "").lower().rstrip("/") + "/":
            raise RuntimeError(f"tokenul e al unei pagini {me.get('name')} ({me.get('id')}), dar nu al "
                               f"facebook.com/{FB_PAGE_USERNAME}; setează FB_PAGE_ID; nu public nimic")
    if FB_PAGE_ID and str(me.get("id")) != FB_PAGE_ID:
        raise RuntimeError(f"pagina găsită ({me.get('id')}) nu e FB_PAGE_ID {FB_PAGE_ID}; nu public nimic")
    FB_PAGE_ID = str(me.get("id"))
    print(f"Public pe: {me.get('name')} ({FB_PAGE_ID})")


def test_fb() -> int:
    """Test fără nimic public: verifică tokenul și creează o postare NEPUBLICATĂ, apoi o șterge."""
    if not FB_PAGE_TOKEN:
        print("Lipsește secretul FB_PAGE_TOKEN.")
        return 1
    check_page()
    pid = fb(f"{FB_PAGE_ID}/feed", {"message": "Test automat partener.eu (nepublicat)", "published": "false"}).get("id")
    print(f"Postare nepublicată creată: {pid}")
    code, r = http("DELETE", f"https://graph.facebook.com/{FB_API}/{pid}?" +
                   urllib.parse.urlencode({"access_token": FB_PAGE_TOKEN}))
    print(f"Ștearsă: {code == 200 and r.get('success')}")
    print("TEST OK: tokenul poate publica pe pagină.")
    return 0


# ------------------------------------------------------------------ rulare
def main() -> int:
    if os.environ.get("FB_TEST") == "1":
        return test_fb()
    today = d(os.environ.get("TODAY")) or dt.date.today()
    st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    publish = FLAG.exists() and bool(FB_PAGE_TOKEN)
    if publish:  # la fiecare rulare: tokenul trebuie să fie chiar al paginii, altfel nu publicăm nimic
        check_page()
    data = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else {}
    calls = data.get("calls", [])
    gen = d(data.get("generatedAt"))
    # date vechi sau suspecte = nu postăm nimic (colectorul de pe NAS n-a rulat)
    if not gen or (today - gen).days > 2 or len(calls) < 20:
        last = d(st.get("staleAlert"))
        if not last or (today - last).days >= 3:
            issue("Facebook: date vechi, nu s-a postat nimic",
                  f"partener-eu/web/data/apeluri.json are data {data.get('generatedAt')} și {len(calls)} apeluri. "
                  "Verifică task-ul de pe NAS (alerte-mipe-zilnic).", ["fb-propunere", "eroare"])
            st["staleAlert"] = today.isoformat()
        save(st)
        return 1

    groups = candidates(calls, st, today)
    chosen = groups[:MAX_POSTS]
    OUT.mkdir(exist_ok=True)
    md, posted = [], []
    for g in chosen:
        msg, link = post_text(g, today)
        png = render_png(card_html(g, today), OUT / f"card-{len(md) + 1}.png")
        if publish:
            pid = fb_photo(png, msg)
            posted.append(pid)
            md.append(f"### Publicat ({pid})\n\n```\n{msg}\n```")
        else:
            md.append(f"### Postare propusă\n\n```\n{msg}\n```")
        for k in done_keys(g):
            st["done"][k] = today.isoformat()
        save(st)  # după fiecare postare, ca o eroare ulterioară să nu ducă la dubluri

    # ziua și ora reelului le decide workflow-ul (REEL=1); o singură dată pe zi
    reel_day = os.environ.get("REEL") == "1" and st.get("lastReel") != today.isoformat()
    if reel_day:
        cs = reel_calls(calls, today)
        if cs:
            mp4 = render_reel(cs, today)
            desc = reel_text(cs, today)
            if publish:
                st["lastReel"] = today.isoformat()
                save(st)
                vid = fb_reel(mp4, desc)
                md.append(f"### Reel publicat ({vid})\n\n```\n{desc}\n```")
            else:
                run = os.environ.get("RUN_URL", "")
                md.append(f"### Reel propus\n\nFișierul reel.mp4 e în artefactele rulării: {run}\n\nDescriere:\n\n```\n{desc}\n```")
            st["lastReel"] = today.isoformat()

    # curățăm „done” mai vechi de 120 de zile
    st["done"] = {k: v for k, v in st["done"].items() if (today - d(v)).days <= 120}
    if md:
        body = "\n\n".join(md)
        (OUT / "postari.md").write_text(body, encoding="utf-8")
        if not publish:
            issue(f"Facebook: {len(md)} postări propuse {today:%d.%m.%Y}",
                  "Texte generate automat din calendarul MFE (fără AI). Copiază-le pe pagină sau, după ce "
                  "activezi publicarea automată (alerte-mipe/PUBLICA_FACEBOOK), vor pleca singure.\n\n" + body,
                  ["fb-propunere"])
        print(body)
    else:
        print("Nimic de postat azi.")
    st["lastRun"] = today.isoformat()
    save(st)
    return 0


def save(st: dict):
    if DRY_RUN:
        return
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # orice eroare = issue, ca să nu treacă neobservată
        print(f"EROARE: {e}", file=sys.stderr)
        try:
            issue("Facebook: eroare la generare/publicare", f"`{e}`\n\n{os.environ.get('RUN_URL', '')}",
                  ["fb-propunere", "eroare"])
        except Exception as e2:
            print(f"nici issue-ul n-a mers: {e2}", file=sys.stderr)
        sys.exit(1)
