"""Pobieranie czcionek zastepczych w tle i czekanie na nie przed renderowaniem."""

from __future__ import annotations

import asyncio
import logging

from homeassistant.core import HomeAssistant

from . import rdzen
from .const import DOMAIN, KATALOG_CZCIONEK

_LOGGER = logging.getLogger(__name__)

KLUCZ_ZADANIA = "czcionki_zadanie"
LIMIT_CZEKANIA = 90


def katalog_pobranych(hass: HomeAssistant) -> str:
    return hass.config.path(KATALOG_CZCIONEK, "pobrane")


async def _pobierz(hass: HomeAssistant) -> None:
    katalog = katalog_pobranych(hass)
    if not await hass.async_add_executor_job(rdzen.brakujace_zamienniki, katalog):
        return
    pobrane, bledy = await hass.async_add_executor_job(rdzen.pobierz_zamienniki, katalog)
    if pobrane:
        _LOGGER.info("Pobrano czcionki zastepcze: %s", ", ".join(pobrane))
    if bledy:
        _LOGGER.warning(
            "Nie pobrano czcionek zastepczych (%s). Tekst bez nich nie bedzie mial polskich znakow, "
            "mozna wgrac wlasna czcionke w karcie", "; ".join(bledy)
        )


def async_uruchom(hass: HomeAssistant) -> None:
    hass.data[DOMAIN][KLUCZ_ZADANIA] = hass.async_create_background_task(
        _pobierz(hass), "etykieciarka_czcionki"
    )


async def async_czekaj(hass: HomeAssistant) -> None:
    """Czeka na pobranie czcionek, zeby pierwszy podglad i wydruk mialy wlasciwe kroje."""
    zadanie = hass.data.get(DOMAIN, {}).get(KLUCZ_ZADANIA)
    if zadanie is None or zadanie.done():
        return
    await asyncio.wait({zadanie}, timeout=LIMIT_CZEKANIA)
