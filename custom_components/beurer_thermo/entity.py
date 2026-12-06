"""Gemeinsame Basis für alle Entitäten des Thermometers."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, MANUFACTURER
from .device import BeurerThermometer


class BeurerEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, device: BeurerThermometer, key: str) -> None:
        self._device = device
        self._attr_translation_key = key
        self._attr_unique_id = f"{device.address}_{key}"
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, device.address)},
            identifiers={(DOMAIN, device.address)},
            manufacturer=MANUFACTURER,
            model="FT 95",
            name=device.name,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._device.async_add_listener(self.async_write_ha_state))
