"""Przycisk kalibracji czujnika przerwy."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .drukarka import Drukarka
from .sensor import info_urzadzenia


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    drukarka: Drukarka = hass.data[DOMAIN]["drukarki"][entry.entry_id]
    async_add_entities([Kalibracja(drukarka)])


class Kalibracja(ButtonEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "kalibracja"
    _attr_icon = "mdi:ruler"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, drukarka: Drukarka) -> None:
        self._drukarka = drukarka
        self._attr_unique_id = f"{drukarka.entry.entry_id}_kalibracja"
        self._attr_device_info = info_urzadzenia(drukarka)

    async def async_press(self) -> None:
        await self._drukarka.async_kalibruj()
