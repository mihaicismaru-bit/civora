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

PROIECTE = [
    {
        "titlu": "RO4 RURALBIZ, dezvoltare rurală și antreprenoriat",
        "cod": "POSDRU/83/5.2/S/47717",
        "rol": "Partener",
        "text": "Proiect multiregional, cu mai mulți parteneri. Euroconsult a asigurat consultanță antreprenorială și și-a urmărit propriile obligații de implementare.",
        "rezultat": "Indicatorii sunt consemnați în evidența firmei ca îndepliniți la termenele din graficul de activități.",
    },
    {
        "titlu": "Competență prin calificare, formare profesională în turism",
        "cod": "POSDRU/108/2.3/G/83018",
        "rol": "Partener",
        "text": "Calificarea angajaților din turism. Euroconsult a contribuit la activitățile de implementare ale proiectului.",
        "rezultat": "Indicatorii sunt consemnați în evidența firmei ca îndepliniți la termen.",
    },
]

ECHIPA = [
    {
        "nume": "Mihai Cismaru", "rol": "Finanțări europene și management de proiect",
        "text": "Manager de proiect în proiecte cu finanțare europeană, printre care GRANT Plus, derulat de Camera de Comerț și Industrie Vâlcea.",
        "sursa": ("Pagina proiectului GRANT Plus", "https://www.ccivl.ro/grant-plus/"),
    },
    {
        "nume": "Valentin Cismaru", "rol": "Coordonare și mediul de afaceri",
        "text": "Președinte al Camerei de Comerț și Industrie Vâlcea, instituție la a cărei reînființare a contribuit în 1990. Experiență în management de proiect și afaceri internaționale.",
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
