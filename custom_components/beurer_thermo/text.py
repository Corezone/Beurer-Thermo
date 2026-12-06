"""Eingabefeld für die 6-stellige Kopplungs-PIN."""

from __future__ import annotations

from homeassistant.components.text import TextEntity, TextMode
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BeurerConfigEntry
from .entity import BeurerEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BeurerConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([PinText(entry.runtime_data)])


class PinText(BeurerEntity, TextEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = TextMode.TEXT
    _attr_native_min = 0
    _attr_native_max = 6
    _attr_pattern = r"^(\d{6})?$"
    _attr_icon = "mdi:bluetooth-connect"

    def __init__(self, device) -> None:
        super().__init__(device, "pin")

    @property
    def native_value(self) -> str:
        return self._device.pin or ""

    async def async_set_value(self, value: str) -> None:
        self._device.async_set_pin(value.strip() or None)
