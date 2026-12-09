"""Etykieciarka: drukarki etykiet TSPL (Xprinter i zgodne) po sieci, port 9100."""

from __future__ import annotations

import logging
import os

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from . import czcionki, rdzen
from .const import DOMAIN, KATALOG_CZCIONEK, PLATFORMS, URL_KARTY, WERSJA
from .drukarka import Drukarka
from .magazyn import Magazyn
from .uslugi import async_zarejestruj_uslugi
from .websocket import async_zarejestruj

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def _zarejestruj_karte(hass: HomeAssistant) -> None:
    if getattr(hass, "http", None) is None:
        return
    sciezka = os.path.join(os.path.dirname(__file__), "frontend", "etykieciarka-card.js")
    try:
        from homeassistant.components.http import StaticPathConfig

        await hass.http.async_register_static_paths([StaticPathConfig(URL_KARTY, sciezka, False)])
    except ImportError:  # pragma: no cover - HA starszy niz 2024.7
        hass.http.register_static_path(URL_KARTY, sciezka, False)

    from homeassistant.components.frontend import add_extra_js_url

    add_extra_js_url(hass, "{0}?v={1}".format(URL_KARTY, WERSJA))


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    magazyn = Magazyn(hass)
    await magazyn.async_wczytaj()
    hass.data[DOMAIN] = {"magazyn": magazyn, "drukarki": {}, "obrazy": {}}

    if not magazyn.szablony:
        await magazyn.async_zapisz_szablon(await hass.async_add_executor_job(rdzen.szablon_przykladowy))

    await hass.async_add_executor_job(
        rdzen.ustaw_katalogi_czcionek, [hass.config.path(KATALOG_CZCIONEK)]
    )
    czcionki.async_uruchom(hass)

    async_zarejestruj(hass)
    async_zarejestruj_uslugi(hass)
    await _zarejestruj_karte(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    drukarka = Drukarka(hass, entry, hass.data[DOMAIN]["magazyn"])
    hass.data[DOMAIN]["drukarki"][entry.entry_id] = drukarka
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_po_zmianie_opcji))
    return True


async def _po_zmianie_opcji(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data[DOMAIN]["drukarki"].pop(entry.entry_id, None)
    return ok
