"""Sensors of the SunESS Power."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import SunessCoordinator
from .entity import SunessEntity

Data = Dict[str, Any]


@dataclass(frozen=True, kw_only=True)
class SunessSensorDescription(SensorEntityDescription):
    object_id: str
    legacy_unique_id: Optional[str] = None
    value_fn: Optional[Callable[[Data], Any]] = None
    ems: bool = False


def _positive(key: str, sign: int) -> Callable[[Data], Any]:
    def value(data: Data) -> Any:
        raw = data.get(key)
        return None if raw is None else max(sign * raw, 0)

    return value


def _sum(*keys: str) -> Callable[[Data], Any]:
    def value(data: Data) -> Any:
        parts = [data.get(k) for k in keys]
        known = [p for p in parts if p is not None]
        return sum(known) if known else None

    return value


def _lookup(key: str, states: Tuple[str, ...]) -> Callable[[Data], Any]:
    def value(data: Data) -> Any:
        code = data.get(key)
        return states[code] if isinstance(code, int) and 0 <= code < len(states) else None

    return value


STATUS = ("initializing", "standby", "on_grid", "off_grid", "fault")
MODES = ("stop", "storage", "backup", "peak_shaving", "self_consumption")
PRIORITIES = ("grid", "battery", "load")


def _power(key: str, object_id: str, legacy: Optional[str] = None, **kw: Any) -> SunessSensorDescription:
    return SunessSensorDescription(
        key=key,
        translation_key=key,
        object_id=object_id,
        legacy_unique_id=legacy,
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        **kw,
    )


def _energy(key: str, object_id: str, legacy: Optional[str] = None, **kw: Any) -> SunessSensorDescription:
    return SunessSensorDescription(
        key=key,
        translation_key=key,
        object_id=object_id,
        legacy_unique_id=legacy,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        **kw,
    )


def _measure(
    key: str, object_id: str, legacy: Optional[str], unit: str, device_class: Optional[SensorDeviceClass], **kw: Any
) -> SunessSensorDescription:
    return SunessSensorDescription(
        key=key,
        translation_key=key,
        object_id=object_id,
        legacy_unique_id=legacy,
        native_unit_of_measurement=unit,
        device_class=device_class,
        state_class=SensorStateClass.MEASUREMENT,
        **kw,
    )


def _enum(key: str, object_id: str, legacy: Optional[str], source: str, states: Tuple[str, ...]) -> SunessSensorDescription:
    return SunessSensorDescription(
        key=key,
        translation_key=key,
        object_id=object_id,
        legacy_unique_id=legacy,
        device_class=SensorDeviceClass.ENUM,
        options=list(states),
        value_fn=_lookup(source, states),
    )


def _diagnostic(key: str, object_id: str, legacy: Optional[str], **kw: Any) -> SunessSensorDescription:
    return SunessSensorDescription(
        key=key,
        translation_key=key,
        object_id=object_id,
        legacy_unique_id=legacy,
        entity_category=EntityCategory.DIAGNOSTIC,
        **kw,
    )


V = UnitOfElectricPotential.VOLT
OFF = {"entity_registry_enabled_default": False}

SENSORS: Tuple[SunessSensorDescription, ...] = (
    # Power. Raw device signs: grid negative = import, battery positive = charging.
    _power("pv1_power", "suness_pv1_leistung", "sunwoda_pv1_power"),
    _power("pv2_power", "suness_pv2_leistung", "sunwoda_pv2_power"),
    _power("pv_power", "suness_pv_leistung_gesamt", "sunwoda_pv_power_total", value_fn=_sum("pv1_power", "pv2_power")),
    _power("grid_power", "suness_netz_leistung", "sunwoda_grid_power"),
    _power("grid_import_power", "suness_netzbezug_leistung", "sunwoda_grid_import_power", value_fn=_positive("grid_power", -1)),
    _power("grid_export_power", "suness_einspeisung_leistung", "sunwoda_grid_export_power", value_fn=_positive("grid_power", 1)),
    _power("grid_power_l1", "suness_netz_leistung_l1", "sunwoda_grid_power_l1"),
    _power("grid_power_l2", "suness_netz_leistung_l2"),
    _power("grid_power_l3", "suness_netz_leistung_l3"),
    _power("battery_power", "suness_batterie_leistung", "sunwoda_battery_power"),
    _power("battery_charge_power", "suness_batterie_ladeleistung", "sunwoda_bat_charge_power", value_fn=_positive("battery_power", 1)),
    _power("battery_discharge_power", "suness_batterie_entladeleistung", "sunwoda_bat_discharge_power", value_fn=_positive("battery_power", -1)),
    _power("home_load_power", "suness_hauslast_leistung", "sunwoda_home_load_power"),
    _power("backup_load_power", "suness_backup_last_leistung", "sunwoda_backup_load_power"),
    _power("inverter_power", "suness_wechselrichter_leistung", "sunwoda_inverter_power"),
    # Battery and temperatures
    _measure("battery_soc", "suness_batterie_soc", "sunwoda_soc", PERCENTAGE, SensorDeviceClass.BATTERY),
    _measure("battery_soh", "suness_batterie_soh", "sunwoda_soh", PERCENTAGE, None),
    _measure("battery_voltage", "suness_batterie_spannung", "sunwoda_battery_voltage", V, SensorDeviceClass.VOLTAGE, suggested_display_precision=1),
    _measure("battery_current", "suness_batterie_strom", "sunwoda_battery_current", UnitOfElectricCurrent.AMPERE, SensorDeviceClass.CURRENT, suggested_display_precision=1),
    _measure("cell_temperature", "suness_zelltemperatur", "sunwoda_cell_temp", UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE, suggested_display_precision=1),
    _measure("inverter_temperature", "suness_wechselrichter_temperatur", "sunwoda_inverter_temp", UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE, suggested_display_precision=1),
    # Grid
    _measure("grid_frequency", "suness_netzfrequenz", "sunwoda_grid_freq", UnitOfFrequency.HERTZ, SensorDeviceClass.FREQUENCY, suggested_display_precision=2),
    _measure("grid_voltage_l1", "suness_netzspannung_l1", "sunwoda_grid_voltage_l1", V, SensorDeviceClass.VOLTAGE, suggested_display_precision=1),
    _measure("grid_voltage_l2", "suness_netzspannung_l2", None, V, SensorDeviceClass.VOLTAGE, suggested_display_precision=1),
    _measure("grid_voltage_l3", "suness_netzspannung_l3", None, V, SensorDeviceClass.VOLTAGE, suggested_display_precision=1),
    # Energy
    _energy("pv_energy_today", "suness_pv_energie_heute", "sunwoda_pv_energy_today"),
    _energy("pv_energy_total", "suness_pv_energie_gesamt", "sunwoda_pv_energy_total"),
    _energy("pv1_energy_today", "suness_pv1_energie_heute", **OFF),
    _energy("pv1_energy_total", "suness_pv1_energie_gesamt", **OFF),
    _energy("pv2_energy_today", "suness_pv2_energie_heute", **OFF),
    _energy("pv2_energy_total", "suness_pv2_energie_gesamt", **OFF),
    _energy("import_energy_today", "suness_netzbezug_heute"),
    _energy("import_energy_total", "suness_netzbezug_gesamt", "sunwoda_import_total"),
    _energy("export_energy_today", "suness_einspeisung_heute"),
    _energy("export_energy_total", "suness_einspeisung_gesamt", "sunwoda_export_total"),
    _energy("home_energy_today", "suness_hausverbrauch_heute"),
    _energy("home_energy_total", "suness_hausverbrauch_gesamt", "sunwoda_home_energy_total"),
    _energy("backup_energy_today", "suness_backup_verbrauch_heute"),
    _energy("backup_energy_total", "suness_backup_verbrauch_gesamt", "sunwoda_backup_energy_total"),
    _energy("battery_charge_today", "suness_batterie_geladen_heute"),
    _energy("battery_charge_total", "suness_batterie_geladen_gesamt", "sunwoda_bat_charge_total"),
    _energy("battery_discharge_today", "suness_batterie_entladen_heute"),
    _energy("battery_discharge_total", "suness_batterie_entladen_gesamt", "sunwoda_bat_discharge_total"),
    # Status
    _enum("status", "suness_status", "sunwoda_status_text", "status_code", STATUS),
    _enum("operating_mode", "suness_betriebsmodus", "sunwoda_mode_text", "mode_code", MODES),
    _enum("priority", "suness_prioritaet", None, "priority_code", PRIORITIES),
    _diagnostic("ems_alarm", "suness_ems_alarm", "sunwoda_ems_alarm"),
    _diagnostic("ems_fault", "suness_ems_fehler", "sunwoda_ems_fault"),
    _diagnostic("serial_number", "suness_seriennummer", "sunwoda_sn"),
    _diagnostic("model", "suness_modell", "sunwoda_model"),
    _diagnostic(
        "rated_power",
        "suness_nennleistung",
        "sunwoda_rated_power",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
    ),
    # Battery control (EMS option)
    _power("ems_max_charge_power", "suness_ems_max_ladeleistung", "sunwoda_ems_max_charge", ems=True),
    _power("ems_max_discharge_power", "suness_ems_max_entladeleistung", "sunwoda_ems_max_discharge", ems=True),
    _power("ems_battery_power", "suness_ems_batterie_istleistung", "sunwoda_ems_bat_running_power", ems=True),
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: SunessCoordinator = entry.runtime_data
    async_add_entities(
        SunessSensor(coordinator, description)
        for description in SENSORS
        if coordinator.ems_enabled or not description.ems
    )


class SunessSensor(SunessEntity, SensorEntity):
    entity_description: SunessSensorDescription
    _suness_domain = "sensor"

    def __init__(self, coordinator: SunessCoordinator, description: SunessSensorDescription) -> None:
        super().__init__(coordinator, description, description.object_id)

    @property
    def native_value(self) -> Any:
        description = self.entity_description
        data = self.coordinator.data or {}
        if description.value_fn is not None:
            return description.value_fn(data)
        return data.get(description.key)
