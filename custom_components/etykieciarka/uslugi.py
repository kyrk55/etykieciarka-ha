"""Uslugi do automatyzacji i skryptow."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from . import github, rdzen
from .const import DOMAIN, OPT_GITHUB_TOKEN, OPT_GITHUB_URL

ATTR_DRUKARKA = "drukarka"

WSPOLNE = {
    vol.Optional(ATTR_DRUKARKA): cv.string,
    vol.Optional("kopie", default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=9999)),
    vol.Optional("numer_start"): vol.Coerce(int),
    vol.Optional("krok"): vol.Coerce(int),
    vol.Optional("zmienne"): dict,
}

SCHEMAT_DRUKUJ = vol.Schema({vol.Required("szablon"): cv.string, **WSPOLNE})
SCHEMAT_DRUKUJ_JSON = vol.Schema({vol.Required("szablon"): dict, **WSPOLNE})
SCHEMAT_DRUKUJ_TEKST = vol.Schema(
    {
        vol.Required("tekst"): cv.string,
        vol.Optional("pismo_mm", default=4.0): vol.Coerce(float),
        vol.Optional("czcionka"): cv.string,
        vol.Optional("wyrownanie", default="do lewej"): vol.In(rdzen.WYROWNANIA),
        vol.Optional("x_mm", default=2.0): vol.Coerce(float),
        vol.Optional("y_mm", default=2.0): vol.Coerce(float),
        vol.Optional("szer_mm"): vol.Coerce(float),
        vol.Optional("wys_mm"): vol.Coerce(float),
        **WSPOLNE,
    }
)
SCHEMAT_KALIBRUJ = vol.Schema({vol.Optional(ATTR_DRUKARKA): cv.string})
SCHEMAT_IMPORTUJ = vol.Schema({vol.Optional("url"): cv.string, vol.Optional(ATTR_DRUKARKA): cv.string})


def _drukarka(hass: HomeAssistant, wskazanie: str | None):
    """Drukarka po entry_id, nazwie albo adresie. Bez wskazania pierwsza."""
    drukarki = hass.data[DOMAIN]["drukarki"]
    if not drukarki:
        raise HomeAssistantError("Nie skonfigurowano zadnej drukarki")
    if not wskazanie:
        return next(iter(drukarki.values()))
    wskazanie_m = wskazanie.strip().lower()
    for entry_id, drukarka in drukarki.items():
        if wskazanie_m in (entry_id.lower(), drukarka.nazwa.lower(), drukarka.adres.lower()):
            return drukarka
    raise HomeAssistantError("Nie ma drukarki: {0}".format(wskazanie))


@callback
def async_zarejestruj_uslugi(hass: HomeAssistant) -> None:
    magazyn = hass.data[DOMAIN]["magazyn"]

    async def drukuj(call: ServiceCall):
        znaleziony = magazyn.znajdz(call.data["szablon"])
        if not znaleziony:
            raise HomeAssistantError("Nie ma szablonu: {0}".format(call.data["szablon"]))
        return await _drukarka(hass, call.data.get(ATTR_DRUKARKA)).async_drukuj(
            znaleziony[1], call.data["kopie"], call.data.get("numer_start"),
            call.data.get("krok"), call.data.get("zmienne"),
        )

    async def drukuj_json(call: ServiceCall):
        try:
            szablon = rdzen.normalizuj_szablon(call.data["szablon"])
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        return await _drukarka(hass, call.data.get(ATTR_DRUKARKA)).async_drukuj(
            szablon, call.data["kopie"], call.data.get("numer_start"),
            call.data.get("krok"), call.data.get("zmienne"),
        )

    async def drukuj_tekst(call: ServiceCall):
        drukarka = _drukarka(hass, call.data.get(ATTR_DRUKARKA))
        szablon = drukarka.szablon_domyslny("tekst")
        if "szer_mm" in call.data:
            szablon["etykieta"]["szer_mm"] = call.data["szer_mm"]
        if "wys_mm" in call.data:
            szablon["etykieta"]["wys_mm"] = call.data["wys_mm"]
        element = rdzen.nowy_element("tekst")
        element.update(
            tresc=call.data["tekst"], pismo_mm=call.data["pismo_mm"],
            wyrownanie=call.data["wyrownanie"], x_mm=call.data["x_mm"], y_mm=call.data["y_mm"],
        )
        if call.data.get("czcionka"):
            element["czcionka"] = call.data["czcionka"]
        szablon["elementy"] = [element]
        return await drukarka.async_drukuj(
            szablon, call.data["kopie"], call.data.get("numer_start"),
            call.data.get("krok"), call.data.get("zmienne"),
        )

    async def kalibruj(call: ServiceCall):
        await _drukarka(hass, call.data.get(ATTR_DRUKARKA)).async_kalibruj()

    async def importuj(call: ServiceCall):
        drukarka = _drukarka(hass, call.data.get(ATTR_DRUKARKA))
        url = call.data.get("url") or drukarka.entry.options.get(OPT_GITHUB_URL)
        if not url:
            raise HomeAssistantError("Podaj adres repozytorium albo ustaw go w opcjach integracji")
        token = drukarka.entry.options.get(OPT_GITHUB_TOKEN) or None
        wynik = {"zaimportowane": [], "bledy": []}
        for plik in await github.async_lista(hass, url, token):
            try:
                szablon = await github.async_pobierz_szablon(hass, plik["url"], token)
                await magazyn.async_zapisz_szablon(szablon, zastap_po_nazwie=True)
                wynik["zaimportowane"].append(szablon["nazwa"])
            except HomeAssistantError as err:
                wynik["bledy"].append(str(err))
        return wynik

    for nazwa, funkcja, schemat in (
        ("drukuj", drukuj, SCHEMAT_DRUKUJ),
        ("drukuj_json", drukuj_json, SCHEMAT_DRUKUJ_JSON),
        ("drukuj_tekst", drukuj_tekst, SCHEMAT_DRUKUJ_TEKST),
        ("importuj_z_github", importuj, SCHEMAT_IMPORTUJ),
    ):
        hass.services.async_register(
            DOMAIN, nazwa, funkcja, schema=schemat, supports_response=SupportsResponse.OPTIONAL
        )
    hass.services.async_register(DOMAIN, "kalibruj", kalibruj, schema=SCHEMAT_KALIBRUJ)
