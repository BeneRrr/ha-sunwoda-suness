# Sunwoda SunESS Power für Home Assistant

Lokale Integration für **Sunwoda SunESS Power**-Hybridwechselrichter. Sie liest den Wechselrichter direkt im Heimnetz aus (Modbus RTU over TCP, Port 9371). Es braucht keine Cloud und keine zusätzliche Hardware.

## Funktionen

- Einrichtung in der Oberfläche, mit Verbindungstest.
- Leistungen: PV1, PV2, Netz (gesamt und je Phase), Batterie, Haus-Last, Backup-Last und Wechselrichter.
- Netzbezug und Einspeisung sowie Laden und Entladen als getrennte Sensoren.
- Energiezähler für heute und gesamt: PV, Netzbezug, Einspeisung, Haus, Backup, Batterie geladen und entladen. Alle sind für das Energie-Dashboard geeignet.
- Batterie: Ladestand, Gesundheit (SOH), Spannung, Strom und Temperaturen.
- Status, Betriebsmodus und Priorität im Klartext.
- Optional: Batteriesteuerung (EMS) mit Schalter und Sollwert in Watt.

## Installation

1. Öffne in HACS **⋮ → Benutzerdefinierte Repositories**. Füge `https://github.com/BeneRrr/ha-sunwoda-suness` mit dem Typ **Integration** hinzu.
2. Installiere **Sunwoda SunESS Power** und starte Home Assistant neu.
3. Gehe zu **Einstellungen → Geräte & Dienste → Integration hinzufügen → Sunwoda SunESS Power**. Trag die IP-Adresse des Wechselrichters ein. Der Port ist 9371, die Modbus-Adresse 1.

> **Wichtig:** Der Netzwerkadapter des Wechselrichters nimmt **nur eine Verbindung gleichzeitig** an. Schließe vorher jede andere Modbus-Verbindung zu ihm, zum Beispiel ein YAML-Paket, ein Testskript oder eine andere Integration.

Vergib dem Wechselrichter im Router eine feste IP-Adresse.

## Umstieg vom YAML-Paket

Die Entitäts-IDs sind dieselben wie im YAML-Paket (`sensor.suness_…`). Deshalb laufen Verlauf, Statistiken, Energie-Dashboard, Automationen und Apps, die diese Sensoren lesen, einfach weiter.

1. **Paket entfernen:** die Datei unter `/config/packages/` löschen. Wenn du darin noch eigene Dinge hast, entferne nur die Teile `modbus:`, `template:`, `input_boolean:`, `input_number:`, `script:` und `automation:` des SunESS-Pakets.
2. **Home Assistant neu starten.** Die alten Sensoren stehen jetzt als „nicht mehr verfügbar“ da.
3. **Integration hinzufügen**, wie oben unter Installation beschrieben.

Beim Einrichten entfernt die Integration die alten YAML-Entitäten und übernimmt ihre Entitäts-IDs. Sind die YAML-Sensoren noch aktiv, bricht die Einrichtung mit einem Hinweis ab.

**Was sich ändert:**
- **Betriebsmodus** zeigt nur noch den Modus. Die Priorität ist jetzt ein eigener Sensor (`sensor.suness_prioritaet`).
- Die Phasenwerte heißen jetzt `…_l2` und `…_l3`, nicht mehr `…_l1_1` und `…_l1_2`.
- Die Roh-Codes (`…_code`) entfallen.
- **Neu:** Backup-Verbrauch heute und gesamt sowie Netzbezug, Einspeisung, Hausverbrauch und Batterie je **heute**. Die Werte für PV1 und PV2 einzeln sind vorhanden, aber standardmäßig ausgeblendet.

## Energie-Dashboard

| Feld | Sensor |
|---|---|
| Sonnenkollektoren | PV Energie gesamt |
| Batteriespeicher | Batterie geladen gesamt / Batterie entladen gesamt |
| Stromnetz Bezug / Rückspeisung | Netzbezug gesamt / Einspeisung gesamt |

Nimm die Netzzähler des SunESS nur, wenn sein Zähler direkt am Hausanschluss sitzt. Misst dort ein anderes Gerät, etwa ein Shelly, gehört dieses ins Feld „Stromnetz“.

## Vorzeichen

Die Rohwerte behalten die Vorzeichen des Geräts. Die getrennten Sensoren (Netzbezug/Einspeisung, Laden/Entladen) sind immer positiv.

| Sensor | Positiv | Negativ |
|---|---|---|
| Netz Leistung | Einspeisung | Bezug |
| Netz Leistung L1–L3 | Bezug | Einspeisung |
| Batterie Leistung | Laden | Entladen |

## Batteriesteuerung (optional)

Unter **Integration → Konfigurieren → Batteriesteuerung (EMS)** einschalten. Danach gibt es:

- einen Schalter **Batteriesteuerung**;
- einen **Batterie Sollwert** in Watt (+ laden, − entladen).

Solange der Schalter an ist, macht die Integration Folgendes:

- Sie stellt den Wechselrichter einmal auf Speichermodus mit Last-Vorrang (Register 930 und 931).
- Danach schreibt sie jede Minute den Sollwert in Register 940.
- Sie begrenzt den Sollwert auf das Maximum, das der Wechselrichter meldet (Register 937 und 938).

Nach dem Ausschalten schreibt die Integration nichts mehr. Der Wechselrichter kehrt dann innerhalb von 5 Minuten in den Modus zurück, der in der Hersteller-App eingestellt ist.

**Hinweis:** Jeder Zugriff auf die EMS-Register, auch nur lesend, lässt den Wechselrichter Home Assistant als Energiemanager ansehen. Lass die Option aus, wenn du sie nicht brauchst.

**Unterschied zum YAML-Paket:** Der Wechselrichter versteht laut Protokoll nur die Funktionscodes 03, 04 und 10. Die Integration schreibt deshalb mit 10. Das YAML-Paket hat einen einzelnen Wert mit `modbus.write_register` geschrieben, also mit Funktionscode 06.

## Fehlersuche

**Keine Verbindung**
- IP-Adresse und Port prüfen.
- Sicherstellen, dass keine andere Verbindung zum Adapter offen ist.
- Prüfen, ob das WLAN- oder LAN-Modul des Wechselrichters online ist.

**Diagnose:** Auf der Geräteseite der Integration lässt sich die Diagnose herunterladen. Sie enthält die Registerwerte ohne IP-Adresse und Seriennummer.

## Haftungsausschluss

Dies ist ein Community-Projekt. Es steht in keiner Verbindung zu Sunwoda und wird von Sunwoda weder unterstützt noch geprüft. Die Nutzung erfolgt auf eigene Gefahr, besonders bei der Batteriesteuerung.

Grundlage: Sunwoda Modbus Protocol Hybrid Inverter V1.14.
