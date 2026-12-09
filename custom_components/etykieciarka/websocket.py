"""API websocket dla karty edytora."""

from __future__ import annotations

import base64
import binascii
import copy
import hashlib
import os
import re

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from . import czcionki, github, rdzen
from .const import DOMAIN, KATALOG_CZCIONEK, OPT_GITHUB_TOKEN, OPT_GITHUB_URL, WERSJA

LIMIT_OBRAZOW = 300


# ---------------------------------------------------------------------------
# Obrazy po referencji: karta nie musi wysylac base64 przy kazdym podgladzie
# ---------------------------------------------------------------------------


def _obrazy(hass: HomeAssistant) -> dict:
    return hass.data[DOMAIN].setdefault("obrazy", {})


def zarejestruj_obraz(hass: HomeAssistant, dane: str) -> str:
    ref = hashlib.md5(dane.encode("ascii", "ignore")).hexdigest()
    pamiec = _obrazy(hass)
    pamiec[ref] = dane
    while len(pamiec) > LIMIT_OBRAZOW:
        pamiec.pop(next(iter(pamiec)))
    return ref


def dodaj_referencje(hass: HomeAssistant, szablon: dict) -> dict:
    """Kopia szablonu z dane_ref przy kazdym obrazie (dla karty)."""
    wynik = copy.deepcopy(szablon)
    for element in wynik.get("elementy", []):
        if element.get("typ") == "obraz" and element.get("dane"):
            element["dane_ref"] = zarejestruj_obraz(hass, element["dane"])
    return wynik


def rozwin_obrazy(hass: HomeAssistant, szablon: dict) -> dict:
    """Odtwarza dane obrazow z referencji. Rzuca HomeAssistantError, gdy brak."""
    wynik = copy.deepcopy(szablon)
    pamiec = _obrazy(hass)
    if not pamiec:
        # po restarcie HA: zaladuj obrazy z zapisanych szablonow
        for zapisany in hass.data[DOMAIN]["magazyn"].szablony.values():
            dodaj_referencje(hass, zapisany)
    for element in wynik.get("elementy", []):
        ref = element.pop("dane_ref", None)
        if element.get("typ") != "obraz":
            continue
        if element.get("dane"):
            zarejestruj_obraz(hass, element["dane"])
            continue
        if ref:
            if ref not in pamiec:
                for zapisany in hass.data[DOMAIN]["magazyn"].szablony.values():
                    dodaj_referencje(hass, zapisany)
            if ref not in pamiec:
                raise HomeAssistantError("Brak obrazu w pamieci serwera, wczytaj obrazek ponownie")
            element["dane"] = pamiec[ref]
    return wynik


# ---------------------------------------------------------------------------


def _drukarka(hass: HomeAssistant, entry_id: str | None):
    drukarki = hass.data[DOMAIN]["drukarki"]
    if not drukarki:
        raise HomeAssistantError("Nie skonfigurowano zadnej drukarki")
    if entry_id:
        if entry_id not in drukarki:
            raise HomeAssistantError("Nie ma drukarki {0}".format(entry_id))
        return drukarki[entry_id]
    return next(iter(drukarki.values()))


def _magazyn(hass: HomeAssistant):
    return hass.data[DOMAIN]["magazyn"]


def _blad(connection, msg, err):
    connection.send_error(msg["id"], "etykieciarka", str(err))


@callback
def async_zarejestruj(hass: HomeAssistant) -> None:
    for komenda in (
        ws_start, ws_szablon, ws_szablon_zapisz, ws_szablon_usun, ws_podglad,
        ws_drukuj, ws_kalibruj, ws_diagnostyka, ws_obraz, ws_czcionka,
        ws_github_lista, ws_github_importuj,
    ):
        websocket_api.async_register_command(hass, komenda)


def _stan_poczatkowy(hass: HomeAssistant) -> dict:
    drukarki = [d.opis() for d in hass.data[DOMAIN]["drukarki"].values()]
    pierwsza = next(iter(hass.data[DOMAIN]["drukarki"].values()), None)
    return {
        "wersja": WERSJA,
        "drukarki": drukarki,
        "szablony": _magazyn(hass).lista(),
        "czcionki": rdzen.lista_czcionek(),
        "github_url": (pierwsza.entry.options.get(OPT_GITHUB_URL, "") if pierwsza else ""),
        "listy": {
            "typy": rdzen.TYPY_ELEMENTOW,
            "metody": rdzen.METODY,
            "dopasowanie": rdzen.DOPASOWANIE,
            "symboliki": rdzen.SYMBOLIKI,
            "wyrownania": rdzen.WYROWNANIA,
            "korekcje": rdzen.KOREKCJE_QR,
        },
        "nowe": {typ: rdzen.nowy_element(typ) for typ in rdzen.TYPY_ELEMENTOW},
    }


@websocket_api.websocket_command({vol.Required("type"): "etykieciarka/start"})
@websocket_api.async_response
async def ws_start(hass, connection, msg):
    await czcionki.async_czekaj(hass)
    connection.send_result(msg["id"], _stan_poczatkowy(hass))


@websocket_api.websocket_command({vol.Required("type"): "etykieciarka/szablon", vol.Required("szablon_id"): str})
@websocket_api.async_response
async def ws_szablon(hass, connection, msg):
    znaleziony = _magazyn(hass).znajdz(msg["szablon_id"])
    if not znaleziony:
        connection.send_error(msg["id"], "not_found", "Nie ma takiego szablonu")
        return
    connection.send_result(msg["id"], {"id": znaleziony[0], "szablon": dodaj_referencje(hass, znaleziony[1])})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "etykieciarka/szablon/zapisz",
        vol.Optional("szablon_id"): vol.Any(str, None),
        vol.Required("szablon"): dict,
        vol.Optional("zastap_po_nazwie", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_szablon_zapisz(hass, connection, msg):
    try:
        szablon = rozwin_obrazy(hass, msg["szablon"])
        klucz = await _magazyn(hass).async_zapisz_szablon(
            szablon, msg.get("szablon_id"), msg["zastap_po_nazwie"]
        )
    except (ValueError, HomeAssistantError) as err:
        _blad(connection, msg, err)
        return
    connection.send_result(msg["id"], {"id": klucz, "szablony": _magazyn(hass).lista()})


@websocket_api.websocket_command({vol.Required("type"): "etykieciarka/szablon/usun", vol.Required("szablon_id"): str})
@websocket_api.async_response
async def ws_szablon_usun(hass, connection, msg):
    await _magazyn(hass).async_usun_szablon(msg["szablon_id"])
    connection.send_result(msg["id"], {"szablony": _magazyn(hass).lista()})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "etykieciarka/podglad",
        vol.Required("szablon"): dict,
        vol.Optional("numer"): vol.Any(int, None),
        vol.Optional("zmienne"): vol.Any(dict, None),
    }
)
@websocket_api.async_response
async def ws_podglad(hass, connection, msg):
    def licz(szablon):
        numer = msg.get("numer")
        if numer is None:
            numer = szablon["wydruk"]["nr_start"]
        bitmapa, komendy, obrysy = rdzen.renderuj_szablon(
            szablon, numer=numer, podglad=True, zmienne=msg.get("zmienne")
        )
        return {
            "png": rdzen.bitmapa_na_png(bitmapa),
            "szer": bitmapa.width,
            "wys": bitmapa.height,
            "obrysy": obrysy,
            "komendy": komendy,
        }

    await czcionki.async_czekaj(hass)
    try:
        szablon = rdzen.normalizuj_szablon(rozwin_obrazy(hass, msg["szablon"]))
        wynik = await hass.async_add_executor_job(licz, szablon)
    except (ValueError, TypeError, HomeAssistantError) as err:
        _blad(connection, msg, err)
        return
    connection.send_result(msg["id"], wynik)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "etykieciarka/drukuj",
        vol.Optional("entry_id"): vol.Any(str, None),
        vol.Required("szablon"): dict,
        vol.Optional("kopie", default=1): vol.All(int, vol.Range(min=1, max=9999)),
        vol.Optional("zmienne"): vol.Any(dict, None),
    }
)
@websocket_api.async_response
async def ws_drukuj(hass, connection, msg):
    try:
        drukarka = _drukarka(hass, msg.get("entry_id"))
        szablon = rozwin_obrazy(hass, msg["szablon"])
        wynik = await drukarka.async_drukuj(szablon, msg["kopie"], zmienne=msg.get("zmienne"))
    except (ValueError, HomeAssistantError) as err:
        _blad(connection, msg, err)
        return
    connection.send_result(msg["id"], wynik)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "etykieciarka/kalibruj",
        vol.Optional("entry_id"): vol.Any(str, None),
        vol.Optional("szablon"): vol.Any(dict, None),
    }
)
@websocket_api.async_response
async def ws_kalibruj(hass, connection, msg):
    try:
        szablon = msg.get("szablon")
        if szablon:
            szablon = dict(szablon, elementy=[])
        await _drukarka(hass, msg.get("entry_id")).async_kalibruj(szablon)
    except (ValueError, HomeAssistantError) as err:
        _blad(connection, msg, err)
        return
    connection.send_result(msg["id"], {})


@websocket_api.websocket_command({vol.Required("type"): "etykieciarka/diagnostyka", vol.Optional("entry_id"): vol.Any(str, None)})
@websocket_api.async_response
async def ws_diagnostyka(hass, connection, msg):
    try:
        wynik = await _drukarka(hass, msg.get("entry_id")).async_diagnostyka()
    except HomeAssistantError as err:
        _blad(connection, msg, err)
        return
    connection.send_result(msg["id"], wynik)


@websocket_api.websocket_command({vol.Required("type"): "etykieciarka/obraz", vol.Required("dane"): str})
@websocket_api.async_response
async def ws_obraz(hass, connection, msg):
    surowe = msg["dane"]
    if surowe.startswith("data:"):
        surowe = surowe.split(",", 1)[-1]
    try:
        dane, rozmiar = await hass.async_add_executor_job(
            rdzen.zakoduj_obraz, base64.b64decode(surowe)
        )
    except (binascii.Error, OSError, ValueError) as err:
        _blad(connection, msg, "Nie udalo sie odczytac obrazu: {0}".format(err))
        return
    connection.send_result(
        msg["id"], {"dane": dane, "dane_ref": zarejestruj_obraz(hass, dane), "rozmiar": list(rozmiar)}
    )


@websocket_api.websocket_command(
    {vol.Required("type"): "etykieciarka/czcionka", vol.Required("nazwa"): str, vol.Required("dane"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_czcionka(hass, connection, msg):
    nazwa = os.path.basename(msg["nazwa"])
    nazwa = re.sub(r"[^\w.\- ]", "_", nazwa)
    if not nazwa.lower().endswith((".ttf", ".otf")):
        _blad(connection, msg, "Obslugiwane sa tylko pliki .ttf i .otf")
        return
    surowe = msg["dane"].split(",", 1)[-1] if msg["dane"].startswith("data:") else msg["dane"]
    try:
        bajty = base64.b64decode(surowe)
    except binascii.Error as err:
        _blad(connection, msg, err)
        return

    katalog = hass.config.path(KATALOG_CZCIONEK)

    def zapisz():
        from PIL import ImageFont

        os.makedirs(katalog, exist_ok=True)
        sciezka = os.path.join(katalog, nazwa)
        with open(sciezka, "wb") as plik:
            plik.write(bajty)
        try:
            ImageFont.truetype(sciezka, 12)
        except Exception as err:
            os.remove(sciezka)
            raise ValueError("To nie jest poprawna czcionka: {0}".format(err)) from err
        rdzen.odswiez_czcionki()

    try:
        await hass.async_add_executor_job(zapisz)
    except (OSError, ValueError) as err:
        _blad(connection, msg, err)
        return
    connection.send_result(
        msg["id"], {"czcionki": rdzen.lista_czcionek(), "nazwa": os.path.splitext(nazwa)[0]}
    )


def _token(hass, entry_id):
    try:
        return _drukarka(hass, entry_id).entry.options.get(OPT_GITHUB_TOKEN) or None
    except HomeAssistantError:
        return None


@websocket_api.websocket_command(
    {vol.Required("type"): "etykieciarka/github/lista", vol.Required("url"): str, vol.Optional("entry_id"): vol.Any(str, None)}
)
@websocket_api.async_response
async def ws_github_lista(hass, connection, msg):
    try:
        pliki = await github.async_lista(hass, msg["url"], _token(hass, msg.get("entry_id")))
    except HomeAssistantError as err:
        _blad(connection, msg, err)
        return
    connection.send_result(msg["id"], {"pliki": pliki})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "etykieciarka/github/importuj",
        vol.Required("urle"): [str],
        vol.Optional("entry_id"): vol.Any(str, None),
    }
)
@websocket_api.async_response
async def ws_github_importuj(hass, connection, msg):
    token = _token(hass, msg.get("entry_id"))
    zaimportowane, bledy = [], []
    for url in msg["urle"]:
        try:
            szablon = await github.async_pobierz_szablon(hass, url, token)
            klucz = await _magazyn(hass).async_zapisz_szablon(szablon, zastap_po_nazwie=True)
            zaimportowane.append({"id": klucz, "nazwa": szablon["nazwa"]})
        except HomeAssistantError as err:
            bledy.append(str(err))
    connection.send_result(
        msg["id"], {"zaimportowane": zaimportowane, "bledy": bledy, "szablony": _magazyn(hass).lista()}
    )
