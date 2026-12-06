"""Beurer Fieberthermometer (FT 95) über Bluetooth LE."""

from __future__ import annotations

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_track_time_interval

from .const import POLL_INTERVAL
from .device import BeurerThermometer

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.SENSOR, Platform.TEXT]

type BeurerConfigEntry = ConfigEntry[BeurerThermometer]


async def async_setup_entry(hass: HomeAssistant, entry: BeurerConfigEntry) -> bool:
    address: str = entry.unique_id
    device = BeurerThermometer(hass, entry.entry_id, address, entry.title)
    await device.async_load()
    entry.runtime_data = device

    entry.async_on_unload(
        bluetooth.async_register_callback(
            hass,
            device.async_handle_advertisement,
            bluetooth.BluetoothCallbackMatcher(address=address, connectable=True),
            bluetooth.BluetoothScanningMode.ACTIVE,
        )
    )
    entry.async_on_unload(
        async_track_time_interval(
            hass, device.async_poll_last_seen, timedelta(seconds=POLL_INTERVAL)
        )
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BeurerConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
