"""Diagnose-Download: GATT-Dienste und Rohdaten, falls das Protokoll abweicht."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import BeurerConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: BeurerConfigEntry
) -> dict[str, Any]:
    return entry.runtime_data.diagnostics()
