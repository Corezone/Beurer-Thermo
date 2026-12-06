"""BlueZ-Kopplungsagent, der die 6-stellige PIN des Thermometers liefert.

Ohne Agent bricht BlueZ eine Passkey-Kopplung mit
„AuthenticationCanceled“ ab. Der Agent wird nur für die Dauer einer
Kopplung als Standard-Agent registriert, damit andere Bluetooth-Geräte
(die z. B. „Just Works“ koppeln) nicht beeinflusst werden.

Achtung: kein ``from __future__ import annotations`` – dbus-fast liest die
D-Bus-Signaturen aus den Annotationen.
"""

import logging
from collections.abc import Awaitable, Callable

from dbus_fast import BusType, DBusError, Message, MessageType
from dbus_fast.aio import MessageBus
from dbus_fast.service import ServiceInterface, method

_LOGGER = logging.getLogger(__name__)

AGENT_PATH = "/io/github/corezone/beurer_thermo/agent"
CAPABILITY = "KeyboardDisplay"


class _Agent(ServiceInterface):
    def __init__(self, get_passkey: Callable[[], Awaitable[int | None]]) -> None:
        super().__init__("org.bluez.Agent1")
        self._get_passkey = get_passkey

    async def _passkey(self, device: str) -> int:
        _LOGGER.debug("PIN angefragt für %s", device)
        passkey = await self._get_passkey()
        if passkey is None:
            raise DBusError("org.bluez.Error.Rejected", "Keine PIN eingegeben")
        return passkey

    @method()
    def Release(self):  # noqa: N802
        return

    @method()
    async def RequestPasskey(self, device: "o") -> "u":  # noqa: N802, F821
        return await self._passkey(device)

    @method()
    async def RequestPinCode(self, device: "o") -> "s":  # noqa: N802, F821
        return f"{await self._passkey(device):06d}"

    @method()
    def DisplayPasskey(self, device: "o", passkey: "u", entered: "q"):  # noqa: N802, F821
        _LOGGER.debug("DisplayPasskey %s: %06d", device, passkey)

    @method()
    def DisplayPinCode(self, device: "o", pincode: "s"):  # noqa: N802, F821
        _LOGGER.debug("DisplayPinCode %s: %s", device, pincode)

    @method()
    def RequestConfirmation(self, device: "o", passkey: "u"):  # noqa: N802, F821
        _LOGGER.debug("RequestConfirmation %s: %06d – akzeptiert", device, passkey)

    @method()
    def RequestAuthorization(self, device: "o"):  # noqa: N802, F821
        return

    @method()
    def AuthorizeService(self, device: "o", uuid: "s"):  # noqa: N802, F821
        return

    @method()
    def Cancel(self):  # noqa: N802
        _LOGGER.debug("Kopplung von BlueZ abgebrochen")


class PairingAgent:
    """Registriert den Agenten für die Dauer eines ``async with``-Blocks."""

    def __init__(self, get_passkey: Callable[[], Awaitable[int | None]]) -> None:
        self._agent = _Agent(get_passkey)
        self._bus: MessageBus | None = None

    async def _call(self, member: str, signature: str, body: list) -> None:
        assert self._bus is not None
        reply = await self._bus.call(
            Message(
                destination="org.bluez",
                path="/org/bluez",
                interface="org.bluez.AgentManager1",
                member=member,
                signature=signature,
                body=body,
            )
        )
        if reply.message_type == MessageType.ERROR:
            raise DBusError(reply.error_name, str(reply.body))

    async def __aenter__(self) -> "PairingAgent":
        self._bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        self._bus.export(AGENT_PATH, self._agent)
        await self._call("RegisterAgent", "os", [AGENT_PATH, CAPABILITY])
        await self._call("RequestDefaultAgent", "o", [AGENT_PATH])
        _LOGGER.debug("Kopplungsagent registriert")
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._bus is None:
            return
        try:
            await self._call("UnregisterAgent", "o", [AGENT_PATH])
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Agent abmelden fehlgeschlagen: %s", err)
        self._bus.disconnect()
        self._bus = None


async def async_remove_bluez_device(device_path: str, adapter_path: str) -> None:
    """Gerät samt Kopplungsdaten aus BlueZ entfernen (sauberer Neustart)."""
    bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
    try:
        reply = await bus.call(
            Message(
                destination="org.bluez",
                path=adapter_path,
                interface="org.bluez.Adapter1",
                member="RemoveDevice",
                signature="o",
                body=[device_path],
            )
        )
        if reply.message_type == MessageType.ERROR:
            raise DBusError(reply.error_name, str(reply.body))
    finally:
        bus.disconnect()
