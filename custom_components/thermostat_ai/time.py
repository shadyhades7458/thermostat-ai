from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .entity_meta import TIMES, device_info, seed_state


def _parse_time(raw: str | None) -> time | None:
    if not raw:
        return None
    piece = raw.split(" ")[-1][:8]
    parsed = dt_util.parse_time(piece)
    return parsed


async def async_setup_entry(hass, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(ThermostatAITime(coordinator, *row) for row in TIMES)


class ThermostatAITime(RestoreEntity, TimeEntity):
    _attr_has_entity_name = False

    def __init__(self, coordinator, key, name, hour, minute) -> None:
        self.coordinator = coordinator
        self._key = key
        self._attr_name = name
        self._attr_native_value = time(hour, minute)
        self._attr_unique_id = f"thermostat_ai_{key}"
        self.entity_id = f"time.thermostat_ai_{key}"
        self._attr_device_info = device_info(coordinator)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        parsed = _parse_time(last.state) if last is not None else None
        if parsed is None:
            seeded = seed_state(self.hass, "time", self._key)
            parsed = _parse_time(None if seeded is None else seeded.state)
        if parsed is not None:
            self._attr_native_value = parsed

    async def async_set_value(self, value: time) -> None:
        self._attr_native_value = value
        self.async_write_ha_state()
