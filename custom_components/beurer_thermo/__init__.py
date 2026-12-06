"""Beurer Fieberthermometer (FT 95) über Bluetooth LE."""

from __future__ import annotations

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from datetime import timedelta
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.helpers.event import async_track_time_interval

from .const import DOMAIN, POLL_INTERVAL
from .device import BeurerThermometer

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.SENSOR, Platform.TEXT]

type BeurerConfigEntry = ConfigEntry[BeurerThermometer]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

CARD_URL = f"/{DOMAIN}/beurer-thermo-card.js"
CARD_FILE = Path(__file__).parent / "frontend" / "beurer-thermo-card.js"
CARD_VERSION = "0.4.0"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Karte ausliefern und im Frontend laden – keine manuelle Ressource nötig."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(CARD_FILE), True)]
    )
    add_extra_js_url(hass, f"{CARD_URL}?v={CARD_VERSION}")
    return True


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
