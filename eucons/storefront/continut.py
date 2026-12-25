"""Textele de vânzare ale eucons.ro. Sursa serviciilor: eucons/services/service_registry.json."""

SERVICII = [
    {
        "id": "eligibilitate",
        "cale": "/servicii/strategie-finantare-eligibilitate/",
        "etapa": "Caut finanțare",
        "nume": "Verificarea eligibilității",
        "scurt": "Afli dacă investiția ta are un apel potrivit, înainte să plătești scrierea unui proiect.",
        "lung": "Luăm organizația și investiția ta și le trecem prin condițiile din ghidurile apelurilor. La final știi pe ce apel merită să depui, ce condiții îți lipsesc sau că, deocamdată, nu există o potrivire.",
        "primesti": [
            "lista scurtă a apelurilor care ți se potrivesc sau concluzia motivată că nu există unul acum",
            "condițiile din ghid, una câte una: îndeplinită, neîndeplinită, de lămurit",
            "ce ai de pregătit până la depunere și în ce ordine",
        ],
        "trimiti": ["datele organizației: CUI, activitate, județ", "investiția sau activitățile pe care le vrei", "suma aproximativă și când ai nevoie de ea"],
        "pasi": ["Ne trimiți datele organizației și ideea de proiect.", "Căutăm apelurile deschise și pe cele anunțate.", "Verificăm întâi criteriile care te pot elimina.", "Primești concluzia în scris, cu pașii următori."],
        "limite": ["Nu include scrierea cererii de finanțare.", "Un apel care nu s-a lansat încă este trecut ca estimativ, nu ca deschis."],
        "cere": "Cere verificarea eligibilității",
    },
    {
        "id": "scriere",
        "cale": "/servicii/pregatire-depunere-proiect/",
        "etapa": "Vreau să depun",
        "nume": "Scrierea și depunerea proiectului",
        "scurt": "Cererea de finanțare, bugetul și anexele, pregătite pentru depunere.",
        "lung": "Construim proiectul de la nevoie la buget, pe grila de evaluare a apelului: activități, indicatori, grup țintă, calendar, achiziții. Tu ne dai datele și deciziile, noi ținem dosarul complet și coerent.",
        "primesti": [
            "cererea de finanțare: obiective, activități, indicatori, calendar",
            "bugetul, legat linie cu linie de activități",
            "lista anexelor, cu ce lipsește și cine trebuie să aducă",
            "verificarea finală pe grila de evaluare, înainte de depunere",
        ],
        "trimiti": ["apelul vizat, dacă îl știi", "datele juridice și financiare ale solicitantului", "documentele tehnice pe care le ai deja"],
        "pasi": ["Confirmăm eligibilitatea pe ghidul apelului.", "Stabilim activitățile, indicatorii și bugetul.", "Scriem cererea și strângem anexele.", "Verificăm totul pe grilă și pregătim depunerea."],
        "limite": ["Nimeni nu poate garanta punctajul sau aprobarea, nici noi.", "Depunem în numele tău numai dacă ne dai mandat și acces."],
        "cere": "Cere ofertă pentru scriere",
    },
    {
        "id": "implementare",
        "cale": "/servicii/implementare-raportare/",
        "etapa": "Am contract semnat",
        "nume": "Implementarea proiectului",
        "scurt": "Management, achiziții, cereri de rambursare și raportări, până la închiderea proiectului.",
        "lung": "Preluăm partea de management pe care echipa ta nu are când să o facă: termene, achiziții, documente justificative, indicatori, cereri de plată și de rambursare. Poți contracta tot pachetul sau numai o parte.",
        "primesti": [
            "calendarul obligațiilor din contract, cu responsabil pentru fiecare",
            "dosarele de achiziții, de la necesitate la recepție",
            "cererile de plată și de rambursare, cu documentele verificate",
            "rapoartele de progres și evidența indicatorilor",
        ],
        "trimiti": ["contractul de finanțare și actele adiționale", "bugetul și calendarul în vigoare", "ce s-a depus și ce s-a decontat până acum"],
        "pasi": ["Citim contractul și stadiul proiectului.", "Facem calendarul obligațiilor și împărțim rolurile.", "Lucrăm lunar: documente, achiziții, raportări.", "Răspundem la clarificări și pregătim închiderea."],
        "limite": ["Responsabilitatea legală față de finanțator rămâne a beneficiarului.", "Nu înlocuim contabilitatea sau auditul, acolo unde sunt obligatorii."],
        "cere": "Cere ofertă pentru implementare",
        "parti": [
            ("achizitii", "Achiziții", "Planul de achiziții, documentația, clarificările și dosarul fiecărei proceduri."),
            ("rambursari", "Plăți și rambursări", "Bugetul, facturile și plățile puse cap la cap, apoi cererea de plată sau de rambursare."),
            ("monitorizare", "Termene și indicatori", "Evidența obligațiilor și a indicatorilor, cu semnalarea întârzierilor din timp."),
            ("echipa", "Organizarea echipei", "Roluri, proceduri și instrumente de lucru, dacă vrei să faci managementul cu oamenii tăi."),
        ],
    },
    {
        "id": "remediere",
        "cale": "/servicii/remediere-recuperare-proiect/",
        "etapa": "Proiectul s-a blocat",
        "nume": "Deblocarea proiectului",
        "scurt": "Pentru întârzieri, clarificări grele, cheltuieli respinse sau neconformități.",
        "lung": "Refacem istoricul din documente, separăm ce se poate dovedi de ce nu și stabilim ce mai poate fi salvat. Apoi pregătim răspunsurile, notificările sau actele adiționale necesare.",
        "primesti": [
            "diagnosticul: ce s-a întâmplat, când și ce spune contractul",
            "riscurile, în ordinea banilor pe care îi poți pierde",
            "planul de remediere, cu termene și responsabili",
            "proiectele de răspuns sau de modificare, dacă le contractezi",
        ],
        "trimiti": ["scrisoarea sau clarificarea primită", "termenul până la care trebuie răspuns", "contractul și corespondența legată de problemă"],
        "pasi": ["Ne spui termenul de răspuns: de aici începem.", "Citim documentele și refacem cronologia.", "Primești diagnosticul și opțiunile.", "Pregătim răspunsul sau modificarea aleasă."],
        "limite": ["Nu putem promite anularea unei corecții.", "Nu refacem și nu antedatăm documente.", "Pentru contestații în instanță ai nevoie de avocat."],
        "cere": "Cere ajutor pentru proiectul blocat",
    },
]

PUBLICURI = [
    {
        "id": "companii", "cale": "/pentru-companii/", "nume": "Companii",
        "titlu": "Fonduri europene pentru investiția firmei tale",
        "lead": "Utilaje, digitalizare, tehnologii noi, formarea angajaților. Începem cu întrebarea care contează: există un apel deschis pentru firma ta sau nu?",
        "situatii": [
            ("Ai o investiție, dar nu știi din ce program", "eligibilitate"),
            ("Ai găsit apelul și termenul se apropie", "scriere"),
            ("Ai semnat contractul și nu ai om de proiect", "implementare"),
            ("Ți s-au respins cheltuieli la rambursare", "remediere"),
        ],
    },
    {
        "id": "publice", "cale": "/pentru-autoritati-publice/", "nume": "Primării, școli și instituții publice",
        "titlu": "Proiecte europene pentru primării, școli și instituții publice",
        "lead": "Echipa ta are deja un program plin. Noi pregătim cererea, ținem dosarul și urmărim termenele, iar tu iei deciziile.",
        "situatii": [
            ("Ai mai multe nevoi și vrei să știi care are finanțare", "eligibilitate"),
            ("Vrei să depui pe un apel deschis", "scriere"),
            ("Ai contracte în lucru și raportări de făcut", "implementare"),
            ("Ai primit constatări sau ai întârzieri", "remediere"),
        ],
    },
    {
        "id": "ong", "cale": "/pentru-ong/", "nume": "ONG-uri",
        "titlu": "Finanțare europeană pentru fundații și asociații",
        "lead": "Servicii sociale, educație, ocupare. Cunoști oamenii pe care îi ajuți, iar noi transformăm asta într-un proiect care respectă ghidul și se poate deconta.",
        "situatii": [
            ("Cauți un apel potrivit cu activitatea ta", "eligibilitate"),
            ("Ai ideea și ai nevoie de cerere și buget", "scriere"),
            ("Ai proiect în derulare și echipa e depășită", "implementare"),
            ("Finanțatorul a cerut clarificări dificile", "remediere"),
        ],
    },
]

PASI_COLABORARE = [
    ("Ne scrii", "Completezi formularul: cine ești, ce vrei să faci și în ce stadiu ești."),
    ("Discutăm", "Lămurim situația și îți spunem dacă te putem ajuta și cu ce."),
    ("Primești oferta", "Scrisă: ce livrăm, până când și cât costă. Hotărăști după ce o citești."),
    ("Începem lucrul", "După semnarea contractului, cu lista documentelor de care avem nevoie."),
]

INTREBARI = [
    ("Cât costă?", "Depinde de apel, de valoarea proiectului și de cât lucru preiei tu. Îți spunem suma în oferta scrisă, înainte să semnezi ceva."),
    ("Garantați că obțin finanțarea?", "Nu. Decizia este a finanțatorului, iar cine îți promite aprobarea te induce în eroare. Îți spunem în schimb de la început ce condiții nu îndeplinești."),
    ("Nu știu ce apel mi se potrivește. Pot să vă scriu?", "Da. Alege „Caut finanțare” în formular și descrie investiția. De acolo începe verificarea eligibilității."),
    ("Depuneți voi în MySMIS?", "Da, dacă ne dai mandat și acces. Altfel îți predăm dosarul pregătit și îl depui tu."),
    ("Am scris proiectul cu altcineva. Preluați implementarea?", "Da. Începem cu citirea contractului și a stadiului, ca să știm ce preluăm."),
    ("Consultanța se poate deconta din proiect?", "La unele apeluri, da, în limita din ghid. Verificăm plafonul pe apelul tău și ți-l arătăm în ofertă."),
]

SEMNE = [
    ("Ți se promite aprobarea", "Punctajul îl dă evaluatorul. Nimeni nu poate vinde rezultatul."),
    ("Nu ți se arată ghidul", "Fiecare condiție trebuie să aibă o pagină în ghidul apelului."),
    ("Nu știi ce primești pentru bani", "Livrabilele și termenele trebuie scrise în contract, inclusiv răspunsul la clarificări."),
    ("Ești grăbit să semnezi", "Termenul apelului este public. Verifică-l singur în calendarul oficial."),
]

# Referințe aprobate de Mihai la 25.12.2026. Rolurile vin din contractele de muncă și CV-urile
# echipei; scrierea și depunerea, la toate, sunt confirmate de Mihai (25.12.2026). Rezultatele vin din raportul final sau din CV. Nu se trec aici proiecte aflate în
# evaluare, ciorne sau respinse.
REZULTATE = [
    {
        "titlu": "GRANT Plus", "cod": "POCU 105600", "ani": "2018–2020",
        "unde": "Camera de Comerț și Industrie Vâlcea", "rol": "Scriere, depunere, management de proiect, formare și monitorizarea firmelor finanțate",
        "scurt": "40 de firme înființate și 89 de locuri de muncă create.",
        "rezultat": "340 de persoane instruite, 313 planuri de afaceri depuse, 40 de firme înființate și finanțate, 89 de locuri de muncă create.",
    },
    {
        "titlu": "START INVEST", "cod": "POCU 105598", "ani": "2018–2021",
        "unde": "Fundația Antreprenoriat Social", "rol": "Scriere, depunere și management de proiect",
        "scurt": "40 de planuri de afaceri finanțate în Regiunea Vest.",
        "rezultat": "Aproximativ 300 de persoane instruite și 40 de planuri de afaceri finanțate în Regiunea Vest.",
    },
    {
        "titlu": "START ROMANIA", "cod": "POCU 105605", "ani": "2017–2020",
        "unde": "Fundația Centrul de Pregătire Profesională Vâlcea", "rol": "Scriere, depunere, management de proiect și recrutarea participanților",
        "scurt": "24 de planuri de afaceri finanțate pentru românii din diaspora.",
        "rezultat": "Aproximativ 300 de români din diaspora instruiți și 24 de planuri de afaceri finanțate.",
    },
]

PARTENER = [
    {
        "titlu": "RO4 RURALBIZ, inițiative pentru dezvoltare rurală", "cod": "POSDRU/83/5.2/S/47717",
        "text": "Consultanță antreprenorială în regiunile Sud-Vest Oltenia și Vest.",
    },
    {
        "titlu": "Competență prin calificare, șanse și stabilitate pe piața muncii", "cod": "POSDRU/108/2.3/G/83018",
        "text": "Pregătirea angajaților pentru meseria de administrator de pensiune turistică, în Sud-Vest Oltenia.",
    },
]

_CCI = "Camera de Comerț și Industrie Vâlcea"
_CPP = "Fundația Centrul de Pregătire Profesională Vâlcea"
_FAS = "Fundația Antreprenoriat Social"

# (titlu, cod, organizația, rolul echipei)
REGISTRU = [
    ("Contracte semnate în programele 2021–2027", [
        ("Calificare și Adaptabilitate", "SMIS 313159", _CCI, "Scriere, depunere și management de proiect"),
        ("Avans în Carieră", "SMIS 313175", _CCI, "Scriere, depunere și management de proiect"),
        ("Excelență în Carieră", "SMIS 313176", _CPP, "Scriere, depunere și coordonarea grupului țintă"),
        ("Dezvoltare și Performanță", "SMIS 313177", _CPP, "Scriere, depunere și coordonarea grupului țintă"),
        ("Stagii de practică, Colegiul Energetic Râmnicu Vâlcea", "SMIS 309980", _CCI, "Scriere, depunere și buget"),
        ("Stagii de practică, Colegiul Energetic Râmnicu Vâlcea", "SMIS 313376", _FAS, "Scriere, depunere și contractare"),
        ("Stagii de practică, Liceul Constantin Brâncoveanu Horezu", "SMIS 310252", _CCI, "Scriere, depunere și management de proiect"),
        ("Stagii de practică, Liceul Tehnologic Căpitan Nicolae Pleșoianu", "SMIS 310224", _CCI, "Scriere, depunere și management de proiect"),
        ("Îngrijire la domiciliu pentru vârstnici", "SMIS 352881", "Comuna Ștefănești, Vâlcea", "Scriere și depunere"),
        ("Centru sportiv și cultural pentru copii", "SMIS 336864", "Comuna Ștefănești, Vâlcea", "Scriere și depunere"),
    ]),
    ("Proiecte din perioada 2014–2020", [
        ("Train4IT, competențe digitale pentru angajați", "POCU 142935", _CCI, "Scriere, depunere și management de proiect"),
        ("IT4SME, competențe digitale pentru angajați", "POCU 142934", _CCI, "Scriere, depunere și management de proiect"),
        ("ACCENT pe calificare", "POCU 136095", _CCI, "Scriere, depunere, management de proiect și recrutarea participanților"),
        ("EDU Activ", "POCU 128258", _CCI, "Scriere, depunere și management de proiect"),
    ]),
    ("Proiecte din perioada 2007–2013", [
        ("Academia Gusturilor Românești", "POSDRU 126890", _FAS, "Scriere, depunere și management de proiect"),
        ("Academia Gusturilor Românești Vest", "POSDRU 130010", _FAS + ", Filiala Arad", "Scriere, depunere și management de proiect"),
        ("FUTURE, formare pentru mediul rural", "POSDRU 127663", _FAS, "Scriere, depunere, management de proiect și coordonarea formării"),
        ("EGAL, egalitate de șanse pe piața muncii", "POSDRU 127008", _FAS, "Scriere, depunere, management de proiect și incluziune socială"),
        ("PROFI, calificare profesională", "POSDRU 136093", _CCI, "Scriere, depunere și recrutarea participanților"),
        ("Dezvoltarea culturii antreprenoriale în Caraș-Severin, Alba și Vâlcea", "POSDRU 52320", _CCI, "Scriere, depunere și management de proiect la partener"),
        ("O calificare în turism", "POSDRU 58195", _CCI, "Scriere, depunere și management de proiect la partener"),
        ("Pregătirea specialiștilor în mecanică, hidraulică și pneumatică", "POSDRU 47649", _CCI, "Scriere, depunere și coordonare la partener"),
        ("Schemă inovativă de adaptabilitate și specializare", "POSDRU 51296", _CCI, "Scriere, depunere și coordonarea regională a formării"),
        ("Educația antreprenorială, cheia competitivității IMM-urilor", "POSDRU 62928", _FAS, "Scriere, depunere și programe de formare"),
        ("Creșterea gradului de ocupare a șomerilor din Sud-Vest Oltenia", "POSDRU 75764", _CPP, "Scriere, depunere și management de proiect"),
        ("Un viitor mai bun, o calificare mai bună", "POSDRU 34909", _CPP, "Scriere, depunere și management de proiect"),
        ("Fii profesionist, califică-te!", "POSDRU 80040", _CPP, "Scriere, depunere, informare și publicitate"),
        ("PRO RURAL", "POSDRU 54377", _CPP, "Scriere, depunere și expertiză în management"),
        ("Sprijin antreprenorial", "POSDRU 37047", _CPP, "Scriere, depunere și comunicare"),
    ]),
]

# Admise la evaluarea tehnică și financiară, fără contract semnat la 23.11.2026.
ADMISE = [
    ("Grant4SES urban", "310471"), ("InVest4SOCIAL urban", "310472"), ("Urban InVest", "310490"),
    ("Grant SOCIAL urban", "312010"), ("Grant4SES rural", "310509"), ("InVest4SOCIAL rural", "310487"),
    ("Rural InVest", "310511"), ("Grant SOCIAL rural", "312029"), ("Economia Socială Vest și Sud-Vest", "316689"),
    ("Economie sustenabilă prin digitalizare și locuri de muncă verzi", "318079"),
]

# Faptele vin din CV-uri și din paginile publice citate la „sursa”. Un citat apare pe site numai după ce
# îl aprobă persoana căreia îi aparține. „poza” este un fișier din static/ (portret 4:5) sau None.
ECHIPA = [
    {
        "nume": "Mihai Cismaru", "rol": "Scrierea proiectelor și managementul lor", "poza": "mihai-cismaru.jpg",
        "citat": "Multe dintre proiectele pe care le-am scris le-am și condus, ani la rând. Așa am învățat să nu promit într-o cerere ceva ce nu pot dovedi la rambursare.",
        "citat_scurt": "Dacă proiectul tău nu trece de condițiile din ghid, îți spun înainte să cheltui bani pe el.",
        "text": "Lucrează cu fonduri europene din 2010. A fost manager de proiect la GRANT Plus, START INVEST și START ROMANIA, prin care au fost finanțate peste 100 de planuri de afaceri. Cu el vorbești de la prima verificare a apelului până la ultimul raport.",
        "fapte": [
            ("Management de proiect", "Peste 11 ani de contracte ca manager de proiect"),
            ("Scriere", "În 2023, opt cereri pentru economie socială. Toate opt au fost admise la evaluarea tehnică și financiară."),
            ("Studii", "Economist, Academia de Studii Economice. Licențiat în drept, Universitatea din București."),
            ("Certificări", "Expert achiziții publice și formator"),
        ],
        "sursa": ("Pagina proiectului GRANT Plus", "https://www.ccivl.ro/grant-plus/"),
    },
    {
        "nume": "Valentin Cismaru", "rol": "Mediul de afaceri și parteneriate", "poza": None,
        "citat": "Lucrez cu firmele din Vâlcea din 1990. Cele care au reușit cu fonduri europene știau ce vor să construiască înainte să se deschidă apelul.",
        "citat_scurt": "Spune-mi întâi ce vrei să construiești. Apelul îl căutăm după aceea.",
        "text": "Conduce Camera de Comerț și Industrie Vâlcea din 1990, când a contribuit la reînființarea ei. A fost manager de proiect în programe de formare profesională cu bani europeni și cunoaște firmele și instituțiile de aici.",
        "fapte": [
            ("Camera de Comerț", "Președinte la Vâlcea din 1990. Vicepreședinte al Camerei Naționale între 2007 și 2010."),
            ("Management de proiect", "Trei proiecte de calificare și ocupare, între 2009 și 2013"),
            ("Studii", "Inginer, Politehnica din Cluj. Cursuri postuniversitare de drept comercial și de afaceri internaționale."),
            ("Limbi străine", "Engleză, franceză și italiană"),
        ],
        "sursa": ("Despre CCI Vâlcea", "https://www.ccivl.ro/despre-cci/"),
    },
]

# Adresele vechi, indexate deja, duc la pagina nouă care le ține locul.
REDIRECTIONARI = {
    "/servicii/achizitii-proiecte-finantate/": "/servicii/implementare-raportare/#achizitii",
    "/servicii/management-financiar-plati-rambursari/": "/servicii/implementare-raportare/#rambursari",
    "/servicii/monitorizare-conformitate/": "/servicii/implementare-raportare/#monitorizare",
    "/servicii/capacitate-management-proiect/": "/servicii/implementare-raportare/#echipa",
    "/ce-finantare-mi-se-potriveste/": "/servicii/strategie-finantare-eligibilitate/",
    "/verifica-proiectul/": "/servicii/pregatire-depunere-proiect/",
    "/proiect-in-implementare/": "/servicii/implementare-raportare/",
    "/proiect-cu-probleme/": "/servicii/remediere-recuperare-proiect/",
    "/evaluare-proiect/": "/contact/",
    "/solicita-oferta/": "/contact/",
    "/echipa/": "/despre/",
    "/expertiza/": "/despre/",
    "/ghiduri/": "/finantari/",
    "/articole/": "/finantari/",
    "/resurse/": "/finantari/",
}
