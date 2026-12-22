import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
    CONF_BEDROOM_1,
    CONF_BEDROOM_1_HUM,
    CONF_BEDROOM_1_NAME,
    CONF_BEDROOM_1_ROOM,
    CONF_BEDROOM_2,
    CONF_BEDROOM_2_HUM,
    CONF_BEDROOM_2_NAME,
    CONF_BEDROOM_2_ROOM,
    CONF_CLIMATE,
    CONF_LIVING_HUM,
    CONF_LIVING_TEMP,
    CONF_NOTIFY,
    CONF_NOTIFY_FALLBACK,
    CONF_OCCUPANCY,
    CONF_OFFICE,
    CONF_OFFICE_HUM,
    CONF_OFFICE_NAME,
    CONF_OFFICE_ROOM,
    CONF_OUTDOOR,
    CONF_SCHEDULE,
    CONF_TRACKER,
    CONF_VACATION,
    CONF_VACATION_END,
    CONF_VACATION_START,
    CONF_AUX,
    CONF_WEATHER,
    DEFAULTS,
    DOMAIN,
)


def _notify_options(hass: HomeAssistant | None, include_none: bool = True) -> list[dict]:
    opts = []
    if include_none:
        opts.append({"value": "", "label": "None"})
    opts.append({"value": "notification_feed.add", "label": "notification_feed.add (house feed)"})
    opts.append({"value": "script.notification_feed_add", "label": "script.notification_feed_add (shim)"})
    if hass is not None:
        if hass.services.has_service("notification_feed", "add"):
            pass
        for svc in sorted((hass.services.async_services().get("notify") or {})):
            name = f"notify.{svc}"
            opts.append({"value": name, "label": name})
    return opts


ROOM_OPTIONS = ["Bedroom", "Office", "Living", "Other"]
MAX_SENSORS = 8


def _room_select():
    return selector.SelectSelector(
        selector.SelectSelectorConfig(options=ROOM_OPTIONS, mode=selector.SelectSelectorMode.DROPDOWN)
    )


def _sensor_list(data: dict) -> list[dict]:
    raw = data.get("sensors")
    if isinstance(raw, list) and raw:
        return [dict(row) for row in raw if isinstance(row, dict) and row.get("temp")]
    out = []
    for temp_key, name_key, room_key, hum_key, fallback in (
        (CONF_BEDROOM_1, CONF_BEDROOM_1_NAME, CONF_BEDROOM_1_ROOM, CONF_BEDROOM_1_HUM, "Bedroom 1"),
        (CONF_BEDROOM_2, CONF_BEDROOM_2_NAME, CONF_BEDROOM_2_ROOM, CONF_BEDROOM_2_HUM, "Bedroom 2"),
        (CONF_OFFICE, CONF_OFFICE_NAME, CONF_OFFICE_ROOM, CONF_OFFICE_HUM, "Office"),
    ):
        temp = data.get(temp_key) or ""
        if not temp:
            continue
        out.append(
            {
                "temp": temp,
                "name": (data.get(name_key) or fallback).strip() or fallback,
                "room": data.get(room_key) or ("Office" if fallback == "Office" else "Bedroom"),
                "humidity": data.get(hum_key) or "",
            }
        )
    return out


def _sensor_lines(rows: list[dict]) -> str:
    if not rows:
        return "No room sensors yet."
    lines = []
    for row in rows:
        hum = f" · {row['humidity']}" if row.get("humidity") else ""
        lines.append(f"• {row.get('name') or 'Sensor'} · {row.get('room') or 'Other'} · {row.get('temp')}{hum}")
    return "\n".join(lines)


def _id_list(data: dict, list_key: str, single_key: str) -> list[str]:
    raw = data.get(list_key)
    if isinstance(raw, list) and raw:
        return [item for item in raw if item]
    single = data.get(single_key) or ""
    return [single] if single else []


def _house_lines(data: dict) -> str:
    sensors = _sensor_lines(_sensor_list(data))
    trackers = _id_list(data, "trackers", CONF_TRACKER)
    occ = _id_list(data, "occupancy", CONF_OCCUPANCY)
    parts = [
        "Trackers: " + (", ".join(trackers) if trackers else "none"),
        "Occupancy: " + (", ".join(occ) if occ else "none"),
        sensors,
    ]
    return "\n".join(parts)


def _schema(defaults: dict, hass: HomeAssistant | None = None) -> vol.Schema:
    d = {**DEFAULTS, **(defaults or {})}
    notify_default = d.get(CONF_NOTIFY) or "notification_feed.add"
    fallback_default = d.get(CONF_NOTIFY_FALLBACK) or ""
    notify_opts = _notify_options(hass)
    outdoor_default = d.get(CONF_OUTDOOR) or d.get(CONF_WEATHER) or "weather.forecast_home"
    return vol.Schema(
        {
            vol.Required(CONF_CLIMATE, default=d[CONF_CLIMATE]): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="climate")
            ),
            vol.Required(CONF_SCHEDULE, default=d[CONF_SCHEDULE]): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="schedule")
            ),
            vol.Optional(CONF_NOTIFY, default=notify_default): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=notify_opts,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    custom_value=True,
                )
            ),
            vol.Optional(CONF_NOTIFY_FALLBACK, default=fallback_default): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=notify_opts,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    custom_value=True,
                )
            ),
            vol.Optional(CONF_OUTDOOR, default=outdoor_default): selector.EntitySelector(
                selector.EntitySelectorConfig(
                    filter=[
                        {"domain": "weather"},
                        {"domain": "sensor", "device_class": "temperature"},
                    ]
                )
            ),
            vol.Optional(CONF_VACATION, default=d.get(CONF_VACATION, DEFAULTS[CONF_VACATION])): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="input_boolean")
            ),
            vol.Optional(
                CONF_VACATION_START, default=d.get(CONF_VACATION_START, DEFAULTS[CONF_VACATION_START])
            ): selector.EntitySelector(selector.EntitySelectorConfig(domain="input_datetime")),
            vol.Optional(
                CONF_VACATION_END, default=d.get(CONF_VACATION_END, DEFAULTS[CONF_VACATION_END])
            ): selector.EntitySelector(selector.EntitySelectorConfig(domain="input_datetime")),
            vol.Optional(CONF_LIVING_TEMP, default=d[CONF_LIVING_TEMP]): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class="temperature")
            ),
            vol.Optional(CONF_LIVING_HUM, default=d[CONF_LIVING_HUM]): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class="humidity")
            ),
        }
    )


def _normalize(user_input: dict) -> dict:
    data = dict(user_input)
    outdoor = data.get(CONF_OUTDOOR) or ""
    if outdoor.startswith("weather."):
        data[CONF_WEATHER] = outdoor
    elif CONF_WEATHER not in data:
        data[CONF_WEATHER] = DEFAULTS[CONF_WEATHER]
    return data


class ThermostatAIConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")

        if user_input is not None:
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()
            data = _normalize(user_input)
            data["sensors"] = _sensor_list(data)
            return self.async_create_entry(title="Thermostat AI", data=data)

        return self.async_show_form(step_id="user", data_schema=_schema(DEFAULTS, self.hass))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return ThermostatAIOptionsFlow()


class ThermostatAIOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        return await self.async_step_home()

    async def async_step_home(self, user_input=None):
        data = {**DEFAULTS, **(self.config_entry.data or {}), **(self.config_entry.options or {})}
        sensors = _sensor_list(data)
        trackers = _id_list(data, "trackers", CONF_TRACKER)
        occ = _id_list(data, "occupancy", CONF_OCCUPANCY)
        hums = sum(1 for row in sensors if row.get("humidity"))
        return self.async_show_menu(
            step_id="home",
            menu_options={
                "add_tracker": f"Add tracker ({len(trackers)} in use)",
                "add_occupancy": f"Add occupancy ({len(occ)} in use)",
                "add_sensor": f"Add temperature ({len(sensors)} in use)",
                "add_humidity": f"Add humidity ({hums} in use)",
                "edit_all": "Edit house entities",
                "office_days": "Office days",
                "aux_switch": "Aux heat switch",
            },
        )

    async def async_step_office_days(self, user_input=None):
        data = {**DEFAULTS, **(self.config_entry.data or {}), **(self.config_entry.options or {})}
        current = data.get("office_days") or ["tuesday", "thursday"]
        if user_input is not None:
            picked = user_input.get("office_days") or []
            if isinstance(picked, str):
                picked = [picked]
            data["office_days"] = [item for item in picked if item]
            self.hass.config_entries.async_update_entry(self.config_entry, data=_normalize(data))
            return await self.async_step_init()
        return self.async_show_form(
            step_id="office_days",
            data_schema=vol.Schema(
                {
                    vol.Optional("office_days", default=current): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[
                                {"value": "monday", "label": "Monday"},
                                {"value": "tuesday", "label": "Tuesday"},
                                {"value": "wednesday", "label": "Wednesday"},
                                {"value": "thursday", "label": "Thursday"},
                                {"value": "friday", "label": "Friday"},
                                {"value": "saturday", "label": "Saturday"},
                                {"value": "sunday", "label": "Sunday"},
                            ],
                            multiple=True,
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def async_step_aux_switch(self, user_input=None):
        data = {**DEFAULTS, **(self.config_entry.data or {}), **(self.config_entry.options or {})}
        current = data.get(CONF_AUX) or DEFAULTS[CONF_AUX]
        if user_input is not None:
            data[CONF_AUX] = user_input.get(CONF_AUX) or ""
            self.hass.config_entries.async_update_entry(self.config_entry, data=_normalize(data))
            return await self.async_step_init()
        return self.async_show_form(
            step_id="aux_switch",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_AUX, default=current): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain="switch")
                    )
                }
            ),
        )

    async def async_step_add_tracker(self, user_input=None):
        data = {**DEFAULTS, **(self.config_entry.data or {}), **(self.config_entry.options or {})}
        rows = _id_list(data, "trackers", CONF_TRACKER)
        if user_input is not None:
            entity = user_input["entity"]
            if entity and entity not in rows:
                rows.append(entity)
            data["trackers"] = rows
            data[CONF_TRACKER] = rows[0] if rows else ""
            self.hass.config_entries.async_update_entry(self.config_entry, data=_normalize(data))
            return await self.async_step_init()
        return self.async_show_form(
            step_id="add_tracker",
            data_schema=vol.Schema(
                {
                    vol.Required("entity"): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain="device_tracker")
                    )
                }
            ),
        )

    async def async_step_add_occupancy(self, user_input=None):
        data = {**DEFAULTS, **(self.config_entry.data or {}), **(self.config_entry.options or {})}
        rows = _id_list(data, "occupancy", CONF_OCCUPANCY)
        if user_input is not None:
            entity = user_input["entity"]
            if entity and entity not in rows:
                rows.append(entity)
            data["occupancy"] = rows
            data[CONF_OCCUPANCY] = rows[0] if rows else ""
            self.hass.config_entries.async_update_entry(self.config_entry, data=_normalize(data))
            return await self.async_step_init()
        return self.async_show_form(
            step_id="add_occupancy",
            data_schema=vol.Schema(
                {
                    vol.Required("entity"): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain="binary_sensor")
                    )
                }
            ),
        )

    async def async_step_remove_item(self, user_input=None):
        data = {**DEFAULTS, **(self.config_entry.data or {}), **(self.config_entry.options or {})}
        sensors = _sensor_list(data)
        trackers = _id_list(data, "trackers", CONF_TRACKER)
        occ = _id_list(data, "occupancy", CONF_OCCUPANCY)
        options = [f"tracker:{item}" for item in trackers] + [f"occupancy:{item}" for item in occ] + [
            f"sensor:{row['name']}" for row in sensors
        ]
        if user_input is not None:
            picked = user_input.get("item") or ""
            kind, _, value = picked.partition(":")
            if kind == "tracker":
                trackers = [item for item in trackers if item != value]
                data["trackers"] = trackers
                data[CONF_TRACKER] = trackers[0] if trackers else ""
            elif kind == "occupancy":
                occ = [item for item in occ if item != value]
                data["occupancy"] = occ
                data[CONF_OCCUPANCY] = occ[0] if occ else ""
            elif kind == "sensor":
                data["sensors"] = [row for row in sensors if row.get("name") != value]
            self.hass.config_entries.async_update_entry(self.config_entry, data=_normalize(data))
            return await self.async_step_init()
        if not options:
            return await self.async_step_init()
        return self.async_show_form(
            step_id="remove_item",
            data_schema=vol.Schema(
                {
                    vol.Required("item"): selector.SelectSelector(
                        selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.DROPDOWN)
                    )
                }
            ),
        )

    async def async_step_add_sensor(self, user_input=None):
        data = {**DEFAULTS, **(self.config_entry.data or {}), **(self.config_entry.options or {})}
        rows = _sensor_list(data)
        if user_input is not None:
            if len(rows) >= MAX_SENSORS:
                return self.async_abort(reason="already_configured")
            rows.append(
                {
                    "temp": user_input["temp"],
                    "name": (user_input.get("name") or f"Sensor {len(rows) + 1}").strip(),
                    "room": user_input.get("room") or "Bedroom",
                    "humidity": user_input.get("humidity") or "",
                }
            )
            data["sensors"] = rows
            self.hass.config_entries.async_update_entry(self.config_entry, data=_normalize(data))
            return await self.async_step_init()
        return self.async_show_form(
            step_id="add_sensor",
            data_schema=vol.Schema(
                {
                    vol.Required("temp"): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain="sensor", device_class="temperature")
                    ),
                    vol.Required("name", default=f"Sensor {len(rows) + 1}"): selector.TextSelector(),
                    vol.Required("room", default="Bedroom"): _room_select(),
                    vol.Optional("humidity", default=""): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain="sensor", device_class="humidity")
                    ),
                }
            ),
        )

    async def async_step_add_humidity(self, user_input=None):
        data = {**DEFAULTS, **(self.config_entry.data or {}), **(self.config_entry.options or {})}
        rows = _sensor_list(data)
        if user_input is not None:
            name = user_input.get("name")
            for row in rows:
                if row.get("name") == name:
                    row["humidity"] = user_input.get("humidity") or ""
            data["sensors"] = rows
            self.hass.config_entries.async_update_entry(self.config_entry, data=_normalize(data))
            return await self.async_step_init()
        if not rows:
            return await self.async_step_init()
        return self.async_show_form(
            step_id="add_humidity",
            data_schema=vol.Schema(
                {
                    vol.Required("name"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[row["name"] for row in rows],
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Required("humidity"): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain="sensor", device_class="humidity")
                    ),
                }
            ),
        )

    async def async_step_remove_sensor(self, user_input=None):
        data = {**DEFAULTS, **(self.config_entry.data or {}), **(self.config_entry.options or {})}
        rows = _sensor_list(data)
        if user_input is not None:
            name = user_input.get("name")
            data["sensors"] = [row for row in rows if row.get("name") != name]
            self.hass.config_entries.async_update_entry(self.config_entry, data=_normalize(data))
            return await self.async_step_init()
        if not rows:
            return await self.async_step_init()
        return self.async_show_form(
            step_id="remove_sensor",
            data_schema=vol.Schema(
                {
                    vol.Required("name"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[row["name"] for row in rows],
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def async_step_edit_all(self, user_input=None):
        current = {**DEFAULTS, **(self.config_entry.data or {}), **(self.config_entry.options or {})}
        sensors = _sensor_list(current)
        trackers = _id_list(current, "trackers", CONF_TRACKER)
        occ = _id_list(current, "occupancy", CONF_OCCUPANCY)
        if user_input is not None:
            new_trackers = []
            for i, _item in enumerate(trackers):
                value = user_input.get(f"Tracker {i + 1}") or ""
                if value:
                    new_trackers.append(value)
            new_occ = []
            for i, _item in enumerate(occ):
                value = user_input.get(f"Occupancy {i + 1}") or ""
                if value:
                    new_occ.append(value)
            new_sensors = []
            for i, row in enumerate(sensors):
                temp = user_input.get(f"Sensor {i + 1} temperature") or ""
                if not temp:
                    continue
                new_sensors.append(
                    {
                        "temp": temp,
                        "name": (user_input.get(f"Sensor {i + 1} name") or row.get("name") or f"Sensor {i + 1}").strip(),
                        "room": user_input.get(f"Sensor {i + 1} room") or row.get("room") or "Bedroom",
                        "humidity": user_input.get(f"Sensor {i + 1} humidity") or "",
                    }
                )
            merged = {**current, **_normalize(user_input)}
            merged["trackers"] = new_trackers
            merged["occupancy"] = new_occ
            merged["sensors"] = new_sensors
            merged[CONF_TRACKER] = new_trackers[0] if new_trackers else ""
            merged[CONF_OCCUPANCY] = new_occ[0] if new_occ else ""
            self.hass.config_entries.async_update_entry(self.config_entry, data=merged)
            return self.async_create_entry(title="", data={})
        schema = {**_schema(current, self.hass).schema}
        for i, item in enumerate(trackers):
            schema[vol.Optional(f"Tracker {i + 1}", default=item)] = selector.EntitySelector(
                selector.EntitySelectorConfig(domain="device_tracker")
            )
        for i, item in enumerate(occ):
            schema[vol.Optional(f"Occupancy {i + 1}", default=item)] = selector.EntitySelector(
                selector.EntitySelectorConfig(domain="binary_sensor")
            )
        for i, row in enumerate(sensors):
            n = i + 1
            schema[vol.Optional(f"Sensor {n} name", default=row.get("name") or f"Sensor {n}")] = selector.TextSelector()
            schema[vol.Optional(f"Sensor {n} room", default=row.get("room") or "Bedroom")] = _room_select()
            schema[vol.Optional(f"Sensor {n} temperature", default=row.get("temp") or "")] = selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class="temperature")
            )
            schema[vol.Optional(f"Sensor {n} humidity", default=row.get("humidity") or "")] = selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class="humidity")
            )
        return self.async_show_form(
            step_id="edit_all",
            data_schema=vol.Schema(schema),
            description_placeholders={"sensors": "Clear a field and submit to remove it. Add new ones from the menu."},
        )
