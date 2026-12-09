/*
 * Etykieciarka - karta Lovelace z edytorem szablonow etykiet.
 * Rendering i druk odbywaja sie po stronie Home Assistanta (ten sam kod
 * co w programie na PC), karta wysyla tylko szablon i pokazuje wynik.
 */

const ETYKIECIARKA_WERSJA = "1.0.0";

const STYL = `
:host { display:block; }
ha-card { padding:12px; color:var(--primary-text-color); }
.pasek { display:flex; flex-wrap:wrap; gap:6px; align-items:center; margin-bottom:10px; }
.pasek .odstep { flex:1; }
.uklad { display:flex; flex-wrap:wrap; gap:12px; align-items:flex-start; }
.lewa { flex:1 1 460px; min-width:300px; display:flex; flex-direction:column; gap:10px; }
.prawa { flex:1 1 360px; min-width:300px; display:flex; flex-direction:column; gap:10px; }
fieldset { border:1px solid var(--divider-color, #ccc); border-radius:8px; margin:0; padding:8px 10px 10px; }
legend { padding:0 4px; font-weight:500; color:var(--secondary-text-color, #666); }
.siatka { display:grid; grid-template-columns:auto 1fr auto 1fr; gap:6px 8px; align-items:center; }
.siatka label { white-space:nowrap; color:var(--secondary-text-color, #666); font-size:0.92em; }
.wiersz { display:flex; flex-wrap:wrap; gap:6px; align-items:center; margin-top:6px; }
input, select, textarea, button {
  font:inherit; color:var(--primary-text-color);
  background:var(--input-fill-color, var(--secondary-background-color, #f2f2f2));
  border:1px solid var(--divider-color, #ccc); border-radius:4px; padding:4px 6px; box-sizing:border-box;
}
input[type=number] { width:100%; min-width:60px; }
input[type=text], select { width:100%; min-width:0; }
input[type=checkbox] { width:auto; }
input[type=range] { width:100%; padding:0; }
textarea { width:100%; min-height:110px; resize:vertical; font-family:var(--code-font-family, monospace); }
button { cursor:pointer; background:var(--secondary-background-color, #eee); white-space:nowrap; }
button:hover:not(:disabled) { border-color:var(--primary-color, #03a9f4); }
button:disabled { opacity:0.5; cursor:default; }
button.glowny { background:var(--primary-color, #03a9f4); color:var(--text-primary-color, #fff); border-color:var(--primary-color, #03a9f4); font-weight:600; padding:8px 16px; }
.podglad { background:var(--secondary-background-color, #d9d9d9); border-radius:6px; padding:10px; display:flex; justify-content:center; align-items:center; min-height:200px; outline:none; overflow:hidden; }
.podglad:focus { box-shadow:0 0 0 2px var(--primary-color, #03a9f4) inset; }
.kartka { position:relative; display:inline-block; line-height:0; box-shadow:0 0 0 1px #666; background:#fff; touch-action:none; user-select:none; }
.kartka img { image-rendering:pixelated; image-rendering:crisp-edges; display:block; pointer-events:none; }
.zazn { position:absolute; border:2px dashed #1a6fb4; pointer-events:none; display:none; box-sizing:border-box; }
.uchwyt { position:absolute; right:-6px; bottom:-6px; width:10px; height:10px; background:#1a6fb4; border:1px solid #fff; display:none; }
.info { font-size:0.9em; color:var(--secondary-text-color, #666); }
.lista { border:1px solid var(--divider-color, #ccc); border-radius:4px; max-height:260px; overflow:auto; }
.lista div { padding:4px 8px; cursor:pointer; display:flex; gap:10px; border-bottom:1px solid var(--divider-color, #ccc); }
.lista div:last-child { border-bottom:none; }
.lista div.wybrany { background:var(--primary-color, #03a9f4); color:var(--text-primary-color, #fff); }
.lista .typ { width:95px; flex:none; opacity:0.8; }
.lista .opis { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.pusto { padding:8px; color:var(--secondary-text-color, #666); }
.status { margin-top:10px; padding:6px 8px; border-top:1px solid var(--divider-color, #ccc); font-size:0.92em; color:var(--secondary-text-color, #666); min-height:1.2em; }
.status.blad { color:var(--error-color, #c00); }
.panel { border:1px solid var(--primary-color, #03a9f4); border-radius:8px; padding:10px; margin-bottom:10px; }
.panel table { border-collapse:collapse; }
.panel td { padding:2px 12px 2px 0; vertical-align:top; }
.pliki label { display:block; padding:2px 0; }
.ukryty { display:none !important; }
.nazwa-pliku { font-size:0.9em; color:var(--secondary-text-color, #666); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; max-width:220px; }
`;

const OBROTY = ["0", "90", "180", "270"];

function fmt(v) {
  const n = Number(v);
  if (!isFinite(n)) return "";
  return String(Math.round(n * 1000) / 1000);
}

function liczba(tekst, domyslna) {
  const n = parseFloat(String(tekst).replace(",", "."));
  return isFinite(n) ? n : domyslna;
}

function kopia(o) {
  return JSON.parse(JSON.stringify(o));
}

function el(tag, atrybuty = {}, ...dzieci) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(atrybuty)) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "text") e.textContent = v;
    else if (v === true) e.setAttribute(k, "");
    else if (v !== false && v !== null && v !== undefined) e.setAttribute(k, v);
  }
  for (const d of dzieci) if (d !== null && d !== undefined) e.append(d);
  return e;
}

function opcje(select, wartosci, biezaca) {
  select.innerHTML = "";
  for (const w of wartosci) {
    const [wartosc, etykieta] = Array.isArray(w) ? w : [w, w];
    select.append(el("option", { value: wartosc, text: etykieta }));
  }
  if (biezaca !== undefined && biezaca !== null) {
    if (![...select.options].some((o) => o.value === String(biezaca))) {
      select.append(el("option", { value: biezaca, text: biezaca }));
    }
    select.value = String(biezaca);
  }
}

function wczytajPlik(plik, jako = "dataurl") {
  return new Promise((ok, zle) => {
    const r = new FileReader();
    r.onload = () => ok(r.result);
    r.onerror = () => zle(r.error);
    if (jako === "tekst") r.readAsText(plik, "utf-8");
    else r.readAsDataURL(plik);
  });
}

function wczytajObrazek(zrodlo) {
  return new Promise((ok, zle) => {
    const img = new Image();
    img.onload = () => ok(img);
    img.onerror = () => zle(new Error("Nie udalo sie odczytac obrazka"));
    img.src = zrodlo;
  });
}

async function pomniejszObrazek(plik, maksBok = 900) {
  const url = URL.createObjectURL(plik);
  try {
    const img = await wczytajObrazek(url);
    const skala = Math.min(1, maksBok / Math.max(img.naturalWidth, img.naturalHeight));
    const w = Math.max(1, Math.round(img.naturalWidth * skala));
    const h = Math.max(1, Math.round(img.naturalHeight * skala));
    const c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, w, h);
    ctx.drawImage(img, 0, 0, w, h);
    return c.toDataURL("image/png");
  } finally {
    URL.revokeObjectURL(url);
  }
}

class EtykieciarkaCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this.d = null;
    this.s = null;
    this.sid = null;
    this.zmieniony = false;
    this.wybr = null;
    this.cof = [];
    this.pon = [];
    this.wSerii = false;
    this.obrysy = [];
    this.dots = { w: 1, h: 1 };
    this.skala = 1;
    this.nrPodgladu = 0;
    this.ciag = null;
    this.zajety = false;
    this.polaFormularza = {};
  }

  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    this._config = config || {};
  }

  getCardSize() {
    return 14;
  }

  getGridOptions() {
    return { columns: "full", min_columns: 12, rows: "auto" };
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._wystartowany) {
      this._wystartowany = true;
      this._zbuduj();
      this._start();
    }
  }

  ws(typ, dane = {}) {
    return this._hass.callWS({ type: "etykieciarka/" + typ, ...dane });
  }

  status(tekst, blad = false) {
    this.$status.textContent = tekst || "";
    this.$status.classList.toggle("blad", !!blad);
  }

  bladWs(e) {
    this.status((e && (e.message || e.code)) || String(e), true);
  }

  // ---------------------------------------------------------------- budowa

  _zbuduj() {
    const r = this.shadowRoot;
    r.innerHTML = "";
    r.append(el("style", { text: STYL }));

    const q = (s) => r.querySelector(s);
    const karta = el("ha-card");
    r.append(karta);

    // pasek szablonow
    this.$szablon = el("select", { onchange: () => this._zmienSzablon(), style: "width:auto;min-width:180px" });
    this.$plikJson = el("input", { type: "file", accept: ".json,application/json", class: "ukryty", onchange: (e) => this._importPliku(e) });
    this.$plikObrazu = el("input", { type: "file", accept: "image/*", class: "ukryty", onchange: (e) => this._wczytajObraz(e) });
    this.$plikCzcionki = el("input", { type: "file", accept: ".ttf,.otf", class: "ukryty", onchange: (e) => this._wgrajCzcionke(e) });
    this.$cofnij = el("button", { text: "Cofnij", onclick: () => this.cofnij() });
    this.$ponow = el("button", { text: "Ponów", onclick: () => this.ponow() });

    karta.append(
      el("div", { class: "pasek" },
        this.$szablon,
        el("button", { text: "Nowy", onclick: () => this.nowy() }),
        el("button", { text: "Zapisz", onclick: () => this.zapisz(false) }),
        el("button", { text: "Zapisz jako", onclick: () => this.zapisz(true) }),
        el("button", { text: "Usuń", onclick: () => this.usun() }),
        el("button", { text: "Wgraj JSON", onclick: () => this.$plikJson.click() }),
        el("button", { text: "Pobierz JSON", onclick: () => this.eksport() }),
        el("button", { text: "GitHub", onclick: () => this._pokazGithub() }),
        el("span", { class: "odstep" }),
        this.$cofnij, this.$ponow,
        this.$plikJson, this.$plikObrazu, this.$plikCzcionki,
      ),
    );

    // panel GitHub
    this.$ghUrl = el("input", { type: "text", placeholder: "https://github.com/uzytkownik/repo/tree/main/szablony" });
    this.$ghPliki = el("div", { class: "pliki" });
    this.$ghPanel = el("div", { class: "panel ukryty" },
      el("div", { class: "wiersz", style: "margin-top:0" },
        el("label", { text: "Repozytorium" }),
        el("span", { style: "flex:1;min-width:240px" }, this.$ghUrl),
        el("button", { text: "Pokaż pliki", onclick: () => this._githubLista() }),
      ),
      this.$ghPliki,
      el("div", { class: "wiersz" },
        el("button", { text: "Importuj zaznaczone", onclick: () => this._githubImport() }),
        el("button", { text: "Zamknij", onclick: () => this.$ghPanel.classList.add("ukryty") }),
      ),
    );
    karta.append(this.$ghPanel);

    // panel diagnostyki
    this.$diagTresc = el("div");
    this.$diag = el("div", { class: "panel ukryty" }, this.$diagTresc,
      el("div", { class: "wiersz" }, el("button", { text: "Zamknij", onclick: () => this.$diag.classList.add("ukryty") })));
    karta.append(this.$diag);

    // podglad
    this.$img = el("img", { alt: "" });
    this.$uchwyt = el("div", { class: "uchwyt" });
    this.$zazn = el("div", { class: "zazn" }, this.$uchwyt);
    this.$kartka = el("div", { class: "kartka" }, this.$img, this.$zazn);
    this.$podglad = el("div", { class: "podglad", tabindex: "0" }, this.$kartka);
    this.$info = el("div", { class: "info" });

    this.$kartka.addEventListener("pointerdown", (e) => this._naKlik(e));
    this.$kartka.addEventListener("pointermove", (e) => this._naRuchu(e));
    this.$kartka.addEventListener("pointerup", (e) => this._naPuszczeniu(e));
    this.$kartka.addEventListener("pointercancel", (e) => this._naPuszczeniu(e));
    this.$podglad.addEventListener("keydown", (e) => this._naKlawiszu(e));
    this.addEventListener("keydown", (e) => this._skroty(e));

    // etykieta i druk
    const pole = (klucz, typ = "number", krok = "0.5") => {
      const i = el("input", { type: typ, step: krok });
      i.addEventListener("input", () => this._zmianaUstawien(klucz, i));
      this.polaUstawien[klucz] = i;
      return i;
    };
    this.polaUstawien = {};

    const kierunek = el("select");
    opcje(kierunek, ["0", "1"]);
    kierunek.addEventListener("change", () => this._zmianaUstawien("wydruk.kierunek", kierunek));
    this.polaUstawien["wydruk.kierunek"] = kierunek;

    this.$drukarka = el("select");
    this.$kopie = el("input", { type: "number", min: "1", max: "9999", step: "1", value: "1" });
    this.$zmienne = el("input", { type: "text", placeholder: "klucz=wartość; klucz2=wartość" });
    this.$zmienne.addEventListener("input", () => this.zaplanujPodglad(300));
    this.$druk = el("button", { class: "glowny", text: "DRUKUJ", onclick: () => this.drukuj() });

    const lewa = el("div", { class: "lewa" },
      this.$podglad,
      this.$info,
      el("fieldset", {}, el("legend", { text: "Etykieta" }),
        el("div", { class: "siatka" },
          el("label", { text: "Nazwa" }), el("div", { style: "grid-column:span 3" }, pole("nazwa", "text")),
          el("label", { text: "Szerokość mm" }), pole("etykieta.szer_mm"),
          el("label", { text: "Wysokość mm" }), pole("etykieta.wys_mm"),
          el("label", { text: "Przerwa mm" }), pole("etykieta.przerwa_mm"),
          el("label", { text: "DPI" }), pole("etykieta.dpi", "number", "1"),
        )),
      el("fieldset", {}, el("legend", { text: "Druk" }),
        el("div", { class: "siatka" },
          el("label", { text: "Gęstość" }), pole("wydruk.gestosc", "number", "1"),
          el("label", { text: "Prędkość" }), pole("wydruk.predkosc", "number", "1"),
          el("label", { text: "Kierunek" }), kierunek,
          el("label", { text: "Kopie" }), this.$kopie,
          el("label", { text: "Numer początkowy" }), pole("wydruk.nr_start", "number", "1"),
          el("label", { text: "Krok" }), pole("wydruk.nr_krok", "number", "1"),
          el("label", { text: "Zmienne" }), el("div", { style: "grid-column:span 3" }, this.$zmienne),
          el("label", { text: "Drukarka" }), el("div", { style: "grid-column:span 3" }, this.$drukarka),
        ),
        el("div", { class: "wiersz" },
          this.$druk,
          el("button", { text: "Kalibracja", onclick: () => this.kalibruj() }),
          el("button", { text: "Odczytaj z drukarki", onclick: () => this.diagnostyka() }),
        )),
    );

    // elementy
    this.$lista = el("div", { class: "lista" });
    this.$nowyTyp = el("select", { style: "width:auto" });
    const prawa = el("div", { class: "prawa" },
      el("fieldset", {}, el("legend", { text: "Elementy" }),
        this.$lista,
        el("div", { class: "wiersz" },
          el("button", { text: "W górę", onclick: () => this.przesunNaLiscie(-1) }),
          el("button", { text: "W dół", onclick: () => this.przesunNaLiscie(1) }),
          el("button", { text: "Kopiuj", onclick: () => this.duplikuj() }),
          el("button", { text: "Usuń", onclick: () => this.usunElement() }),
        ),
        el("div", { class: "wiersz" },
          this.$nowyTyp,
          el("button", { text: "Dodaj", onclick: () => this.dodaj(this.$nowyTyp.value) }),
          el("button", { text: "Obraz na całą etykietę", onclick: () => this.dodajObrazCaly() }),
        )),
      this.$wlasciwosciRamka = el("fieldset", {}, el("legend", { text: "Właściwości" }),
        this.$wlasciwosci = el("div")),
    );

    karta.append(el("div", { class: "uklad" }, lewa, prawa));
    this.$status = el("div", { class: "status" });
    karta.append(this.$status);

    new ResizeObserver(() => this._skalujPodglad()).observe(this.$podglad);
    void q;
  }

  // ---------------------------------------------------------------- start

  async _start() {
    try {
      this.d = await this.ws("start");
    } catch (e) {
      this.status("Integracja Etykieciarka nie odpowiada: " + ((e && e.message) || e), true);
      return;
    }
    opcje(this.$nowyTyp, this.d.listy.typy, this.d.listy.typy[0]);
    opcje(this.$drukarka, this.d.drukarki.map((p) => [p.entry_id, p.nazwa + " (" + p.adres + ")"]));
    if (this._config.drukarka) {
      const p = this.d.drukarki.find((x) => x.entry_id === this._config.drukarka || x.nazwa === this._config.drukarka);
      if (p) this.$drukarka.value = p.entry_id;
    }
    if (!this.d.drukarki.length) this.status("Nie ma skonfigurowanej drukarki. Dodaj ją w Ustawienia > Urządzenia i usługi.", true);
    this.$ghUrl.value = this.d.github_url || "";
    this._odswiezListeSzablonow();

    const startowy = this._config.szablon
      ? this.d.szablony.find((s) => s.id === this._config.szablon || s.nazwa === this._config.szablon)
      : this.d.szablony[0];
    if (startowy) await this.otworz(startowy.id);
    else this._ustawSzablon(this._szablonDomyslny("Nowy szablon"), null);
  }

  _drukarkaWybrana() {
    return this.d.drukarki.find((p) => p.entry_id === this.$drukarka.value) || this.d.drukarki[0] || null;
  }

  _szablonDomyslny(nazwa) {
    const p = this._drukarkaWybrana();
    const s = p ? kopia(p.domyslny) : {
      wersja: 1, nazwa, elementy: [],
      etykieta: { szer_mm: 57, wys_mm: 43, przerwa_mm: 2, dpi: 203 },
      wydruk: { gestosc: 8, predkosc: 4, kierunek: "1", nr_start: 1, nr_krok: 1 },
    };
    s.nazwa = nazwa;
    s.elementy = [];
    return s;
  }

  _odswiezListeSzablonow() {
    const wartosci = this.d.szablony.map((s) => [s.id, s.nazwa]);
    if (!this.sid) wartosci.unshift(["", (this.s && this.s.nazwa ? this.s.nazwa : "Nowy szablon") + " (niezapisany)"]);
    opcje(this.$szablon, wartosci, this.sid || "");
  }

  // ---------------------------------------------------------------- szablony

  async otworz(id) {
    try {
      const wynik = await this.ws("szablon", { szablon_id: id });
      this._ustawSzablon(wynik.szablon, wynik.id);
      this.status("Wczytano " + wynik.szablon.nazwa);
    } catch (e) {
      this.bladWs(e);
    }
  }

  _ustawSzablon(s, id) {
    this.s = s;
    this.sid = id;
    this.cof = [];
    this.pon = [];
    this.zmieniony = false;
    this.wybr = s.elementy.length ? 0 : null;
    this._odswiezListeSzablonow();
    this._wypelnijUstawienia();
    this._odswiezListe();
    this._zbudujWlasciwosci();
    this._odswiezCofanie();
    this.podglad();
  }

  _porzucic() {
    return !this.zmieniony || confirm("Porzucić niezapisane zmiany w szablonie „" + this.s.nazwa + "”?");
  }

  async _zmienSzablon() {
    const id = this.$szablon.value;
    if (id === (this.sid || "")) return;
    if (!this._porzucic()) {
      this.$szablon.value = this.sid || "";
      return;
    }
    if (id) await this.otworz(id);
  }

  nowy() {
    if (!this._porzucic()) return;
    const nazwa = prompt("Nazwa szablonu", "Nowy szablon");
    if (nazwa === null) return;
    this._ustawSzablon(this._szablonDomyslny(nazwa.trim() || "Nowy szablon"), null);
    this.zmieniony = true;
  }

  _doWyslania() {
    const s = kopia(this.s);
    for (const e of s.elementy) {
      if (e.typ === "obraz" && e.dane_ref) delete e.dane;
    }
    return s;
  }

  async zapisz(jako) {
    let id = this.sid;
    if (jako || !id) {
      const nazwa = prompt("Nazwa szablonu", this.s.nazwa || "Szablon");
      if (nazwa === null) return;
      this.s.nazwa = nazwa.trim() || "Szablon";
      this.polaUstawien["nazwa"].value = this.s.nazwa;
      id = null;
    }
    try {
      const wynik = await this.ws("szablon/zapisz", { szablon_id: id, szablon: this._doWyslania() });
      this.sid = wynik.id;
      this.d.szablony = wynik.szablony;
      this.zmieniony = false;
      this._odswiezListeSzablonow();
      this.status("Zapisano " + this.s.nazwa);
    } catch (e) {
      this.bladWs(e);
    }
  }

  async usun() {
    if (!this.sid) {
      if (!this._porzucic()) return;
      const pierwszy = this.d.szablony[0];
      if (pierwszy) await this.otworz(pierwszy.id);
      return;
    }
    if (!confirm("Usunąć szablon „" + this.s.nazwa + "”?")) return;
    try {
      const wynik = await this.ws("szablon/usun", { szablon_id: this.sid });
      this.d.szablony = wynik.szablony;
      this.sid = null;
      this.zmieniony = false;
      if (this.d.szablony.length) await this.otworz(this.d.szablony[0].id);
      else this._ustawSzablon(this._szablonDomyslny("Nowy szablon"), null);
      this.status("Usunięto szablon");
    } catch (e) {
      this.bladWs(e);
    }
  }

  async _importPliku(zdarzenie) {
    const plik = zdarzenie.target.files[0];
    zdarzenie.target.value = "";
    if (!plik || !this._porzucic()) return;
    try {
      const dane = JSON.parse(await wczytajPlik(plik, "tekst"));
      if (!dane.nazwa) dane.nazwa = plik.name.replace(/\.json$/i, "");
      const wynik = await this.ws("szablon/zapisz", { szablon: dane });
      this.d.szablony = wynik.szablony;
      await this.otworz(wynik.id);
      this.status("Zaimportowano " + plik.name);
    } catch (e) {
      this.bladWs(e);
    }
  }

  eksport() {
    const s = kopia(this.s);
    for (const e of s.elementy) delete e.dane_ref;
    const blob = new Blob([JSON.stringify(s, null, 2)], { type: "application/json" });
    const a = el("a", { href: URL.createObjectURL(blob), download: (s.nazwa || "szablon") + ".json" });
    this.shadowRoot.append(a);
    a.click();
    setTimeout(() => {
      URL.revokeObjectURL(a.href);
      a.remove();
    }, 1000);
  }

  _pokazGithub() {
    this.$ghPanel.classList.toggle("ukryty");
    if (!this.$ghPanel.classList.contains("ukryty") && this.$ghUrl.value && !this.$ghPliki.childElementCount) {
      this._githubLista();
    }
  }

  async _githubLista() {
    const url = this.$ghUrl.value.trim();
    if (!url) return;
    this.$ghPliki.innerHTML = "";
    this.status("Pobieranie listy z GitHuba...");
    try {
      const wynik = await this.ws("github/lista", { url, entry_id: this.$drukarka.value || null });
      if (!wynik.pliki.length) {
        this.$ghPliki.append(el("div", { class: "pusto", text: "Brak plików .json" }));
      }
      for (const p of wynik.pliki) {
        this.$ghPliki.append(el("label", {}, el("input", { type: "checkbox", value: p.url, checked: true }), " " + p.sciezka));
      }
      this.status("Plików: " + wynik.pliki.length);
    } catch (e) {
      this.bladWs(e);
    }
  }

  async _githubImport() {
    const urle = [...this.$ghPliki.querySelectorAll("input:checked")].map((i) => i.value);
    if (!urle.length) return;
    if (!this._porzucic()) return;
    this.status("Importowanie...");
    try {
      const wynik = await this.ws("github/importuj", { urle, entry_id: this.$drukarka.value || null });
      this.d.szablony = wynik.szablony;
      this._odswiezListeSzablonow();
      if (wynik.zaimportowane.length) await this.otworz(wynik.zaimportowane[0].id);
      const tekst = "Zaimportowano: " + wynik.zaimportowane.map((z) => z.nazwa).join(", ");
      this.status(wynik.bledy.length ? tekst + ". Błędy: " + wynik.bledy.join("; ") : tekst, !!wynik.bledy.length);
    } catch (e) {
      this.bladWs(e);
    }
  }

  // ---------------------------------------------------------------- historia

  przedZmiana(scalaj = false) {
    if (scalaj) {
      clearTimeout(this._koniecSerii);
      this._koniecSerii = setTimeout(() => (this.wSerii = false), 800);
      if (this.wSerii) return;
      this.wSerii = true;
    } else {
      this.wSerii = false;
    }
    this.cof.push(JSON.stringify(this.s));
    if (this.cof.length > 40) this.cof.shift();
    this.pon = [];
    this.zmieniony = true;
    this._odswiezCofanie();
  }

  _odswiezCofanie() {
    this.$cofnij.disabled = !this.cof.length;
    this.$ponow.disabled = !this.pon.length;
  }

  _przywroc(stan) {
    this.s = JSON.parse(stan);
    this.wSerii = false;
    this.zmieniony = true;
    if (this.wybr !== null && this.wybr >= this.s.elementy.length) this.wybr = this.s.elementy.length ? 0 : null;
    this._wypelnijUstawienia();
    this._odswiezListe();
    this._zbudujWlasciwosci();
    this._odswiezCofanie();
    this.podglad();
  }

  cofnij() {
    if (!this.cof.length) return;
    this.pon.push(JSON.stringify(this.s));
    this._przywroc(this.cof.pop());
    this.status("Cofnięto zmianę");
  }

  ponow() {
    if (!this.pon.length) return;
    this.cof.push(JSON.stringify(this.s));
    this._przywroc(this.pon.pop());
    this.status("Ponowiono zmianę");
  }

  _skroty(e) {
    if (!(e.ctrlKey || e.metaKey)) return;
    const cel = e.composedPath()[0];
    if (cel && (cel.tagName === "INPUT" || cel.tagName === "TEXTAREA")) return;
    const k = e.key.toLowerCase();
    if (k === "z" && !e.shiftKey) {
      e.preventDefault();
      this.cofnij();
    } else if (k === "y" || (k === "z" && e.shiftKey)) {
      e.preventDefault();
      this.ponow();
    } else if (k === "s") {
      e.preventDefault();
      this.zapisz(false);
    }
  }

  // ---------------------------------------------------------------- ustawienia etykiety

  _wypelnijUstawienia() {
    for (const [klucz, pole] of Object.entries(this.polaUstawien)) {
      const [grupa, nazwa] = klucz.includes(".") ? klucz.split(".") : [null, klucz];
      const w = grupa ? this.s[grupa][nazwa] : this.s[nazwa];
      pole.value = pole.type === "number" ? fmt(w) : (w ?? "");
    }
  }

  _zmianaUstawien(klucz, pole) {
    this.przedZmiana(true);
    if (klucz === "nazwa") {
      this.s.nazwa = pole.value;
      this._odswiezListeSzablonow();
      return;
    }
    const [grupa, nazwa] = klucz.split(".");
    const calkowite = ["dpi", "gestosc", "predkosc", "nr_start", "nr_krok"];
    if (nazwa === "kierunek") this.s[grupa][nazwa] = pole.value;
    else {
      const n = liczba(pole.value, null);
      if (n === null) return;
      this.s[grupa][nazwa] = calkowite.includes(nazwa) ? Math.round(n) : n;
    }
    this.zaplanujPodglad(250);
  }

  _zmienne() {
    const wynik = {};
    for (const kawalek of this.$zmienne.value.split(/[;\n]/)) {
      const i = kawalek.indexOf("=");
      if (i > 0) wynik[kawalek.slice(0, i).trim()] = kawalek.slice(i + 1).trim();
    }
    return wynik;
  }

  // ---------------------------------------------------------------- lista elementow

  _opis(e) {
    if (["tekst", "kod kreskowy", "kod QR"].includes(e.typ)) return String(e.tresc || "").replace(/\n/g, " / ").slice(0, 60);
    if (e.typ === "obraz") return (e.plik || "(brak pliku)") + "  " + fmt(e.szer_mm) + " x " + fmt(e.wys_mm) + " mm";
    if (e.typ === "ramka") return fmt(e.szer_mm) + " x " + fmt(e.wys_mm) + " mm";
    if (e.typ === "linia") return "długość " + fmt(e.szer_mm) + " mm";
    return "";
  }

  _odswiezListe() {
    this.$lista.innerHTML = "";
    if (!this.s.elementy.length) {
      this.$lista.append(el("div", { class: "pusto", text: "Brak elementów" }));
      return;
    }
    this.s.elementy.forEach((e, i) => {
      const wiersz = el("div", { class: i === this.wybr ? "wybrany" : "", onclick: () => this.wybierz(i) },
        el("span", { class: "typ", text: e.typ }), el("span", { class: "opis", text: this._opis(e) }));
      this.$lista.append(wiersz);
    });
  }

  _odswiezWierszListy(i) {
    const wiersz = this.$lista.children[i];
    if (wiersz && this.s.elementy[i]) wiersz.querySelector(".opis").textContent = this._opis(this.s.elementy[i]);
  }

  wybierz(i) {
    if (this.wybr === i) return;
    this.wybr = i;
    this._odswiezListe();
    this._zbudujWlasciwosci();
    this._rysujZaznaczenie();
  }

  dodaj(typ, nadpisz = {}) {
    this.przedZmiana();
    const e = { ...kopia(this.d.nowe[typ]), ...nadpisz };
    this.s.elementy.push(e);
    this.wybr = this.s.elementy.length - 1;
    this._odswiezListe();
    this._zbudujWlasciwosci();
    this.podglad();
    return e;
  }

  dodajObrazCaly() {
    this.dodaj("obraz", {
      x_mm: 0, y_mm: 0, szer_mm: this.s.etykieta.szer_mm, wys_mm: this.s.etykieta.wys_mm,
      dopasowanie_obrazu: this.d.listy.dopasowanie[0], metoda_obrazu: this.d.listy.metody[1],
    });
    this._dopasujPoWczytaniu = false;
    this.$plikObrazu.click();
  }

  usunElement() {
    if (this.wybr === null) return;
    this.przedZmiana();
    this.s.elementy.splice(this.wybr, 1);
    this.wybr = this.s.elementy.length ? Math.min(this.wybr, this.s.elementy.length - 1) : null;
    this._odswiezListe();
    this._zbudujWlasciwosci();
    this.podglad();
  }

  duplikuj() {
    if (this.wybr === null) return;
    this.przedZmiana();
    const k = kopia(this.s.elementy[this.wybr]);
    k.y_mm = Number(k.y_mm || 0) + 5;
    this.s.elementy.splice(this.wybr + 1, 0, k);
    this.wybr += 1;
    this._odswiezListe();
    this._zbudujWlasciwosci();
    this.podglad();
  }

  przesunNaLiscie(kierunek) {
    const i = this.wybr;
    const j = i === null ? null : i + kierunek;
    if (i === null || j < 0 || j >= this.s.elementy.length) return;
    this.przedZmiana();
    const el2 = this.s.elementy;
    [el2[i], el2[j]] = [el2[j], el2[i]];
    this.wybr = j;
    this._odswiezListe();
    this.podglad();
  }

  // ---------------------------------------------------------------- wlasciwosci

  _zbudujWlasciwosci() {
    const k = this.$wlasciwosci;
    k.innerHTML = "";
    this.polaFormularza = {};
    if (this.wybr === null || !this.s.elementy[this.wybr]) {
      k.append(el("div", { class: "pusto", text: "Zaznacz element na liście albo na podglądzie" }));
      return;
    }
    const e = this.s.elementy[this.wybr];
    const L = this.d.listy;
    const siatka = el("div", { class: "siatka" });
    k.append(siatka);

    const dodajPole = (etykieta, kontrolka, pelny = false) => {
      siatka.append(el("label", { text: etykieta }));
      siatka.append(pelny ? el("div", { style: "grid-column:span 3" }, kontrolka) : kontrolka);
    };

    const num = (klucz, krok = "0.5", calkowita = false, domyslna = 0) => {
      const i = el("input", { type: "number", step: krok });
      i.value = fmt(e[klucz] ?? domyslna);
      i.addEventListener("input", () => {
        const n = liczba(i.value, null);
        if (n === null) return;
        this._ustawPole(klucz, calkowita ? Math.round(n) : n);
      });
      this.polaFormularza[klucz] = i;
      return i;
    };

    const wybor = (klucz, lista, domyslna, liczbowa = false) => {
      const s = el("select");
      opcje(s, lista, String(e[klucz] ?? domyslna));
      s.addEventListener("change", () => this._ustawPole(klucz, liczbowa ? parseInt(s.value, 10) : s.value, false));
      this.polaFormularza[klucz] = s;
      return s;
    };

    const zaznacz = (klucz, etykieta, domyslna) => {
      const c = el("input", { type: "checkbox" });
      c.checked = !!(e[klucz] ?? domyslna);
      c.addEventListener("change", () => this._ustawPole(klucz, c.checked, false));
      return el("label", {}, c, " " + etykieta);
    };

    const suwak = (klucz, min, max, krok, domyslna) => {
      const r = el("input", { type: "range", min, max, step: krok });
      r.value = e[klucz] ?? domyslna;
      const w = el("span", { text: fmt(r.value), style: "min-width:3em;text-align:right" });
      r.addEventListener("input", () => {
        w.textContent = fmt(r.value);
        this._ustawPole(klucz, Number(r.value));
      });
      this.polaFormularza[klucz] = r;
      return el("div", { style: "display:flex;gap:6px;align-items:center" }, r, w);
    };

    const tresc = () => {
      const t = el("textarea", { spellcheck: "false" });
      t.value = e.tresc ?? "";
      t.addEventListener("input", () => this._ustawPole("tresc", t.value));
      this.polaFormularza.tresc = t;
      return t;
    };

    dodajPole("X mm", num("x_mm"));
    dodajPole("Y mm", num("y_mm"));
    dodajPole("Obrót", wybor("obrot", OBROTY, "0", true), true);

    if (e.typ === "tekst") {
      const czcionka = wybor("czcionka", this.d.czcionki, e.czcionka || this.d.czcionki[0]);
      dodajPole("Czcionka", el("div", { style: "display:flex;gap:6px" }, czcionka,
        el("button", { text: "Wgraj czcionkę", onclick: () => this.$plikCzcionki.click() })), true);
      dodajPole("Pismo mm", num("pismo_mm", "0.5", false, 4));
      dodajPole("Odstęp", num("odstep", "0.1", false, 1.2));
      dodajPole("Wyrównanie", wybor("wyrownanie", L.wyrownania, "do lewej"), true);
      dodajPole("Treść", tresc(), true);
    } else if (e.typ === "obraz") {
      dodajPole("Szer mm", num("szer_mm", "0.5", false, 20));
      dodajPole("Wys mm", num("wys_mm", "0.5", false, 20));
      const nazwa = el("span", { class: "nazwa-pliku", text: e.plik || "(brak pliku)", title: e.plik || "" });
      dodajPole("Plik", el("div", { style: "display:flex;gap:6px;align-items:center;flex-wrap:wrap" },
        el("button", { text: "Wczytaj obrazek", onclick: () => { this._dopasujPoWczytaniu = true; this.$plikObrazu.click(); } }),
        el("button", { text: "Dopasuj proporcje", onclick: () => this.dopasujProporcje() }),
        nazwa), true);
      dodajPole("Dithering", wybor("metoda_obrazu", L.metody, L.metody[1]), true);
      dodajPole("Dopasowanie", wybor("dopasowanie_obrazu", L.dopasowanie, L.dopasowanie[0]), true);
      dodajPole("", zaznacz("negatyw", "Negatyw", false), true);
      dodajPole("Jasność", suwak("jasnosc", 0.2, 2.5, 0.05, 1), true);
      dodajPole("Kontrast", suwak("kontrast", 0.2, 3, 0.05, 1), true);
      dodajPole("Próg", suwak("prog", 16, 240, 1, 128), true);
      dodajPole("", el("button", { text: "Reset suwaków", onclick: () => this._resetSuwakow() }), true);
    } else if (e.typ === "ramka") {
      dodajPole("Szer mm", num("szer_mm", "0.5", false, 20));
      dodajPole("Wys mm", num("wys_mm", "0.5", false, 10));
      dodajPole("Grubość", num("grubosc", "1", true, 2));
    } else if (e.typ === "linia") {
      dodajPole("Długość mm", num("szer_mm", "0.5", false, 20));
      dodajPole("Grubość", num("grubosc", "1", true, 2));
    } else if (e.typ === "kod kreskowy") {
      dodajPole("Wysokość mm", num("wys_mm", "0.5", false, 10));
      dodajPole("Moduł", num("modul", "1", true, 2));
      dodajPole("Symbolika", wybor("symbolika", L.symboliki, "128"));
      dodajPole("", zaznacz("czytelny", "Zapis czytelny", true));
      dodajPole("Treść", tresc(), true);
    } else if (e.typ === "kod QR") {
      dodajPole("Rozmiar komórki", num("modul", "1", true, 4));
      dodajPole("Korekcja", wybor("korekcja", L.korekcje, "M"));
      dodajPole("Treść", tresc(), true);
    }
  }

  _ustawPole(klucz, wartosc, scalaj = true) {
    if (this.wybr === null) return;
    this.przedZmiana(scalaj);
    this.s.elementy[this.wybr][klucz] = wartosc;
    this._odswiezWierszListy(this.wybr);
    this.zaplanujPodglad(klucz === "tresc" ? 250 : 150);
  }

  _resetSuwakow() {
    if (this.wybr === null) return;
    this.przedZmiana();
    Object.assign(this.s.elementy[this.wybr], { jasnosc: 1, kontrast: 1, prog: 128 });
    this._zbudujWlasciwosci();
    this.podglad();
  }

  _synchronizujFormularz() {
    if (this.wybr === null) return;
    const e = this.s.elementy[this.wybr];
    for (const klucz of ["x_mm", "y_mm", "szer_mm", "wys_mm"]) {
      const pole = this.polaFormularza[klucz];
      if (pole && this.shadowRoot.activeElement !== pole && e[klucz] !== undefined) pole.value = fmt(e[klucz]);
    }
    this._odswiezWierszListy(this.wybr);
  }

  async _wczytajObraz(zdarzenie) {
    const plik = zdarzenie.target.files[0];
    zdarzenie.target.value = "";
    if (!plik || this.wybr === null) return;
    const e = this.s.elementy[this.wybr];
    if (e.typ !== "obraz") return;
    this.status("Wczytywanie obrazka...");
    try {
      const dataUrl = await pomniejszObrazek(plik);
      const wynik = await this.ws("obraz", { dane: dataUrl });
      this.przedZmiana();
      e.dane = wynik.dane;
      e.dane_ref = wynik.dane_ref;
      e.plik = plik.name;
      e.zrodlo_px = wynik.rozmiar;
      if (this._dopasujPoWczytaniu !== false) {
        e.wys_mm = Math.max(1, Math.round((Number(e.szer_mm) * wynik.rozmiar[1] / wynik.rozmiar[0]) * 10) / 10);
      }
      this._dopasujPoWczytaniu = true;
      this._zbudujWlasciwosci();
      this._odswiezListe();
      this.podglad();
      this.status("Osadzono " + plik.name + " (" + wynik.rozmiar[0] + "x" + wynik.rozmiar[1] + " px, " + Math.round(wynik.dane.length / 1024) + " kB)");
    } catch (err) {
      this.bladWs(err);
    }
  }

  async dopasujProporcje() {
    if (this.wybr === null) return;
    const e = this.s.elementy[this.wybr];
    let rozmiar = e.zrodlo_px;
    if ((!rozmiar || rozmiar.length !== 2) && e.dane) {
      try {
        const img = await wczytajObrazek("data:image/png;base64," + e.dane);
        rozmiar = [img.naturalWidth, img.naturalHeight];
      } catch (err) {
        rozmiar = null;
      }
    }
    if (!rozmiar) {
      this.status("Element nie ma osadzonego obrazu", true);
      return;
    }
    this.przedZmiana();
    e.wys_mm = Math.max(1, Math.round((Number(e.szer_mm) * rozmiar[1] / rozmiar[0]) * 10) / 10);
    this._synchronizujFormularz();
    this.podglad();
  }

  async _wgrajCzcionke(zdarzenie) {
    const plik = zdarzenie.target.files[0];
    zdarzenie.target.value = "";
    if (!plik) return;
    this.status("Wgrywanie czcionki...");
    try {
      const wynik = await this.ws("czcionka", { nazwa: plik.name, dane: await wczytajPlik(plik) });
      this.d.czcionki = wynik.czcionki;
      if (this.wybr !== null && this.s.elementy[this.wybr].typ === "tekst") {
        this.przedZmiana();
        this.s.elementy[this.wybr].czcionka = wynik.nazwa;
      }
      this._zbudujWlasciwosci();
      this.podglad();
      this.status("Dodano czcionkę " + wynik.nazwa);
    } catch (err) {
      this.bladWs(err);
    }
  }

  // ---------------------------------------------------------------- podglad

  zaplanujPodglad(opoznienie = 150) {
    clearTimeout(this._podgladTimer);
    this._podgladTimer = setTimeout(() => this.podglad(), opoznienie);
  }

  async podglad() {
    clearTimeout(this._podgladTimer);
    if (!this.s) return;
    const nr = ++this.nrPodgladu;
    try {
      const wynik = await this.ws("podglad", { szablon: this._doWyslania(), zmienne: this._zmienne() });
      if (nr !== this.nrPodgladu) return;
      this.dots = { w: wynik.szer, h: wynik.wys };
      this.obrysy = wynik.obrysy;
      this.$img.src = "data:image/png;base64," + wynik.png;
      this._skalujPodglad();
      this.$info.textContent = fmt(this.s.etykieta.szer_mm) + " x " + fmt(this.s.etykieta.wys_mm) + " mm = " +
        wynik.szer + " x " + wynik.wys + " punktów przy " + this.s.etykieta.dpi + " dpi, elementów: " +
        this.s.elementy.length + ", polecenia natywne: " + wynik.komendy.length;
      if (this.$status.classList.contains("blad") && this._bladPodgladu) this.status("");
      this._bladPodgladu = false;
    } catch (e) {
      if (nr !== this.nrPodgladu) return;
      this._bladPodgladu = true;
      this.bladWs(e);
    }
  }

  _skalujPodglad() {
    if (!this.dots.w) return;
    const dostepna = Math.max(100, this.$podglad.clientWidth - 24);
    let skala = Math.min(dostepna / this.dots.w, 520 / this.dots.h, 4);
    if (skala >= 1) skala = Math.floor(skala * 4) / 4;
    this.skala = skala;
    this.$img.style.width = Math.round(this.dots.w * skala) + "px";
    this.$img.style.height = Math.round(this.dots.h * skala) + "px";
    this._rysujZaznaczenie();
  }

  _obrysWybranego() {
    return this.obrysy.find((o) => o.indeks === this.wybr) || null;
  }

  _skalowalny(i) {
    const e = this.s.elementy[i];
    return !!e && ["obraz", "ramka", "linia", "kod kreskowy"].includes(e.typ);
  }

  _rysujZaznaczenie(obrys) {
    obrys = obrys || this._obrysWybranego();
    if (!obrys) {
      this.$zazn.style.display = "none";
      return;
    }
    const s = this.skala;
    Object.assign(this.$zazn.style, {
      display: "block",
      left: obrys.x * s - 2 + "px",
      top: obrys.y * s - 2 + "px",
      width: obrys.w * s + 4 + "px",
      height: obrys.h * s + 4 + "px",
    });
    this.$uchwyt.style.display = this._skalowalny(obrys.indeks) ? "block" : "none";
  }

  _naPunkty(zdarzenie) {
    const r = this.$kartka.getBoundingClientRect();
    return [(zdarzenie.clientX - r.left) / this.skala, (zdarzenie.clientY - r.top) / this.skala];
  }

  _trafiony(x, y) {
    const margines = 6 / this.skala;
    for (let n = this.obrysy.length - 1; n >= 0; n--) {
      const o = this.obrysy[n];
      const prawy = o.x + o.w;
      const dolny = o.y + o.h;
      if (this._skalowalny(o.indeks) && Math.abs(x - prawy) <= margines && Math.abs(y - dolny) <= margines) {
        return [o.indeks, "skalowanie"];
      }
      const wObszarze = o.x - margines <= x && x <= prawy + margines && o.y - margines <= y && y <= dolny + margines;
      if (!wObszarze) continue;
      const e = this.s.elementy[o.indeks];
      if (e && e.typ === "ramka") {
        const g = Math.max(margines, Number(e.grubosc || 2) + margines);
        const przyKrawedzi = Math.abs(x - o.x) <= g || Math.abs(x - prawy) <= g || Math.abs(y - o.y) <= g || Math.abs(y - dolny) <= g;
        if (!przyKrawedzi) continue;
      }
      return [o.indeks, "przesuwanie"];
    }
    return [null, null];
  }

  _naKlik(zdarzenie) {
    if (zdarzenie.button !== 0) return;
    this.$podglad.focus();
    const [x, y] = this._naPunkty(zdarzenie);
    const [indeks, tryb] = this._trafiony(x, y);
    if (indeks === null) {
      this.ciag = null;
      this.wybr = null;
      this._odswiezListe();
      this._zbudujWlasciwosci();
      this._rysujZaznaczenie();
      return;
    }
    if (indeks !== this.wybr) {
      this.wybr = indeks;
      this._odswiezListe();
      this._zbudujWlasciwosci();
    }
    const obrys = this._obrysWybranego();
    this.ciag = {
      tryb, x, y, poruszony: false,
      bazowe: kopia(this.s.elementy[indeks]),
      obrys: obrys ? { ...obrys } : null,
    };
    this.$kartka.setPointerCapture(zdarzenie.pointerId);
    this._rysujZaznaczenie();
    zdarzenie.preventDefault();
  }

  _naRuchu(zdarzenie) {
    const [x, y] = this._naPunkty(zdarzenie);
    if (!this.ciag) {
      const [, tryb] = this._trafiony(x, y);
      this.$kartka.style.cursor = tryb === "skalowanie" ? "nwse-resize" : tryb === "przesuwanie" ? "move" : "default";
      return;
    }
    const c = this.ciag;
    let dx = x - c.x;
    let dy = y - c.y;
    if (zdarzenie.shiftKey) {
      if (Math.abs(dx) >= Math.abs(dy)) dy = 0;
      else dx = 0;
    }
    if (!c.poruszony && Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
    if (!c.poruszony) this.przedZmiana();
    c.poruszony = true;
    const naMm = 25.4 / Math.max(1, Number(this.s.etykieta.dpi) || 203);
    const e = this.s.elementy[this.wybr];
    const b = c.bazowe;
    const obrys = c.obrys ? { ...c.obrys } : null;
    if (c.tryb === "przesuwanie") {
      e.x_mm = Math.max(0, Math.round((Number(b.x_mm || 0) + dx * naMm) * 10) / 10);
      e.y_mm = Math.max(0, Math.round((Number(b.y_mm || 0) + dy * naMm) * 10) / 10);
      if (obrys) {
        obrys.x += (e.x_mm - Number(b.x_mm || 0)) / naMm;
        obrys.y += (e.y_mm - Number(b.y_mm || 0)) / naMm;
      }
    } else {
      if ("szer_mm" in e) {
        e.szer_mm = Math.max(1, Math.round((Number(b.szer_mm || 10) + dx * naMm) * 10) / 10);
        if (obrys) obrys.w = Math.max(1, obrys.w + (e.szer_mm - Number(b.szer_mm || 10)) / naMm);
      }
      if ("wys_mm" in e) {
        e.wys_mm = Math.max(1, Math.round((Number(b.wys_mm || 10) + dy * naMm) * 10) / 10);
        if (obrys) obrys.h = Math.max(1, obrys.h + (e.wys_mm - Number(b.wys_mm || 10)) / naMm);
      }
    }
    if (obrys) this._rysujZaznaczenie(obrys);
    this._synchronizujFormularz();
    this.zaplanujPodglad(120);
  }

  _naPuszczeniu(zdarzenie) {
    if (!this.ciag) return;
    const poruszony = this.ciag.poruszony;
    this.ciag = null;
    try {
      this.$kartka.releasePointerCapture(zdarzenie.pointerId);
    } catch (e) {
      /* nic */
    }
    if (poruszony) this.podglad();
  }

  _naKlawiszu(zdarzenie) {
    if (this.wybr === null) return;
    if (zdarzenie.key === "Delete") {
      zdarzenie.preventDefault();
      this.usunElement();
      return;
    }
    const krok = zdarzenie.shiftKey ? 0.1 : 0.5;
    const ruchy = { ArrowLeft: [-krok, 0], ArrowRight: [krok, 0], ArrowUp: [0, -krok], ArrowDown: [0, krok] };
    const ruch = ruchy[zdarzenie.key];
    if (!ruch) return;
    zdarzenie.preventDefault();
    this.przedZmiana(true);
    const e = this.s.elementy[this.wybr];
    e.x_mm = Math.max(0, Math.round((Number(e.x_mm || 0) + ruch[0]) * 100) / 100);
    e.y_mm = Math.max(0, Math.round((Number(e.y_mm || 0) + ruch[1]) * 100) / 100);
    this._synchronizujFormularz();
    this.zaplanujPodglad(100);
  }

  // ---------------------------------------------------------------- drukarka

  async _zajmij(opis, funkcja) {
    if (this.zajety) return;
    this.zajety = true;
    this.$druk.disabled = true;
    this.status(opis);
    try {
      await funkcja();
    } catch (e) {
      this.bladWs(e);
    } finally {
      this.zajety = false;
      this.$druk.disabled = false;
    }
  }

  drukuj() {
    if (!this.s.elementy.length) {
      this.status("Dodaj przynajmniej jeden element", true);
      return;
    }
    const kopie = Math.max(1, Math.min(9999, Math.round(liczba(this.$kopie.value, 1))));
    return this._zajmij("Wysyłanie...", async () => {
      const w = await this.ws("drukuj", {
        entry_id: this.$drukarka.value || null, szablon: this._doWyslania(), kopie, zmienne: this._zmienne(),
      });
      this.status("Wysłano " + w.zadan + " zadań, " + w.bajtow + " bajtów" + (w.adres ? " (" + w.adres + ")" : ""));
    });
  }

  kalibruj() {
    return this._zajmij("Kalibracja czujnika przerwy...", async () => {
      await this.ws("kalibruj", { entry_id: this.$drukarka.value || null, szablon: this._doWyslania() });
      this.status("Wysłano kalibrację");
    });
  }

  diagnostyka() {
    return this._zajmij("Odpytywanie drukarki...", async () => {
      const w = await this.ws("diagnostyka", { entry_id: this.$drukarka.value || null });
      const tabela = el("table");
      for (const [k, v] of Object.entries(w)) tabela.append(el("tr", {}, el("td", { text: k }), el("td", { text: String(v) })));
      this.$diagTresc.innerHTML = "";
      this.$diagTresc.append(tabela);
      this.$diag.classList.remove("ukryty");
      this.status("Odczyt zakończony");
    });
  }
}

if (!customElements.get("etykieciarka-card")) {
  customElements.define("etykieciarka-card", EtykieciarkaCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "etykieciarka-card",
    name: "Etykieciarka",
    description: "Edytor i druk etykiet TSPL",
    preview: false,
  });
  console.info("%c ETYKIECIARKA %c " + ETYKIECIARKA_WERSJA, "background:#1a6fb4;color:#fff", "");
}
