"""Constants for the Sunwoda SunESS Power integration."""

from __future__ import annotations

DOMAIN = "sunwoda_suness"
MANUFACTURER = "Sunwoda"
DEFAULT_NAME = "SunESS"
DEFAULT_MODEL = "SunESS Power"

CONF_SLAVE = "slave"
CONF_EMS_CONTROL = "ems_control"

DEFAULT_PORT = 9371
DEFAULT_SLAVE = 1
DEFAULT_SCAN_INTERVAL = 10
MIN_SCAN_INTERVAL = 5
MAX_SCAN_INTERVAL = 300

# Rewrite the battery setpoint well within the inverter's 5 minute timeout
EMS_KEEPALIVE_SECONDS = 60

# Unique IDs of the community YAML package (modbus and template platforms).
# Entities with these IDs are replaced by this integration under the same
# entity ID, so that recorded statistics continue.
LEGACY_PLATFORMS = ("modbus", "template")
LEGACY_OBSOLETE_UNIQUE_IDS = (
    "sunwoda_status_code",
    "sunwoda_mode1_code",
    "sunwoda_mode2_code",
    "sunwoda_grid_power_l1_1",
    "sunwoda_grid_power_l1_2",
    "sunwoda_grid_voltage_l1_1",
    "sunwoda_grid_voltage_l1_2",
)
