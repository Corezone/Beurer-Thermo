"""Parser für die GATT-Charakteristik „Temperature Measurement“ (0x2A1C).

Bewusst ohne Home-Assistant-Importe, damit er für sich testbar ist.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import struct

_FLAG_FAHRENHEIT = 0x01
_FLAG_TIMESTAMP = 0x02
_FLAG_TYPE = 0x04

# IEEE-11073 Sonderwerte (NaN, NRes, +INF, -INF, reserviert)
_SPECIAL_MANTISSAS = {0x7FFFFF, 0x800000, 0x7FFFFE, 0x800002, 0x800001}


@dataclass(frozen=True)
class TemperatureMeasurement:
    """Ein Messwert, wie ihn das Thermometer liefert."""

    value: float  # immer °C
    timestamp: datetime | None  # Uhrzeit des Geräts (ohne Zeitzone)
    temp_type: int | None
    raw: str


def parse_ieee11073_float(data: bytes) -> float | None:
    """32-Bit-FLOAT nach IEEE 11073-20601 (24 Bit Mantisse, 8 Bit Exponent)."""
    if len(data) < 4:
        return None
    raw = int.from_bytes(data[:4], "little")
    mantissa = raw & 0xFFFFFF
    exponent = (raw >> 24) & 0xFF
    if mantissa in _SPECIAL_MANTISSAS:
        return None
    if mantissa >= 0x800000:
        mantissa -= 0x1000000
    if exponent >= 0x80:
        exponent -= 0x100
    return mantissa * (10**exponent)


def parse_temperature_measurement(data: bytes) -> TemperatureMeasurement | None:
    """Ein Paket der Charakteristik 0x2A1C dekodieren."""
    if len(data) < 5:
        return None
    flags = data[0]
    value = parse_ieee11073_float(data[1:5])
    if value is None:
        return None
    if flags & _FLAG_FAHRENHEIT:
        value = (value - 32) * 5 / 9

    offset = 5
    timestamp: datetime | None = None
    if flags & _FLAG_TIMESTAMP:
        if len(data) < offset + 7:
            return None
        year, month, day, hour, minute, second = struct.unpack_from(
            "<HBBBBB", data, offset
        )
        offset += 7
        if year and month and day:
            try:
                timestamp = datetime(year, month, day, hour, minute, second)
            except ValueError:
                timestamp = None

    temp_type: int | None = None
    if flags & _FLAG_TYPE and len(data) > offset:
        temp_type = data[offset]

    return TemperatureMeasurement(
        value=round(value, 2),
        timestamp=timestamp,
        temp_type=temp_type,
        raw=data.hex(),
    )


def build_current_time(now: datetime) -> bytes:
    """Wert für „Current Time“ (0x2A2B): Datum/Uhrzeit, Wochentag, Fraction, Grund."""
    return struct.pack(
        "<HBBBBBBBB",
        now.year,
        now.month,
        now.day,
        now.hour,
        now.minute,
        now.second,
        now.isoweekday(),
        0,
        0x01,  # manuell gesetzt
    )


def build_date_time(now: datetime) -> bytes:
    """Wert für „Date Time“ (0x2A08)."""
    return struct.pack(
        "<HBBBBB", now.year, now.month, now.day, now.hour, now.minute, now.second
    )
