from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .entity_meta import SWITCHES, device_info, seed_state


async def async_setup_entry(hass, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(ThermostatAISwitch(coordinator, *row) for row in SWITCHES)


class ThermostatAISwitch(RestoreEntity, SwitchEntity):
    _attr_has_entity_name = False

    def __init__(self, coordinator, key, name, icon, default, category) -> None:
        self.coordinator = coordinator
        self._key = key
        self._default = default
        self._attr_name = name
        self._attr_icon = icon
        self._attr_unique_id = f"thermostat_ai_{key}"
        self.entity_id = f"switch.thermostat_ai_{key}"
        self._attr_device_info = device_info(coordinator)
        self._attr_entity_category = category
        self._attr_is_on = default

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state not in ("unknown", "unavailable"):
            self._attr_is_on = last.state == "on"
            return
        seeded = seed_state(self.hass, "switch", self._key)
        if seeded is not None:
            self._attr_is_on = seeded.state == "on"

    async def async_turn_on(self, **kwargs) -> None:
        self._attr_is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        self._attr_is_on = False
        self.async_write_ha_state()
