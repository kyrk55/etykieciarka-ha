"""Trwale dane integracji: szablony i zapamietane adresy drukarek."""

from __future__ import annotations

import uuid

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from . import rdzen
from .const import DOMAIN

WERSJA_MAGAZYNU = 1


class Magazyn:
    def __init__(self, hass: HomeAssistant) -> None:
        self._store = Store(hass, WERSJA_MAGAZYNU, f"{DOMAIN}.dane")
        self.szablony: dict[str, dict] = {}
        self.adresy: dict[str, dict] = {}

    async def async_wczytaj(self) -> None:
        dane = await self._store.async_load() or {}
        self.szablony = dane.get("szablony", {})
        self.adresy = dane.get("adresy", {})

    def _dane(self) -> dict:
        return {"szablony": self.szablony, "adresy": self.adresy}

    async def async_zapisz(self) -> None:
        await self._store.async_save(self._dane())

    def zapisz_pozniej(self) -> None:
        self._store.async_delay_save(self._dane, 5)

    # --- szablony ---

    def lista(self) -> list[dict]:
        wynik = [
            {"id": klucz, "nazwa": s.get("nazwa", klucz), "elementow": len(s.get("elementy", []))}
            for klucz, s in self.szablony.items()
        ]
        return sorted(wynik, key=lambda p: p["nazwa"].lower())

    def znajdz(self, klucz_lub_nazwa: str) -> tuple[str, dict] | None:
        if klucz_lub_nazwa in self.szablony:
            return klucz_lub_nazwa, self.szablony[klucz_lub_nazwa]
        szukana = str(klucz_lub_nazwa).strip().lower()
        for klucz, szablon in self.szablony.items():
            if str(szablon.get("nazwa", "")).strip().lower() == szukana:
                return klucz, szablon
        return None

    async def async_zapisz_szablon(self, szablon: dict, klucz: str | None = None,
                                   zastap_po_nazwie: bool = False) -> str:
        szablon = rdzen.normalizuj_szablon(szablon)
        if klucz is None and zastap_po_nazwie:
            znaleziony = self.znajdz(szablon["nazwa"])
            if znaleziony:
                klucz = znaleziony[0]
        klucz = klucz or uuid.uuid4().hex[:12]
        self.szablony[klucz] = szablon
        await self.async_zapisz()
        return klucz

    async def async_usun_szablon(self, klucz: str) -> bool:
        if klucz in self.szablony:
            del self.szablony[klucz]
            await self.async_zapisz()
            return True
        return False

    # --- adresy ---

    def zapamietany_ip(self, entry_id: str, adres: str) -> str | None:
        wpis = self.adresy.get(entry_id) or {}
        if str(wpis.get("adres", "")).lower() == str(adres).lower():
            return wpis.get("ip")
        return None

    def zapamietaj_ip(self, entry_id: str, adres: str, ip: str) -> None:
        if self.adresy.get(entry_id) != {"adres": adres, "ip": ip}:
            self.adresy[entry_id] = {"adres": adres, "ip": ip}
            self.zapisz_pozniej()
