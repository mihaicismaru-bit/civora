# eucons.ro, magazinul de servicii

Site static. Se construiește fără dependențe:

    python eucons/storefront/build.py --target _site
    python eucons/storefront/verifica.py _site

| Fișier | Ce conține |
|---|---|
| `firma.json` | contact, prețuri, referințe, termene de apel corectate. `null` = nu apare pe site |
| `continut.py` | serviciile, întrebările, echipa, proiectele, redirecționările de la adresele vechi |
| `build.py` | paginile și alegerea apelurilor |
| `static/` | CSS, JavaScript, fontul Archivo (licență OFL) |

Apelurile vin din `partener-eu/web/data/apeluri.json`. Sunt lăsate deoparte asistența tehnică, apelurile fără beneficiari potriviți și cele care se închid în mai puțin de 7 zile.

Publicarea se face din repo-ul `eucons-ro`, zilnic și la cerere (workflow „EUCONS Production Deploy”).

Formularul nu trimite date către un server: pregătește un email către adresa din `firma.json`.
Repo-ul este public: nu pune aici date din MySMIS sau nume de clienți fără acordul lor.
