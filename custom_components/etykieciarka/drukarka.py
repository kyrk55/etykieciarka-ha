"""Obsluga jednej drukarki (jeden wpis konfiguracji)."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from . import czcionki, rdzen
from .const import (
    CONF_ADRES,
    CONF_NAZWA,
    CONF_PORT,
    DOMYSLNY_PORT,
    OPT_DPI,
    OPT_GESTOSC,
    OPT_KIERUNEK,
    OPT_PREDKOSC,
    OPT_PRZERWA,
    OPT_SZER,
    OPT_WYS,
)
from .magazyn import Magazyn

_LOGGER = logging.getLogger(__name__)


class Drukarka:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, magazyn: Magazyn) -> None:
        self.hass = hass
        self.entry = entry
        self.magazyn = magazyn
        self.ostatni_opis = ""

    # --- konfiguracja ---

    def _ust(self, klucz, domyslna=None):
        if klucz in self.entry.options:
            return self.entry.options[klucz]
        return self.entry.data.get(klucz, domyslna)

    @property
    def adres(self) -> str:
        return str(self._ust(CONF_ADRES, "")).strip()

    @property
    def port(self) -> int:
        return int(self._ust(CONF_PORT, DOMYSLNY_PORT))

    @property
    def nazwa(self) -> str:
        return self.entry.title or self.entry.data.get(CONF_NAZWA) or self.adres

    @property
    def ip(self) -> str | None:
        if rdzen.jest_adresem_ip(self.adres):
            return self.adres
        return self.magazyn.zapamietany_ip(self.entry.entry_id, self.adres)

    def szablon_domyslny(self, nazwa="Nowy szablon") -> dict:
        """Pusty szablon z wymiarami i parametrami druku z opcji drukarki."""
        szablon = rdzen.nowy_szablon(nazwa)
        etykieta = szablon["etykieta"]
        wydruk = szablon["wydruk"]
        etykieta["szer_mm"] = float(self._ust(OPT_SZER, etykieta["szer_mm"]))
        etykieta["wys_mm"] = float(self._ust(OPT_WYS, etykieta["wys_mm"]))
        etykieta["przerwa_mm"] = float(self._ust(OPT_PRZERWA, etykieta["przerwa_mm"]))
        etykieta["dpi"] = int(self._ust(OPT_DPI, etykieta["dpi"]))
        wydruk["gestosc"] = int(self._ust(OPT_GESTOSC, wydruk["gestosc"]))
        wydruk["predkosc"] = int(self._ust(OPT_PREDKOSC, wydruk["predkosc"]))
        wydruk["kierunek"] = str(self._ust(OPT_KIERUNEK, wydruk["kierunek"]))
        return szablon

    def opis(self) -> dict:
        return {
            "entry_id": self.entry.entry_id,
            "nazwa": self.nazwa,
            "adres": self.adres,
            "port": self.port,
            "ip": self.ip,
            "domyslny": self.szablon_domyslny(),
        }

    # --- siec ---

    async def async_ip(self) -> str:
        adres = self.adres
        zapamietane = self.magazyn.zapamietany_ip(self.entry.entry_id, adres)
        try:
            ip, opis = await self.hass.async_add_executor_job(
                rdzen.rozwiaz_adres, adres, self.port, zapamietane
            )
        except (OSError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err
        self.ostatni_opis = opis
        if not rdzen.jest_adresem_ip(adres):
            self.magazyn.zapamietaj_ip(self.entry.entry_id, adres, ip)
        return ip

    async def async_wyslij(self, zadania: list[bytes], czekaj: float = 0.6) -> int:
        ip = await self.async_ip()
        try:
            return await self.hass.async_add_executor_job(rdzen.wyslij, ip, self.port, zadania, czekaj)
        except OSError as err:
            raise HomeAssistantError(
                "Blad polaczenia z {0} ({1}:{2}): {3}".format(self.adres, ip, self.port, err)
            ) from err

    async def async_drukuj(self, szablon: dict, kopie: int = 1, numer_start=None,
                           krok=None, zmienne: dict | None = None) -> dict:
        szablon = rdzen.normalizuj_szablon(szablon)
        await czcionki.async_czekaj(self.hass)
        try:
            zadania = await self.hass.async_add_executor_job(
                rdzen.zadania_wydruku, szablon, kopie, numer_start, krok, zmienne
            )
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        bajty = await self.async_wyslij(zadania, 0.6 if len(zadania) > 1 else 1.0)
        _LOGGER.debug("Wydrukowano %s zadan, %s bajtow na %s", len(zadania), bajty, self.adres)
        return {"zadan": len(zadania), "bajtow": bajty, "adres": self.ostatni_opis}

    async def async_kalibruj(self, szablon: dict | None = None) -> None:
        szablon = rdzen.normalizuj_szablon(szablon) if szablon else self.szablon_domyslny()
        await self.async_wyslij([rdzen.zbuduj_kalibracje(szablon)], 2.5)

    async def async_status(self) -> tuple[int | None, list[str]]:
        ip = await self.async_ip()
        try:
            return await self.hass.async_add_executor_job(rdzen.odczytaj_status, ip, self.port)
        except OSError as err:
            raise HomeAssistantError(str(err)) from err

    async def async_diagnostyka(self) -> dict:
        ip = await self.async_ip()
        try:
            wynik = await self.hass.async_add_executor_job(rdzen.diagnostyka, ip, self.port)
        except OSError as err:
            raise HomeAssistantError(str(err)) from err
        return {"Adres": self.ostatni_opis or ip, **wynik}
