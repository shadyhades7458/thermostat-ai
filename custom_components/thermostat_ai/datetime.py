from datetime import datetime, timezone

from homeassistant.components.datetime import DateTimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .entity_meta import DATETIMES, device_info, seed_state


async def async_setup_entry(hass, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(ThermostatAIDateTime(coordinator, *row) for row in DATETIMES)


class ThermostatAIDateTime(RestoreEntity, DateTimeEntity):
    _attr_has_entity_name = False

    def __init__(self, coordinator, key, name) -> None:
        self.coordinator = coordinator
        self._key = key
        self._attr_name = name
        self._attr_native_value = datetime(2020, 1, 1, tzinfo=timezone.utc)
        self._attr_unique_id = f"thermostat_ai_{key}"
        self.entity_id = f"datetime.thermostat_ai_{key}"
        self._attr_device_info = device_info(coordinator)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        parsed = None
        if last is not None and last.state not in ("unknown", "unavailable"):
            parsed = dt_util.parse_datetime(last.state)
        if parsed is None:
            seeded = seed_state(self.hass, "datetime", self._key)
            if seeded is not None:
                parsed = dt_util.parse_datetime(seeded.state)
        if parsed is not None:
            self._attr_native_value = dt_util.as_local(parsed)

    async def async_set_value(self, value: datetime) -> None:
        if value.tzinfo is None:
            value = dt_util.as_local(value)
        self._attr_native_value = value
        self.async_write_ha_state()
