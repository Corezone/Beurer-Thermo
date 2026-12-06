"""BLE-Logik: verbinden, Messwerte abholen, Zustand halten."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import time
from typing import Any

from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components import bluetooth, persistent_notification
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .agent import PairingAgent, async_remove_bluez_device
from .const import (
    CONNECT_BUDGET,
    PIN_WAIT,
    CHAR_BATTERY_LEVEL,
    CHAR_CURRENT_TIME,
    CHAR_DATE_TIME,
    CHAR_INTERMEDIATE_TEMPERATURE,
    CHAR_TEMPERATURE_MEASUREMENT,
    COOLDOWN_AFTER_ATTEMPT,
    DOMAIN,
    EVENT_MEASUREMENT,
    FIRST_VALUE_TIMEOUT,
    IDLE_TIMEOUT,
    MAX_SEEN_KEYS,
    MAX_SESSION,
    STORAGE_VERSION,
    TEMP_TYPES,
)
from .parser import (
    TemperatureMeasurement,
    build_current_time,
    build_date_time,
    parse_temperature_measurement,
)

_LOGGER = logging.getLogger(__name__)
_ONE_DAY = timedelta(days=1)


@dataclass
class Reading:
    """Ein in HA übernommener Messwert."""

    value: float
    measured_at: datetime  # mit Zeitzone
    temp_type: int | None
    from_device_clock: bool


class BeurerThermometer:
    """Hält die Verbindung zum Thermometer und den letzten Messwert."""

    def __init__(self, hass: HomeAssistant, entry_id: str, address: str, name: str) -> None:
        self.hass = hass
        self.address = address
        self.name = name
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}"
        )
        self._lock = asyncio.Lock()
        self._listeners: list[Callable[[], None]] = []
        self._last_attempt = 0.0
        self._last_seen: float | None = None
        self.pin: str | None = None
        self._pin_event = asyncio.Event()
        self._seen: list[str] = []

        self.last: Reading | None = None
        self.battery: int | None = None
        self.last_connected: datetime | None = None
        self.last_error: str | None = None
        self.services: list[dict[str, Any]] = []
        self.raw_log: deque[dict[str, str]] = deque(maxlen=60)

    # ---------------------------------------------------------------- Speicher
    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self._seen = data.get("seen", [])
        self.battery = data.get("battery")
        self.pin = data.get("pin")
        if (last := data.get("last")) and (ts := dt_util.parse_datetime(last["measured_at"])):
            self.last = Reading(
                value=last["value"],
                measured_at=ts,
                temp_type=last.get("temp_type"),
                from_device_clock=last.get("from_device_clock", True),
            )

    @callback
    def _async_schedule_save(self) -> None:
        self._store.async_delay_save(self._data_to_save, 2)

    def _data_to_save(self) -> dict[str, Any]:
        last = None
        if self.last:
            last = {
                "value": self.last.value,
                "measured_at": self.last.measured_at.isoformat(),
                "temp_type": self.last.temp_type,
                "from_device_clock": self.last.from_device_clock,
            }
        return {
            "last": last,
            "battery": self.battery,
            "pin": self.pin,
            "seen": self._seen[-MAX_SEEN_KEYS:],
        }

    # --------------------------------------------------------------- Listener
    @callback
    def async_add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(update)

        @callback
        def _remove() -> None:
            self._listeners.remove(update)

        return _remove

    @callback
    def _async_notify(self) -> None:
        for update in list(self._listeners):
            update()

    # ------------------------------------------------------------ Bluetooth
    @callback
    def async_handle_advertisement(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        """Neues bzw. geändertes Advertisement (HA meldet gleiche Daten nicht erneut)."""
        self._last_seen = service_info.time
        self._async_trigger()

    @callback
    def async_poll_last_seen(self, _now: Any = None) -> None:
        """Jede Sekunde prüfen, ob das Thermometer wieder funkt.

        Home Assistant ruft Callbacks nur auf, wenn sich der Inhalt des
        Advertisements ändert. Das FT 95 sendet aber immer dasselbe – der
        Zeitstempel in der Historie wird trotzdem bei jedem Paket erneuert.
        """
        info = bluetooth.async_last_service_info(self.hass, self.address, connectable=True)
        if info is None:
            return
        if self._last_seen is None:
            self._last_seen = info.time  # Ausgangswert beim Start, nicht verbinden
            return
        if info.time > self._last_seen:
            self._last_seen = info.time
            self._async_trigger()

    @callback
    def _async_trigger(self) -> None:
        """Das Thermometer funkt nur kurz nach einer Messung – dann sofort verbinden."""
        if self._lock.locked():
            return
        now = time.monotonic()
        if now - self._last_attempt < COOLDOWN_AFTER_ATTEMPT:
            return
        self._last_attempt = now
        self.hass.async_create_background_task(
            self._async_fetch(), f"{DOMAIN}_fetch_{self.address}"
        )

    async def _async_fetch(self) -> None:
        async with self._lock:
            ble_device = bluetooth.async_ble_device_from_address(
                self.hass, self.address, connectable=True
            )
            if ble_device is None:
                _LOGGER.debug("%s: kein verbindbarer Adapter/Proxy in Reichweite", self.address)
                return
            try:
                received = await self._async_session(ble_device)
            except (BleakError, TimeoutError, asyncio.TimeoutError) as err:
                self.last_error = f"{type(err).__name__}: {err}"
                _LOGGER.warning("%s: Abholen fehlgeschlagen: %s", self.name, err)
                self._async_notify()
                return
            self.last_error = None
            self.last_connected = dt_util.utcnow()
            self._process(received)
            self._async_schedule_save()
            self._async_notify()

    async def _async_session(self, ble_device: BLEDevice) -> list[TemperatureMeasurement]:
        loop = asyncio.get_running_loop()
        received: list[TemperatureMeasurement] = []
        last_rx = loop.time()

        def _on_data(char: Any, data: bytearray) -> None:
            nonlocal last_rx
            last_rx = loop.time()
            self.raw_log.append(
                {"time": dt_util.utcnow().isoformat(), "char": str(getattr(char, "uuid", char)), "data": bytes(data).hex()}
            )
            if (m := parse_temperature_measurement(bytes(data))) is not None:
                _LOGGER.debug("%s: Messwert %s", self.name, m)
                received.append(m)

        _LOGGER.debug("%s: verbinde über %s", self.name, ble_device.details)
        # Kurz halten: Das FT 95 ist nur wenige Sekunden nach einer Messung
        # verbindbar. Ein langer Fehlversuch würde die nächste Messung blockieren.
        async with asyncio.timeout(CONNECT_BUDGET):
            client = await establish_connection(
                BleakClientWithServiceCache, ble_device, self.name, max_attempts=2
            )
        try:
            self._record_services(client)
            if client.services.get_characteristic(CHAR_TEMPERATURE_MEASUREMENT) is None:
                raise BleakError(
                    "Gerät bietet keine Temperature-Measurement-Charakteristik (0x2A1C) – "
                    "bitte Diagnose herunterladen"
                )
            # Das FT 95 trennt sofort, wenn ohne Kopplung gelesen wird –
            # deshalb zuerst koppeln (bei bestehender Kopplung ein No-op).
            await self._async_pair(client, ble_device)
            await client.start_notify(CHAR_TEMPERATURE_MEASUREMENT, _on_data)
            _LOGGER.debug("%s: Indications aktiv, warte auf Messwerte", self.name)
            await self._async_read_battery(client)
            await self._async_sync_time(client)

            start = loop.time()
            while True:
                await asyncio.sleep(0.5)
                now = loop.time()
                if now - start > MAX_SESSION:
                    break
                if received and now - last_rx > IDLE_TIMEOUT:
                    break
                if not received and now - start > FIRST_VALUE_TIMEOUT:
                    break
        finally:
            try:
                await client.disconnect()
            except BleakError:
                pass
        return received

    # ------------------------------------------------------------- Kopplung
    @callback
    def async_set_pin(self, pin: str | None) -> None:
        self.pin = pin or None
        self._async_schedule_save()
        if self.pin:
            self._pin_event.set()
        self._async_notify()

    async def _async_get_passkey(self) -> int | None:
        """Vom BlueZ-Agenten aufgerufen, wenn das Thermometer die PIN verlangt."""
        if not self.pin:
            self._pin_event.clear()
            persistent_notification.async_create(
                self.hass,
                f"{self.name} möchte gekoppelt werden. Gib die 6-stellige PIN vom "
                f"Display in das Feld „Kopplungs-PIN“ des Geräts ein "
                f"(innerhalb von {PIN_WAIT} Sekunden).",
                title="Beurer Thermometer koppeln",
                notification_id=self._notification_id,
            )
            try:
                await asyncio.wait_for(self._pin_event.wait(), PIN_WAIT)
            except TimeoutError:
                _LOGGER.warning("%s: keine PIN eingegeben", self.name)
                return None
        _LOGGER.debug("%s: übergebe PIN an BlueZ", self.name)
        return int(self.pin) if self.pin else None

    async def async_reset_pairing(self, ble_device: BLEDevice | None = None) -> bool:
        """Kopplung in BlueZ löschen, damit die nächste Kopplung sauber startet."""
        self.async_set_pin(None)
        if ble_device is None:
            ble_device = bluetooth.async_ble_device_from_address(
                self.hass, self.address, connectable=True
            )
        details = ble_device.details if ble_device and isinstance(ble_device.details, dict) else {}
        path = details.get("path")
        adapter = (details.get("props") or {}).get("Adapter") or (
            path.rsplit("/", 1)[0] if path else None
        )
        if not path or not adapter:
            _LOGGER.info("%s: kein lokaler BlueZ-Eintrag zum Zurücksetzen", self.name)
            return False
        try:
            await async_remove_bluez_device(path, adapter)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("%s: Zurücksetzen fehlgeschlagen: %s", self.name, err)
            return False
        _LOGGER.info("%s: BlueZ-Eintrag %s entfernt", self.name, path)
        return True

    @property
    def _notification_id(self) -> str:
        return f"{DOMAIN}_pair_{self.address}"

    async def _async_pair(self, client: BleakClientWithServiceCache, ble_device: BLEDevice) -> None:
        details = ble_device.details if isinstance(ble_device.details, dict) else {}
        try:
            if "path" in details:  # lokaler BlueZ-Adapter
                async with PairingAgent(self._async_get_passkey):
                    result = await client.pair()
            else:
                result = await client.pair()
            _LOGGER.debug("%s: Kopplung Ergebnis: %s", self.name, result)
            persistent_notification.async_dismiss(self.hass, self._notification_id)
        except NotImplementedError:
            _LOGGER.warning(
                "%s: Kopplung über diesen Adapter/Proxy nicht unterstützt", self.name
            )
        except Exception as err:  # BleakError, DBusError
            _LOGGER.warning("%s: Kopplung fehlgeschlagen: %s", self.name, err)
            # Halbe Kopplung nicht hängen lassen – beim nächsten Mal sauber neu
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                pass
            await self.async_reset_pairing(ble_device)
            raise BleakError(f"Kopplung fehlgeschlagen: {err}") from err

    def _record_services(self, client: BleakClientWithServiceCache) -> None:
        self.services = [
            {
                "service": service.uuid,
                "characteristics": [
                    {"uuid": char.uuid, "properties": list(char.properties)}
                    for char in service.characteristics
                ],
            }
            for service in client.services
        ]
        _LOGGER.debug("%s: GATT-Dienste: %s", self.name, self.services)

    async def _async_sync_time(self, client: BleakClientWithServiceCache) -> None:
        """Uhr des Thermometers stellen, damit die Messzeiten stimmen."""
        now = dt_util.now()
        for uuid, payload in (
            (CHAR_CURRENT_TIME, build_current_time(now)),
            (CHAR_DATE_TIME, build_date_time(now)),
        ):
            char = client.services.get_characteristic(uuid)
            if char is None or not {"write", "write-without-response"} & set(char.properties):
                continue
            try:
                await client.write_gatt_char(char, payload, response="write" in char.properties)
                _LOGGER.debug("%s: Uhrzeit gesetzt über %s", self.name, uuid)
                return
            except BleakError as err:
                _LOGGER.debug("%s: Uhrzeit setzen fehlgeschlagen: %s", self.name, err)

    async def _async_read_battery(self, client: BleakClientWithServiceCache) -> None:
        if client.services.get_characteristic(CHAR_BATTERY_LEVEL) is None:
            return
        try:
            data = await client.read_gatt_char(CHAR_BATTERY_LEVEL)
            if data:
                self.battery = int(data[0])
        except BleakError as err:
            _LOGGER.debug("%s: Akku lesen fehlgeschlagen: %s", self.name, err)

    # ---------------------------------------------------------- Auswertung
    def _process(self, received: list[TemperatureMeasurement]) -> None:
        if not received:
            return
        tz = dt_util.get_default_time_zone()
        now = dt_util.utcnow()

        with_clock = [m for m in received if m.timestamp is not None]
        if not with_clock:
            # Ohne Zeitstempel: jede Verbindung entspricht einer neuen Messung
            m = received[-1]
            new = [Reading(m.value, now, m.temp_type, False)]
        else:
            first_run = not self._seen
            candidates: list[Reading] = []
            for m in with_clock:
                key = f"{m.timestamp.isoformat()}|{m.value}"
                if key in self._seen:
                    continue
                self._seen.append(key)
                ts = m.timestamp.replace(tzinfo=tz)
                plausible = m.timestamp.year >= 2020 and ts <= now + _ONE_DAY
                candidates.append(
                    Reading(m.value, ts if plausible else now, m.temp_type, plausible)
                )
            self._seen = self._seen[-MAX_SEEN_KEYS:]
            if not candidates:
                return
            candidates.sort(key=lambda r: r.measured_at)
            # Beim allerersten Abholen nur den neuesten Wert übernehmen,
            # nicht den ganzen Gerätespeicher als Ereignisse feuern.
            new = candidates[-1:] if first_run else candidates

        for reading in new:
            self.hass.bus.async_fire(
                EVENT_MEASUREMENT,
                {
                    "address": self.address,
                    "name": self.name,
                    "temperature": reading.value,
                    "measured_at": reading.measured_at.isoformat(),
                    "type": TEMP_TYPES.get(reading.temp_type or 0),
                },
            )
        self.last = new[-1]

    # ---------------------------------------------------------- Diagnose
    def diagnostics(self) -> dict[str, Any]:
        return {
            "address": self.address,
            "name": self.name,
            "last": self._data_to_save()["last"],
            "battery": self.battery,
            "last_connected": self.last_connected.isoformat() if self.last_connected else None,
            "last_error": self.last_error,
            "services": self.services,
            "raw_log": list(self.raw_log),
        }

