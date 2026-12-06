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
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BeurerConfigEntry
from .const import TEMP_TYPES
from .device import BeurerThermometer
from .entity import BeurerEntity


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


class TemperatureSensor(BeurerEntity, SensorEntity):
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


class MeasuredAtSensor(BeurerEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, device: BeurerThermometer) -> None:
        super().__init__(device, "measured_at")

    @property
    def native_value(self) -> datetime | None:
        return self._device.last.measured_at if self._device.last else None


class BatterySensor(BeurerEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, device: BeurerThermometer) -> None:
        super().__init__(device, "battery")

    @property
    def native_value(self) -> int | None:
        return self._device.battery


class LastConnectedSensor(BeurerEntity, SensorEntity):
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
