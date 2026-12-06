"""Konstanten für die Beurer-Fieberthermometer-Integration."""

DOMAIN = "beurer_thermo"
MANUFACTURER = "Beurer"

# Standard-GATT (Bluetooth SIG)
SERVICE_HEALTH_THERMOMETER = "00001809-0000-1000-8000-00805f9b34fb"
CHAR_TEMPERATURE_MEASUREMENT = "00002a1c-0000-1000-8000-00805f9b34fb"
CHAR_INTERMEDIATE_TEMPERATURE = "00002a1e-0000-1000-8000-00805f9b34fb"
CHAR_BATTERY_LEVEL = "00002a19-0000-1000-8000-00805f9b34fb"
CHAR_CURRENT_TIME = "00002a2b-0000-1000-8000-00805f9b34fb"
CHAR_DATE_TIME = "00002a08-0000-1000-8000-00805f9b34fb"

# Timing (Sekunden)
COOLDOWN_AFTER_ATTEMPT = 5  # nicht öfter verbinden als alle X s
FIRST_VALUE_TIMEOUT = 8  # so lange auf den ersten Messwert warten
IDLE_TIMEOUT = 3  # nach dem letzten Wert noch X s warten (Speicher-Übertragung)
MAX_SESSION = 45
POLL_INTERVAL = 1  # Sekunden
PIN_WAIT = 25
CONNECT_BUDGET = 12  # Sekunden für den Verbindungsaufbau  # so lange auf die PIN-Eingabe warten  # maximale Dauer einer Verbindung

EVENT_MEASUREMENT = f"{DOMAIN}_measurement"

STORAGE_VERSION = 1
MAX_SEEN_KEYS = 150

TEMP_TYPES = {
    1: "armpit",
    2: "body",
    3: "ear",
    4: "finger",
    5: "gastro_intestinal",
    6: "mouth",
    7: "rectum",
    8: "toe",
    9: "tympanum",
}
