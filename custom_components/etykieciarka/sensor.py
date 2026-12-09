"""Sensor stanu drukarki odczytywany poleceniem <ESC>!?."""

from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .const import DOMAIN, DOMYSLNY_INTERWAL, OPT_INTERWAL
from .drukarka import Drukarka

_LOGGER = logging.getLogger(__name__)


def info_urzadzenia(drukarka: Drukarka) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, drukarka.entry.entry_id)},
        name=drukarka.nazwa,
        manufacturer="TSPL",
        model="Drukarka etykiet",
        configuration_url=None,
    )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    drukarka: Drukarka = hass.data[DOMAIN]["drukarki"][entry.entry_id]

    async def odczyt():
        try:
            bajt, opisy = await drukarka.async_status()
        except HomeAssistantError as err:
            raise UpdateFailed(str(err)) from err
        return {"bajt": bajt, "opisy": opisy, "ip": drukarka.ip}

    koordynator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        config_entry=entry,
        name=f"{DOMAIN}_{entry.entry_id}",
        update_method=odczyt,
        update_interval=timedelta(seconds=int(entry.options.get(OPT_INTERWAL, DOMYSLNY_INTERWAL))),
    )
    await koordynator.async_refresh()
    async_add_entities([StatusDrukarki(koordynator, drukarka)])


class StatusDrukarki(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "status"
    _attr_icon = "mdi:printer-pos"

    def __init__(self, koordynator, drukarka: Drukarka) -> None:
        super().__init__(koordynator)
        self._drukarka = drukarka
        self._attr_unique_id = f"{drukarka.entry.entry_id}_status"
        self._attr_device_info = info_urzadzenia(drukarka)

    @property
    def native_value(self):
        # Polaczenie udane, ale drukarka nie odsyla bajtu statusu (czesc
        # firmware'ow nie obsluguje <ESC>!? po LAN): sama dostepnosc.
        # Brak polaczenia konczy sie UpdateFailed, czyli encja niedostepna.
        dane = self.coordinator.data or {}
        if dane.get("bajt") is None:
            return "dostępna"
        return ", ".join(dane.get("opisy") or [])[:255]

    @property
    def extra_state_attributes(self):
        dane = self.coordinator.data or {}
        return {
            "status_obslugiwany": dane.get("bajt") is not None,
            "kod": dane.get("bajt"),
            "adres": self._drukarka.adres,
            "ip": dane.get("ip"),
            "port": self._drukarka.port,
        }
