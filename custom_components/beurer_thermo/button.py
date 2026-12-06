"""Knopf zum Zurücksetzen der Bluetooth-Kopplung."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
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
    async_add_entities([ResetPairingButton(entry.runtime_data)])


class ResetPairingButton(BeurerEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:bluetooth-off"

    def __init__(self, device) -> None:
        super().__init__(device, "reset_pairing")

    async def async_press(self) -> None:
        await self._device.async_reset_pairing()
