"""Base entity for the SunESS Power."""

from __future__ import annotations

from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import SunessCoordinator


class SunessEntity(CoordinatorEntity[SunessCoordinator]):
    """Entity with a fixed entity ID.

    The IDs (``sensor.suness_…``) match the YAML package this integration replaces,
    so automations, dashboards and the energy statistics keep working.
    """

    _attr_has_entity_name = True
    _suness_domain = "sensor"

    def __init__(self, coordinator: SunessCoordinator, description: EntityDescription, object_id: str) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.serial}_{description.key}"
        self._attr_device_info = coordinator.device_info
        self.entity_id = f"{self._suness_domain}.{object_id}"
