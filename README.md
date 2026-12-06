# Beurer Fieberthermometer für Home Assistant

Custom-Integration für das kontaktlose Fieberthermometer **Beurer FT 95** über Bluetooth LE (lokaler Adapter oder ESPHome-Bluetooth-Proxy). Funktioniert grundsätzlich mit jedem Thermometer, das den Standard-Dienst „Health Thermometer“ (0x1809) anbietet.

## Installation
HACS → Benutzerdefinierte Repositories → `https://github.com/Corezone/beurer-thermo` (Typ: Integration) → installieren → Home Assistant neu starten.

## Einrichtung
1. Am Thermometer Bluetooth einschalten (siehe Bedienungsanleitung, Grundeinstellungen).
2. Eine Messung machen – erst dann funkt das Gerät kurz.
3. Home Assistant erkennt es automatisch, oder: Einstellungen → Geräte & Dienste → Integration hinzufügen → „Beurer Fieberthermometer“.

## Was man bekommt
- `sensor.…_temperatur` – letzter Messwert in °C (Attribute: Messzeit, Messart)
- `sensor.…_letzte_messung` – Zeitpunkt der Messung
- `sensor.…_batterie` – falls das Gerät sie meldet
- Ereignis `beurer_thermo_measurement` bei jeder neuen Messung (für Node-RED/Automationen)

Nach jeder Messung verbindet sich HA, stellt die Uhr des Thermometers, holt die Werte und trennt wieder.

## Wenn nichts ankommt
Einstellungen → Geräte & Dienste → Beurer Fieberthermometer → ⋮ → **Diagnose herunterladen**. Darin stehen die GATT-Dienste und die Rohdaten. Debug-Log:

```yaml
logger:
  logs:
    custom_components.beurer_thermo: debug
```
