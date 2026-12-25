"use strict";
(() => {
  // Dosarul de pe prima pagină: fără JavaScript, toate cele patru foi rămân vizibile.
  const dosar = document.querySelector(".dosar");
  if (dosar) {
    const taburi = [...dosar.querySelectorAll("[role=tab]")];
    const arata = (tab, focus) => {
      for (const t of taburi) {
        const ales = t === tab;
        t.setAttribute("aria-selected", ales);
        t.tabIndex = ales ? 0 : -1;
        document.getElementById(t.getAttribute("aria-controls")).hidden = !ales;
      }
      if (focus) tab.focus();
    };
    dosar.classList.add("activ");
    arata(taburi[0]);
    taburi.forEach((t, i) => {
      t.addEventListener("click", () => arata(t));
      t.addEventListener("keydown", (e) => {
        const n = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: taburi.length - 1 }[e.key];
        if (n === undefined) return;
        e.preventDefault();
        arata(taburi[(n + taburi.length) % taburi.length], true);
      });
    });
  }

  // Un apel expirat nu se mai arată, chiar dacă site-ul nu a fost reconstruit între timp.
  const azi = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Bucharest" }).format(new Date());
  for (const a of document.querySelectorAll(".apel")) if (a.dataset.sfarsit < azi) a.remove();

  for (const l of document.querySelectorAll("[data-apel]")) {
    const u = new URL(l.href);
    u.searchParams.set("apel", l.dataset.apel);
    l.href = u;
  }

  const filtre = [...document.querySelectorAll("[data-filtru]")];
  if (filtre.length) {
    const numar = document.querySelector(".numar");
    const aplica = (cheie) => {
      let n = 0;
      for (const a of document.querySelectorAll(".apel")) {
        a.hidden = Boolean(cheie) && !a.dataset.pentru.split(" ").includes(cheie);
        if (!a.hidden) n += 1;
      }
      for (const b of filtre) b.setAttribute("aria-pressed", b.dataset.filtru === cheie);
      numar.textContent = n === 1 ? "Un apel deschis" : `${n}${n % 100 > 19 || (n && n % 100 === 0) ? " de" : ""} apeluri deschise`;
    };
    for (const b of filtre) b.addEventListener("click", () => {
      history.replaceState(null, "", b.dataset.filtru ? `#${b.dataset.filtru}` : location.pathname);
      aplica(b.dataset.filtru);
    });
    const dinAdresa = location.hash.slice(1);
    aplica(filtre.some((b) => b.dataset.filtru === dinAdresa) ? dinAdresa : "");
  }

  const f = document.getElementById("cerere");
  if (f) {
    const q = new URLSearchParams(location.search);
    const s = [...f.elements.serviciu].find((r) => r.value === q.get("serviciu"));
    if (s) s.checked = true;
    if (q.get("apel")) f.elements.apel.value = q.get("apel").slice(0, 200);
    const stare = f.querySelector(".stare");
    const text = () => {
      const v = (n) => f.elements[n].value.trim();
      const ales = [...f.elements.serviciu].find((r) => r.checked);
      return {
        subiect: `Cerere de ofertă: ${ales.dataset.nume}, ${v("organizatie")}`,
        corp: [
          `Serviciu: ${ales.dataset.nume}`,
          `Nume: ${v("nume")}`,
          `Organizație: ${v("organizatie")} (${v("tip")})`,
          ...(v("telefon") ? [`Telefon: ${v("telefon")}`] : []),
          ...(v("apel") ? [`Apel: ${v("apel")}`] : []),
          "",
          v("mesaj"),
        ].join("\n"),
      };
    };
    const trimite = async (canal) => {
      if (!f.reportValidity()) return;
      const m = text();
      if (canal === "copiere") {
        try {
          await navigator.clipboard.writeText(`${m.subiect}\n\n${m.corp}`);
          stare.textContent = `Text copiat. Lipește-l într-un email către ${f.dataset.email}.`;
        } catch {
          stare.textContent = `Browserul nu permite copierea. Scrie-ne direct la ${f.dataset.email}.`;
        }
      } else if (canal === "whatsapp") {
        window.open(`https://wa.me/${f.dataset.whatsapp}?text=${encodeURIComponent(`${m.subiect}\n\n${m.corp}`)}`, "_blank", "noopener");
      } else {
        location.href = `mailto:${f.dataset.email}?subject=${encodeURIComponent(m.subiect)}&body=${encodeURIComponent(m.corp.replace(/\n/g, "\r\n"))}`;
        stare.textContent = `Apasă „Trimite” în programul de email. Dacă nu s-a deschis nimic, copiază textul și trimite-l la ${f.dataset.email}.`;
      }
    };
    f.addEventListener("submit", (e) => { e.preventDefault(); trimite("email"); });
    for (const b of f.querySelectorAll("[data-canal]")) b.addEventListener("click", () => trimite(b.dataset.canal));
  }
})();
