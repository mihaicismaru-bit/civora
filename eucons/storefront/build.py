#!/usr/bin/env python3
"""Construiește eucons.ro: magazinul de servicii Euroconsult.

    python eucons/storefront/build.py --target _site

Datele firmei: firma.json. Textele: continut.py. Apelurile: calendarul MFE adunat zilnic
pentru partener.eu (partener-eu/web/data/apeluri.json).
"""
from __future__ import annotations

import argparse
import datetime as dt
import functools
import hashlib
import html
import json
import re
import shutil
from pathlib import Path

import continut as C

AICI = Path(__file__).resolve().parent
RADACINA = AICI.parents[1]
APELURI = RADACINA / "partener-eu" / "web" / "data" / "apeluri.json"
ORIGINE = "https://eucons.ro"
LUNI = "ianuarie februarie martie aprilie mai iunie iulie august septembrie octombrie noiembrie decembrie".split()

SERVICIU = {s["id"]: s for s in C.SERVICII}


def esc(v) -> str:
    return html.escape(str(v), quote=True)


def data_ro(iso: str) -> str:
    z = dt.date.fromisoformat(iso)
    return f"{z.day} {LUNI[z.month - 1]} {z.year}"


def bani(v) -> str:
    if not v:
        return ""
    return f"{v / 1e6:.1f}".replace(".", ",").removesuffix(",0") + " mil. euro"


# --- apeluri ---------------------------------------------------------------

ASISTENTA = re.compile(r"asisten[țţt][ăa] tehnic|\bAT\b|sistemului de management|cod(uri(lor)?)? (de intervenție )?1[78]\d|fișelor de proiecte selectate|_cod \d|Acord de finanțare MIPE", re.I)
CINE = {
    "companii": re.compile(r"întreprinder|societ[ăa][țţt]i comerciale|angajator|patronal", re.I),
    "publice": re.compile(r"unit[ăa][țţt]i?(le)? administrativ|autorit[ăa][țţt]i publice locale|centrale sau locale|instituții publice|învățământ|școl|DGASPC|asistență social|penitenciar", re.I),
    "ong": re.compile(r"asocia[țţ]ii|funda[țţ]ii|neguvernamental|\bONG\b|servicii sociale privați", re.I),
}
DOAR_ADR = re.compile(r"^organism neguvernamental nonprofit[^;]*\(ADR\)$", re.I)


def apeluri_deschise(azi: dt.date, firma: dict) -> tuple[list[dict], str]:
    brut = json.loads(APELURI.read_text(encoding="utf-8"))
    corectate = firma.get("termene_corectate", {})
    rez = []
    for a in brut["calls"]:
        a = dict(a)
        # corecția contează numai cât timp calendarul oficial arată un termen mai vechi
        corectat = corectate.get(f"{a['program']}|{a['nr_apel']}", {}).get("end_date", "")
        if a.get("end_date") and corectat > a["end_date"]:
            a["end_date"] = corectat
        start, sfarsit = a.get("start_date"), a.get("end_date")
        cine = (a.get("beneficiari_eligibili") or "").strip()
        if a["stare_apel"] != "VALIDAT" or not start or not sfarsit:
            continue
        zile = (dt.date.fromisoformat(sfarsit) - azi).days
        # sub o săptămână nu se mai poate pregăti un dosar; peste un an sunt finanțări permanente ale statului
        if dt.date.fromisoformat(start) > azi or not 7 <= zile <= 365:
            continue
        if ASISTENTA.search(a["denumire_apel"]) or DOAR_ADR.match(cine):
            continue
        a["pentru"] = [k for k, r in CINE.items() if r.search(cine)]
        if not a["pentru"]:
            continue
        rez.append(a)
    rez.sort(key=lambda a: (a["end_date"], a["denumire_apel"]))
    return rez, brut["generatedAt"]


def program_scurt(p: str) -> str:
    return re.sub(r"\s*\(fost.*\)", "", re.sub(r"^Program (pentru )?", "", p)).strip()


def nume_apel(a: dict) -> str:
    """Titlul fără codul intern din față (PRNV/2026/114/1 - ...), dacă rămâne ceva de citit."""
    nume = re.sub(r"\s+", " ", a["denumire_apel"]).strip(" ”\"")
    return re.sub(r"^PR ?[A-Z]*[/\d.A-Z ]*\d/? *[-–/]? *(?=[A-ZĂÂÎȘȚ][a-zăâîșț])", "", nume)


def rand_apel(a: dict) -> str:
    nume = nume_apel(a)
    meta = " ".join(f"<span>{esc(x)}</span>" for x in (program_scurt(a["program"]), bani(a.get("buget_total_euro"))) if x)
    ref = esc(f"{program_scurt(a['program'])}, apel {a['nr_apel']}")
    return f"""<li class="apel" data-sfarsit="{a['end_date']}" data-pentru="{' '.join(a['pentru'])}">
<div class="apel-termen"><span>până la</span><b>{data_ro(a['end_date'])}</b></div>
<div class="apel-text"><h3><a href="{esc(a['url'])}">{esc(nume)}</a></h3><p class="meta">{meta}</p></div>
<a class="buton mic" href="/contact/?serviciu=eligibilitate&amp;apel={esc(a['nr_apel'])}" data-apel="{ref}" aria-label="Verifică dacă te încadrezi: {esc(nume)}">Verifică dacă te încadrezi</a>
</li>"""


# --- pagină ----------------------------------------------------------------

NAV = [("/servicii/", "Servicii"), ("/finantari/", "Apeluri deschise"), ("/proiecte/", "Experiență"), ("/despre/", "Despre noi")]


def contact_direct(f: dict) -> str:
    parti = [f'<a href="mailto:{f["email"]}">{f["email"]}</a>']
    if f["telefon"]:
        parti.insert(0, f'<a href="tel:{re.sub(r"[^+0-9]", "", f["telefon"])}">{esc(f["telefon"])}</a>')
    if f["whatsapp"]:
        parti.append(f'<a href="https://wa.me/{re.sub(r"[^0-9]", "", f["whatsapp"])}">WhatsApp</a>')
    return "".join(f"<li>{p}</li>" for p in parti)


@functools.cache
def fisier(nume: str) -> str:
    """Adresa se schimbă odată cu fișierul, ca browserul să nu pună stilul vechi, din memorie, pe pagina nouă."""
    return f"/{nume}?v={hashlib.sha256((AICI / 'static' / nume).read_bytes()).hexdigest()[:10]}"


def pagina(f: dict, cale: str, titlu: str, descriere: str, corp: str, index: bool = True) -> str:
    nav = "".join(f'<a href="{h}"{" aria-current=page" if cale == h else ""}>{t}</a>' for h, t in NAV)
    servicii = "".join(f'<li><a href="{s["cale"]}">{s["nume"]}</a></li>' for s in C.SERVICII)
    publicuri = "".join(f'<li><a href="{p["cale"]}">{p["nume"]}</a></li>' for p in C.PUBLICURI)
    sediu = f'<br>{esc(f["sediu"])}' if f["sediu"] else f'<br>Județul {esc(f["judet"])}'
    org = {"@context": "https://schema.org", "@type": "ProfessionalService", "name": f["nume"], "legalName": f["denumire_legala"],
           "url": ORIGINE + "/", "email": f["email"], "taxID": f["cui"], "foundingDate": str(f["an_infiintare"]),
           "areaServed": "RO", "address": {"@type": "PostalAddress", "addressRegion": f["judet"], "addressCountry": "RO"}}
    if f["telefon"]:
        org["telephone"] = f["telefon"]
    return f"""<!doctype html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; img-src 'self' data:; form-action 'self' mailto:; base-uri 'self'">
<meta name="referrer" content="strict-origin-when-cross-origin">
<title>{esc(titlu)}</title>
<meta name="description" content="{esc(descriere)}">
<meta name="robots" content="{'index,follow' if index else 'noindex'}">
<link rel="canonical" href="{ORIGINE}{cale}">
<meta property="og:type" content="website"><meta property="og:locale" content="ro_RO"><meta property="og:site_name" content="Euroconsult">
<meta property="og:title" content="{esc(titlu)}"><meta property="og:description" content="{esc(descriere)}">
<meta property="og:url" content="{ORIGINE}{cale}"><meta property="og:image" content="{ORIGINE}{fisier('og.png')}">
<link rel="icon" href="{fisier('favicon.svg')}" type="image/svg+xml">
<link rel="preload" href="/fonts/archivo-latin-wdth-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{fisier('site.css')}">
<script defer src="{fisier('site.js')}"></script>
<script type="application/ld+json">{json.dumps(org, ensure_ascii=False)}</script>
</head>
<body>
<a class="sari" href="#continut">Sari la conținut</a>
<header class="sus"><div class="lat">
<a class="logo" href="/">{SIGLA}</a>
<nav aria-label="Principal">{nav}</nav>
<a class="buton" href="/contact/">Cere ofertă</a>
</div></header>
<main id="continut">{corp}</main>
<footer class="jos"><div class="lat">
<div><p class="logo">{SIGLA}</p><p>{esc(f['denumire_legala'])}<br>CUI {f['cui']}, {f['reg_com']}{sediu}</p></div>
<div><h2>Servicii</h2><ul>{servicii}</ul></div>
<div><h2>Pentru</h2><ul>{publicuri}</ul></div>
<div><h2>Contact</h2><ul>{contact_direct(f)}<li><a href="/termeni/">Termeni</a></li><li><a href="/confidentialitate/">Confidențialitate</a></li></ul></div>
</div></footer>
</body>
</html>
"""


def lista(xs, clasa="") -> str:
    return f'<ul class="{clasa}">' + "".join(f"<li>{esc(x[0].upper() + x[1:])}</li>" for x in xs) + "</ul>"


def pret(f: dict, sid: str) -> str:
    p = f["preturi"].get(sid)
    return f'<p class="pret"><b>{esc(p)}</b></p>' if p else '<p class="pret"><b>Preț în oferta scrisă,</b> înainte să semnezi.</p>'


SIGLA = '<svg width="36" height="36" viewBox="5 5 22 22" aria-hidden="true"><path fill="currentColor" d="M6 7.5A1.5 1.5 0 0 1 7.5 6H14l2.5 3H26v4.5H13v2h10v4H13v2h13V26H7.5A1.5 1.5 0 0 1 6 24.5z"/></svg><span>EURO<span class="subtire">consult</span></span>'


def dosar(f: dict) -> str:
    taburi, foi = "", ""
    for i, s in enumerate(C.SERVICII):
        taburi += f'<button type="button" role="tab" id="tab-{s["id"]}" aria-controls="foaie-{s["id"]}" aria-selected="{str(i == 0).lower()}"{"" if i == 0 else " tabindex=-1"}>{s["etapa"]}</button>'
        foi += f"""<section class="foaie" role="tabpanel" id="foaie-{s['id']}" aria-labelledby="tab-{s['id']}">
<div class="foaie-cap"><h2>{s['nume']}</h2><p>{s['scurt']}</p>{pret(f, s['id'])}
<p class="actiuni"><a class="buton" href="/contact/?serviciu={s['id']}">{s['cere']}</a> <a href="{s['cale']}">Vezi cum lucrăm</a></p></div>
<div><h3>Primești</h3>{lista(s['primesti'], 'bife')}</div>
<div><h3>Ne trimiți</h3>{lista(s['trimiti'])}</div>
</section>"""
    return f'<div class="dosar"><div class="taburi" role="tablist" aria-label="Unde ești acum cu proiectul?">{taburi}</div>{foi}</div>'


def bloc_apeluri(alese: list[dict], verificat: str) -> str:
    return f'<ol class="apeluri">{"".join(rand_apel(a) for a in alese)}</ol><p class="nota">Sursa: calendarul Ministerului Fondurilor Europene, citit la {data_ro(verificat)}. Termenele se pot schimba, de aceea le confirmăm în ghid înainte de ofertă.</p>'


def alege_pentru_vitrina(apeluri: list[dict], azi: dt.date, publicuri=("companii", "publice", "ong"), fiecare: int = 2) -> list[dict]:
    """Câteva apeluri din fiecare fel, cu timp de pregătire și buget mare, fără variante ale aceluiași apel."""
    alese, vazute = [], set()

    def bun(a):
        litere = [c for c in a["denumire_apel"] if c.isalpha()]
        return ((dt.date.fromisoformat(a["end_date"]) - azi).days >= 21
                and re.search(r"[a-zăâîșț]{4,} [a-zăâîșț]", a["denumire_apel"])
                and sum(c.isupper() for c in litere) < len(litere) / 2)

    ordine = sorted(filter(bun, apeluri), key=lambda a: (not a.get("prioritar"), -(a.get("buget_total_euro") or 0)))
    for public in publicuri:
        n = 0
        # ONG-urile depun mai ales pe programele sociale și de educație; restul listei vine după
        for a in sorted(ordine, key=lambda a: public == "ong" and not re.search("Incluziune|Educație", a["program"])):
            titlu = re.split(r" [-–] | regiun", nume_apel(a).lower())[0][:40]
            if public in a["pentru"] and titlu not in vazute and n < fiecare:
                vazute.add(titlu)
                alese.append(a)
                n += 1
    return sorted(alese, key=lambda a: a["end_date"])


def formular(f: dict) -> str:
    etape = "".join(f'<label class="alege"><input type="radio" name="serviciu" value="{s["id"]}" data-nume="{esc(s["nume"])}" required><span>{s["etapa"]}</span></label>' for s in C.SERVICII)
    wa = '<button class="buton contur" type="button" data-canal="whatsapp">Trimite pe WhatsApp</button>' if f["whatsapp"] else ""
    nr = re.sub(r"[^0-9]", "", f["whatsapp"] or "")
    return f"""<form class="cerere" id="cerere" data-email="{f['email']}" data-whatsapp="{nr}">
<fieldset><legend>Unde ești acum?</legend><div class="alegeri">{etape}</div></fieldset>
<div class="doua">
<label>Numele tău<input name="nume" autocomplete="name" required maxlength="120"></label>
<label>Organizația<input name="organizatie" autocomplete="organization" required maxlength="160"></label>
<label>Tipul organizației<select name="tip"><option>Companie</option><option>Primărie sau altă instituție publică</option><option>Școală sau liceu</option><option>ONG</option><option>Altceva</option></select></label>
<label>Telefon, ca să te sunăm<input name="telefon" type="tel" autocomplete="tel" maxlength="30"></label>
</div>
<label>Apelul de finanțare, dacă îl știi<input name="apel" maxlength="200"></label>
<label>Ce vrei să faci sau ce s-a întâmplat<textarea name="mesaj" rows="5" required maxlength="1500"></textarea></label>
<div class="actiuni"><button class="buton" type="submit">Deschide emailul gata scris</button>{wa}<button class="legatura" type="button" data-canal="copiere">Copiază textul</button></div>
<p class="stare" role="status"></p>
<p class="nota">Site-ul nu păstrează ce scrii aici. Mesajul pleacă din adresa ta de email, către {f['email']}. <a href="/confidentialitate/">Cum folosim datele</a></p>
<noscript><p>Scrie-ne direct la <a href="mailto:{f['email']}">{f['email']}</a>.</p></noscript>
</form>"""


def inchidere(titlu="Spune-ne unde ești cu proiectul", sid="") -> str:
    q = f"?serviciu={sid}" if sid else ""
    return f'<section class="final"><div class="lat"><h2>{titlu}</h2><p>Primești în scris ce livrăm, până când și cât costă.</p><a class="buton" href="/contact/{q}">Cere ofertă</a></div></section>'


def pasi_html(pasi) -> str:
    return '<ol class="pasi">' + "".join(f"<li><h3>{a}</h3><p>{b}</p></li>" for a, b in pasi) + "</ol>"


def poza(p: dict) -> str:
    if not p["poza"]:
        return ""
    return f'<img class="poza" src="{fisier(p["poza"])}" width="800" height="1000" loading="lazy" alt="{esc(p["nume"])}">'


def citat(text: str) -> str:
    """„le-am” rămâne pe același rând."""
    return re.sub(r"\w+-\w+", r'<span class="legat">\g<0></span>', esc(text))


def om(p: dict) -> str:
    fapte = "".join(f"<dt>{esc(a)}</dt><dd>{esc(b)}</dd>" for a, b in p["fapte"])
    return f"""<article class="lat bloc om"><div class="om-vorba">{poza(p)}<blockquote><p>{citat(p['citat'])}</p></blockquote></div>
<div><h2>{esc(p['nume'])}</h2><p class="etapa">{esc(p['rol'])}</p><p>{esc(p['text'])}</p><dl class="date">{fapte}</dl><p><a href="{p['sursa'][1]}">{esc(p['sursa'][0])}</a></p></div></article>"""


def oameni_scurt() -> str:
    return '<ul class="oameni">' + "".join(f'<li>{poza(p)}<figure><blockquote><p>{citat(p["citat_scurt"])}</p></blockquote><figcaption><a href="/despre/">{esc(p["nume"])}</a>, {esc(p["rol"][0].lower() + p["rol"][1:])}</figcaption></figure></li>' for p in C.ECHIPA) + "</ul>"


# --- pagini ----------------------------------------------------------------

def acasa(f, apeluri, verificat, azi):
    faq = "".join(f"<details><summary>{q}</summary><p>{a}</p></details>" for q, a in C.INTREBARI)
    semne = "".join(f"<li><h3>{a}</h3><p>{b}</p></li>" for a, b in C.SEMNE)
    proiecte = "".join(f'<li><h3>{p["titlu"]}</h3><p>{p["scurt"]}</p></li>' for p in C.REZULTATE)
    return f"""<section class="erou"><div class="lat">
<div class="erou-sus"><div><h1>Scriem proiecte cu finanțare europeană și le ducem până la ultima rambursare</h1>
<p class="lead">Pentru companii, instituții publice și ONG-uri. Alege unde ești acum și vezi ce primești.</p></div>
<img src="{fisier('dosar.svg')}" width="528" height="376" alt="Un dosar deschis din care se ridică un atelier, o școală și o casă, cu munții în spate"></div>
{dosar(f)}
</div></section>
<section class="lat bloc"><div class="cap"><h2>Apeluri la care poți depune acum</h2><p>{len(apeluri)} apeluri deschise pentru companii, instituții publice și ONG-uri. <a href="/finantari/">Vezi-le pe toate</a></p></div>
{bloc_apeluri(alege_pentru_vitrina(apeluri, azi), verificat)}</section>
<section class="fond"><div class="lat bloc"><h2>Cum începem</h2>{pasi_html(C.PASI_COLABORARE)}</div></section>
<section class="lat bloc coloane"><div><h2>Din {f['an_infiintare']}, în județul {f['judet']}</h2><p>Oamenii din echipă au condus proiecte europene de antreprenoriat, formare profesională și competențe digitale. Iată trei dintre ele.</p><p><a href="/proiecte/">Vezi toate proiectele</a> și <a href="/despre/">cine suntem</a></p></div><ul class="simple">{proiecte}</ul></section>
<section class="lat oameni-bloc"><h2>Cu cine lucrezi</h2>{oameni_scurt()}</section>
<section class="fond"><div class="lat bloc coloane"><div><h2>Patru semne că trebuie să te oprești</h2><p>Valabile pentru orice consultant, inclusiv pentru noi.</p></div><ul class="simple">{semne}</ul></div></section>
<section class="lat bloc coloane"><h2>Întrebări frecvente</h2><div class="faq">{faq}</div></section>
{inchidere()}"""


def pagina_serviciu(f, s):
    parti = ""
    if s.get("parti"):
        parti = '<section class="lat bloc coloane"><div><h2>Poți lua numai o parte</h2><p>Dacă echipa ta acoperă restul, contractezi doar ce îți lipsește.</p></div><ul class="simple">' + "".join(f'<li id="{i}"><h3>{a}</h3><p>{b}</p></li>' for i, a, b in s["parti"]) + "</ul></section>"
    pasi = '<ol class="pasi">' + "".join(f"<li><p>{p}</p></li>" for p in s["pasi"]) + "</ol>"
    return f"""<section class="erou scurt"><div class="lat"><h1>{s['nume']}</h1><p class="lead">{s['lung']}</p>{pret(f, s['id'])}<p class="actiuni"><a class="buton" href="/contact/?serviciu={s['id']}">{s['cere']}</a></p></div></section>
<section class="lat bloc trei"><div><h2>Primești</h2>{lista(s['primesti'], 'bife')}</div><div><h2>Ne trimiți</h2>{lista(s['trimiti'])}</div><div><h2>Bine de știut</h2>{lista(s['limite'])}</div></section>
<section class="fond"><div class="lat bloc"><h2>Cum lucrăm</h2>{pasi}</div></section>
{parti}{inchidere(sid=s['id'])}"""


def pagina_servicii(f):
    rand = "".join(f"""<li><div><p class="etapa">{s['etapa']}</p><h2><a href="{s['cale']}">{s['nume']}</a></h2><p>{s['scurt']}</p></div>{lista(s['primesti'][:3], 'bife')}<div>{pret(f, s['id'])}<a class="buton" href="/contact/?serviciu={s['id']}">{s['cere']}</a></div></li>""" for s in C.SERVICII)
    return f'<section class="erou scurt"><div class="lat"><h1>Patru servicii, după stadiul proiectului</h1><p class="lead">Le poți lua pe rând. Verificarea eligibilității nu te obligă să continui cu scrierea.</p></div></section><section class="lat bloc"><ul class="raft">{rand}</ul></section>{inchidere()}'


def pagina_public(f, p, apeluri, verificat, azi):
    ale_lor = [a for a in apeluri if p["id"] in a["pentru"]]
    sit = "".join(f'<li><h3>{t}</h3><p>{SERVICIU[s]["scurt"]}</p><p><a href="{SERVICIU[s]["cale"]}">{SERVICIU[s]["nume"]}</a></p></li>' for t, s in p["situatii"])
    ap = ""
    if ale_lor:
        ap = f'<section class="fond"><div class="lat bloc"><div class="cap"><h2>Apeluri deschise pentru tine</h2><p>Selecție după beneficiarii din calendarul oficial. <a href="/finantari/#{p["id"]}">Vezi toate cele {len(ale_lor)}</a></p></div>{bloc_apeluri(alege_pentru_vitrina(ale_lor, azi, (p['id'],), 5), verificat)}</div></section>'
    return f"""<section class="erou scurt"><div class="lat"><h1>{p['titlu']}</h1><p class="lead">{p['lead']}</p><p class="actiuni"><a class="buton" href="/contact/?serviciu=eligibilitate">Cere verificarea eligibilității</a></p></div></section>
<section class="lat bloc coloane"><h2>Cu ce te ajutăm</h2><ul class="simple">{sit}</ul></section>{ap}{inchidere()}"""


def pagina_apeluri(apeluri, verificat):
    fil = "".join(f'<button type="button" data-filtru="{k}" aria-pressed="{str(k == "").lower()}">{t}</button>' for k, t in [("", "Toate")] + [(p["id"], p["nume"]) for p in C.PUBLICURI])
    return f"""<section class="erou scurt"><div class="lat"><h1>Apeluri deschise acum</h1><p class="lead">Alege apelul și îți spunem dacă organizația ta îndeplinește condițiile. Am lăsat deoparte apelurile rezervate ministerelor și agențiilor.</p></div></section>
<section class="lat bloc"><div class="filtre" role="group" aria-label="Arată apelurile pentru">{fil}</div><p class="numar" role="status"></p>{bloc_apeluri(apeluri, verificat)}
<p>Pentru apelurile anunțate, dar nelansate încă, vezi <a href="https://partener.eu/calendar-apeluri/">calendarul complet pe partener.eu</a>.</p></section>{inchidere("Nu găsești apelul potrivit?", "eligibilitate")}"""


def pagina_proiecte(f):
    rezultate = "".join(f'<li><h3>{esc(p["titlu"])}</h3><p>{esc(p["rezultat"])}</p><dl><dt>Rolul echipei</dt><dd>{esc(p["rol"])}</dd><dt>Organizația</dt><dd>{esc(p["unde"])}, {p["ani"]}</dd><dt>Cod proiect</dt><dd>{esc(p["cod"])}</dd></dl></li>' for p in C.REZULTATE)
    partener = "".join(f'<li><h3>{esc(p["titlu"])}</h3><p>{esc(p["text"])}</p><p class="meta">{esc(p["cod"])}</p></li>' for p in C.PARTENER)
    registru = "".join(
        f'<h3>{esc(t)}</h3><table class="registru"><thead><tr><th scope="col">Proiect</th><th scope="col">Organizația</th><th scope="col">Rolul echipei</th></tr></thead><tbody>'
        + "".join(f'<tr><th scope="row">{esc(n)}<span class="meta">{esc(c)}</span></th><td>{esc(o)}</td><td>{esc(r)}</td></tr>' for n, c, o, r in randuri)
        + "</tbody></table>" for t, randuri in C.REGISTRU)
    admise = "".join(f'<li>{esc(n)} <span class="meta">SMIS {c}</span></li>' for n, c in C.ADMISE)
    return f"""<section class="erou scurt"><div class="lat"><h1>Proiecte la care a lucrat echipa noastră</h1><p class="lead">Le-am scris și le-am depus pe toate. În cele mai multe, oamenii din Euroconsult au fost angajați de organizația care a derulat proiectul. În două, firma a fost partener.</p></div></section>
<section class="lat bloc"><h2>Ce a rămas după proiect</h2><ul class="fise">{rezultate}</ul></section>
<section class="fond"><div class="lat bloc coloane"><h2>Euroconsult ca partener</h2><ul class="simple">{partener}</ul></div></section>
<section class="lat bloc"><h2>Celelalte proiecte</h2>{registru}</section>
<section class="fond"><div class="lat bloc coloane"><div><h2>Admise la evaluare</h2><p>Au trecut de evaluarea tehnică și financiară, dar nu aveau contract semnat în noiembrie 2026.</p></div><ul class="simple">{admise}</ul></div></section>{inchidere()}"""


def pagina_despre(f):
    prim, *restul = C.ECHIPA
    ech = om(prim) + "".join(f'<div class="fond">{om(p)}</div>' for p in restul)
    sediu = f'<dt>Adresă</dt><dd>{esc(f["sediu"])}</dd>' if f["sediu"] else f'<dt>Județ</dt><dd>{f["judet"]}</dd>'
    return f"""<section class="erou scurt"><div class="lat"><h1>Firmă de consultanță din Vâlcea, din {f['an_infiintare']}</h1><p class="lead">Doi oameni care au scris și au condus proiecte europene. Cu ei vorbești direct.</p></div></section>
{ech}
<section><div class="lat bloc coloane"><h2>Datele firmei</h2><dl class="date"><dt>Denumire</dt><dd>{f['denumire_legala']}</dd><dt>CUI</dt><dd>{f['cui']}</dd><dt>Registrul Comerțului</dt><dd>{f['reg_com']}</dd>{sediu}<dt>Activitate</dt><dd>Consultanță pentru afaceri și management</dd></dl></div></section>
<section class="fond"><div class="lat bloc coloane"><h2>Apelurile de finanțare</h2><p>Lista de pe eucons.ro vine de pe <a href="https://partener.eu/">partener.eu</a>, unde calendarul oficial este verificat zilnic.</p></div></section>{inchidere()}"""


def pagina_contact(f):
    return f"""<section class="erou scurt"><div class="lat"><h1>Cere ofertă</h1><p class="lead">Câteva rânduri sunt de ajuns. Nu trimite acum acte de identitate, parole sau date bancare.</p></div></section>
<section class="lat bloc contact"><div>{formular(f)}</div><aside><h2>Sau direct</h2><ul>{contact_direct(f)}</ul><h2>Ce urmează</h2>{pasi_html(C.PASI_COLABORARE[1:])}</aside></section>"""


def text_juridic(titlu, sectiuni):
    return f'<section class="erou scurt"><div class="lat"><h1>{titlu}</h1></div></section><section class="lat bloc juridic">' + "".join(f"<h2>{a}</h2><p>{b}</p>" for a, b in sectiuni) + "</section>"


def pagina_termeni(f):
    return text_juridic("Termeni de utilizare", [
        ("Cine administrează site-ul", f"{f['denumire_legala']}, CUI {f['cui']}, {f['reg_com']}. Ne poți scrie la {f['email']}."),
        ("Ce este site-ul", "Prezentarea serviciilor noastre și a unor apeluri de finanțare. Nimic de aici nu garantează eligibilitatea, punctajul sau obținerea finanțării."),
        ("Cererea de ofertă nu este contract", "Obligațiile apar numai după semnarea unui contract, în care sunt scrise livrabilele, termenele și prețul."),
        ("Apelurile de finanțare", "Lista vine din calendarul Ministerului Fondurilor Europene și se poate schimba. Înainte de o decizie, consultă ghidul oficial al apelului."),
        ("Legături către alte site-uri", "Trimitem către surse oficiale și către partener.eu. Nu răspundem de conținutul site-urilor terților."),
    ])


def pagina_confidentialitate(f):
    return text_juridic("Confidențialitate", [
        ("Cine răspunde de date", f"{f['denumire_legala']}, CUI {f['cui']}, {f['email']}."),
        ("Ce colectează site-ul", "Nimic din ce scrii în formular. Formularul pregătește un text pe dispozitivul tău, iar tu alegi dacă îl trimiți. Nu folosim cookie-uri și nici instrumente de analiză a traficului. Site-ul este găzduit de GitHub Pages, care poate înregistra adresa IP a vizitatorilor, din motive de securitate."),
        ("Ce facem cu mesajul tău", "Dacă ne scrii, folosim numele, datele de contact și descrierea proiectului ca să îți răspundem și să pregătim oferta, la cererea ta. Mesajele primite pe email sunt copiate într-un spațiu privat găzduit de GitHub, iar la citirea lor și la pregătirea răspunsurilor folosim Claude, asistentul companiei Anthropic. Nu te abonăm la nimic."),
        ("Cât păstrăm", "Cererile care nu devin contract se șterg după cel mult 180 de zile de la ultima discuție. Pentru contracte se aplică termenele legale de păstrare."),
        ("Drepturile tale", f"Poți cere acces, corectare, ștergere, restricționare sau portabilitate și te poți opune prelucrării, la {f['email']}. Te poți adresa și Autorității Naționale de Supraveghere a Prelucrării Datelor cu Caracter Personal, la dataprotection.ro."),
    ])


# --- construcție -----------------------------------------------------------

def construieste(tinta: Path, azi: dt.date) -> dict:
    f = json.loads((AICI / "firma.json").read_text(encoding="utf-8"))
    apeluri, verificat = apeluri_deschise(azi, f)
    pagini = {
        "/": ("Euroconsult: consultanță pentru proiecte cu fonduri europene", "Verificarea eligibilității, scrierea proiectului, implementare și rambursări, pentru companii, instituții publice și ONG-uri.", acasa(f, apeluri, verificat, azi)),
        "/servicii/": ("Servicii de consultanță pentru fonduri europene | Euroconsult", "Verificarea eligibilității, scrierea și depunerea proiectului, implementarea și deblocarea proiectelor cu probleme.", pagina_servicii(f)),
        "/finantari/": ("Apeluri de finanțare europeană deschise acum | Euroconsult", f"{len(apeluri)} apeluri deschise pentru companii, instituții publice și ONG-uri, din calendarul oficial.", pagina_apeluri(apeluri, verificat)),
        "/proiecte/": ("Proiecte europene în care am lucrat | Euroconsult", "Proiecte de antreprenoriat, formare profesională și servicii sociale la care a lucrat echipa Euroconsult.", pagina_proiecte(f)),
        "/despre/": ("Despre Euroconsult, consultanță din Vâlcea", "Cine sunt oamenii din Euroconsult și datele firmei.", pagina_despre(f)),
        "/contact/": ("Cere ofertă | Euroconsult", "Spune-ne unde ești cu proiectul și primești o ofertă scrisă.", pagina_contact(f)),
        "/termeni/": ("Termeni de utilizare | Euroconsult", "Condițiile de utilizare a site-ului eucons.ro.", pagina_termeni(f)),
        "/confidentialitate/": ("Confidențialitate | Euroconsult", "Ce date folosim când ne scrii și cât le păstrăm.", pagina_confidentialitate(f)),
    }
    for s in C.SERVICII:
        pagini[s["cale"]] = (f"{s['nume']} pentru fonduri europene | Euroconsult", s["scurt"], pagina_serviciu(f, s))
    for p in C.PUBLICURI:
        pagini[p["cale"]] = (f"{p['titlu']} | Euroconsult", p["lead"], pagina_public(f, p, apeluri, verificat, azi))

    if tinta.exists():
        shutil.rmtree(tinta)
    shutil.copytree(AICI / "static", tinta)

    def scrie(cale, text):
        fis = tinta / cale.strip("/") / "index.html"
        fis.parent.mkdir(parents=True, exist_ok=True)
        fis.write_text(text, encoding="utf-8")

    for cale, (titlu, desc, corp) in pagini.items():
        scrie(cale, pagina(f, cale, titlu, desc, corp))
    for veche, noua in C.REDIRECTIONARI.items():
        scrie(veche, f'<!doctype html><html lang="ro"><meta charset="utf-8"><title>Pagina s-a mutat</title><link rel="canonical" href="{ORIGINE}{noua.split("#")[0]}"><meta http-equiv="refresh" content="0;url={noua}"><p><a href="{noua}">Pagina s-a mutat aici</a></p></html>\n')
    (tinta / "404.html").write_text(pagina(f, "/404.html", "Pagina nu există | Euroconsult", "Pagina căutată nu există.", '<section class="erou scurt"><div class="lat"><h1>Pagina nu există</h1><p class="lead">Vezi <a href="/servicii/">serviciile</a> sau <a href="/finantari/">apelurile deschise</a>.</p></div></section>', index=False), encoding="utf-8")
    (tinta / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{ORIGINE}{c}</loc></url>" for c in pagini) + "</urlset>\n", encoding="utf-8")
    (tinta / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {ORIGINE}/sitemap.xml\n", encoding="utf-8")
    return {"pagini": len(pagini), "redirectionari": len(C.REDIRECTIONARI), "apeluri": len(apeluri), "date_din": verificat}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", required=True, type=Path)
    ap.add_argument("--azi", type=dt.date.fromisoformat, default=dt.date.today())
    a = ap.parse_args()
    print(json.dumps(construieste(a.target, a.azi), ensure_ascii=False))
