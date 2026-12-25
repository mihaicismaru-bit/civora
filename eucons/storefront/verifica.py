#!/usr/bin/env python3
"""Verifică site-ul construit înainte de publicare: python eucons/storefront/verifica.py _site"""
from __future__ import annotations

import datetime as dt
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

rad = Path(sys.argv[1])
erori: list[str] = []


class P(HTMLParser):
    def __init__(self):
        super().__init__()
        self.legaturi, self.iduri, self.h1, self.sfarsituri = [], set(), 0, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.h1 += tag == "h1"
        if a.get("id") in self.iduri:
            erori.append(f"id dublu: {a['id']}")
        if a.get("id"):
            self.iduri.add(a["id"])
        self.legaturi += [a[k] for k in ("href", "src") if a.get(k)]
        if "data-sfarsit" in a:
            self.sfarsituri.append(a["data-sfarsit"])


pagini = {}
for fis in rad.rglob("*.html"):
    p = P()
    text = fis.read_text(encoding="utf-8")
    p.feed(text)
    cale = "/" + str(fis.relative_to(rad)).removesuffix("index.html")
    pagini[cale] = p
    if "http-equiv=\"refresh\"" not in text and p.h1 != 1:
        erori.append(f"{cale}: {p.h1} titluri h1")
    if re.search(r">None<|\bnull\b|undefined|TODO|lorem", text):
        erori.append(f"{cale}: text de umplutură")

for cale, p in pagini.items():
    for leg in p.legaturi:
        u = urlsplit(leg)
        if u.scheme or u.netloc:
            continue
        tinta = u.path or cale
        if not (tinta in pagini or (rad / tinta.lstrip("/")).is_file()):
            erori.append(f"{cale}: legătură ruptă {leg}")
        elif cale != "/finantari/" and u.fragment and tinta != "/finantari/" and u.fragment not in pagini[tinta].iduri:
            erori.append(f"{cale}: ancoră lipsă {leg}")

for fis in rad.rglob("*.html"):
    if re.search(r'(?:href|src)="/[\w-]+\.(?:css|js|svg|jpg)"', fis.read_text(encoding="utf-8")):
        erori.append(f"{fis.name}: fișier static fără versiune în adresă")

azi = dt.date.today().isoformat()
if any(s < azi for p in pagini.values() for s in p.sfarsituri):
    erori.append("apel expirat în listă")
if len(pagini["/finantari/"].sfarsituri) < 3:
    erori.append("sub 3 apeluri: datele din partener-eu par stricate")
if "mailto:" not in (rad / "contact/index.html").read_text(encoding="utf-8"):
    erori.append("contact fără email")

print("\n".join(erori) or f"OK: {len(pagini)} pagini")
sys.exit(bool(erori))
