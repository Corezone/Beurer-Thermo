# Beurer Fieberthermometer für Home Assistant

Lokale Integration für das kontaktlose Fieberthermometer **Beurer FT 95** über Bluetooth LE – ohne Beurer-App und ohne Cloud. Jede Messung landet automatisch in Home Assistant, inklusive Uhrzeit vom Gerät. Eine passende Dashboard-Karte ist dabei.

![Beurer Thermo Card](docs/card.png)

Funktioniert grundsätzlich mit jedem Thermometer, das den Bluetooth-Standarddienst „Health Thermometer“ (0x1809) anbietet.

---

## Voraussetzungen

- Home Assistant **2024.8** oder neuer
- Ein Bluetooth-Adapter in Home Assistant (eingebaut oder USB-Stick). Das Thermometer muss beim Messen **in Funkreichweite** dieses Adapters sein.
- Das Thermometer darf **nicht** gleichzeitig mit der Beurer-App auf einem Handy verbunden sein – ein Bluetooth-Gerät nimmt nur eine Verbindung an.

> Getestet mit dem eingebauten Adapter (BlueZ). Über einen ESPHome-Bluetooth-Proxy kann die Kopplung scheitern, weil Proxys die Kopplung nicht immer unterstützen.

---

## 1. Installieren

**Über den Marketplace (HACS):**

1. Einstellungen → Marketplace → ⋮ → **Benutzerdefiniertes Repository**
2. `https://github.com/Corezone/beurer-thermo`, Kategorie **Integration**
3. „Beurer Fieberthermometer“ installieren und **Home Assistant neu starten**

**Manuell:** den Ordner `custom_components/beurer_thermo` nach `/config/custom_components/` kopieren und neu starten.

## 2. Bluetooth am Thermometer einschalten

Bluetooth ist ab Werk aus. So schaltest du es ein:

1. Thermometer einschalten und **LIGHT/SET 3 Sekunden** gedrückt halten – die Temperatureinheit blinkt.
2. Mit **LIGHT/SET** weiterblättern (Einheit, Datum, Uhrzeit, Beleuchtung, Ton), bis das **Bluetooth-Symbol** blinkt. Mit **MODE/MEM** auf **On** stellen.
3. Mit **LIGHT/SET** speichern – das Gerät schaltet sich aus.

Nach einer Messung blinkt jetzt kurz das Bluetooth-Symbol: In diesen Sekunden ist das Thermometer erreichbar.

## 3. Einrichten

1. Eine Messung machen. Home Assistant erkennt das Thermometer und zeigt es unter Einstellungen → Geräte & Dienste als **Entdeckt** an.
   Alternativ: **Integration hinzufügen** → „Beurer Fieberthermometer“ (kurz vorher messen).
2. Bestätigen – fertig.

## 4. Erste Kopplung

Beim ersten Abholen koppelt sich Home Assistant mit dem Thermometer. Das passiert einmalig und bleibt gespeichert.

1. Mit dem Thermometer **nah an den Home-Assistant-Server** gehen (bzw. den Bluetooth-Adapter).
2. Messen. Nach wenigen Sekunden erscheinen die Werte in Home Assistant.
3. Zeigt das Thermometer eine **6-stellige PIN**, diese innerhalb von 25 Sekunden in das Feld **„Kopplungs-PIN“** des Geräts eintragen (Home Assistant meldet sich mit einer Benachrichtigung). Viele Geräte koppeln aber ganz ohne PIN.

Danach genügt es, zu messen – die Werte kommen automatisch.

---

## Was man bekommt

| Entität | Beschreibung |
|---|---|
| `sensor.<name>_temperatur` | Letzter Messwert in °C. Attribute: `measured_at` (Zeit vom Gerät), `measurement_type` |
| `sensor.<name>_letzte_messung` | Zeitpunkt der letzten Messung |
| `sensor.<name>_batterie` | Batteriestand in % (Diagnose) |
| `sensor.<name>_letzte_verbindung` | Letzter erfolgreicher Abruf (Diagnose, standardmäßig aus) |
| `text.<name>_kopplungs_pin` | PIN für die erste Kopplung (Konfiguration) |
| `button.<name>_kopplung_zurucksetzen` | Kopplung löschen und neu beginnen (Konfiguration) |

Bei jeder Verbindung stellt Home Assistant die Uhr des Thermometers (sofern das Gerät das anbietet) und übernimmt die gespeicherten Messungen. Doppelte Werte werden erkannt; beim allerersten Abruf zählt nur der neueste Wert aus dem Gerätespeicher.

## Dashboard-Karte

Die Karte wird von der Integration **automatisch geladen** – keine Ressource, kein Extra-Repository. Im Dashboard: **Karte hinzufügen** → „Beurer Fieberthermometer“, oder per YAML:

```yaml
type: custom:beurer-thermo-card
entity: sensor.ft95_temperatur
battery_entity: sensor.ft95_batterie   # optional
name: Fieberthermometer                # optional
hours_to_show: 168                      # optional, Verlauf (Standard: 7 Tage)
```

Die Karte zeigt den letzten Wert groß, eine Ampel wie die LED am Gerät (**Normal** unter 37,5 °C, **Erhöht** bis 37,9 °C, **Fieber** ab 38,0 °C), eine Skala, den Verlauf mit Min/Max und den Batteriestand. Ein Tipp öffnet die Detailansicht.

> Nach einem Update der Integration ggf. den Browser-Cache bzw. in der App „Frontend-Cache zurücksetzen“, damit die neue Karte geladen wird.

## Automationen / Node-RED

Bei jeder **neuen** Messung feuert das Ereignis `beurer_thermo_measurement`:

```json
{
  "address": "FF:00:00:00:17:C0",
  "name": "FT95",
  "temperature": 38.4,
  "measured_at": "2026-12-06T10:43:27+01:00",
  "type": "body"
}
```

Beispiel – Push bei Fieber:

```yaml
triggers:
  - trigger: event
    event_type: beurer_thermo_measurement
conditions:
  - condition: template
    value_template: "{{ trigger.event.data.temperature >= 38 }}"
actions:
  - action: notify.mobile_app_handy
    data:
      message: "Fieber gemessen: {{ trigger.event.data.temperature }} °C"
```

In Node-RED: Node **events: all** mit Event-Typ `beurer_thermo_measurement`.

---

## Fehlerbehebung

| Problem | Lösung |
|---|---|
| Thermometer wird nicht gefunden | Bluetooth am Gerät eingeschaltet? (Abschnitt 2). Nach dem Messen muss das Bluetooth-Symbol kurz blinken. |
| Werte kommen nicht an, im Log „Timeout“ | **Reichweite**: Thermometer näher an den Bluetooth-Adapter. Das Gerät ist nur wenige Sekunden nach einer Messung erreichbar. |
| Kopplung schlägt fehl | Button **„Kopplung zurücksetzen“** drücken, Batterien 10 s entnehmen, nah am Adapter erneut messen. |
| Handy-App verbunden | Bluetooth am Handy ausschalten oder das FT 95 in der Beurer-App entfernen. |
| Etwas anderes | Gerät → ⋮ → **Diagnose herunterladen** (enthält GATT-Dienste und Rohdaten) und ein Issue öffnen. |

Ausführliches Log:

```yaml
logger:
  logs:
    custom_components.beurer_thermo: debug
```

Oder unter Einstellungen → Geräte & Dienste → Beurer Fieberthermometer → **Debug-Protokollierung aktivieren**.

---

*Hinweis: Diese Integration ist kein Medizinprodukt und ersetzt keine ärztliche Beurteilung. Die Ampel-Schwellen entsprechen der Anzeige am Gerät.*
