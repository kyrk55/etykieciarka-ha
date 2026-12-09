"""Pobieranie szablonow JSON z repozytorium GitHub."""

from __future__ import annotations

import json

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import rdzen

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
MAKS_ROZMIAR = 20 * 1024 * 1024


def _naglowki(token: str | None, api: bool) -> dict:
    naglowki = {"User-Agent": "etykieciarka-ha"}
    if api:
        naglowki["Accept"] = "application/vnd.github+json"
    if token:
        naglowki["Authorization"] = "Bearer " + token.strip()
    return naglowki


async def _pobierz(hass: HomeAssistant, url: str, token: str | None, api: bool):
    sesja = async_get_clientsession(hass)
    try:
        async with sesja.get(url, headers=_naglowki(token, api), timeout=30) as odp:
            if odp.status == 404:
                raise HomeAssistantError("Nie znaleziono: {0} (prywatne repo wymaga tokenu)".format(url))
            if odp.status in (401, 403):
                raise HomeAssistantError("Brak dostepu do {0} (HTTP {1})".format(url, odp.status))
            if odp.status >= 400:
                raise HomeAssistantError("HTTP {0} dla {1}".format(odp.status, url))
            dane = await odp.read()
    except HomeAssistantError:
        raise
    except Exception as err:
        raise HomeAssistantError("Nie udalo sie pobrac {0}: {1}".format(url, err)) from err
    if len(dane) > MAKS_ROZMIAR:
        raise HomeAssistantError("Plik za duzy: {0}".format(url))
    return dane


async def _galaz(hass, wlasciciel, repo, token):
    dane = json.loads(await _pobierz(hass, f"{API}/repos/{wlasciciel}/{repo}", token, True))
    return dane.get("default_branch") or "main"


async def async_lista(hass: HomeAssistant, url: str, token: str | None = None) -> list[dict]:
    """Pliki .json pod adresem (katalog albo pojedynczy plik). Zwraca nazwa, sciezka, url."""
    try:
        wlasciciel, repo, galaz, sciezka = rdzen.parsuj_github(url)
    except ValueError as err:
        raise HomeAssistantError(str(err)) from err

    galaz = galaz or await _galaz(hass, wlasciciel, repo, token)

    if sciezka.lower().endswith(".json"):
        return [{
            "nazwa": sciezka.rsplit("/", 1)[-1],
            "sciezka": sciezka,
            "url": f"{RAW}/{wlasciciel}/{repo}/{galaz}/{sciezka}",
        }]

    adres = f"{API}/repos/{wlasciciel}/{repo}/contents/{sciezka}?ref={galaz}"
    pozycje = json.loads(await _pobierz(hass, adres, token, True))
    if not isinstance(pozycje, list):
        raise HomeAssistantError("Pod tym adresem nie ma katalogu")
    return [
        {
            "nazwa": p["name"],
            "sciezka": p["path"],
            "url": p.get("download_url") or f"{RAW}/{wlasciciel}/{repo}/{galaz}/{p['path']}",
        }
        for p in pozycje
        if p.get("type") == "file" and p.get("name", "").lower().endswith(".json")
    ]


async def async_pobierz_szablon(hass: HomeAssistant, url: str, token: str | None = None) -> dict:
    surowe = await _pobierz(hass, url, token, False)
    try:
        return rdzen.normalizuj_szablon(json.loads(surowe.decode("utf-8-sig")))
    except (ValueError, UnicodeDecodeError) as err:
        raise HomeAssistantError("{0}: {1}".format(url.rsplit("/", 1)[-1], err)) from err
