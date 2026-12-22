from homeassistant.components.number import NumberEntity, NumberMode, RestoreNumber
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity_meta import NUMBERS, device_info, seed_state


async def async_setup_entry(hass, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(ThermostatAINumber(coordinator, *row) for row in NUMBERS)


class ThermostatAINumber(RestoreNumber, NumberEntity):
    _attr_has_entity_name = False
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, key, name, min_v, max_v, step, unit, default, icon) -> None:
        self.coordinator = coordinator
        self._key = key
        self._default = float(default)
        self._attr_name = name
        self._attr_icon = icon
        self._attr_unique_id = f"thermostat_ai_{key}"
        self.entity_id = f"number.thermostat_ai_{key}"
        self._attr_device_info = device_info(coordinator)
        self._attr_native_min_value = min_v
        self._attr_native_max_value = max_v
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit
        self._attr_native_value = self._default

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self._attr_native_value = float(last.native_value)
            return
        seeded = seed_state(self.hass, "number", self._key)
        if seeded is not None:
            try:
                self._attr_native_value = float(seeded.state)
            except (TypeError, ValueError):
                self._attr_native_value = self._default

    async def async_set_native_value(self, value: float) -> None:
        self._attr_native_value = value
        self.async_write_ha_state()
