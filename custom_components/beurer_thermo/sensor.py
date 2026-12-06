"""Sensoren: Temperatur, Messzeitpunkt, Akku, letzte Verbindung."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BeurerConfigEntry
from .const import DOMAIN, MANUFACTURER, TEMP_TYPES
from .device import BeurerThermometer


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BeurerConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    device = entry.runtime_data
    async_add_entities(
        [
            TemperatureSensor(device),
            MeasuredAtSensor(device),
            BatterySensor(device),
            LastConnectedSensor(device),
        ]
    )


class _Base(SensorEntity):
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


class TemperatureSensor(_Base):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_suggested_display_precision = 1

    def __init__(self, device: BeurerThermometer) -> None:
        super().__init__(device, "temperature")

    @property
    def native_value(self) -> float | None:
        return self._device.last.value if self._device.last else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        last = self._device.last
        if last is None:
            return None
        return {
            "measured_at": last.measured_at.isoformat(),
            "measurement_type": TEMP_TYPES.get(last.temp_type or 0),
            "device_clock": last.from_device_clock,
        }


class MeasuredAtSensor(_Base):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, device: BeurerThermometer) -> None:
        super().__init__(device, "measured_at")

    @property
    def native_value(self) -> datetime | None:
        return self._device.last.measured_at if self._device.last else None


class BatterySensor(_Base):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, device: BeurerThermometer) -> None:
        super().__init__(device, "battery")

    @property
    def native_value(self) -> int | None:
        return self._device.battery


class LastConnectedSensor(_Base):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, device: BeurerThermometer) -> None:
        super().__init__(device, "last_connected")

    @property
    def native_value(self) -> datetime | None:
        return self._device.last_connected

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"last_error": self._device.last_error}
