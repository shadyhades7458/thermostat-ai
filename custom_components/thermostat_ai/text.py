from homeassistant.components.text import TextEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .entity_meta import TEXTS, device_info, seed_state


async def async_setup_entry(hass, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(ThermostatAIText(coordinator, *row) for row in TEXTS)


class ThermostatAIText(RestoreEntity, TextEntity):
    _attr_has_entity_name = False
    _attr_native_max = 100
    _attr_native_min = 0
    _attr_mode = "text"

    def __init__(self, coordinator, key, name) -> None:
        self.coordinator = coordinator
        self._key = key
        self._attr_name = name
        self._attr_native_value = ""
        self._attr_unique_id = f"thermostat_ai_{key}"
        self.entity_id = f"text.thermostat_ai_{key}"
        self._attr_device_info = device_info(coordinator)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state not in ("unknown", "unavailable"):
            self._attr_native_value = last.state
            return
        seeded = seed_state(self.hass, "text", self._key)
        if seeded is not None:
            self._attr_native_value = seeded.state

    async def async_set_value(self, value: str) -> None:
        self._attr_native_value = value
        self.async_write_ha_state()
