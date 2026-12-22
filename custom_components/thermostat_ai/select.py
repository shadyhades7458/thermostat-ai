from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .entity_meta import SELECTS, device_info, seed_state


async def async_setup_entry(hass, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    entities = []
    for row in SELECTS:
        key, name, icon, options, default = row
        if key in ("wfh_bedroom", "sleep_bedroom"):
            options, default = coordinator.wfh_sensor_options()
            if key == "sleep_bedroom":
                options = [("Bedroom average" if item == "Average" else item) for item in options]
                default = "Bedroom average" if "Bedroom average" in options else default
        entities.append(ThermostatAISelect(coordinator, key, name, icon, options, default))
    async_add_entities(entities)


class ThermostatAISelect(RestoreEntity, SelectEntity):
    _attr_has_entity_name = False

    def __init__(self, coordinator, key, name, icon, options, default) -> None:
        self.coordinator = coordinator
        self._key = key
        self._default = default
        self._attr_name = name
        self._attr_icon = icon
        self._attr_options = list(options)
        self._attr_current_option = default
        self._attr_unique_id = f"thermostat_ai_{key}"
        self.entity_id = f"select.thermostat_ai_{key}"
        self._attr_device_info = device_info(coordinator)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state == "Average" and "Bedroom average" in self._attr_options:
            self._attr_current_option = "Bedroom average"
            return
        if last is not None and last.state in self._attr_options:
            self._attr_current_option = last.state
            self.async_write_ha_state()
            return
        seeded = seed_state(self.hass, "select", self._key)
        if seeded is not None and seeded.state in self._attr_options:
            self._attr_current_option = seeded.state
            self.async_write_ha_state()

    async def async_select_option(self, option: str) -> None:
        self._attr_current_option = option
        self.async_write_ha_state()
