"""Konfiguracja przez UI: adres reczny albo wyszukiwanie w sieci, oraz opcje."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import rdzen
from .const import (
    CONF_ADRES,
    CONF_BEZ_SPRAWDZANIA,
    CONF_NAZWA,
    CONF_PORT,
    DOMAIN,
    DOMYSLNY_INTERWAL,
    DOMYSLNY_PORT,
    OPT_DPI,
    OPT_GESTOSC,
    OPT_GITHUB_TOKEN,
    OPT_GITHUB_URL,
    OPT_INTERWAL,
    OPT_KIERUNEK,
    OPT_PREDKOSC,
    OPT_PRZERWA,
    OPT_SZER,
    OPT_WYS,
)


async def _sprawdz(hass, adres: str, port: int) -> tuple[str | None, str | None]:
    """Zwraca (ip, klucz bledu)."""
    try:
        ip, _opis = await hass.async_add_executor_job(rdzen.rozwiaz_adres, adres, port, None)
    except (OSError, ValueError):
        return None, "nie_znaleziono"
    if not await hass.async_add_executor_job(rdzen.port_otwarty, ip, port, 3.0):
        return None, "brak_polaczenia"
    return ip, None


class EtykieciarkaConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._znalezione: list[dict] = []
        self._port = DOMYSLNY_PORT
        self._podsieci = ""

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return EtykieciarkaOptionsFlow()

    async def async_step_user(self, user_input=None):
        return self.async_show_menu(step_id="user", menu_options=["reczny", "szukaj"])

    async def _utworz(self, adres: str, port: int, nazwa: str):
        await self.async_set_unique_id(adres.lower())
        self._abort_if_unique_id_configured(updates={CONF_ADRES: adres, CONF_PORT: port})
        return self.async_create_entry(
            title=nazwa or adres, data={CONF_ADRES: adres, CONF_PORT: port, CONF_NAZWA: nazwa or adres}
        )

    async def async_step_reczny(self, user_input: dict[str, Any] | None = None):
        bledy: dict[str, str] = {}
        if user_input is not None:
            adres = user_input[CONF_ADRES].strip()
            port = int(user_input[CONF_PORT])
            if not user_input.get(CONF_BEZ_SPRAWDZANIA):
                _ip, blad = await _sprawdz(self.hass, adres, port)
                if blad:
                    bledy["base"] = blad
            if not bledy:
                return await self._utworz(adres, port, user_input.get(CONF_NAZWA, "").strip())

        domyslne = user_input or {}
        schemat = vol.Schema(
            {
                vol.Required(CONF_ADRES, default=domyslne.get(CONF_ADRES, "")): str,
                vol.Required(CONF_PORT, default=domyslne.get(CONF_PORT, DOMYSLNY_PORT)): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=65535)
                ),
                vol.Optional(CONF_NAZWA, default=domyslne.get(CONF_NAZWA, "")): str,
                vol.Optional(CONF_BEZ_SPRAWDZANIA, default=False): bool,
            }
        )
        return self.async_show_form(step_id="reczny", data_schema=schemat, errors=bledy)

    async def async_step_szukaj(self, user_input: dict[str, Any] | None = None):
        bledy: dict[str, str] = {}
        if user_input is not None:
            self._port = int(user_input[CONF_PORT])
            self._podsieci = user_input.get("podsieci", "").strip()
            try:
                wynik = await self.hass.async_add_executor_job(
                    rdzen.wyszukaj_drukarki, self._port, self._podsieci, ""
                )
            except ValueError:
                bledy["podsieci"] = "zla_podsiec"
            else:
                self._znalezione = wynik["urzadzenia"]
                if self._znalezione:
                    return await self.async_step_wybor()
                bledy["base"] = "nic_nie_znaleziono"

        podpowiedz = ", ".join(str(s) for s in await self.hass.async_add_executor_job(rdzen.podsieci_lokalne))
        schemat = vol.Schema(
            {
                vol.Required(CONF_PORT, default=self._port): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
                vol.Optional("podsieci", default=self._podsieci or podpowiedz): str,
            }
        )
        return self.async_show_form(step_id="szukaj", data_schema=schemat, errors=bledy)

    async def async_step_wybor(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            ip = user_input["urzadzenie"]
            urzadzenie = next((u for u in self._znalezione if u["ip"] == ip), {"ip": ip, "nazwa": ""})
            adres = ip
            if user_input.get("po_nazwie") and urzadzenie.get("nazwa"):
                adres = urzadzenie["nazwa"].split(".")[0]
            nazwa = user_input.get(CONF_NAZWA, "").strip() or (urzadzenie.get("nazwa") or ip).split(".")[0]
            return await self._utworz(adres, self._port, nazwa)

        opcje = [
            selector.SelectOptionDict(
                value=u["ip"],
                label=" ".join(c for c in (u["ip"], u.get("nazwa") or "", u.get("mac") or "") if c),
            )
            for u in self._znalezione
        ]
        schemat = vol.Schema(
            {
                vol.Required("urzadzenie", default=opcje[0]["value"]): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=opcje, mode=selector.SelectSelectorMode.LIST)
                ),
                vol.Optional("po_nazwie", default=False): bool,
                vol.Optional(CONF_NAZWA, default=""): str,
            }
        )
        return self.async_show_form(step_id="wybor", data_schema=schemat)


class EtykieciarkaOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        wpis = self.config_entry
        bledy: dict[str, str] = {}

        if user_input is not None:
            adres = user_input[CONF_ADRES].strip()
            port = int(user_input[CONF_PORT])
            zmiana = adres != wpis.data.get(CONF_ADRES) or port != wpis.data.get(CONF_PORT)
            if zmiana and not user_input.get(CONF_BEZ_SPRAWDZANIA):
                _ip, blad = await _sprawdz(self.hass, adres, port)
                if blad:
                    bledy["base"] = blad
            url = user_input.get(OPT_GITHUB_URL, "").strip()
            if url:
                try:
                    rdzen.parsuj_github(url)
                except ValueError:
                    bledy[OPT_GITHUB_URL] = "zly_github"
            if not bledy:
                dane = dict(user_input)
                dane.pop(CONF_BEZ_SPRAWDZANIA, None)
                dane[CONF_ADRES] = adres
                dane[OPT_GITHUB_URL] = url
                return self.async_create_entry(title="", data=dane)

        biezace = {**wpis.data, **wpis.options, **(user_input or {})}
        domyslny = rdzen.nowy_szablon()
        e, d = domyslny["etykieta"], domyslny["wydruk"]

        def liczba(minimum, maksimum, krok, jednostka=None):
            return selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=minimum, max=maksimum, step=krok, mode=selector.NumberSelectorMode.BOX,
                    unit_of_measurement=jednostka,
                )
            )

        schemat = vol.Schema(
            {
                vol.Required(CONF_ADRES, default=biezace.get(CONF_ADRES, "")): str,
                vol.Required(CONF_PORT, default=int(biezace.get(CONF_PORT, DOMYSLNY_PORT))): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=65535)
                ),
                vol.Optional(CONF_BEZ_SPRAWDZANIA, default=False): bool,
                vol.Required(OPT_SZER, default=float(biezace.get(OPT_SZER, e["szer_mm"]))): liczba(5, 250, 0.5, "mm"),
                vol.Required(OPT_WYS, default=float(biezace.get(OPT_WYS, e["wys_mm"]))): liczba(5, 500, 0.5, "mm"),
                vol.Required(OPT_PRZERWA, default=float(biezace.get(OPT_PRZERWA, e["przerwa_mm"]))): liczba(0, 30, 0.5, "mm"),
                vol.Required(OPT_DPI, default=int(biezace.get(OPT_DPI, e["dpi"]))): vol.All(
                    vol.Coerce(int), vol.In([152, 203, 300, 600])
                ),
                vol.Required(OPT_GESTOSC, default=int(biezace.get(OPT_GESTOSC, d["gestosc"]))): vol.All(
                    vol.Coerce(int), vol.Range(min=0, max=15)
                ),
                vol.Required(OPT_PREDKOSC, default=int(biezace.get(OPT_PREDKOSC, d["predkosc"]))): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=12)
                ),
                vol.Required(OPT_KIERUNEK, default=str(biezace.get(OPT_KIERUNEK, d["kierunek"]))): vol.In(["0", "1"]),
                vol.Required(OPT_INTERWAL, default=int(biezace.get(OPT_INTERWAL, DOMYSLNY_INTERWAL))): vol.All(
                    vol.Coerce(int), vol.Range(min=10, max=3600)
                ),
                vol.Optional(OPT_GITHUB_URL, default=biezace.get(OPT_GITHUB_URL, "")): str,
                vol.Optional(OPT_GITHUB_TOKEN, default=biezace.get(OPT_GITHUB_TOKEN, "")): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schemat, errors=bledy)
