from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ThermostatAICoordinator
from .entity_meta import device_info

UID = {
    "hold_active": "thermostat_ai_manual_hold_active",
    "vacation_active": "thermostat_ai_vacation_active",
    "bedroom_ready": "thermostat_ai_bedroom_sensors_ready",
    "someone_home": "thermostat_ai_someone_home",
    "wfh_active": "thermostat_ai_wfh_active",
    "fan_running": "thermostat_ai_fan_running",
    "execution_ready": "thermostat_ai_hvac_execution_ready",
    "occupancy_fresh": "thermostat_ai_occupancy_fresh",
}

BINARY = (
    BinarySensorEntityDescription(key="hold_active", name="Thermostat AI manual hold active", icon="mdi:hand-back-right"),
    BinarySensorEntityDescription(key="vacation_active", name="Thermostat AI vacation active", icon="mdi:airplane-check"),
    BinarySensorEntityDescription(key="bedroom_ready", name="Thermostat AI bedroom sensors ready", icon="mdi:bed"),
    BinarySensorEntityDescription(key="someone_home", name="Thermostat AI someone home", icon="mdi:home-account"),
    BinarySensorEntityDescription(key="wfh_active", name="Thermostat AI WFH active", icon="mdi:briefcase"),
    BinarySensorEntityDescription(
        key="fan_running",
        name="Thermostat AI fan running",
        icon="mdi:fan",
        device_class=BinarySensorDeviceClass.RUNNING,
    ),
    BinarySensorEntityDescription(
        key="execution_ready",
        name="Thermostat AI HVAC execution ready",
        icon="mdi:shield-check",
    ),
    BinarySensorEntityDescription(
        key="occupancy_fresh",
        name="Thermostat AI occupancy fresh",
        icon="mdi:motion-sensor",
        device_class=BinarySensorDeviceClass.OCCUPANCY,
    ),
)


async def async_setup_entry(hass, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: ThermostatAICoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(ThermostatAIBinary(coordinator, desc) for desc in BINARY)


class ThermostatAIBinary(CoordinatorEntity[ThermostatAICoordinator], BinarySensorEntity):
    _attr_has_entity_name = False

    def __init__(self, coordinator: ThermostatAICoordinator, description: BinarySensorEntityDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = UID[description.key]
        self.entity_id = f"binary_sensor.{UID[description.key]}"
        self._attr_device_info = device_info(coordinator)

    @property
    def is_on(self) -> bool:
        data = self.coordinator.data or {}
        return bool(data.get(self.entity_description.key))
