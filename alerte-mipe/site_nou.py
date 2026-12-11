"""Generatorul site-ului partener.eu din colectorul de apeluri (stdlib, fără rețea).

build_site(rows, today, mti_items, log, prioritate) -> {cale_relativa: html}
Căile sunt relative la partener-eu/web. Totul se reface zilnic din calendarul
oficial MFE (RAW) și din comunicatele Fondului pentru Modernizare (MTI).
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import unicodedata
import urllib.parse

BASE = "https://partener.eu"
MFE_CAL = "https://mfe.gov.ro/calendar-apeluri-de-proiecte/"
SOON_OPEN_DAYS = 30
SOON_CLOSE_DAYS = 14

SHORT = {
    "Program Educație și Ocupare": "PEO",
    "Program Incluziune și Demnitate Socială": "PIDS",
    "Program Sănătate": "PS",
    "Program Transport": "PT",
    "Program Creștere Inteligentă, Digitalizare și Instrumente Financiare": "PoCIDIF",
    "Program Asistență Tehnică": "PoAT",
    "Program pentru Acvacultură și Pescuit": "PAP",
    "Program Dezvoltare Durabilă și Tranziție Justă (fost PTJ)": "PDDTJ (Tranziție Justă)",
    "Program Dezvoltare Durabilă și Tranziție Justă (fost PDD)": "PDDTJ (Dezvoltare Durabilă)",
}

# Fondul pentru Modernizare: fapte verificate pe mt.ro / fonduri.mt.ro la data indicată
FM_VERIFIED = "11.12.2026"
FM_SCHEMES = [
    {
        "name": "e-DRIVE: înlocuirea autoturismelor, microbuzelor și autocarelor cu vehicule electrice",
        "state": "Ghiduri în consultare publică (3–18.11.2026). Data apelului nu e anunțată.",
        "kind": "soon",
        "facts": [
            "Buget total 56,9 mil. €, până la 100%.",
            "Măsura 1 (de minimis, 15 mil. €): orice IMM, orice CAEN; înlocuire M1/M2 deținute de cel puțin 1 an; "
            "max. 30.000 € pe autoturism, 130.000 € pe microbuz, 300.000 € pe firmă în 3 ani.",
            "Măsura 2 (ajutor de stat, 41,9 mil. €): transportatori CAEN 4931/4932/4933, inclusiv întreprinderi mari; "
            "M1, M2, M3; se finanțează costul suplimentar față de un vehicul convențional; max. 4 mil. € pe beneficiar; "
            "licitații separate pe categorii.",
        ],
        "src": [("Anunț consultare e-DRIVE", "https://www.mt.ro/spatiul-media/comunicate-de-presa/fm-comunicate/fm03112026"),
                ("Schema 8 pe fonduri.mt.ro", "https://www.fonduri.mt.ro/documente-si-publicatii/finantari-fm/scheme-de-ajutor-de-stat/schema-de-ajutor-de-stat-8")],
    },
    {
        "name": "e-MOVE RO, Submăsura 3: stații de încărcare publice cu regenerabile și stocare",
        "state": "Deschis 02.12.2026 – 15.01.2027.",
        "kind": "open",
        "facts": [
            "Buget 77 mil. €. Apel PFM/1247/PFM_P9/NA/P9_OS3/FM_9.3, depunere în MySMIS 2021.",
            "Beneficiari: microîntreprinderi, IMM și întreprinderi mari (fără start-up-uri).",
            "Din 07.12.2026: dovada trimiterii documentației de racordare e acceptată și după lansarea apelului, "
            "dacă e anterioară depunerii.",
        ],
        "src": [("Lansare apel", "https://www.mt.ro/spatiul-media/comunicate-de-presa/fm-comunicate/fm26112026"),
                ("Modificare condiții", "https://www.mt.ro/spatiul-media/comunicate-de-presa/fm-comunicate/fm07122026")],
    },
    {
        "name": "Vehicule cu emisii zero pentru marfă (camioane, tren, naval)",
        "state": "Camioane N2/N3 închis la 07.12.2026. Feroviar și naval: deschis până la 08.03.2027.",
        "kind": "open",
        "facts": [
            "Cele 5 apeluri au 149,5 mil. €; camioane: N2 3,4 mil. €, N3 71,6 mil. €.",
            "Până la 100% din diferența de preț față de un vehicul convențional; max. 18 mil. € pe întreprindere; "
            "vehiculul înlocuit deținut și operat de cel puțin 1 an, apoi casat.",
        ],
        "src": [("Calendar modificat (OMTI 1229/2026)", "https://www.mt.ro/spatiul-media/comunicate-de-presa/fm-comunicate/fm08122026")],
    },
]

CSS = """
:root{--ink:#14202b;--mut:#5b6875;--line:#e3e7eb;--acc:#0b5cad;--soft:#f5f7f9;--warn:#b7791f}
*{box-sizing:border-box}body{margin:0;font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink);background:#fff}
a{color:var(--acc)}header{border-bottom:1px solid var(--line)}header .w{display:flex;align-items:center;gap:20px;flex-wrap:wrap}
.brand{font-weight:800;color:var(--ink);text-decoration:none;display:flex;align-items:center;gap:8px}.brand span{color:var(--acc)}
nav a{color:var(--mut);text-decoration:none;margin-right:14px;font-size:15px}nav a:hover,nav a[aria-current]{color:var(--acc)}
.w{max-width:1080px;margin:0 auto;padding:14px 20px}h1{font-size:30px;line-height:1.2;margin:28px 0 8px}
h2{font-size:22px;margin:36px 0 8px}h3{font-size:16px;margin:22px 0 8px;color:var(--mut)}.c{color:var(--mut);font-weight:400}
.lead{color:var(--mut);max-width:760px}.src{font-size:14px;color:var(--mut)}
.kpis{display:flex;gap:12px;flex-wrap:wrap;margin:18px 0}.kpi{border:1px solid var(--line);border-radius:8px;padding:12px 16px;min-width:150px;text-decoration:none;color:var(--ink)}
.kpi b{display:block;font-size:26px}.kpi span{color:var(--mut);font-size:14px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px}
.card{border:1px solid var(--line);border-radius:8px;padding:14px;text-decoration:none;color:var(--ink);display:block}
.card b{display:block}.card span{color:var(--mut);font-size:14px}
.tw{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:15px}
th{text-align:left;font-size:13px;color:var(--mut);font-weight:600;border-bottom:1px solid var(--line);padding:6px 8px}
td{border-bottom:1px solid var(--line);padding:8px;vertical-align:top}td.n{white-space:nowrap;font-variant-numeric:tabular-nums}
.m{font-size:13px;color:var(--mut)}tr.prio td{background:#fff8e6}
.b{font-size:12px;padding:2px 6px;border-radius:4px;white-space:nowrap}.ok{background:#e6f4ea;color:#1e6b34}
.est{background:var(--soft);color:var(--mut)}.urg{background:#fdecea;color:#9b1c1c}.soon{background:#e8f0fb;color:var(--acc)}
dl.f{display:grid;grid-template-columns:200px 1fr;gap:6px 16px;margin:16px 0}dl.f dt{color:var(--mut)}dl.f dd{margin:0}
.note{border-left:4px solid var(--warn);background:#fffaf0;padding:10px 14px;margin:16px 0}
input[type=search]{width:100%;max-width:520px;padding:10px 12px;font-size:16px;border:1px solid var(--line);border-radius:6px}
.bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:12px 0;position:sticky;top:0;background:#fff;padding:8px 0;z-index:2}
.bar select,.bar input{padding:9px 10px;font-size:15px;border:1px solid var(--line);border-radius:6px;background:#fff}
.bar input{flex:1;min-width:200px}.chips{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}
.chip{border:1px solid var(--line);border-radius:999px;padding:6px 12px;background:#fff;font-size:14px;cursor:pointer;color:var(--ink)}
.chip[aria-pressed=true]{background:var(--acc);border-color:var(--acc);color:#fff}
.list{list-style:none;padding:0;margin:0}.it{border-bottom:1px solid var(--line);padding:12px 2px}
.it a.t{font-weight:600;text-decoration:none;color:var(--ink)}.it a.t:hover{color:var(--acc)}
.it .r{display:flex;gap:10px;flex-wrap:wrap;font-size:14px;color:var(--mut);margin-top:4px;align-items:center}
.it.prio{background:#fff8e6}.cnt{color:var(--mut);font-size:14px}
footer{border-top:1px solid var(--line);margin-top:48px;color:var(--mut);font-size:14px}
@media(max-width:640px){dl.f{grid-template-columns:1fr}h1{font-size:25px}}
"""

NAV = [("/", "Apeluri", "home"), ("/calendar-apeluri/", "Calendar", "calendar"),
       ("/fonduri-modernizare/", "Fondul Modernizare", "fm"), ("/noutati/", "Noutăți", "noutati")]


# ------------------------------------------------------------------ utilitare
def esc(v) -> str:
    return html.escape(str(v if v is not None else ""))


def d(s) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def ro(s) -> str:
    x = d(s) if not isinstance(s, dt.date) else s
    return x.strftime("%d.%m.%Y") if x else "—"


def money(v) -> str:
    try:
        return f"{float(v):,.0f} €".replace(",", ".")
    except (TypeError, ValueError):
        return "—"


def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60] or "x"


def short(prog: str) -> str:
    return SHORT.get(prog) or re.sub(r"^Program(ul)?\s+", "", prog or "")


def prog_slug(prog: str) -> str:
    return slug(short(prog))


def call_path(r: dict) -> str:
    return f"apel/{prog_slug(r.get('program'))}-{slug(r.get('nr_apel'))}/"


def state(r: dict, today: dt.date) -> str | None:
    s, e = d(r.get("start_date")), d(r.get("end_date"))
    if s and e and s <= today <= e:
        return "open"
    if s and s > today:
        return "soon"
    return None


def page(title: str, desc: str, path: str, body: str, today: dt.date, nav: str = "", extra_head: str = "") -> str:
    links = "".join(f'<a href="{h}"{" aria-current=page" if k == nav else ""}>{esc(t)}</a>' for h, t, k in NAV)
    return f"""<!DOCTYPE html>
<html lang="ro"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} · PARTENER.EU</title><meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{BASE}/{path}"><link rel="icon" type="image/svg+xml" href="/brand-mark-v1.svg">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{BASE}/{path}">
<style>{CSS}</style>{extra_head}</head><body>
<header><div class=w><a class=brand href="/"><img src="/brand-mark-v1.svg" alt="" width="26" height="26"><b>PARTENER<span>.EU</span></b></a>
<nav aria-label="Navigație principală">{links}</nav></div></header>
<main class=w>
{body}
</main>
<footer><div class=w>PARTENER.EU · finanțări europene din surse oficiale · actualizat la {today:%d.%m.%Y} ·
<a href="/romana-pentru-munca/">Română pentru Muncă</a> · <a href="https://eucons.ro/evaluare-proiect/">Ajutor la scrierea proiectului</a></div></footer>
</body></html>
"""


def badge(r: dict, today: dt.date) -> str:
    st = state(r, today)
    e, s = d(r.get("end_date")), d(r.get("start_date"))
    if st == "open" and e and (e - today).days <= SOON_CLOSE_DAYS:
        left = (e - today).days
        return '<span class="b urg">ultima zi azi</span>' if left == 0 else (
            '<span class="b urg">se închide mâine</span>' if left == 1 else f'<span class="b urg">se închide în {left} zile</span>')
    if st == "open":
        return '<span class="b ok">deschis</span>'
    if st == "soon" and s:
        return f'<span class="b soon">din {ro(s)}</span>'
    return '<span class="b est">închis</span>'


def table(rows: list[dict], today: dt.date, prio, show_prog=False) -> str:
    out = ['<div class=tw><table><thead><tr><th>Apel</th>' + ('<th>Program</th>' if show_prog else '')
           + '<th>Deschidere</th><th>Închidere</th><th>Buget total</th><th>Stare</th></tr></thead><tbody>']
    for r in rows:
        cls = ' class="prio"' if prio and prio.search(r.get("denumire_apel") or "") else ""
        est = "" if r.get("stare_apel") == "VALIDAT" else ' <span class="b est">estimativ</span>'
        out.append(
            f'<tr{cls}><td><a href="/{call_path(r)}">{esc((r.get("denumire_apel") or "").strip())}</a>'
            f'<div class=m>{esc(r.get("tip_apel") or "")}{" · " + esc(r.get("zona_geografica")) if r.get("zona_geografica") else ""}</div></td>'
            + (f'<td>{esc(short(r.get("program")))}</td>' if show_prog else "")
            + f'<td class=n>{ro(r.get("start_date"))}</td><td class=n>{ro(r.get("end_date"))}{est}</td>'
            f'<td class=n>{esc(money(r.get("buget_total_euro")))}</td><td>{badge(r, today)}</td></tr>')
    out.append("</tbody></table></div>")
    return "\n".join(out)


# ------------------------------------------------------------------ pagini
def build_site(rows: list[dict], today: dt.date, mti_items=None, log=None, prioritate=None) -> dict[str, str]:
    mti_items, log = mti_items or [], log or []
    live = [r for r in rows if state(r, today)]
    live.sort(key=lambda r: (r.get("end_date") or "", r.get("denumire_apel") or ""))
    opened = [r for r in live if state(r, today) == "open"]
    upcoming = sorted([r for r in live if state(r, today) == "soon"], key=lambda r: r.get("start_date") or "")
    closing = [r for r in opened if (d(r.get("end_date")) - today).days <= SOON_CLOSE_DAYS]
    opening = [r for r in upcoming if (d(r.get("start_date")) - today).days <= SOON_OPEN_DAYS]
    prio = [r for r in live if prioritate and prioritate.search(r.get("denumire_apel") or "")]
    progs: dict[str, list[dict]] = {}
    for r in live:
        progs.setdefault(r.get("program") or "Alt program", []).append(r)
    files: dict[str, str] = {}
    src_line = (f'<p class=src>Sursa: <a href="{MFE_CAL}">calendarul oficial de apeluri MFE</a> (generat din MySMIS), '
                f'verificat zilnic. „Estimativ” = apel încă în configurare în MySMIS. Ultima verificare: {today:%d.%m.%Y}.</p>')

    # acasă = un singur căutător de apeluri (filtre: text, program, stare, termen)
    def item(r):
        st = state(r, today)
        e, sd = d(r.get("end_date")), d(r.get("start_date"))
        closing_flag = "1" if st == "open" and (e - today).days <= SOON_CLOSE_DAYS else "0"
        opening_flag = "1" if st == "soon" and (sd - today).days <= SOON_OPEN_DAYS else "0"
        pr = prioritate and prioritate.search(r.get("denumire_apel") or "")
        est = "" if r.get("stare_apel") == "VALIDAT" else ' <span class="b est">dată estimativă</span>'
        return (f'<li class="it{" prio" if pr else ""}" data-p="{esc(prog_slug(r.get("program")))}" data-s="{st}" '
                f'data-c="{closing_flag}" data-o="{opening_flag}" data-e="{r.get("end_date") or ""}" data-st="{r.get("start_date") or ""}">'
                f'<a class=t href="/{call_path(r)}">{esc((r.get("denumire_apel") or "").strip())}</a>'
                f'<div class=r>{badge(r, today)}<span>{esc(short(r.get("program")))}</span>'
                f'<span>{ro(sd)} → {ro(e)}{est}</span><span>{esc(money(r.get("buget_total_euro")))}</span>'
                f'{"<span>" + esc(r.get("zona_geografica")) + "</span>" if r.get("zona_geografica") else ""}</div></li>')
    ordered = closing + [r for r in opened if r not in closing] + upcoming
    opts = "".join(f'<option value="{esc(prog_slug(p))}">{esc(short(p))} ({len(rs)})</option>'
                   for p, rs in sorted(progs.items(), key=lambda x: short(x[0])))
    fm_line = " · ".join(f'<a href="/fonduri-modernizare/">{esc(x["name"].split(":")[0])}</a>: {esc(x["state"])}' for x in FM_SCHEMES)
    body = f"""<h1>Ce finanțări europene poți accesa acum</h1>
<p class=lead>{len(opened)} apeluri deschise și {len(upcoming)} programate, din calendarul oficial MFE, verificat zilnic.</p>
<div class=chips role=group aria-label="Filtre rapide">
<button class=chip data-f="open" aria-pressed=true>Deschise acum ({len(opened)})</button>
<button class=chip data-f="closing" aria-pressed=false>Se închid în {SOON_CLOSE_DAYS} zile ({len(closing)})</button>
<button class=chip data-f="opening" aria-pressed=false>Se deschid în {SOON_OPEN_DAYS} zile ({len(opening)})</button>
<button class=chip data-f="soon" aria-pressed=false>Toate programate ({len(upcoming)})</button>
<button class=chip data-f="all" aria-pressed=false>Toate ({len(live)})</button></div>
<div class=bar><input id=q type=search placeholder="Caută: IMM, școli, digitalizare, Nord-Est…" aria-label="Caută apeluri">
<select id=p aria-label="Program"><option value="">Toate programele</option>{opts}</select></div>
<p class=cnt id=n></p>
<ul class=list id=l>{"".join(item(r) for r in ordered)}</ul>
<p class=note>Fondul pentru Modernizare (transporturi): {fm_line}</p>
{src_line}
<script>
(function(){{const L=[...document.querySelectorAll('#l .it')],q=document.getElementById('q'),p=document.getElementById('p'),n=document.getElementById('n');
const u=new URLSearchParams(location.search);let f=u.get('f')||'open';q.value=u.get('q')||'';p.value=u.get('program')||'';
const N=s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
function go(){{const t=N(q.value);let k=0;L.forEach(li=>{{const d=li.dataset;let ok=f=='all'||(f=='open'&&d.s=='open')||(f=='soon'&&d.s=='soon')||(f=='closing'&&d.c=='1')||(f=='opening'&&d.o=='1');
ok=ok&&(!p.value||d.p==p.value)&&(!t||N(li.textContent).includes(t));li.hidden=!ok;if(ok)k++}});
n.textContent=k+' apeluri';document.querySelectorAll('.chip').forEach(b=>b.setAttribute('aria-pressed',b.dataset.f==f));
const s=new URLSearchParams();if(f!='open')s.set('f',f);if(q.value)s.set('q',q.value);if(p.value)s.set('program',p.value);try{{history.replaceState(null,'',s.toString()?'?'+s:location.pathname)}}catch(e){{}}}}
document.querySelectorAll('.chip').forEach(b=>b.onclick=()=>{{f=b.dataset.f;go()}});q.oninput=go;p.onchange=go;go()}})();
</script>"""
    files["index.html"] = page("PARTENER.EU: finanțări europene deschise acum",
                               f"{len(opened)} apeluri de finanțare deschise și {len(upcoming)} programate, din calendarul oficial MFE, actualizat zilnic.",
                               "", body, today, "home")

    # calendar complet
    def cal_block(kind, title):
        rs = sorted([r for r in live if state(r, today) == kind], key=lambda r: (short(r.get("program")), r.get("start_date") or ""))
        out, cur = [f'<h2 id="{kind}">{title} <span class=c>{len(rs)}</span></h2>'], None
        groups: dict[str, list] = {}
        for r in rs:
            groups.setdefault(r.get("program") or "", []).append(r)
        for p, g in groups.items():
            out.append(f'<h3><a href="/?f=all&program={prog_slug(p)}">{esc(p)}</a></h3>' + table(g, today, prioritate))
        return "\n".join(out)
    body = (f"<h1>Calendarul apelurilor de finanțare</h1><p class=lead>{len(opened)} apeluri sunt deschise acum și "
            f"{len(upcoming)} sunt programate în programele europene 2021–2027 gestionate de MIPE.</p>{src_line}"
            f"{cal_block('open', 'Deschise acum')}{cal_block('soon', 'Programate')}")
    files["calendar-apeluri/index.html"] = page("Calendarul apelurilor de finanțare MFE: deschise și programate",
                                                f"{len(opened)} apeluri deschise și {len(upcoming)} programate, din calendarul oficial MFE, actualizat zilnic.",
                                                "calendar-apeluri/", body, today, "calendar")

    # fișe de apel
    for r in live:
        name = (r.get("denumire_apel") or "").strip()
        st = state(r, today)
        e, s = d(r.get("end_date")), d(r.get("start_date"))
        when = (f"Deschis. Termen: {ro(e)}." if st == "open"
                else f"Programat să se deschidă pe {ro(s)}.")
        est = r.get("stare_apel") != "VALIDAT"
        q = urllib.parse.quote_plus(name[:120])
        rows_dl = [("Program", f'<a href="/?f=all&program={prog_slug(r.get("program"))}">{esc(r.get("program"))}</a>'),
                   ("Cod apel în calendar", esc(r.get("nr_apel"))), ("Stare", f"{badge(r, today)} {esc(when)}"),
                   ("Deschidere", ro(s)), ("Închidere", ro(e)),
                   ("Date", "estimative: apelul e încă în configurare în MySMIS" if est else "confirmate în MySMIS (VALIDAT)"),
                   ("Buget total", esc(money(r.get("buget_total_euro")))), ("Tip apel", esc(r.get("tip_apel") or "—")),
                   ("Zonă", esc(r.get("zona_geografica") or "—")),
                   ("Beneficiari eligibili", esc(r.get("beneficiari_eligibili") or "—"))]
        dl = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows_dl)
        ld = {"@context": "https://schema.org", "@type": "Event", "name": name,
              "startDate": r.get("start_date"), "endDate": r.get("end_date"),
              "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode",
              "location": {"@type": "VirtualLocation", "url": "https://mysmis2021.gov.ro/"},
              "organizer": {"@type": "Organization", "name": "Ministerul Investițiilor și Proiectelor Europene", "url": "https://mfe.gov.ro/"}}
        body = (f"<p class=m><a href='/?f=all&program={prog_slug(r.get('program'))}'>← {esc(short(r.get('program')))}</a></p>"
                f"<h1>{esc(name)}</h1><dl class=f>{dl}</dl>"
                + ('<p class=note>Datele sunt estimative până când apelul e validat în MySMIS. Verifică ghidul înainte de a planifica.</p>' if est else '')
                + f"<h2>Surse</h2><ul><li><a href='{MFE_CAL}'>Calendarul oficial MFE</a></li>"
                f"<li><a href='https://mfe.gov.ro/?s={q}'>Caută ghidul solicitantului pe mfe.gov.ro</a></li>"
                f"<li><a href='https://mysmis2021.gov.ro/'>MySMIS 2021 (depunere)</a></li></ul>"
                f"<p class=src>Fișă generată din calendarul oficial MFE, verificat la {today:%d.%m.%Y}. Condițiile complete sunt în ghidul solicitantului.</p>")
        files[call_path(r) + "index.html"] = page(name[:110], f"{short(r.get('program'))}: {when} Buget {money(r.get('buget_total_euro'))}.",
                                                  call_path(r), body, today, "home",
                                                  f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>')

    # Fondul pentru Modernizare
    cards = []
    for sch in FM_SCHEMES:
        b = '<span class="b ok">deschis</span>' if sch["kind"] == "open" else '<span class="b soon">în pregătire</span>'
        cards.append(f"<h2>{esc(sch['name'])}</h2><p>{b} {esc(sch['state'])}</p><ul>"
                     + "".join(f"<li>{esc(f)}</li>" for f in sch["facts"]) + "</ul><p class=src>Surse oficiale: "
                     + " · ".join(f'<a href="{u}">{esc(t)}</a>' for t, u in sch["src"]) + "</p>")
    news = "".join(f'<li><a href="{esc(u)}">{esc(t)}</a></li>' for u, t in mti_items[:15])
    body = (f"<h1>Fondul pentru Modernizare (transporturi)</h1><p class=lead>Scheme gestionate de Ministerul Transporturilor și "
            f"Infrastructurii. Nu apar în calendarul MFE, așa că le urmărim separat.</p>"
            f"<p class=note>Detaliile schemelor au fost verificate pe mt.ro și fonduri.mt.ro la {FM_VERIFIED}. "
            f"Lista de comunicate de mai jos se actualizează zilnic.</p>{''.join(cards)}"
            + (f"<h2>Ultimele comunicate MTI</h2><ul>{news}</ul>" if news else "")
            + '<p class=src>Sursa: <a href="https://www.mt.ro/spatiul-media/comunicate-de-presa/fm-comunicate">comunicatele MTI pentru Fondul pentru Modernizare</a>.</p>')
    files["fonduri-modernizare/index.html"] = page("Fondul pentru Modernizare: e-DRIVE, e-MOVE RO, vehicule cu emisii zero",
                                                   "Schemele Fondului pentru Modernizare pentru transporturi: stare, termene, buget și surse oficiale.",
                                                   "fonduri-modernizare/", body, today, "fm")

    # noutăți
    items = "".join(f'<li><span class=m>{ro(x.get("date"))}</span> {esc(x.get("text"))}'
                    + (f' · <a href="{esc(x["url"])}">detalii</a>' if x.get("url") else "") + "</li>" for x in log[:200])
    body = ("<h1>Noutăți</h1><p class=lead>Ce s-a schimbat în calendarul apelurilor și în comunicatele Fondului pentru Modernizare.</p>"
            + (f"<ul>{items}</ul>" if items else "<p class=m>Lista se completează începând de azi, la fiecare verificare zilnică.</p>"))
    files["noutati/index.html"] = page("Noutăți despre apeluri de finanțare", "Apeluri noi, termene modificate și comunicate oficiale, zilnic.",
                                       "noutati/", body, today, "noutati")

    # 404 pentru adresele vechi (dosare, finantari etc.)
    files["404.html"] = page("Pagina nu mai există", "Pagina nu mai există.", "404.html",
                             "<h1>Pagina nu mai există</h1><p class=lead>Am reorganizat site-ul. Găsești apelurile actuale aici:</p>"
                             "<div class=grid><a class=card href='/'><b>Apeluri deschise acum</b></a>"
                             "<a class=card href='/calendar-apeluri/'><b>Calendar apeluri</b></a>"
                             "<a class=card href='/fonduri-modernizare/'><b>Fondul pentru Modernizare</b></a></div>", today)

    urls = ["", "calendar-apeluri/", "fonduri-modernizare/", "noutati/", "romana-pentru-munca/"]
    urls += [call_path(r) for r in live]
    files["sitemap.xml"] = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                            + "\n".join(f"<url><loc>{BASE}/{u}</loc><lastmod>{today.isoformat()}</lastmod></url>" for u in urls)
                            + "\n</urlset>\n")
    files["robots.txt"] = f"User-agent: *\nAllow: /\n\nSitemap: {BASE}/sitemap.xml\n"
    return files
