"""
Rdzen Etykieciarki: renderowanie szablonu, obrobka obrazu, TSPL, siec.

Modul nie zalezy od Home Assistanta ani od Tk, wszystkie funkcje sa
synchroniczne i w HA sa wywolywane w puli watkow (executor).
Format szablonu jest ten sam co w programie na PC, wiec pliki JSON
mozna przenosic w obie strony.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import io
import ipaddress
import os
import re
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

try:
    import qrcode as _qrcode

    QR_DOSTEPNY = True
except ImportError:  # pragma: no cover
    QR_DOSTEPNY = False

try:
    DITHER_NONE = Image.Dither.NONE
    DITHER_FS = Image.Dither.FLOYDSTEINBERG
    RESAMPLE = Image.Resampling.LANCZOS
    NEAREST = Image.Resampling.NEAREST
    AFFINE = Image.Transform.AFFINE
except AttributeError:  # pragma: no cover
    DITHER_NONE = Image.NONE
    DITHER_FS = Image.FLOYDSTEINBERG
    RESAMPLE = Image.LANCZOS
    NEAREST = Image.NEAREST
    AFFINE = Image.AFFINE


TIMEOUT = 5.0

BAYER8 = [
    [0, 32, 8, 40, 2, 34, 10, 42],
    [48, 16, 56, 24, 50, 18, 58, 26],
    [12, 44, 4, 36, 14, 46, 6, 38],
    [60, 28, 52, 20, 62, 30, 54, 22],
    [3, 35, 11, 43, 1, 33, 9, 41],
    [51, 19, 59, 27, 49, 17, 57, 25],
    [15, 47, 7, 39, 13, 45, 5, 37],
    [63, 31, 55, 23, 61, 29, 53, 21],
]

METODY = ["Floyd-Steinberg", "Atkinson", "Bayer 8x8", "Prog (bez ditheringu)"]
DOPASOWANIE = ["Zmiesc calosc", "Wypelnij i przytnij", "Rozciagnij", "Bez skalowania"]
TYPY_ELEMENTOW = ["tekst", "obraz", "ramka", "linia", "kod kreskowy", "kod QR"]
SYMBOLIKI = ["128", "39", "EAN13", "93", "ITF14"]
WYROWNANIA = ["do lewej", "wysrodkowany", "do prawej"]
KOREKCJE_QR = ["L", "M", "Q", "H"]

MAKS_BOK_ZRODLA = 900

DOMYSLNA_ETYKIETA = {"szer_mm": 57.0, "wys_mm": 43.0, "przerwa_mm": 2.0, "dpi": 203}
DOMYSLNY_WYDRUK = {
    "gestosc": 8,
    "predkosc": 4,
    "kierunek": "1",
    "nr_start": 1,
    "nr_krok": 1,
}


# ---------------------------------------------------------------------------
# Czcionki
# ---------------------------------------------------------------------------

KATALOGI_SYSTEMOWE = [
    "/usr/share/fonts",
    "/usr/local/share/fonts",
    os.path.expanduser("~/.fonts"),
    os.path.expanduser("~/.local/share/fonts"),
    "/Library/Fonts",
    "/System/Library/Fonts",
]
if os.name == "nt":  # pragma: no cover
    KATALOGI_SYSTEMOWE.append(os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts"))

PREFEROWANE = [
    "Carlito-Regular",
    "Arimo-Regular",
    "DejaVuSans",
    "LiberationSans-Regular",
    "calibri",
    "arial",
    "segoeui",
    "tahoma",
    "verdana",
    "DejaVuSansMono",
]

WBUDOWANA = "(wbudowana)"

# Czcionki zastepcze o metryce zgodnej z czcionkami Windows, na licencji OFL,
# pobierane z repozytorium Google Fonts przypietego do konkretnego commita.
# Kazdy plik jest sprawdzany suma SHA-256 przed zapisem.
ZRODLO_ZAMIENNIKOW = (
    "https://raw.githubusercontent.com/google/fonts/1179807583d55291a13604e30b6affd988d08bb4/ofl/"
)
PLIKI_ZAMIENNIKOW = {
    "Carlito-Regular.ttf": ("carlito/Carlito-Regular.ttf", "f6418f708baede9789daef5d458c0f53d2a888af9820e8062934e504fedc6595"),
    "Carlito-Bold.ttf": ("carlito/Carlito-Bold.ttf", "bb5d20f79b82599ec72983597437373a80f2d2085fa91fc144fd74e876a594db"),
    "Carlito-Italic.ttf": ("carlito/Carlito-Italic.ttf", "0b019225e58d702bfedcbd35c21696769f8ee115cb6343f84c2f240312450d1c"),
    "Carlito-BoldItalic.ttf": ("carlito/Carlito-BoldItalic.ttf", "b32928186c119599e03ca6a1ffc680fdcb7fac95772f4b95d989cf6cd3861517"),
    "Arimo[wght].ttf": ("arimo/Arimo%5Bwght%5D.ttf", "e43898b143ec826ac8cb4034816458a7047fbe0836558de2a1f8c6223ae3e0ca"),
    "Arimo-Italic[wght].ttf": ("arimo/Arimo-Italic%5Bwght%5D.ttf", "a80fc54fd0233c1dfe298577c4d00f5ae81d5bb83510975e473c47e699b7f4ed"),
    "Tinos-Regular.ttf": ("tinos/Tinos-Regular.ttf", "60a0e8ef0c04dd5dd69ffe91025fa2ae5836cbd35600a82ba031977557e2cb61"),
    "Tinos-Bold.ttf": ("tinos/Tinos-Bold.ttf", "393269dbab8899f938db19783eca5eac92eb431f7ae0ab45b8349ca895f1a06b"),
    "Tinos-Italic.ttf": ("tinos/Tinos-Italic.ttf", "5942266ed398b155d7dc23e36833e7ec6be988f2439bdbeb8ef1bede808eaa91"),
    "Tinos-BoldItalic.ttf": ("tinos/Tinos-BoldItalic.ttf", "a5de79f0fe863ea0954757acb3d47b3ccd0a930ce3dd5b97230cd3866790a06e"),
    "Cousine-Regular.ttf": ("cousine/Cousine-Regular.ttf", "1da22250675fc4c42fcf3a9736c44bc0570516105331443b663fd5cfbd1412fe"),
    "Cousine-Bold.ttf": ("cousine/Cousine-Bold.ttf", "17c8a7245156d2253531c9e529474937b09d9f641c5ae7695c5e33f22822eef4"),
    "Cousine-Italic.ttf": ("cousine/Cousine-Italic.ttf", "ea2a76ae3d0ece9cd59f0d30fdc08dd70e8f5f457beee5b0852a7b50c2286c7c"),
    "Cousine-BoldItalic.ttf": ("cousine/Cousine-BoldItalic.ttf", "848e858726fee0ae27b754e4cd6a2755209bf1428a8c91f747696d58c33906c3"),
}

# Nazwa kroju -> (plik, waga osi wght dla czcionek zmiennych albo None)
ZAMIENNIKI = {
    "Arimo-Regular": ("Arimo[wght].ttf", 400),
    "Arimo-Bold": ("Arimo[wght].ttf", 700),
    "Arimo-Italic": ("Arimo-Italic[wght].ttf", 400),
    "Arimo-BoldItalic": ("Arimo-Italic[wght].ttf", 700),
}

# Nazwy plikow i rodzin z Windows -> zamiennik o tej samej metryce
ALIASY = {
    "calibri": "Carlito-Regular", "calibrib": "Carlito-Bold",
    "calibrii": "Carlito-Italic", "calibriz": "Carlito-BoldItalic",
    "arial": "Arimo-Regular", "arialbd": "Arimo-Bold",
    "ariali": "Arimo-Italic", "arialbi": "Arimo-BoldItalic",
    "times": "Tinos-Regular", "timesbd": "Tinos-Bold",
    "timesi": "Tinos-Italic", "timesbi": "Tinos-BoldItalic",
    "times new roman": "Tinos-Regular",
    "cour": "Cousine-Regular", "courbd": "Cousine-Bold",
    "couri": "Cousine-Italic", "courbi": "Cousine-BoldItalic",
    "courier new": "Cousine-Regular",
}

_CZCIONKI: dict[str, str] = {}
_KATALOGI_DODATKOWE: list[str] = []
_BLOKADA_CZCIONEK = threading.Lock()


def ustaw_katalogi_czcionek(katalogi):
    """Dodatkowe katalogi (np. czcionki wgrane przez UI) i ponowne skanowanie."""
    with _BLOKADA_CZCIONEK:
        _KATALOGI_DODATKOWE[:] = [k for k in katalogi if k]
    odswiez_czcionki()


def odswiez_czcionki():
    znalezione = {}
    pliki_wg_nazwy = {}
    # dodatkowe pierwsze, zeby wgrana czcionka wygrywala z systemowa
    for katalog in list(_KATALOGI_DODATKOWE) + KATALOGI_SYSTEMOWE:
        if not os.path.isdir(katalog):
            continue
        for korzen, _k, pliki in os.walk(katalog):
            for plik in sorted(pliki):
                if plik.lower().endswith((".ttf", ".otf")):
                    sciezka = os.path.join(korzen, plik)
                    pliki_wg_nazwy.setdefault(plik, sciezka)
                    nazwa = os.path.splitext(plik)[0]
                    if "[" not in nazwa:
                        znalezione.setdefault(nazwa, sciezka)

    # odmiany czcionek zmiennych jako osobne kroje
    for nazwa, (plik, waga) in ZAMIENNIKI.items():
        if plik in pliki_wg_nazwy:
            znalezione.setdefault(nazwa, "{0}#{1}".format(pliki_wg_nazwy[plik], waga))

    # nazwy z Windows wskazuja zamiennik, chyba ze prawdziwy plik jest dostepny
    for alias, cel in ALIASY.items():
        if alias not in znalezione and cel in znalezione:
            znalezione[alias] = znalezione[cel]

    with _BLOKADA_CZCIONEK:
        _CZCIONKI.clear()
        _CZCIONKI.update(znalezione)
    _PAMIEC_CZCIONEK.clear()


def _sciezka_czcionki(nazwa):
    """Sciezka kroju po nazwie, bez rozrozniania wielkosci liter."""
    with _BLOKADA_CZCIONEK:
        if nazwa in _CZCIONKI:
            return _CZCIONKI[nazwa]
        szukana = str(nazwa or "").strip().lower()
        for klucz, sciezka in _CZCIONKI.items():
            if klucz.lower() == szukana:
                return sciezka
    return None


def _otworz_czcionke(sciezka, rozmiar_px):
    plik, _, waga = sciezka.partition("#")
    czcionka = ImageFont.truetype(plik, rozmiar_px)
    if waga:
        try:
            czcionka.set_variation_by_axes([int(waga)])
        except Exception:
            pass
    return czcionka


def brakujace_zamienniki(katalog):
    return [p for p in PLIKI_ZAMIENNIKOW if not os.path.isfile(os.path.join(katalog, p))]


def pobierz_zamienniki(katalog, limit=60):
    """
    Pobiera brakujace czcionki zastepcze do katalogu.
    Zwraca (pobrane, bledy). Plik z niezgodna suma SHA-256 jest odrzucany.
    """
    import urllib.request

    os.makedirs(katalog, exist_ok=True)
    pobrane, bledy = [], []
    for plik in brakujace_zamienniki(katalog):
        sciezka_zdalna, suma = PLIKI_ZAMIENNIKOW[plik]
        try:
            zapytanie = urllib.request.Request(
                ZRODLO_ZAMIENNIKOW + sciezka_zdalna, headers={"User-Agent": "etykieciarka-ha"}
            )
            with urllib.request.urlopen(zapytanie, timeout=limit) as odpowiedz:
                dane = odpowiedz.read(5 * 1024 * 1024)
        except Exception as err:
            bledy.append("{0}: {1}".format(plik, err))
            continue
        if hashlib.sha256(dane).hexdigest() != suma:
            bledy.append("{0}: niezgodna suma kontrolna".format(plik))
            continue
        tymczasowy = os.path.join(katalog, plik + ".tmp")
        with open(tymczasowy, "wb") as uchwyt:
            uchwyt.write(dane)
        os.replace(tymczasowy, os.path.join(katalog, plik))
        pobrane.append(plik)
    if pobrane:
        odswiez_czcionki()
    return pobrane, bledy


def lista_czcionek():
    with _BLOKADA_CZCIONEK:
        nazwy = list(_CZCIONKI.keys())
    wszystkie = sorted(nazwy, key=lambda s: s.lower())
    czolo = [n for n in PREFEROWANE if n in nazwy]
    reszta = [n for n in wszystkie if n not in czolo]
    return [WBUDOWANA] + czolo + reszta


def domyslna_czcionka():
    lista = lista_czcionek()
    return lista[1] if len(lista) > 1 else WBUDOWANA


_PAMIEC_CZCIONEK: dict = {}


def wczytaj_czcionke(nazwa, rozmiar_px):
    rozmiar_px = max(6, int(rozmiar_px))
    klucz = (nazwa, rozmiar_px)
    if klucz in _PAMIEC_CZCIONEK:
        return _PAMIEC_CZCIONEK[klucz]

    czcionka = None
    sciezka = _sciezka_czcionki(nazwa)
    with _BLOKADA_CZCIONEK:
        zapasowe = [_CZCIONKI[n] for n in PREFEROWANE if n in _CZCIONKI]
    kolejka = ([sciezka] if sciezka else []) + ([] if nazwa == WBUDOWANA else zapasowe)
    for kandydat in kolejka:
        try:
            czcionka = _otworz_czcionke(kandydat, rozmiar_px)
            break
        except Exception:
            continue
    if czcionka is None:
        try:
            czcionka = ImageFont.load_default(size=rozmiar_px)
        except TypeError:  # pragma: no cover - Pillow < 10.1
            czcionka = ImageFont.load_default()

    _PAMIEC_CZCIONEK[klucz] = czcionka
    if len(_PAMIEC_CZCIONEK) > 200:
        _PAMIEC_CZCIONEK.pop(next(iter(_PAMIEC_CZCIONEK)))
    return czcionka


ZNACZNIKI = {"b": "pogrubienie", "strong": "pogrubienie", "i": "kursywa", "em": "kursywa", "u": "podkreslenie"}
ENCJE = {"&lt;": "<", "&gt;": ">", "&amp;": "&", "&nbsp;": " ", "&quot;": '"'}
PRZYROSTKI = {
    (True, False): ["bd", "b", "-Bold", "-bold", "Bold"],
    (False, True): ["i", "-Italic", "-Oblique", "-italic", "Italic"],
    (True, True): ["bi", "z", "-BoldItalic", "-BoldOblique", "BoldItalic"],
}


def odkoduj_encje(tekst):
    for encja, znak in ENCJE.items():
        tekst = tekst.replace(encja, znak)
    return tekst


def analizuj_znaczniki(tekst):
    """Rozklada tresc na linie, a linie na fragmenty o jednolitym stylu."""
    linie = [[]]
    aktywne = []
    for token in re.split(r"(<[^<>]*>)", tekst):
        if not token:
            continue
        znacznik = None
        if token.startswith("<") and token.endswith(">"):
            wnetrze = token[1:-1].strip().rstrip("/").strip().lower()
            zamykajacy = wnetrze.startswith("/")
            nazwa = wnetrze.lstrip("/").strip()
            if nazwa == "br":
                linie.append([])
                continue
            if nazwa in ZNACZNIKI:
                znacznik = (ZNACZNIKI[nazwa], zamykajacy)
        if znacznik is not None:
            atrybut, zamykajacy = znacznik
            if zamykajacy:
                if atrybut in aktywne:
                    aktywne.remove(atrybut)
            else:
                aktywne.append(atrybut)
            continue
        for indeks, kawalek in enumerate(odkoduj_encje(token).split("\n")):
            if indeks:
                linie.append([])
            if kawalek:
                linie[-1].append(
                    {
                        "tekst": kawalek,
                        "pogrubienie": "pogrubienie" in aktywne,
                        "kursywa": "kursywa" in aktywne,
                        "podkreslenie": "podkreslenie" in aktywne,
                    }
                )
    return linie


def wariant_czcionki(nazwa, pogrubienie, kursywa):
    """Zwraca (nazwa, emulacja pogrubienia, emulacja kursywy)."""
    if not pogrubienie and not kursywa:
        return nazwa, False, False
    rdzen = nazwa
    for koncowka in ("-Regular", "-regular", "Regular"):
        if rdzen.endswith(koncowka) and len(rdzen) > len(koncowka):
            rdzen = rdzen[: -len(koncowka)]
            break
    for przyrostek in PRZYROSTKI[(pogrubienie, kursywa)]:
        for podstawa in (nazwa, rdzen):
            if _sciezka_czcionki(podstawa + przyrostek):
                return podstawa + przyrostek, False, False
    return nazwa, pogrubienie, kursywa


# ---------------------------------------------------------------------------
# Obrazy
# ---------------------------------------------------------------------------

_ZRODLA_OBRAZOW: dict = {}
_BITMAPY_OBRAZOW: dict = {}
LIMIT_PAMIECI = 24


def _odchudz(pamiec):
    while len(pamiec) > LIMIT_PAMIECI:
        pamiec.pop(next(iter(pamiec)))


def _splaszcz_przezroczystosc(obraz):
    if obraz.mode in ("RGBA", "LA", "P", "PA"):
        obraz = obraz.convert("RGBA")
        tlo = Image.new("RGBA", obraz.size, (255, 255, 255, 255))
        obraz = Image.alpha_composite(tlo, obraz)
    return obraz


def zakoduj_obraz(surowe: bytes, maks_bok=MAKS_BOK_ZRODLA):
    """Bajty dowolnego pliku graficznego -> (base64 PNG w skali szarosci, (w, h))."""
    obraz = Image.open(io.BytesIO(surowe))
    obraz.load()
    obraz = _splaszcz_przezroczystosc(obraz).convert("L")
    dluzszy = max(obraz.size)
    if dluzszy > maks_bok:
        skala = maks_bok / float(dluzszy)
        obraz = obraz.resize(
            (max(1, int(obraz.width * skala)), max(1, int(obraz.height * skala))), RESAMPLE
        )
    bufor = io.BytesIO()
    obraz.save(bufor, format="PNG", optimize=True)
    return base64.b64encode(bufor.getvalue()).decode("ascii"), obraz.size


def odkoduj_obraz(dane):
    if not dane:
        return None
    klucz = hashlib.md5(dane.encode("ascii", "ignore")).hexdigest()
    if klucz in _ZRODLA_OBRAZOW:
        return _ZRODLA_OBRAZOW[klucz]
    try:
        obraz = Image.open(io.BytesIO(base64.b64decode(dane)))
        obraz.load()
        obraz = obraz.convert("L")
    except Exception:
        return None
    _ZRODLA_OBRAZOW[klucz] = obraz
    _odchudz(_ZRODLA_OBRAZOW)
    return obraz


def mm_na_punkty(mm, dpi):
    return int(round(float(mm) * float(dpi) / 25.4))


def dither_atkinson(szary):
    w, h = szary.size
    px = [float(v) for v in szary.getdata()]
    for y in range(h):
        wiersz = y * w
        for x in range(w):
            i = wiersz + x
            stary = px[i]
            nowy = 255.0 if stary >= 128.0 else 0.0
            px[i] = nowy
            blad = (stary - nowy) / 8.0
            if blad == 0.0:
                continue
            for dx, dy in ((1, 0), (2, 0), (-1, 1), (0, 1), (1, 1), (0, 2)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h:
                    px[ny * w + nx] += blad
    wynik = Image.new("L", (w, h))
    wynik.putdata([0 if v < 128 else 255 for v in px])
    return wynik.convert("1", dither=DITHER_NONE)


def dither_bayer(szary):
    w, h = szary.size
    zrodlo = szary.load()
    wynik = Image.new("1", (w, h))
    cel = wynik.load()
    for y in range(h):
        rzad = BAYER8[y % 8]
        for x in range(w):
            prog = (rzad[x % 8] + 0.5) * 255.0 / 64.0
            cel[x, y] = 1 if zrodlo[x, y] > prog else 0
    return wynik


def dither_prog(szary, prog=128):
    return szary.point(lambda p: 255 if p > prog else 0).convert("1", dither=DITHER_NONE)


def przygotuj_obraz(zrodlo, szer_dots, wys_dots, ustawienia):
    """Skalowanie, korekcja tonalna i konwersja do bitmapy 1-bitowej."""
    obraz = _splaszcz_przezroczystosc(zrodlo.copy())
    obrot = int(ustawienia.get("obrot", 0) or 0)
    if obrot:
        obraz = obraz.convert("L").rotate(-obrot, expand=True, fillcolor=255)
    obraz = obraz.convert("L")

    tryb = ustawienia.get("dopasowanie", DOPASOWANIE[0])
    plotno = Image.new("L", (szer_dots, wys_dots), 255)

    if tryb == "Rozciagnij":
        plotno.paste(obraz.resize((szer_dots, wys_dots), RESAMPLE), (0, 0))
    elif tryb == "Wypelnij i przytnij":
        skala = max(szer_dots / obraz.width, wys_dots / obraz.height)
        obraz = obraz.resize(
            (max(1, int(round(obraz.width * skala))), max(1, int(round(obraz.height * skala)))),
            RESAMPLE,
        )
        lewo = (obraz.width - szer_dots) // 2
        gora = (obraz.height - wys_dots) // 2
        plotno.paste(obraz.crop((lewo, gora, lewo + szer_dots, gora + wys_dots)), (0, 0))
    elif tryb == "Bez skalowania":
        plotno.paste(obraz, (max(0, (szer_dots - obraz.width) // 2), max(0, (wys_dots - obraz.height) // 2)))
    else:
        skala = min(szer_dots / obraz.width, wys_dots / obraz.height)
        obraz = obraz.resize(
            (max(1, int(round(obraz.width * skala))), max(1, int(round(obraz.height * skala)))),
            RESAMPLE,
        )
        plotno.paste(obraz, ((szer_dots - obraz.width) // 2, (wys_dots - obraz.height) // 2))

    obraz = plotno
    jasnosc = float(ustawienia.get("jasnosc", 1.0))
    if abs(jasnosc - 1.0) > 0.01:
        obraz = ImageEnhance.Brightness(obraz).enhance(jasnosc)
    kontrast = float(ustawienia.get("kontrast", 1.0))
    if abs(kontrast - 1.0) > 0.01:
        obraz = ImageEnhance.Contrast(obraz).enhance(kontrast)
    if ustawienia.get("negatyw"):
        obraz = ImageOps.invert(obraz)

    metoda = ustawienia.get("metoda", METODY[0])
    if metoda == "Atkinson":
        return dither_atkinson(obraz)
    if metoda == "Bayer 8x8":
        return dither_bayer(obraz)
    if metoda == "Prog (bez ditheringu)":
        return dither_prog(obraz, int(ustawienia.get("prog", 128)))
    return obraz.convert("1", dither=DITHER_FS)


def spakuj_bitmape(bitmapa):
    """Obraz 1-bitowy -> (bajty_szerokosci, wysokosc, dane TSPL BITMAP). Bit 1 = bialy."""
    bitmapa = bitmapa.convert("1", dither=DITHER_NONE)
    w, h = bitmapa.size
    bajty_szer = (w + 7) // 8
    if bajty_szer * 8 != w:
        plotno = Image.new("1", (bajty_szer * 8, h), 1)
        plotno.paste(bitmapa, (0, 0))
        bitmapa = plotno
    return bajty_szer, h, bitmapa.tobytes()


def bitmapa_pusta(bitmapa):
    return bitmapa.convert("L").getextrema()[0] == 255


# ---------------------------------------------------------------------------
# Szablon
# ---------------------------------------------------------------------------


def nowy_element(typ):
    wspolne = {"typ": typ, "x_mm": 3.0, "y_mm": 3.0, "obrot": 0}
    if typ == "tekst":
        wspolne.update(
            {"tresc": "Nowy tekst", "czcionka": domyslna_czcionka(), "pismo_mm": 4.0,
             "wyrownanie": "do lewej", "odstep": 1.2}
        )
    elif typ == "obraz":
        wspolne.update(
            {"szer_mm": 20.0, "wys_mm": 20.0, "dane": "", "plik": "",
             "metoda_obrazu": METODY[1], "dopasowanie_obrazu": DOPASOWANIE[0],
             "negatyw": False, "jasnosc": 1.0, "kontrast": 1.0, "prog": 128}
        )
    elif typ == "ramka":
        wspolne.update({"szer_mm": 20.0, "wys_mm": 10.0, "grubosc": 2})
    elif typ == "linia":
        wspolne.update({"szer_mm": 20.0, "grubosc": 2})
    elif typ == "kod kreskowy":
        wspolne.update({"tresc": "123456789", "symbolika": "128", "wys_mm": 10.0, "modul": 2, "czytelny": True})
    elif typ == "kod QR":
        wspolne.update({"tresc": "https://", "modul": 4, "korekcja": "M"})
    return wspolne


def nowy_szablon(nazwa="Nowy szablon"):
    return {
        "wersja": 1,
        "nazwa": nazwa,
        "etykieta": dict(DOMYSLNA_ETYKIETA),
        "wydruk": dict(DOMYSLNY_WYDRUK),
        "elementy": [],
    }


def szablon_przykladowy():
    szablon = nowy_szablon("Przyklad")
    czcionka = domyslna_czcionka()
    szablon["elementy"] = [
        {"typ": "tekst", "tresc": "Bad Ideas Workshop", "x_mm": 3.0, "y_mm": 3.0, "obrot": 0,
         "czcionka": czcionka, "pismo_mm": 4.5, "wyrownanie": "do lewej", "odstep": 1.2},
        {"typ": "linia", "x_mm": 3.0, "y_mm": 9.5, "obrot": 0, "szer_mm": 51.0, "grubosc": 2},
        {"typ": "tekst", "tresc": "Element: {nr:04}\nData: {data}", "x_mm": 3.0, "y_mm": 12.0,
         "obrot": 0, "czcionka": czcionka, "pismo_mm": 3.0, "wyrownanie": "do lewej", "odstep": 1.3},
        {"typ": "kod kreskowy", "tresc": "{nr:06}", "x_mm": 3.0, "y_mm": 24.0, "obrot": 0,
         "symbolika": "128", "wys_mm": 12.0, "modul": 2, "czytelny": True},
    ]
    return szablon


def normalizuj_szablon(dane):
    """Sprawdza i uzupelnia szablon. Rzuca ValueError przy zlym formacie."""
    if not isinstance(dane, dict) or not isinstance(dane.get("elementy"), list):
        raise ValueError("To nie jest szablon etykiety (brak listy 'elementy')")
    wynik = nowy_szablon(str(dane.get("nazwa") or "Szablon"))
    etykieta = dane.get("etykieta") or {}
    for klucz, domyslna in DOMYSLNA_ETYKIETA.items():
        try:
            wynik["etykieta"][klucz] = type(domyslna)(etykieta.get(klucz, domyslna))
        except (TypeError, ValueError):
            pass
    wydruk = dane.get("wydruk") or {}
    for klucz, domyslna in DOMYSLNY_WYDRUK.items():
        try:
            wynik["wydruk"][klucz] = type(domyslna)(wydruk.get(klucz, domyslna))
        except (TypeError, ValueError):
            pass
    wynik["elementy"] = [dict(e) for e in dane["elementy"] if isinstance(e, dict) and e.get("typ") in TYPY_ELEMENTOW]
    return wynik


WZOR_POLA_NR = re.compile(r"\{nr:0?(\d)\}")
WZOR_POLA = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def podstaw_pola(tekst, numer, kiedy=None, zmienne=None):
    """{data} {czas} {nr} {nr:04} oraz dowolne {nazwa} z przekazanych zmiennych."""
    if not tekst:
        return tekst
    kiedy = kiedy or datetime.datetime.now()
    wynik = str(tekst)
    wynik = wynik.replace("{data}", kiedy.strftime("%Y-%m-%d"))
    wynik = wynik.replace("{czas}", kiedy.strftime("%H:%M"))
    wynik = wynik.replace("{nr}", str(numer))
    wynik = WZOR_POLA_NR.sub(lambda m: str(numer).zfill(int(m.group(1))), wynik)
    if zmienne:
        wynik = WZOR_POLA.sub(
            lambda m: str(zmienne[m.group(1)]) if m.group(1) in zmienne else m.group(0), wynik
        )
    return wynik


def czy_numerowany(elementy):
    return any("{nr" in str(e.get("tresc", "")) for e in elementy)


def _szerokosc_tekstu(czcionka, tekst):
    try:
        return int(czcionka.getlength(tekst)) + 1
    except AttributeError:  # pragma: no cover
        return len(tekst) * 8


def _metryka(czcionka, rozmiar_px):
    try:
        return czcionka.getmetrics()
    except AttributeError:  # pragma: no cover
        return rozmiar_px, max(1, rozmiar_px // 4)


def _maska(kafelek):
    return kafelek.point(lambda p: 255 if p < 250 else 0).convert("1")


def _kafelek_fragmentu(fragment, nazwa_czcionki, rozmiar_px, gora, dol):
    plik, emuluj_pogrubienie, emuluj_kursywe = wariant_czcionki(
        nazwa_czcionki, fragment["pogrubienie"], fragment["kursywa"]
    )
    czcionka = wczytaj_czcionke(plik, rozmiar_px)
    obrys = 1 if emuluj_pogrubienie else 0
    szerokosc = _szerokosc_tekstu(czcionka, fragment["tekst"]) + 2 * obrys
    wysokosc = gora + dol + 2
    kafelek = Image.new("L", (max(1, szerokosc), max(1, wysokosc)), 255)
    rysownik = ImageDraw.Draw(kafelek)
    odsuniecie = max(0, gora - _metryka(czcionka, rozmiar_px)[0])
    if obrys:
        rysownik.text((obrys, odsuniecie), fragment["tekst"], font=czcionka, fill=0,
                      stroke_width=obrys, stroke_fill=0)
    else:
        rysownik.text((0, odsuniecie), fragment["tekst"], font=czcionka, fill=0)
    if fragment["podkreslenie"]:
        grubosc = max(1, rozmiar_px // 14)
        podstawa = gora + max(1, rozmiar_px // 12)
        rysownik.rectangle([0, podstawa, szerokosc - 1, podstawa + grubosc - 1], fill=0)
    if emuluj_kursywe:
        pochylenie = 0.24
        dodatek = int(wysokosc * pochylenie) + 1
        kafelek = kafelek.transform(
            (kafelek.width + dodatek, wysokosc), AFFINE,
            (1, pochylenie, -pochylenie * wysokosc, 0, 1, 0), fillcolor=255,
        )
    return kafelek


def _kafelek_linii(fragmenty, nazwa_czcionki, rozmiar_px):
    if not fragmenty:
        return Image.new("L", (1, max(1, rozmiar_px)), 255)
    gora = dol = 0
    for fragment in fragmenty:
        plik, _p, _k = wariant_czcionki(nazwa_czcionki, fragment["pogrubienie"], fragment["kursywa"])
        metryka = _metryka(wczytaj_czcionke(plik, rozmiar_px), rozmiar_px)
        gora = max(gora, metryka[0])
        dol = max(dol, metryka[1])
    kafelki = [_kafelek_fragmentu(f, nazwa_czcionki, rozmiar_px, gora, dol) for f in fragmenty]
    linia = Image.new("L", (max(1, sum(k.width for k in kafelki)), max(k.height for k in kafelki)), 255)
    przesuniecie = 0
    for kafelek in kafelki:
        linia.paste(kafelek, (przesuniecie, 0), _maska(kafelek))
        przesuniecie += kafelek.width
    return linia


def zloz_tekst(tresc, nazwa_czcionki, rozmiar_px, odstep, wyrownanie):
    kafelki = [_kafelek_linii(f, nazwa_czcionki, rozmiar_px) for f in analizuj_znaczniki(tresc)]
    if not kafelki:
        return None
    szerokosc = max(k.width for k in kafelki)
    krok = int(max(k.height for k in kafelki) * max(0.5, float(odstep)))
    kafelek = Image.new("L", (max(1, szerokosc), max(1, krok * len(kafelki))), 255)
    for numer, linia in enumerate(kafelki):
        if wyrownanie == "wysrodkowany":
            odsuniecie = (szerokosc - linia.width) // 2
        elif wyrownanie == "do prawej":
            odsuniecie = szerokosc - linia.width
        else:
            odsuniecie = 0
        kafelek.paste(linia, (odsuniecie, numer * krok), _maska(linia))
    return kafelek


def zloz_obraz(element, szer_dots, wys_dots):
    dane = element.get("dane")
    if not dane:
        return None
    klucz = (
        hashlib.md5(dane.encode("ascii", "ignore")).hexdigest(),
        element.get("metoda_obrazu", METODY[1]),
        element.get("dopasowanie_obrazu", DOPASOWANIE[0]),
        bool(element.get("negatyw", False)),
        round(float(element.get("jasnosc", 1.0)), 3),
        round(float(element.get("kontrast", 1.0)), 3),
        int(element.get("prog", 128)),
        int(szer_dots),
        int(wys_dots),
    )
    if klucz in _BITMAPY_OBRAZOW:
        return _BITMAPY_OBRAZOW[klucz]
    zrodlo = odkoduj_obraz(dane)
    if zrodlo is None:
        return None
    ustawienia = {
        "metoda": klucz[1], "dopasowanie": klucz[2], "obrot": 0, "negatyw": klucz[3],
        "jasnosc": klucz[4], "kontrast": klucz[5], "prog": klucz[6],
    }
    bitmapa = przygotuj_obraz(zrodlo, max(1, int(szer_dots)), max(1, int(wys_dots)), ustawienia).convert("L")
    _BITMAPY_OBRAZOW[klucz] = bitmapa
    _odchudz(_BITMAPY_OBRAZOW)
    return bitmapa


def _wklej_obrocony(baza, kafelek, x, y, obrot):
    if obrot:
        kafelek = kafelek.rotate(-int(obrot), expand=True, fillcolor=255)
    baza.paste(kafelek, (int(x), int(y)), _maska(kafelek))
    return kafelek.width, kafelek.height


def wymiary_punktow(szablon):
    e = szablon["etykieta"]
    return mm_na_punkty(e["szer_mm"], e["dpi"]), mm_na_punkty(e["wys_mm"], e["dpi"])


def renderuj_szablon(szablon, numer=1, podglad=False, zmienne=None):
    """
    Zwraca (bitmapa 1-bit, komendy TSPL, obrysy).
    Obrysy (prostokaty elementow w punktach) tylko przy podglad=True.
    """
    szer_dots, wys_dots = wymiary_punktow(szablon)
    if szer_dots < 8 or wys_dots < 8 or szer_dots > 2000 or wys_dots > 4000:
        raise ValueError("Nierealny rozmiar etykiety")
    dpi = szablon["etykieta"]["dpi"]

    plotno = Image.new("L", (szer_dots, wys_dots), 255)
    rysownik = ImageDraw.Draw(plotno)
    komendy = []
    obrysy = []
    kiedy = datetime.datetime.now()

    def zapisz_obrys(indeks, x, y, w, h):
        if podglad:
            obrysy.append({"indeks": indeks, "x": int(x), "y": int(y), "w": max(1, int(w)), "h": max(1, int(h))})

    for indeks, element in enumerate(szablon["elementy"]):
        typ = element.get("typ")
        x = mm_na_punkty(element.get("x_mm", 0), dpi)
        y = mm_na_punkty(element.get("y_mm", 0), dpi)
        try:
            obrot = int(element.get("obrot", 0)) % 360
        except (TypeError, ValueError):
            obrot = 0

        if typ == "tekst":
            tresc = podstaw_pola(element.get("tresc", ""), numer, kiedy, zmienne)
            if not tresc:
                continue
            kafelek = zloz_tekst(
                tresc, element.get("czcionka", ""), mm_na_punkty(element.get("pismo_mm", 4.0), dpi),
                float(element.get("odstep", 1.2)), element.get("wyrownanie", "do lewej"),
            )
            if kafelek is None:
                continue
            w, h = _wklej_obrocony(plotno, kafelek, x, y, obrot)
            zapisz_obrys(indeks, x, y, w, h)

        elif typ == "obraz":
            szer = mm_na_punkty(element.get("szer_mm", 20), dpi)
            wys = mm_na_punkty(element.get("wys_mm", 20), dpi)
            kafelek = zloz_obraz(element, szer, wys)
            if kafelek is None:
                if podglad:
                    rysownik.rectangle([x, y, x + szer, y + wys], outline=0, width=1)
                    rysownik.line([x, y, x + szer, y + wys], fill=0, width=1)
                    rysownik.line([x + szer, y, x, y + wys], fill=0, width=1)
                zapisz_obrys(indeks, x, y, szer, wys)
            else:
                w, h = _wklej_obrocony(plotno, kafelek, x, y, obrot)
                zapisz_obrys(indeks, x, y, w, h)

        elif typ == "ramka":
            szer = mm_na_punkty(element.get("szer_mm", 10), dpi)
            wys = mm_na_punkty(element.get("wys_mm", 10), dpi)
            grubosc = max(1, int(element.get("grubosc", 2)))
            rysownik.rectangle([x, y, x + szer, y + wys], outline=0, width=grubosc)
            zapisz_obrys(indeks, x, y, szer, wys)

        elif typ == "linia":
            szer = mm_na_punkty(element.get("szer_mm", 10), dpi)
            grubosc = max(1, int(element.get("grubosc", 2)))
            if obrot in (90, 270):
                rysownik.rectangle([x, y, x + grubosc, y + szer], fill=0)
                zapisz_obrys(indeks, x, y, grubosc, szer)
            else:
                rysownik.rectangle([x, y, x + szer, y + grubosc], fill=0)
                zapisz_obrys(indeks, x, y, szer, grubosc)

        elif typ == "kod kreskowy":
            tresc = podstaw_pola(element.get("tresc", ""), numer, kiedy, zmienne)
            if not tresc:
                continue
            wys = mm_na_punkty(element.get("wys_mm", 10), dpi)
            modul = max(1, int(element.get("modul", 2)))
            czytelny = 1 if element.get("czytelny", True) else 0
            stopnie = obrot if obrot in (0, 90, 180, 270) else 0
            komendy.append(
                'BARCODE {0},{1},"{2}",{3},{4},{5},{6},{7},"{8}"'.format(
                    x, y, element.get("symbolika", "128"), wys, czytelny, stopnie,
                    modul, modul * 2, tresc.replace('"', "'"),
                )
            )
            if podglad:
                szer_szac = len(tresc) * 11 * modul
                rysownik.rectangle([x, y, x + szer_szac, y + wys], outline=0, width=1)
                for kreska in range(x + 3, x + szer_szac - 2, modul * 3):
                    rysownik.rectangle([kreska, y + 2, kreska + modul - 1, y + wys - 2], fill=0)
                zapisz_obrys(indeks, x, y, szer_szac, wys)

        elif typ == "kod QR":
            tresc = podstaw_pola(element.get("tresc", ""), numer, kiedy, zmienne)
            if not tresc:
                continue
            modul = max(1, int(element.get("modul", 4)))
            korekcja = element.get("korekcja", "M")
            if korekcja not in KOREKCJE_QR:
                korekcja = "M"
            stopnie = obrot if obrot in (0, 90, 180, 270) else 0
            komendy.append(
                'QRCODE {0},{1},{2},{3},A,{4},M2,S7,"{5}"'.format(
                    x, y, korekcja, modul, stopnie, tresc.replace('"', "'")
                )
            )
            if podglad:
                bok = 25 * modul
                narysowany = False
                if QR_DOSTEPNY:
                    try:
                        gen = _qrcode.QRCode(
                            error_correction=getattr(
                                _qrcode.constants, "ERROR_CORRECT_" + korekcja,
                                _qrcode.constants.ERROR_CORRECT_M,
                            ),
                            box_size=1, border=1,
                        )
                        gen.add_data(tresc)
                        gen.make(fit=True)
                        symbol = gen.make_image(fill_color="black", back_color="white")
                        symbol = symbol.get_image() if hasattr(symbol, "get_image") else symbol
                        symbol = symbol.convert("L")
                        bok = symbol.width * modul
                        _wklej_obrocony(plotno, symbol.resize((bok, bok), NEAREST), x, y, 0)
                        narysowany = True
                    except Exception:
                        bok = 25 * modul
                if not narysowany:
                    rysownik.rectangle([x, y, x + bok, y + bok], outline=0, width=1)
                    rysownik.line([x, y, x + bok, y + bok], fill=0, width=1)
                    rysownik.line([x + bok, y, x, y + bok], fill=0, width=1)
                zapisz_obrys(indeks, x, y, bok, bok)

    return dither_prog(plotno, 128), komendy, obrysy


def bitmapa_na_png(bitmapa):
    bufor = io.BytesIO()
    bitmapa.convert("1", dither=DITHER_NONE).save(bufor, format="PNG", optimize=True)
    return base64.b64encode(bufor.getvalue()).decode("ascii")


# ---------------------------------------------------------------------------
# TSPL
# ---------------------------------------------------------------------------


def naglowek_tspl(szablon):
    e = szablon["etykieta"]
    d = szablon["wydruk"]
    linie = [
        "DIAGNOSTIC OFF",
        "SIZE {0:g} mm,{1:g} mm".format(float(e["szer_mm"]), float(e["wys_mm"])),
        "GAP {0:g} mm,0".format(float(e["przerwa_mm"])),
        "DIRECTION {0}".format(d["kierunek"]),
        "REFERENCE 0,0",
        "OFFSET 0 mm",
        "DENSITY {0}".format(int(d["gestosc"])),
        "SPEED {0}".format(int(d["predkosc"])),
    ]
    return ("\r\n".join(linie) + "\r\n").encode("ascii")


def zbuduj_zadanie(szablon, bitmapa, komendy, kopie=1):
    zadanie = bytearray(naglowek_tspl(szablon))
    zadanie += b"CLS\r\n"
    if bitmapa is not None and not bitmapa_pusta(bitmapa):
        bajty_szer, wysokosc, dane = spakuj_bitmape(bitmapa)
        zadanie += "BITMAP 0,0,{0},{1},0,".format(bajty_szer, wysokosc).encode("ascii")
        zadanie += dane
        zadanie += b"\r\n"
    for polecenie in komendy or []:
        zadanie += (polecenie + "\r\n").encode("ascii", errors="replace")
    zadanie += "PRINT {0},1\r\n".format(max(1, int(kopie))).encode("ascii")
    return bytes(zadanie)


def zadania_wydruku(szablon, kopie=1, numer_start=None, krok=None, zmienne=None):
    """Lista zadan TSPL. Przy numeracji kazda kopia jest osobnym zadaniem."""
    kopie = max(1, int(kopie))
    start = int(szablon["wydruk"]["nr_start"] if numer_start is None else numer_start)
    krok = int(szablon["wydruk"]["nr_krok"] if krok is None else krok)
    if not szablon["elementy"]:
        raise ValueError("Szablon nie ma elementow")
    if czy_numerowany(szablon["elementy"]) and kopie > 1:
        zadania = []
        for i in range(kopie):
            bitmapa, komendy, _o = renderuj_szablon(szablon, numer=start + i * krok, zmienne=zmienne)
            zadania.append(zbuduj_zadanie(szablon, bitmapa, komendy, 1))
        return zadania
    bitmapa, komendy, _o = renderuj_szablon(szablon, numer=start, zmienne=zmienne)
    return [zbuduj_zadanie(szablon, bitmapa, komendy, kopie)]


def zbuduj_kalibracje(szablon):
    return naglowek_tspl(szablon) + b"GAPDETECT\r\n"


# ---------------------------------------------------------------------------
# Siec
# ---------------------------------------------------------------------------

_BLOKADA_DRUKARKI = threading.Lock()


def wyslij(ip, port, zadania, czekaj=0.6):
    """Wysyla zadania jednym polaczeniem. Zwraca liczbe bajtow, rzuca OSError."""
    razem = 0
    with _BLOKADA_DRUKARKI:
        with socket.create_connection((ip, int(port)), timeout=TIMEOUT) as gniazdo:
            for dane in zadania:
                gniazdo.sendall(dane)
                razem += len(dane)
                time.sleep(czekaj)
    return razem


BITY_STATUSU = [
    "podniesiona glowica", "zaciecie papieru", "brak papieru", "brak tasmy",
    "pauza", "trwa drukowanie", "otwarta pokrywa", "blad",
]


def opisz_status(bajt):
    if bajt == 0:
        return ["gotowa do pracy"]
    return [BITY_STATUSU[i] for i in range(8) if bajt & (1 << i)] or ["kod 0x{0:02X}".format(bajt)]


def oproznij(gniazdo, czas=0.3, limit=65536):
    """
    Odczytuje i odrzuca dane czekajace w gniezdzie.

    Moduly sieciowe czesci drukarek trzymaja odpowiedzi, ktore przyszly po
    zamknieciu poprzedniego polaczenia, i oddaja je nastepnemu klientowi.
    Bez oproznienia taki stary tekst bylby brany za odpowiedz na nowe
    zapytanie. Zwraca liczbe odrzuconych bajtow.
    """
    odrzucone = 0
    gniazdo.settimeout(czas)
    try:
        while odrzucone < limit:
            fragment = gniazdo.recv(4096)
            if not fragment:
                break
            odrzucone += len(fragment)
    except OSError:
        pass
    return odrzucone


def zapytaj(gniazdo, polecenie, limit=64, czekaj=1.5):
    oproznij(gniazdo)
    gniazdo.settimeout(czekaj)
    try:
        gniazdo.sendall(polecenie)
    except OSError:
        return b""
    odpowiedz = b""
    try:
        while len(odpowiedz) < limit:
            fragment = gniazdo.recv(limit - len(odpowiedz))
            if not fragment:
                break
            odpowiedz += fragment
            if odpowiedz.endswith(b"\r") or odpowiedz.endswith(b"\x1a"):
                break
    except OSError:
        pass
    return odpowiedz


def _status_z_gniazda(gniazdo):
    """
    Wysyla <ESC>!? i zwraca bajt statusu albo None.

    Prawidlowa odpowiedz to dokladnie jeden bajt. Jesli zaraz po nim
    przychodza kolejne, to jest tekst (np. spozniona odpowiedz na inne
    zapytanie), a nie status, wiec wynik jest odrzucany.
    """
    surowy = zapytaj(gniazdo, b"\x1b!?", limit=1, czekaj=2.0)
    if not surowy:
        return None
    if oproznij(gniazdo, czas=0.3):
        return None
    return surowy[0]


def odczytaj_status(ip, port):
    """Sam bajt statusu <ESC>!?. Zwraca (bajt albo None, lista opisow)."""
    with _BLOKADA_DRUKARKI:
        with socket.create_connection((ip, int(port)), timeout=TIMEOUT) as gniazdo:
            bajt = _status_z_gniazda(gniazdo)
    if bajt is None:
        return None, ["brak odpowiedzi"]
    return bajt, opisz_status(bajt)


def _zbierz(gniazdo, czas, limit=4096):
    """Zbiera wszystko, co przyjdzie w zadanym czasie, konczac na CR lub SUB."""
    koniec = time.monotonic() + czas
    dane = b""
    while len(dane) < limit:
        zostalo = koniec - time.monotonic()
        if zostalo <= 0:
            break
        gniazdo.settimeout(zostalo)
        try:
            fragment = gniazdo.recv(limit - len(dane))
        except OSError:
            break
        if not fragment:
            break
        dane += fragment
        if dane.endswith((b"\r", b"\x1a")):
            break
    return dane


def pokaz_bajty(dane, maks=48):
    """Bajty jako tekst ASCII i szesnastkowo, do wyswietlenia w diagnostyce."""
    if not dane:
        return "brak"
    kawalek = dane[:maks]
    tekst = "".join(chr(b) if 32 <= b < 127 else "." for b in kawalek)
    szesnastkowo = " ".join("{0:02X}".format(b) for b in kawalek)
    reszta = " (+{0} B)".format(len(dane) - maks) if len(dane) > maks else ""
    return "{0}  [{1}]{2}".format(tekst, szesnastkowo, reszta)


def diagnostyka(ip, port, czekaj=5.0):
    """
    Status, model, pamiec, strona kodowa, przebieg glowicy, RTC.

    Na kazde zapytanie czeka do `czekaj` sekund i pokazuje surowe bajty,
    a na poczatku to, co zalegalo w buforze modulu sieciowego, zeby bylo
    widac, czy drukarka odpowiada z opoznieniem, czy wcale.
    """
    wynik = {}
    with _BLOKADA_DRUKARKI:
        with socket.create_connection((ip, int(port)), timeout=TIMEOUT) as gniazdo:
            wynik["Zalegle w buforze"] = pokaz_bajty(_zbierz(gniazdo, 1.0, limit=65536))

            gniazdo.sendall(b"\x1b!?")
            surowy = _zbierz(gniazdo, min(czekaj, 3.0))
            if len(surowy) == 1:
                wynik["Status"] = ", ".join(opisz_status(surowy[0]))
            elif surowy:
                wynik["Status"] = "tekst zamiast statusu: " + pokaz_bajty(surowy)
            else:
                wynik["Status"] = "brak odpowiedzi w {0:g} s".format(min(czekaj, 3.0))

            for polecenie, etykieta, obrobka in (
                (b"~!T", "Model", lambda b: b.decode("ascii", "replace").strip()),
                (b"~!A", "Wolna pamiec", lambda b: b.decode("ascii", "replace").strip() + " B"),
                (b"~!I", "Strona kodowa i kraj", lambda b: b.decode("ascii", "replace").strip()),
                (b"~!@", "Przebieg glowicy", lambda b: b.decode("ascii", "replace").strip() + " m"),
                (b"~!C", "Zegar RTC", lambda b: "obecny" if b[:1] == b"1" else "brak"),
            ):
                start = time.monotonic()
                gniazdo.sendall(polecenie)
                surowy = _zbierz(gniazdo, czekaj)
                if not surowy:
                    wynik[etykieta] = "brak odpowiedzi w {0:g} s".format(czekaj)
                    continue
                try:
                    wynik[etykieta] = obrobka(surowy)
                except Exception:
                    wynik[etykieta] = repr(surowy)
                wynik[etykieta + " (bajty)"] = "{0}, po {1:.1f} s".format(
                    pokaz_bajty(surowy), time.monotonic() - start
                )
    return wynik


# --- odnajdywanie drukarki po nazwie ---------------------------------------

MAKS_HOSTOW_SKANU = 4096
WZOR_KONCOWKI_MAC = re.compile(r"(?:^|[-_])([0-9A-Fa-f]{6})$")
WZOR_ARP = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3})\D.*?((?:[0-9A-Fa-f]{1,2}[:-]){5}[0-9A-Fa-f]{1,2})")


def jest_adresem_ip(tekst):
    try:
        ipaddress.IPv4Address(str(tekst).strip())
        return True
    except ValueError:
        return False


def koncowka_mac(nazwa):
    trafienie = WZOR_KONCOWKI_MAC.search(str(nazwa).strip().split(".")[0])
    return trafienie.group(1).lower() if trafienie else None


def normalizuj_mac(mac):
    return ":".join(c.zfill(2) for c in re.split(r"[:-]", mac.strip())).lower()


def mac_pasuje(mac, koncowka):
    return bool(mac and koncowka and mac.replace(":", "").lower().endswith(koncowka))


def port_otwarty(ip, port, limit=0.5):
    try:
        with socket.create_connection((ip, int(port)), timeout=limit):
            return True
    except (OSError, ValueError):
        return False


def tablica_arp():
    teksty = []
    if os.path.exists("/proc/net/arp"):
        try:
            with open("/proc/net/arp", "r", encoding="ascii", errors="ignore") as uchwyt:
                teksty.append(uchwyt.read())
        except OSError:
            pass
    for polecenie in (["ip", "neigh"], ["arp", "-a"]):
        try:
            wynik = subprocess.run(polecenie, capture_output=True, timeout=5, check=False)
            teksty.append(wynik.stdout.decode("ascii", "ignore"))
        except (OSError, subprocess.SubprocessError):
            continue
    tablica = {}
    for tekst in teksty:
        for linia in tekst.splitlines():
            trafienie = WZOR_ARP.search(linia)
            if not trafienie:
                continue
            mac = normalizuj_mac(trafienie.group(2))
            if mac in ("00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff"):
                continue
            tablica.setdefault(trafienie.group(1), mac)
    return tablica


def lokalne_adresy():
    adresy = set()
    try:
        gniazdo = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            gniazdo.connect(("10.255.255.255", 1))  # bez wysylania pakietu
            adresy.add(gniazdo.getsockname()[0])
        finally:
            gniazdo.close()
    except Exception:  # brak sieci albo zablokowane gniazdo
        pass
    try:
        adresy.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except Exception:
        pass
    return sorted(a for a in adresy if not a.startswith(("127.", "169.254.", "172.17.")) and a != "0.0.0.0")


def podsieci_lokalne():
    sieci = []
    for adres in lokalne_adresy():
        siec = ipaddress.ip_network(adres + "/24", strict=False)
        if siec not in sieci:
            sieci.append(siec)
    return sieci


def parsuj_podsieci(tekst):
    sieci = []
    for kawalek in re.split(r"[,;\s]+", str(tekst or "").strip()):
        if not kawalek:
            continue
        if "/" not in kawalek:
            kawalek += "/24"
        sieci.append(ipaddress.ip_network(kawalek, strict=False))
    return sieci


def skanuj_siec(sieci, port, limit=0.4, watki=96):
    hosty = []
    for siec in sieci:
        for host in siec.hosts():
            hosty.append(str(host))
            if len(hosty) >= MAKS_HOSTOW_SKANU:
                break
        if len(hosty) >= MAKS_HOSTOW_SKANU:
            break
    if not hosty:
        return []
    with ThreadPoolExecutor(max_workers=watki) as pula:
        wyniki = list(pula.map(lambda ip: port_otwarty(ip, port, limit), hosty))
    return [ip for ip, ok in zip(hosty, wyniki) if ok]


def nazwa_hosta(ip):
    try:
        return socket.gethostbyaddr(ip)[0]
    except (OSError, UnicodeError):
        return ""


def wyszukaj_drukarki(port, podsieci_tekst="", szukana=""):
    """Lista urzadzen z otwartym portem: ip, mac, nazwa, pasuje (do koncowki MAC szukanej nazwy)."""
    sieci = parsuj_podsieci(podsieci_tekst) if podsieci_tekst else podsieci_lokalne()
    znalezione = skanuj_siec(sieci, port)
    arp = tablica_arp()
    koncowka = koncowka_mac(szukana) if szukana else None
    with ThreadPoolExecutor(max_workers=16) as pula:
        nazwy = list(pula.map(nazwa_hosta, znalezione))
    return {
        "podsieci": [str(s) for s in sieci],
        "urzadzenia": [
            {"ip": ip, "mac": arp.get(ip, ""), "nazwa": nazwa, "pasuje": mac_pasuje(arp.get(ip), koncowka)}
            for ip, nazwa in zip(znalezione, nazwy)
        ],
    }


def rozwiaz_adres(adres, port, zapamietane=None):
    """
    Wpis z pola adresu -> (ip, opis). Rzuca OSError, gdy nie znaleziono.

    Kolejnosc: IP wprost, zapamietany adres tej nazwy (przy nazwie z
    koncowka MAC tylko gdy MAC sie zgadza), DNS/mDNS, tablica ARP,
    skan lokalnej podsieci /24 po koncowce MAC.
    """
    adres = str(adres).strip()
    if not adres:
        raise OSError("Nie podano adresu drukarki")
    int(port)
    if jest_adresem_ip(adres):
        return adres, adres

    koncowka = koncowka_mac(adres)

    def zapamietane_dziala():
        if not zapamietane or not port_otwarty(zapamietane, port, 0.8):
            return False
        return koncowka is None or mac_pasuje(tablica_arp().get(zapamietane), koncowka)

    if koncowka and zapamietane_dziala():
        return zapamietane, "{0} -> {1} (zapamietany)".format(adres, zapamietane)

    kandydaci = [adres] + ([adres + ".local"] if "." not in adres else [])
    for kandydat in kandydaci:
        try:
            info = socket.getaddrinfo(kandydat, int(port), socket.AF_INET, socket.SOCK_STREAM)
        except (OSError, UnicodeError):
            continue
        if info:
            return info[0][4][0], "{0} -> {1}".format(adres, info[0][4][0])

    if koncowka is None:
        if zapamietane_dziala():
            return zapamietane, "{0} -> {1} (zapamietany)".format(adres, zapamietane)
        raise OSError("Nie udalo sie rozwiazac nazwy {0}".format(adres))

    for ip, mac in tablica_arp().items():
        if mac_pasuje(mac, koncowka) and port_otwarty(ip, port, 0.8):
            return ip, "{0} -> {1} (MAC {2})".format(adres, ip, mac)

    sieci = podsieci_lokalne()
    if not sieci:
        raise OSError("Brak lokalnej podsieci do przeszukania")
    znalezione = skanuj_siec(sieci, port)
    arp = tablica_arp()
    for ip in znalezione:
        if mac_pasuje(arp.get(ip), koncowka):
            return ip, "{0} -> {1} (MAC {2})".format(adres, ip, arp[ip])
    if znalezione:
        raise OSError(
            "Nie znaleziono {0}. Port {1} otwarty na {2}, ale zaden MAC nie konczy sie na {3}".format(
                adres, port, ", ".join(znalezione), koncowka.upper()
            )
        )
    raise OSError("Nie znaleziono {0} ani zadnego urzadzenia z portem {1} w {2}".format(
        adres, port, ", ".join(str(s) for s in sieci)))


# ---------------------------------------------------------------------------
# GitHub
# ---------------------------------------------------------------------------

WZOR_GITHUB = re.compile(
    r"^https?://(?:www\.)?github\.com/([^/]+)/([^/]+?)(?:\.git)?(?:/(?:tree|blob)/([^/]+)(?:/(.*))?)?/?$"
)
WZOR_RAW = re.compile(r"^https?://raw\.githubusercontent\.com/([^/]+)/([^/]+)/([^/]+)/(.+)$")


def parsuj_github(url):
    """
    Adres GitHuba -> (wlasciciel, repo, galaz albo None, sciezka).
    Obsluguje: repo, /tree/galaz/katalog, /blob/galaz/plik.json, raw.githubusercontent.com.
    """
    url = str(url).strip()
    trafienie = WZOR_RAW.match(url)
    if trafienie:
        return trafienie.group(1), trafienie.group(2), trafienie.group(3), trafienie.group(4)
    trafienie = WZOR_GITHUB.match(url)
    if trafienie:
        return trafienie.group(1), trafienie.group(2), trafienie.group(3), (trafienie.group(4) or "").strip("/")
    raise ValueError("To nie jest adres repozytorium GitHub: {0}".format(url))
