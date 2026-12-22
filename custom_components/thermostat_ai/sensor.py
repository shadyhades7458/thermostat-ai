from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfTemperature, UnitOfTime
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ThermostatAICoordinator
from .entity_meta import device_info

UID = {
    "current_mode": "thermostat_ai_current_mode",
    "status": "thermostat_ai_status",
    "schedule_preset": "thermostat_ai_schedule_preset",
    "week_grid": "thermostat_ai_week_grid",
    "office_days": "thermostat_ai_office_days",
    "target_cooling": "thermostat_ai_target_cooling",
    "target_heating": "thermostat_ai_target_heating",
    "living_temperature": "thermostat_ai_living_temperature",
    "outdoor_temperature": "thermostat_ai_outdoor_temperature",
    "bedroom_average": "thermostat_ai_bedroom_average",
    "home_average": "thermostat_ai_home_average",
    "felt_temperature": "thermostat_ai_felt_temperature",
    "bedroom_humidity": "thermostat_ai_bedroom_humidity",
    "home_humidity": "thermostat_ai_home_humidity",
    "bedroom_status": "thermostat_ai_bedroom_status",
    "hvac_mode": "thermostat_ai_hvac_mode",
    "hvac_action": "thermostat_ai_hvac_action",
    "hvac_running": "thermostat_ai_hvac_running",
    "command_summary": "thermostat_ai_hvac_command_summary",
    "eco_status": "thermostat_ai_eco",
    "emergency_status": "thermostat_ai_emergency_status",
    "execution_status": "thermostat_ai_hvac_execution_status",
    "cooling_today_hours": "thermostat_ai_cooling_today_hours",
    "heating_today_hours": "thermostat_ai_heating_today_hours",
    "fan_today_hours": "thermostat_ai_fan_today_hours",
    "cooling_week_hours": "thermostat_ai_cooling_week_hours",
    "heating_week_hours": "thermostat_ai_heating_week_hours",
    "cooling_today": "thermostat_ai_cooling_today",
    "heating_today": "thermostat_ai_heating_today",
    "cooling_week": "thermostat_ai_cooling_week",
    "heating_week": "thermostat_ai_heating_week",
    "simulated_mode": "thermostat_ai_simulated_mode",
    "simulated_cooling": "thermostat_ai_simulated_cooling",
    "simulated_heating": "thermostat_ai_simulated_heating",
    "simulation_decision": "thermostat_ai_simulation_decision",
    "simulated_action": "thermostat_ai_simulated_action",
    "simulation_summary": "thermostat_ai_simulation_summary",
    "simulation_status": "thermostat_ai_simulation_status",
    "simulated_hvac_mode": "thermostat_ai_simulated_hvac_mode",
    "simulated_hvac_action": "thermostat_ai_simulated_hvac_action",
    "simulated_requested_cooling": "thermostat_ai_simulated_requested_cooling",
    "simulated_requested_heating": "thermostat_ai_simulated_requested_heating",
    "simulated_command_status": "thermostat_ai_simulated_command_status",
    "simulated_command_summary": "thermostat_ai_simulated_command_summary",
}

SENSORS = (
    SensorEntityDescription(key="current_mode", name="Thermostat AI current mode", icon="mdi:robot-thermostat"),
    SensorEntityDescription(key="status", name="Thermostat AI status", icon="mdi:brain"),
    SensorEntityDescription(key="schedule_preset", name="Thermostat AI schedule preset", icon="mdi:calendar-clock"),
    SensorEntityDescription(key="week_grid", name="Thermostat AI week grid", icon="mdi:calendar-week"),
    SensorEntityDescription(key="office_days", name="Thermostat AI office days", icon="mdi:office-building"),
    SensorEntityDescription(
        key="target_cooling",
        name="Thermostat AI target cooling",
        icon="mdi:snowflake",
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="target_heating",
        name="Thermostat AI target heating",
        icon="mdi:fire",
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="living_temperature",
        name="Thermostat AI living temperature",
        icon="mdi:sofa",
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="outdoor_temperature",
        name="Thermostat AI outside temperature",
        icon="mdi:sun-thermometer",
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="bedroom_average",
        name="Thermostat AI bedroom average",
        icon="mdi:bed-thermometer",
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="home_average",
        name="Thermostat AI home average",
        icon="mdi:home-thermometer",
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="felt_temperature",
        name="Thermostat AI felt temperature",
        icon="mdi:thermometer-auto",
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="bedroom_humidity",
        name="Thermostat AI bedroom humidity",
        icon="mdi:water-percent",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="home_humidity",
        name="Thermostat AI home humidity",
        icon="mdi:water-percent",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(key="bedroom_status", name="Thermostat AI bedroom status", icon="mdi:bed"),
    SensorEntityDescription(key="hvac_mode", name="Thermostat AI HVAC mode", icon="mdi:hvac"),
    SensorEntityDescription(key="hvac_action", name="Thermostat AI HVAC action", icon="mdi:thermostat"),
    SensorEntityDescription(key="hvac_running", name="Thermostat AI HVAC running", icon="mdi:fan"),
    SensorEntityDescription(key="command_summary", name="Thermostat AI HVAC command summary", icon="mdi:clipboard-text"),
    SensorEntityDescription(key="eco_status", name="Thermostat AI eco", icon="mdi:leaf"),
    SensorEntityDescription(key="emergency_status", name="Thermostat AI emergency heat", icon="mdi:radiator"),
    SensorEntityDescription(key="execution_status", name="Thermostat AI HVAC execution status", icon="mdi:hvac"),
    SensorEntityDescription(
        key="cooling_today_hours",
        name="Thermostat AI cooling today hours",
        icon="mdi:snowflake",
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    SensorEntityDescription(
        key="heating_today_hours",
        name="Thermostat AI heating today hours",
        icon="mdi:fire",
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    SensorEntityDescription(
        key="fan_today_hours",
        name="Thermostat AI fan today hours",
        icon="mdi:fan",
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    SensorEntityDescription(
        key="cooling_week_hours",
        name="Thermostat AI cooling week hours",
        icon="mdi:snowflake",
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL,
    ),
    SensorEntityDescription(
        key="heating_week_hours",
        name="Thermostat AI heating week hours",
        icon="mdi:fire",
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL,
    ),
    SensorEntityDescription(
        key="cooling_today",
        name="Thermostat AI cooling today",
        icon="mdi:snowflake",
        native_unit_of_measurement=UnitOfTime.MINUTES,
    ),
    SensorEntityDescription(
        key="heating_today",
        name="Thermostat AI heating today",
        icon="mdi:fire",
        native_unit_of_measurement=UnitOfTime.MINUTES,
    ),
    SensorEntityDescription(
        key="cooling_week",
        name="Thermostat AI cooling week",
        icon="mdi:snowflake",
        native_unit_of_measurement=UnitOfTime.MINUTES,
    ),
    SensorEntityDescription(
        key="heating_week",
        name="Thermostat AI heating week",
        icon="mdi:fire",
        native_unit_of_measurement=UnitOfTime.MINUTES,
    ),
    SensorEntityDescription(key="simulated_mode", name="Thermostat AI simulated mode", icon="mdi:robot-thermostat"),
    SensorEntityDescription(
        key="simulated_cooling",
        name="Thermostat AI simulated cooling",
        icon="mdi:snowflake",
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    SensorEntityDescription(
        key="simulated_heating",
        name="Thermostat AI simulated heating",
        icon="mdi:fire",
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    SensorEntityDescription(key="simulation_decision", name="Thermostat AI simulation decision", icon="mdi:brain"),
    SensorEntityDescription(key="simulated_action", name="Thermostat AI simulated action", icon="mdi:thermostat"),
    SensorEntityDescription(key="simulation_summary", name="Thermostat AI simulation summary", icon="mdi:clipboard-text"),
    SensorEntityDescription(key="simulation_status", name="Thermostat AI simulation status", icon="mdi:test-tube"),
    SensorEntityDescription(key="simulated_hvac_mode", name="Thermostat AI simulated HVAC mode", icon="mdi:hvac"),
    SensorEntityDescription(key="simulated_hvac_action", name="Thermostat AI simulated HVAC action", icon="mdi:thermostat"),
    SensorEntityDescription(
        key="simulated_requested_cooling",
        name="Thermostat AI simulated requested cooling",
        icon="mdi:snowflake",
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
    ),
    SensorEntityDescription(
        key="simulated_requested_heating",
        name="Thermostat AI simulated requested heating",
        icon="mdi:fire",
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
    ),
    SensorEntityDescription(key="simulated_command_status", name="Thermostat AI simulated command status", icon="mdi:connection"),
    SensorEntityDescription(key="simulated_command_summary", name="Thermostat AI simulated command summary", icon="mdi:clipboard-text"),
)


async def async_setup_entry(hass, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: ThermostatAICoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(ThermostatAISensor(coordinator, desc) for desc in SENSORS)


class ThermostatAISensor(CoordinatorEntity[ThermostatAICoordinator], SensorEntity, RestoreEntity):
    _attr_has_entity_name = False

    def __init__(self, coordinator: ThermostatAICoordinator, description: SensorEntityDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = UID[description.key]
        self.entity_id = f"sensor.{UID[description.key]}"
        self._attr_device_info = device_info(coordinator)
        self._restored_value: str | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Keep the current-mode sensor from flashing "unknown" for ~1s at
        # startup (before the first coordinator refresh): restore its last
        # real state so health checkers don't see a false mode flapping.
        if self.entity_description.key != "current_mode":
            return
        last = await self.async_get_last_state()
        if last is not None and last.state not in (None, "unknown", "unavailable"):
            self._restored_value = last.state

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        value = data.get(self.entity_description.key)
        if (
            value is None
            and self.entity_description.key == "current_mode"
            and self._restored_value is not None
        ):
            # Only used between entity creation and the first coordinator
            # refresh; the live value wins as soon as data is present.
            return self._restored_value
        return value

    @property
    def icon(self):
        if self.entity_description.key == "hvac_running":
            value = self.native_value
            if value == "heating":
                return "mdi:fire"
            if value == "cooling":
                return "mdi:snowflake"
        return self.entity_description.icon

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data or {}
        if self.entity_description.key == "office_days":
            return {
                "How to change": "Settings → Devices & services → Thermostat AI → Configure → Office days",
            }
        if self.entity_description.key != "week_grid":
            return None
        return {
            "monday": data.get("week_monday"),
            "tuesday": data.get("week_tuesday"),
            "wednesday": data.get("week_wednesday"),
            "thursday": data.get("week_thursday"),
            "friday": data.get("week_friday"),
            "saturday": data.get("week_saturday"),
            "sunday": data.get("week_sunday"),
        }
