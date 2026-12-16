# Alerte MIPE

Colector zilnic pentru [calendarul de apeluri MFE](https://mfe.gov.ro/calendar-apeluri-de-proiecte/).
Înlocuiește crawl-ul cu Chromium (`partener-eu-mipe-ro-crawl-v3`), care rula în fiecare oră și bloca NAS-ul.

## Ce face

1. Descarcă o dată pe zi pagina calendarului (o cerere, ~1,5 MB). Pagina conține deja toate apelurile (peste 1.100) ca JSON.
2. Păstrează apelurile din programele urmărite (implicit PEO și PIDS; se schimbă prin `PROGRAME`).
3. Compară cu ziua anterioară și deschide un issue GitHub cu eticheta `alerta-mipe` doar dacă:
   - apare un apel nou;
   - se schimbă starea (de ex. `IN_EDITARE` → `VALIDAT`), data de deschidere sau închidere, bugetul sau denumirea;
   - un apel se deschide sau se închide în următoarele 7 zile (o singură dată).
4. Pentru apelurile din alertă caută linkul ghidului în API-ul WordPress al MFE.
5. Urcă instantaneul în `alerte-mipe/data/apeluri.json`, ca partener.eu sau Claude să-l poată citi.

GitHub îți trimite e-mail pentru fiecare issue nou, pentru că ești proprietarul repo-ului. Opțional, poți primi și notificare pe telefon prin [ntfy](https://ntfy.sh), cu `NTFY_TOPIC`.

Dacă pagina nu poate fi citită (Cloudflare, structură schimbată), primești un issue `eroare`, cel mult o dată la 3 zile. Dacă NAS-ul nu mai rulează deloc, workflow-ul `alerte-mipe-watchdog` deschide un issue după 48 de ore fără colectare.

## De ce pe NAS

mfe.gov.ro blochează IP-urile de cloud: un test pe runner-ele GitHub din 11.12.2026 a dat „Network is unreachable” pentru toate cererile. Scriptul rulează 10–30 de secunde pe zi, cu sub 50 MB RAM, fără browser și fără runner GitHub.

## Instalare pe Synology (Container Manager)

1. Creează un token GitHub fine-grained: repo `civora`, permisiuni **Contents: Read and write** și **Issues: Read and write**, expirare 1 an.
2. Pe NAS, creează folderul `/volume1/docker/alerte-mipe/` și pune în el `mipe_alerte.py`.
3. În Container Manager, descarcă imaginea `python:3.12-alpine`.
4. În DSM, deschide **Control Panel → Task Scheduler → Create → Scheduled Task → User-defined script**. Rulează ca utilizator `root`, zilnic la 07:00, cu scriptul:

```sh
docker run --rm --memory=128m --cpus=0.5 \
  -e GH_TOKEN='TOKENUL_TAU' \
  -e STATE_DIR=/app/state \
  -v /volume1/docker/alerte-mipe:/app \
  python:3.12-alpine python /app/mipe_alerte.py
```

5. Apasă **Run** o dată, ca să testezi. Prima rulare deschide un issue cu apelurile deschise și cele programate. Apoi primești alerte doar la schimbări.

Fără Docker: dacă DSM are `python3` (versiunea 3.8 sau mai nouă), sarcina poate rula direct `GH_TOKEN=... STATE_DIR=/volume1/docker/alerte-mipe/state python3 /volume1/docker/alerte-mipe/mipe_alerte.py`.

## Test local

```sh
DRY_RUN=1 python3 mipe_alerte.py          # citește pagina reală, nu publică nimic
DRY_RUN=1 SOURCE_FILE=pagina.html python3 mipe_alerte.py
```

## Comunicate Fondul pentru Modernizare (MTI)

Schemele FM (e-DRIVE, e-MOVE RO, vehicule cu emisii zero) nu apar în calendarul MFE.
La fiecare rulare, colectorul citește și lista de comunicate FM de pe mt.ro și deschide
un issue (etichete `alerta-mipe`, `fm-mti`) pentru comunicatele noi. Titlul primește
`[PRIORITAR]` când comunicatul se potrivește cu `MTI_PRIORITATE`
(implicit: e-DRIVE, e-MOVE, emisii zero, vehicul, autocar, autobuz, flotă).
Prima rulare doar memorează lista. O eroare la mt.ro nu oprește alertele MFE.

## Site-ul partener.eu (site_nou.py)

Când există `alerte-mipe/PUBLICA_SITE_NOU` pe main, colectorul generează zilnic tot site-ul
(acasă cu filtre, calendar, fișe de apel, Fondul pentru Modernizare, noutăți, 404, sitemap)
și îl publică într-un singur commit în `partener-eu/web`. Fișele apelurilor închise se șterg.
`site_nou.py` e adus de pe main la fiecare rulare (`SITE_NOU_URL`), așa că sarcina de pe NAS
nu trebuie modificată. Previzualizare locală: `SITE_OUT=/tmp/site DRY_RUN=1 python3 mipe_alerte.py`.

## Facebook „Partener European” (automat)

- `site_nou.py` publică zilnic și `partener-eu/web/data/apeluri.json` (apelurile deschise și programate).
- `.github/workflows/partener-eu-facebook.yml` rulează dimineața după commitul de date al NAS-ului (luni–sâmbătă) și seara după task-ul NAS `partener-eu-seara` (`nas_seara.sh`, luni–vineri 19:20), și pornește `social_fb.py`:
  - alege cel mult 2 subiecte pe zi: apeluri care se închid în 1–7 zile, apeluri validate care se deschid în 3 zile și apeluri noi;
  - scrie textele din șabloane fixe, fără AI, cu link spre fișa apelului;
  - lunea randează un reel de ~20 s (Chromium + ffmpeg, pe GitHub, nu pe NAS).
- **Implicit doar propune:** deschide un issue cu eticheta `fb-propunere`, iar reelul apare ca artefact al rulării.
- **Publicarea automată** pornește doar dacă există `alerte-mipe/PUBLICA_FACEBOOK` și secretele `FB_PAGE_ID` și `FB_PAGE_TOKEN`.
- **Siguranțe:**
  - nimic nu se postează de două ori (`alerte-mipe/social/state.json`);
  - dacă datele sunt mai vechi de 2 zile, nu se postează nimic și se deschide un issue;
  - orice eroare deschide un issue.
