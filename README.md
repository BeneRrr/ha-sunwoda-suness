# Sunwoda SunESS Power for Home Assistant

[![hacs](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz/docs/faq/custom_repositories/)
[![Validate](https://github.com/BeneRrr/ha-sunwoda-suness/actions/workflows/validate.yml/badge.svg)](https://github.com/BeneRrr/ha-sunwoda-suness/actions/workflows/validate.yml)

Local integration for **Sunwoda SunESS Power** hybrid inverters. It reads the inverter directly over your network (Modbus RTU over TCP, port 9371). No cloud and no extra hardware needed.

🇩🇪 [Deutsche Anleitung](README.de.md)

## Features

- Set up in the UI, with a connection test.
- Power values: PV1, PV2, grid (total and per phase), battery, home load, backup load and inverter.
- Grid import and export, and battery charge and discharge, as separate sensors.
- Energy counters for today and in total: PV, grid import, grid export, home, backup, battery charged and discharged. All are ready for the energy dashboard.
- Battery state of charge, state of health, voltage, current and temperatures.
- Status, operating mode and priority as plain text.
- Optional battery control (EMS): a switch and a charge/discharge setpoint in watts.
- One request per register range. Values that change slowly are read less often.

## Installation

1. In HACS, open **⋮ → Custom repositories**. Add `https://github.com/BeneRrr/ha-sunwoda-suness` with the type **Integration**.
2. Install **Sunwoda SunESS Power** and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → Sunwoda SunESS Power**. Enter the inverter's IP address. The port is 9371 and the Modbus address is 1.

> **Note:** The inverter's network adapter accepts **only one connection at a time**. Close any other Modbus connection to it first, such as a YAML package, a test script or another integration.

Give the inverter a fixed IP address in your router.

## Energy dashboard

| Dashboard field | Sensor |
|---|---|
| Solar production | PV energy total |
| Battery: energy going in / out | Battery charged total / Battery discharged total |
| Grid: consumption / return | Grid import total / Grid export total |

Use the grid counters only if the inverter's meter sits at your grid connection. If another meter measures the grid connection, enter that meter instead.

## Signs

The raw values keep the device's signs. Use the split sensors if you want positive values only.

| Sensor | Positive | Negative |
|---|---|---|
| Grid power | export | import |
| Grid power L1–L3 | import | export |
| Battery power | charging | discharging |

## Battery control (optional)

You can turn on battery control in the integration's **options**. You then get:

- a **Battery control** switch;
- a **Battery setpoint** in watts (+ charge, − discharge).

While the switch is on, the integration does the following:

- It sets the inverter once to energy storage mode with load priority (registers 930 and 931).
- It then writes the setpoint to register 940 every minute.
- It limits the setpoint to the maximum the inverter reports (registers 937 and 938).

When you turn the switch off, the integration stops writing. The inverter returns to its own mode within 5 minutes.

Reading or writing the EMS registers makes the inverter treat Home Assistant as its energy manager. Leave this option off unless you need it.

## Moving from the YAML package

The entity IDs match the community YAML package (`sensor.suness_…`), so recorded statistics continue.

1. Remove the package: delete the file, or remove its `modbus`, `template`, `input_*`, `script` and `automation` parts. Then restart Home Assistant.
2. Add the integration.

On setup, the integration removes the leftover YAML entities and takes over their entity IDs. If the YAML sensors are still active, setup stops with a message.

## Troubleshooting

**Cannot connect**
- Check the IP address and port.
- Make sure no other connection to the adapter is open.
- Make sure the inverter's Wi-Fi/LAN module is online.

**Diagnostics:** Download them from the integration's device page. They contain the register values without your IP address or serial number.

## Disclaimer

This is a community project, not affiliated with or endorsed by Sunwoda. Use at your own risk, especially the battery control.

Register map: Sunwoda Modbus Protocol for Hybrid Inverters V1.14.
