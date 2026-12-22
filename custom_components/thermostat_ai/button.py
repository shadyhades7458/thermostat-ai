from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity_meta import BUTTONS, device_info
from .services import (
    async_apply_schedule,
    async_clear_fan,
    async_clear_manual,
    async_execute,
    async_run_fan,
    async_start_hold,
)
from .learning import async_reset_learning

_HANDLERS = {
    "run_fan": async_run_fan,
    "clear_fan": async_clear_fan,
    "apply_schedule": async_apply_schedule,
    "execute": async_execute,
    "clear_manual_mode": async_clear_manual,
    "start_hold": async_start_hold,
    "reset_learning": async_reset_learning,
}


async def async_setup_entry(hass, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(ThermostatAIButton(coordinator, *row) for row in BUTTONS)


class ThermostatAIButton(ButtonEntity):
    _attr_has_entity_name = False

    def __init__(self, coordinator, key, name, icon, action_key) -> None:
        self.coordinator = coordinator
        self._action_key = action_key
        self._attr_name = name
        self._attr_icon = icon
        self._attr_unique_id = f"thermostat_ai_{key}"
        self.entity_id = f"button.thermostat_ai_{key}"
        self._attr_device_info = device_info(coordinator)

    async def async_press(self) -> None:
        handler = _HANDLERS[self._action_key]
        await handler(self.hass, self.coordinator)
