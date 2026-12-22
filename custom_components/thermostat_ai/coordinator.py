from __future__ import annotations

import logging
import math
from datetime import timedelta

from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    AWAY_GRACE_S,
    AWAY_GRACE_WEEKDAY_S,
    OCC_STALE_S,
    PRE_LEAD_CAP_M,
    BEDROOM_CLAMP,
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
    CONF_OCCUPANCY,
    CONF_OFFICE,
    CONF_OFFICE_HUM,
    CONF_OFFICE_NAME,
    CONF_OFFICE_ROOM,
    CONF_OUTDOOR,
    CONF_SCHEDULE,
    CONF_TRACKER,
    CONF_VACATION,
    CONF_VACATION_START,
    CONF_VACATION_END,
    CONF_WEATHER,
    DEFAULTS,
    DOMAIN,
    H_COOL_RATE,
    H_DRIFT_DOWN,
    H_DRIFT_UP,
    H_EXEC,
    H_HEAT_RATE,
    H_SIM,
    H_SKIP_PREP,
    H_WHATIF,
    H_WHATIF_MODE,
)

_LOGGER = logging.getLogger(__name__)

HELPERS = [
    "input_boolean.thermostat_ai_enabled",
    "input_boolean.thermostat_ai_home_comfort_lock",
    "input_boolean.thermostat_ai_wfh",
    "input_boolean.thermostat_ai_guest_home",
    "input_boolean.thermostat_ai_stay_away_tonight",
    "input_boolean.thermostat_ai_stay_home_this_trip",
    "input_boolean.thermostat_ai_arrival_prediction",
    "input_boolean.thermostat_ai_skip_arrival_prep",
    "input_boolean.thermostat_ai_bedroom_control",
    "input_boolean.thermostat_ai_wfh_detection",
    "input_boolean.thermostat_ai_work_monday",
    "input_boolean.thermostat_ai_work_tuesday",
    "input_boolean.thermostat_ai_work_wednesday",
    "input_boolean.thermostat_ai_work_thursday",
    "input_boolean.thermostat_ai_work_friday",
    "input_boolean.thermostat_ai_work_saturday",
    "input_boolean.thermostat_ai_work_sunday",
    "input_select.thermostat_ai_season",
    "input_select.thermostat_ai_override",
    "input_select.thermostat_ai_wfh_bedroom",
    "input_datetime.thermostat_ai_manual_hold_until",
    "input_datetime.thermostat_ai_manual_mode_until",
    "input_datetime.thermostat_ai_typical_away_return",
    "input_number.thermostat_ai_home_cool",
    "input_number.thermostat_ai_home_heat",
    "input_number.thermostat_ai_wfh_cool",
    "input_number.thermostat_ai_wfh_heat",
    "input_number.thermostat_ai_sleep_cool",
    "input_number.thermostat_ai_sleep_heat",
    "input_number.thermostat_ai_away_cool",
    "input_number.thermostat_ai_away_heat",
    "input_number.thermostat_ai_vacation_cool",
    "input_number.thermostat_ai_vacation_heat",
    "input_number.thermostat_ai_max_lead_minutes",
    "input_number.thermostat_ai_occupancy_stale_minutes",
    "input_boolean.thermostat_ai_learn_this_away",
    "input_number.thermostat_ai_cool_rate",
    "input_number.thermostat_ai_heat_rate",
    "input_datetime.thermostat_ai_away_started",
    "input_datetime.thermostat_ai_precondition_started",
    "input_number.thermostat_ai_precool_start_temp",
    "input_number.thermostat_ai_session_cool_min",
    "input_number.thermostat_ai_session_heat_min",
    "input_boolean.thermostat_ai_fan_optimization",
    "input_boolean.thermostat_ai_eco",
    "input_boolean.thermostat_ai_emergency_heat",
    "input_datetime.thermostat_ai_sleep_ready",
    "input_boolean.thermostat_ai_wfh_fan",
    "input_number.thermostat_ai_sleep_fan_minutes",
    "input_number.thermostat_ai_wfh_fan_minutes",
    "input_boolean.thermostat_ai_hvac_execution_enabled",
    "input_boolean.thermostat_ai_hvac_simulation",
    "input_boolean.thermostat_ai_simulation",
    "input_boolean.thermostat_ai_internal_write",
    "input_select.thermostat_ai_simulation_mode",
    "input_number.thermostat_ai_min_runtime_minutes",
    "input_number.thermostat_ai_fan_minutes",
    "input_number.thermostat_ai_fan_hours",
    "input_number.thermostat_ai_alert_low",
    "input_number.thermostat_ai_alert_high",
    "input_datetime.thermostat_ai_last_command",
    "input_datetime.thermostat_ai_work_end_time",
    "input_datetime.thermostat_ai_saturday_end_time",
    "input_datetime.thermostat_ai_sunday_end_time",
    "input_text.thermostat_ai_last_sent_mode",
    "input_text.thermostat_ai_last_sent_season",
]


class ThermostatAICoordinator(DataUpdateCoordinator):
    def __init__(self, hass: HomeAssistant, entry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="Thermostat AI",
            update_interval=timedelta(seconds=30),
            config_entry=entry,
        )
        self.hass = hass
        self.entry = entry
        self.cfg = {**DEFAULTS, **(entry.data or {}), **(entry.options or {})}
        self._wx = None
        self._wx_ts = 0.0
        self._stats = {"day": "", "cool": 0.0, "heat": 0.0, "fan": 0.0, "days": {}}
        self._stats_last = None
        self._store = Store(hass, 1, f"{DOMAIN}_runtime")
        self._store_loaded = False
        self._occ_seen = None
        self._occ_since = None
        self._phone_seen = None
        self._phone_gone_since = None
        self._living_samples: list[tuple[float, float]] = []
        self._bed_adj: dict[str, dict] = {}
        self._eta_prev: dict[str, tuple[float, float]] = {}
        self._eta_closing: dict[str, float] = {}


    def _fmt_clock(self, raw) -> str:
        text = str(raw or "").strip()
        if hasattr(raw, "strftime"):
            try:
                return raw.strftime("%-I:%M %p")
            except Exception:
                return raw.strftime("%H:%M")
        if " " in text:
            text = text.split()[-1]
        text = text[:8]
        try:
            from datetime import datetime

            for fmt in ("%H:%M:%S", "%H:%M"):
                try:
                    return datetime.strptime(text, fmt).strftime("%-I:%M %p")
                except ValueError:
                    continue
        except Exception:
            pass
        return text[:5] or ""

    def _fmt_block(self, block: dict) -> str:
        start = self._fmt_clock(block.get("from") or block.get("start"))
        end = self._fmt_clock(block.get("to") or block.get("end"))
        data = block.get("data") if isinstance(block.get("data"), dict) else {}
        preset = data.get("preset") or block.get("preset") or "On"
        if start and end:
            return f"{preset} {start}–{end}"
        return str(preset)

    def _week_from_raw(self, raw: dict) -> dict:
        days = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
        out = {d: "—" for d in days}
        if not isinstance(raw, dict):
            return out
        if "monday" not in raw and isinstance(raw.get("schedule"), dict):
            raw = raw["schedule"]
        for day in days:
            blocks = raw.get(day) or []
            if isinstance(blocks, dict):
                blocks = [blocks]
            parts = [self._fmt_block(b) for b in blocks if isinstance(b, dict)]
            if parts:
                out[day] = " · ".join(parts)
        return out

    def _schedule_entity(self):
        eid = self._id(CONF_SCHEDULE)
        if not eid:
            return None
        component = self.hass.data.get("schedule")
        if component is None:
            return None
        getter = getattr(component, "get_entity", None)
        if getter:
            ent = getter(eid)
            if ent is not None:
                return ent
        entities = getattr(component, "entities", None)
        if entities:
            return entities.get(eid)
        return None

    async def _sync_saturday(self, on: bool) -> None:
        """Write the Saturday work window into the real schedule, not just the grid."""
        ent = self._schedule_entity()
        if ent is None or not hasattr(ent, "async_update_config"):
            return
        config = dict(getattr(ent, "_config", {}) or {})
        if not config:
            return
        blocks = list(config.get("saturday") or [])
        start = "09:00:00"
        end_raw = self._raw("input_datetime.thermostat_ai_saturday_end_time") or "12:00:00"
        end = end_raw if len(end_raw) == 8 else f"{end_raw}:00"
        kept = []
        for block in blocks:
            data = block.get("data") if isinstance(block.get("data"), dict) else {}
            preset = data.get("preset") or block.get("preset")
            frm = str(block.get("from") or "")
            to = str(block.get("to") or "")
            if preset == "WFH" and frm.startswith("09:00") and to.startswith(end[:5]):
                continue
            kept.append(block)
        if on:
            kept.append({"from": start, "to": end, "data": {"preset": "WFH"}})
        config["saturday"] = kept
        try:
            await ent.async_update_config(config)
        except Exception:
            _LOGGER.debug("Saturday schedule update failed", exc_info=True)
            return
        await self._persist_schedule(ent, config)

    async def _persist_schedule(self, ent, config: dict) -> None:
        try:
            from homeassistant.helpers.storage import Store

            store = Store(self.hass, 1, "schedule")
            blob = await store.async_load() or {}
            items = blob.get("items") or []
            uid = str(getattr(ent, "unique_id", "") or "")
            for item in items:
                if not isinstance(item, dict):
                    continue
                if str(item.get("id") or "") == uid:
                    item["saturday"] = config.get("saturday") or []
                    await store.async_save(blob)
                    return
        except Exception:
            _LOGGER.debug("Saturday schedule persist failed", exc_info=True)

    def _parse_clock(self, text: str) -> int | None:
        raw = (text or "").strip()
        if not raw:
            return None
        try:
            from datetime import datetime

            for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M"):
                try:
                    when = datetime.strptime(raw, fmt)
                    return when.hour * 60 + when.minute
                except ValueError:
                    continue
        except Exception:
            return None
        return None

    def _fmt_min(self, minutes: int) -> str:
        minutes = int(minutes) % (24 * 60)
        hour, minute = divmod(minutes, 60)
        suffix = "AM" if hour < 12 else "PM"
        hour12 = hour % 12 or 12
        return f"{hour12}:{minute:02d} {suffix}"

    def _parse_part(self, part: str):
        text = (part or "").strip()
        if "–" in text:
            left, right = text.split("–", 1)
        elif " - " in text:
            left, right = text.split(" - ", 1)
        else:
            return text.split(" ")[0] if text else "Home", None, None
        bits = left.strip().rsplit(" ", 2)
        if len(bits) >= 3:
            preset = bits[0]
            start = self._parse_clock(f"{bits[1]} {bits[2]}")
        else:
            preset = left.strip().split(" ")[0] or "Home"
            start = None
        return preset, start, self._parse_clock(right.strip())

    def _fmt_span(self, preset: str, start, end) -> str:
        if start is None or end is None:
            return preset
        return f"{preset} {self._fmt_min(start)}–{self._fmt_min(end)}"

    def _merge_spans(self, spans: list) -> list:
        ordered = sorted(spans, key=lambda row: (row[1] is None, row[1] or 0, row[2] or 0))
        merged = []
        for preset, start, end in ordered:
            if (
                merged
                and preset == merged[-1][0]
                and start is not None
                and merged[-1][2] == start
            ):
                merged[-1] = (preset, merged[-1][1], end)
            else:
                merged.append((preset, start, end))
        return merged

    def _split_home(self, spans: list) -> list:
        work = [row for row in spans if row[0] in ("WFH", "Away") and row[1] is not None and row[2] is not None]
        if not work:
            return spans
        out = []
        for preset, start, end in spans:
            if preset != "Home" or start is None or end is None:
                if preset not in ("WFH", "Away"):
                    out.append((preset, start, end))
                continue
            pieces = [(start, end)]
            for _, w_start, w_end in work:
                nxt = []
                for a, b in pieces:
                    if w_end <= a or w_start >= b:
                        nxt.append((a, b))
                        continue
                    if a < w_start:
                        nxt.append((a, w_start))
                    if w_end < b:
                        nxt.append((w_end, b))
                pieces = nxt
            for a, b in pieces:
                if b > a:
                    out.append(("Home", a, b))
        out.extend(work)
        return out

    def _overlay_work_switches(self, week: dict) -> dict:
        """Grid only. Switch on splits Home around the work block. Switch off merges it back to Home."""
        out = dict(week or {})
        for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"):
            cur = out.get(day) or "—"
            parts = [p.strip() for p in cur.split(" · ") if p.strip() and p.strip() != "—"]
            if not parts:
                continue
            spans = [self._parse_part(part) for part in parts]
            on = self._on(f"input_boolean.thermostat_ai_work_{day}")
            office_days = self.cfg.get("office_days") or ["tuesday", "thursday"]
            office = day in {str(item).lower() for item in office_days}
            if day == "saturday" and on:
                window = ("WFH", 9 * 60, 12 * 60)
                if window not in spans:
                    spans.append(window)
            if on:
                label = "Away" if office else "WFH"
                spans = [
                    (label, start, end) if preset in ("WFH", "Away") else (preset, start, end)
                    for preset, start, end in spans
                ]
                spans = self._split_home(spans)
            else:
                spans = [("Home", start, end) if preset in ("WFH", "Away") else (preset, start, end) for preset, start, end in spans]
            spans = self._merge_spans(spans)
            out[day] = "<br>".join(self._fmt_span(preset, start, end) for preset, start, end in spans)
        return out

    def _schedule_week(self) -> dict:
        """Read UI schedule helper blocks from the live entity."""
        days = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
        empty = {d: "—" for d in days}
        eid = self._id(CONF_SCHEDULE)
        if not eid:
            return empty
        try:
            ent = self._schedule_entity()
            if ent is not None and hasattr(ent, "get_schedule"):
                return self._week_from_raw(ent.get_schedule())
            cfg = getattr(ent, "_config", None) if ent is not None else None
            if isinstance(cfg, dict):
                return self._week_from_raw(cfg)
        except Exception:
            _LOGGER.debug("week grid entity read failed for %s", eid, exc_info=True)
        return empty

    async def _async_schedule_week(self) -> dict:
        days = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
        empty = {d: "—" for d in days}
        eid = self._id(CONF_SCHEDULE)
        if not eid:
            return empty
        for svc in ("get_schedule", "get"):
            if not self.hass.services.has_service("schedule", svc):
                continue
            try:
                resp = await self.hass.services.async_call(
                    "schedule",
                    svc,
                    {"entity_id": eid},
                    blocking=True,
                    return_response=True,
                )
                payload = resp
                if isinstance(resp, dict) and eid in resp:
                    payload = resp[eid]
                week = self._week_from_raw(payload if isinstance(payload, dict) else {})
                if not all(v == "—" for v in week.values()):
                    return week
            except Exception:
                _LOGGER.debug("schedule.%s failed", svc, exc_info=True)
        try:
            from homeassistant.helpers import entity_registry as er

            store = Store(self.hass, 1, "schedule")
            blob = await store.async_load() or {}
            items = blob.get("items") or blob.get("schedules") or []
            if isinstance(blob, dict) and not items and any(k in blob for k in days):
                items = [blob]
            oid = eid.split(".", 1)[-1]
            uid = oid
            ent = er.async_get(self.hass).async_get(eid)
            if ent and ent.unique_id:
                uid = str(ent.unique_id)
            picked = None
            for item in items:
                if not isinstance(item, dict):
                    continue
                if str(item.get("id") or "") in (oid, uid, eid):
                    picked = item
                    break
                name = str(item.get("name") or "").lower().replace(" ", "_")
                if name in (oid, "thermostat_ai"):
                    picked = item
                    break
            if picked is None:
                for item in items:
                    if isinstance(item, dict) and any(item.get(d) for d in days):
                        if len(items) == 1:
                            picked = item
                            break
            if picked is not None:
                return self._week_from_raw(picked)
        except Exception:
            _LOGGER.debug("schedule storage read failed", exc_info=True)
        return empty

    def _named_sensors(self) -> list[dict]:
        raw = self.cfg.get("sensors")
        if isinstance(raw, list) and raw:
            out = []
            for row in raw:
                if not isinstance(row, dict):
                    continue
                entity = row.get("temp") or ""
                if not entity:
                    continue
                name = (row.get("name") or "Sensor").strip() or "Sensor"
                room = (row.get("room") or "Other").strip() or "Other"
                out.append({"entity": entity, "name": name, "room": room, "humidity": row.get("humidity") or ""})
            return out
        slots = (
            (CONF_BEDROOM_1, CONF_BEDROOM_1_NAME, CONF_BEDROOM_1_ROOM, "Bedroom 1"),
            (CONF_BEDROOM_2, CONF_BEDROOM_2_NAME, CONF_BEDROOM_2_ROOM, "Bedroom 2"),
            (CONF_OFFICE, CONF_OFFICE_NAME, CONF_OFFICE_ROOM, "Office"),
        )
        out = []
        for temp_key, name_key, room_key, fallback in slots:
            entity = self._id(temp_key)
            if not entity:
                continue
            name = (self.cfg.get(name_key) or fallback).strip() or fallback
            room = (self.cfg.get(room_key) or fallback).strip() or fallback
            out.append({"entity": entity, "name": name, "room": room, "humidity": ""})
        return out

    def wfh_sensor_options(self) -> tuple[list[str], str]:
        names = [row["name"] for row in self._named_sensors()]
        options = names + ["Average"]
        if not names:
            options = ["Average"]
        default = names[0] if names else "Average"
        return options, default

    def _id_list(self, list_key: str, single_key: str) -> list[str]:
        raw = self.cfg.get(list_key)
        if isinstance(raw, list) and raw:
            return [item for item in raw if item]
        single = self._id(single_key)
        return [single] if single else []

    def _id(self, key: str) -> str:

        val = self.cfg.get(key)
        if val:
            return val
        return DEFAULTS.get(key) or ""

    def watched_entities(self) -> list[str]:
        from .writes import _SWAP

        ids = list(HELPERS)
        for eid in HELPERS:
            domain, _, oid = eid.partition(".")
            for alt in _SWAP.get(domain, ()):
                ids.append(f"{alt}.{oid}")
        for key in (
            CONF_CLIMATE,
            CONF_TRACKER,
            CONF_VACATION,
            CONF_VACATION_START,
            CONF_VACATION_END,
            CONF_WEATHER,
            CONF_OCCUPANCY,
            CONF_SCHEDULE,
            CONF_LIVING_TEMP,
            CONF_LIVING_HUM,
            CONF_OUTDOOR,
        ):
            eid = self._id(key)
            if eid:
                ids.append(eid)
        ids.extend(self._id_list("trackers", CONF_TRACKER))
        ids.extend(self._id_list("occupancy", CONF_OCCUPANCY))
        for row in self._named_sensors():
            ids.append(row["entity"])
            if row.get("humidity"):
                ids.append(row["humidity"])
        return list(dict.fromkeys(ids))

    async def handle_state(self, event: Event) -> None:
        old_mode = (self.data or {}).get("current_mode")
        old_phone = (self.data or {}).get("phone_state")
        await self.async_request_refresh()
        new_phone = (self.data or {}).get("phone_state")
        new_mode = (self.data or {}).get("current_mode")
        # Trip learning follows the configured phone trackers only; room
        # occupancy still counts as "someone home" for comfort, but it must
        # not start or finish a learned away trip.
        if old_phone == "home" and new_phone == "not_home":
            from .learning import async_mark_away
            await async_mark_away(self.hass, self)
        elif old_phone == "not_home" and new_phone == "home":
            from .learning import async_learn_arrival
            await async_learn_arrival(self.hass, self)
        if new_mode in ("Precool", "Preheat") and old_mode != new_mode:
            from .learning import async_mark_precondition
            await async_mark_precondition(self.hass, self)

    def _state(self, entity_id: str):
        from .writes import resolve

        return self.hass.states.get(resolve(self.hass, entity_id))

    def _on(self, entity_id: str) -> bool:
        st = self._state(entity_id)
        return bool(st and st.state == "on")

    def _raw(self, entity_id: str) -> str | None:
        st = self._state(entity_id)
        if st is None or st.state in ("unknown", "unavailable", ""):
            return None
        return st.state

    def _float(self, entity_id: str, default: float | None = None) -> float | None:
        raw = self._raw(entity_id)
        if raw is None:
            return default
        try:
            return float(raw)
        except (TypeError, ValueError):
            return default

    def _attr(self, entity_id: str, key: str):
        st = self._state(entity_id)
        return None if st is None else st.attributes.get(key)

    def _ts(self, entity_id: str) -> float:
        raw = self._raw(entity_id)
        if not raw:
            return 0.0
        try:
            return dt_util.as_timestamp(raw) or 0.0
        except (TypeError, ValueError):
            return 0.0

    def _avg(self, entity_ids: list[str]) -> float | None:
        vals = [v for v in (self._float(e) for e in entity_ids) if v is not None]
        if not vals:
            return None
        return round(sum(vals) / len(vals), 1)

    def _weather_temp(self) -> float | None:
        wid = self._id(CONF_WEATHER)
        st = self.hass.states.get(wid)
        if st is None:
            return None
        for key in ("temperature", "native_temperature"):
            raw = st.attributes.get(key)
            if raw is not None:
                try:
                    return float(raw)
                except (TypeError, ValueError):
                    pass
        return self._float(wid)

    async def _async_outdoor(self, outdoor_e: str) -> float:
        if outdoor_e.startswith("weather."):
            st = self.hass.states.get(outdoor_e)
            if st is not None:
                raw = st.attributes.get("temperature")
                if raw is not None:
                    try:
                        return float(raw)
                    except (TypeError, ValueError):
                        pass
        val = self._float(outdoor_e)
        if val is not None and outdoor_e and not outdoor_e.startswith("weather.") and outdoor_e != "sensor.thermostat_ai_outdoor_temperature":
            return val
        wx_ent = self._weather_temp()
        if wx_ent is not None:
            return wx_ent
        now_ts = dt_util.utcnow().timestamp()
        if self._wx is not None and now_ts - self._wx_ts < 600:
            return self._wx
        try:
            zone = self.hass.states.get("zone.home")
            lat = None if zone is None else zone.attributes.get("latitude")
            lon = None if zone is None else zone.attributes.get("longitude")
            if lat is None or lon is None:
                return self._wx or val or 70.0
            session = async_get_clientsession(self.hass)
            url = (
                "https://api.open-meteo.com/v1/forecast"
                f"?latitude={lat}&longitude={lon}&current=temperature_2m&temperature_unit=fahrenheit"
            )
            from aiohttp import ClientTimeout

            async with session.get(url, timeout=ClientTimeout(total=10)) as resp:
                payload = await resp.json()
            self._wx = float(payload["current"]["temperature_2m"])
            self._wx_ts = now_ts
            return self._wx
        except (TypeError, ValueError, KeyError, OSError) as err:
            _LOGGER.debug("Open-Meteo failed: %s", err)
            return self._wx or val or 70.0

    def _eta_minutes(self, trackers: list[str], now_ts: float) -> float | None:
        """Minutes until a tracked phone reaches home, or None if not heading there.

        Closing speed comes from consecutive GPS fixes (the tracker reports no
        speed), smoothed 50/50 per fix. A tracker only counts when it is
        actually getting closer at 3+ mph, or is within the last 0.75 mile —
        a phone parked at work all day must never trigger preheating.
        """
        zone = self.hass.states.get("zone.home")
        if zone is None:
            return None
        try:
            zlat = float(zone.attributes.get("latitude"))
            zlon = float(zone.attributes.get("longitude"))
        except (TypeError, ValueError):
            return None

        def miles(lat1, lon1, lat2, lon2):
            p1, p2 = math.radians(lat1), math.radians(lat2)
            dp = math.radians(lat2 - lat1)
            dl = math.radians(lon2 - lon1)
            a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
            return 2 * 3958.8 * math.asin(math.sqrt(a))

        best = None
        for eid in trackers:
            st = self.hass.states.get(eid)
            if st is None:
                continue
            try:
                lat = float(st.attributes.get("latitude"))
                lon = float(st.attributes.get("longitude"))
            except (TypeError, ValueError):
                continue
            fix_ts = st.last_updated.timestamp() if st.last_updated else now_ts
            if now_ts - fix_ts > 900:
                continue
            dist = miles(lat, lon, zlat, zlon)
            prev = self._eta_prev.get(eid)
            if prev is None:
                self._eta_prev[eid] = (fix_ts, dist)
                continue
            if fix_ts > prev[0]:
                dt_h = (fix_ts - prev[0]) / 3600
                if dt_h > 0:
                    inst = (prev[1] - dist) / dt_h
                    old = self._eta_closing.get(eid)
                    self._eta_closing[eid] = inst if old is None else 0.5 * old + 0.5 * inst
                self._eta_prev[eid] = (fix_ts, dist)
            closing = self._eta_closing.get(eid)
            if closing is None or closing < 3.0:
                if dist > 0.75:
                    continue
                speed = 35.0
            else:
                speed = closing
            eta = dist / speed * 60
            if best is None or eta < best:
                best = eta
        return best

    async def _tick_stats(self, now, action, fan_on: bool) -> None:
        day = now.strftime("%Y-%m-%d")
        if not self._store_loaded:
            stored = await self._store.async_load()
            if stored:
                self._stats.update(stored)
                raw = stored.get("occ_since")
                if raw:
                    try:
                        self._occ_since = float(raw)
                    except (TypeError, ValueError):
                        self._occ_since = None
                raw = stored.get("phone_gone_since")
                if raw:
                    try:
                        self._phone_gone_since = float(raw)
                    except (TypeError, ValueError):
                        self._phone_gone_since = None
            self._store_loaded = True
        if self._stats.get("day") != day:
            if self._stats.get("day"):
                days = dict(self._stats.get("days") or {})
                days[self._stats["day"]] = {
                    "cool": self._stats.get("cool", 0),
                    "heat": self._stats.get("heat", 0),
                    "fan": self._stats.get("fan", 0),
                }
                keep = sorted(days.keys())[-7:]
                self._stats["days"] = {k: days[k] for k in keep}
            self._stats["day"] = day
            self._stats["cool"] = 0.0
            self._stats["heat"] = 0.0
            self._stats["fan"] = 0.0
        elapsed = 0.0
        if self._stats_last is not None:
            elapsed = max(0.0, (now - self._stats_last).total_seconds())
        self._stats_last = now
        if elapsed and elapsed < 120:
            hours = elapsed / 3600.0
            if action == "cooling":
                self._stats["cool"] += hours
            elif action == "heating":
                self._stats["heat"] += hours
            if fan_on:
                self._stats["fan"] += hours
        self._stats["occ_since"] = self._occ_since
        self._stats["phone_gone_since"] = self._phone_gone_since
        if int(now.minute) % 5 == 0 and int(now.second) < 35:
            await self._store.async_save(self._stats)
        elif self._stats.get("occ_since") != self._occ_since or self._stats.get("phone_gone_since") != self._phone_gone_since:
            self._stats["occ_since"] = self._occ_since
            self._stats["phone_gone_since"] = self._phone_gone_since
            await self._store.async_save(self._stats)

    def _week_hours(self, kind: str) -> float:
        total = float(self._stats.get(kind, 0) or 0)
        for row in (self._stats.get("days") or {}).values():
            total += float(row.get(kind, 0) or 0)
        return round(total, 3)

    def _sim_targets(self, mode: str, home_cool, home_heat, cool, heat):
        mapping = {
            "WFH": ("input_number.thermostat_ai_wfh_cool", "input_number.thermostat_ai_wfh_heat"),
            "Sleep": ("input_number.thermostat_ai_sleep_cool", "input_number.thermostat_ai_sleep_heat"),
            "Late Sleep": ("input_number.thermostat_ai_sleep_cool", "input_number.thermostat_ai_sleep_heat"),
            "Away": ("input_number.thermostat_ai_away_cool", "input_number.thermostat_ai_away_heat"),
            "Vacation": ("input_number.thermostat_ai_vacation_cool", "input_number.thermostat_ai_vacation_heat"),
            "Home": ("input_number.thermostat_ai_home_cool", "input_number.thermostat_ai_home_heat"),
            "Keep Home": ("input_number.thermostat_ai_home_cool", "input_number.thermostat_ai_home_heat"),
            "Precool": ("input_number.thermostat_ai_home_cool", "input_number.thermostat_ai_home_heat"),
            "Preheat": ("input_number.thermostat_ai_home_cool", "input_number.thermostat_ai_home_heat"),
        }
        if mode in mapping:
            c_e, h_e = mapping[mode]
            return self._float(c_e, home_cool) or home_cool, self._float(h_e, home_heat) or home_heat
        return cool, heat

    async def _load_store(self) -> None:
        if self._store_loaded:
            return
        stored = None
        try:
            stored = await self._store.async_load()
        except Exception as err:
            _LOGGER.warning("Thermostat AI store load failed: %s", err)
            stored = None
        if stored:
            self._stats.update(stored)
            raw = stored.get("occ_since")
            if raw:
                try:
                    self._occ_since = float(raw)
                except (TypeError, ValueError):
                    self._occ_since = None
            raw = stored.get("phone_gone_since")
            if raw:
                try:
                    self._phone_gone_since = float(raw)
                except (TypeError, ValueError):
                    self._phone_gone_since = None
        self._store_loaded = True

    async def _async_update_data(self) -> dict:
        now = dt_util.now()
        now_ts = now.timestamp()
        await self._load_store()
        climate = self._id(CONF_CLIMATE)
        trackers = self._id_list("trackers", CONF_TRACKER)
        occ_ids = self._id_list("occupancy", CONF_OCCUPANCY)
        tracker = trackers[0] if trackers else ""
        occ_id = occ_ids[0] if occ_ids else ""
        living_e = self._id(CONF_LIVING_TEMP)
        bed1 = self._id(CONF_BEDROOM_1)
        bed2 = self._id(CONF_BEDROOM_2)
        office = self._id(CONF_OFFICE)
        named = self._named_sensors()
        outdoor_e = self._id(CONF_OUTDOOR)
        schedule_e = self._id(CONF_SCHEDULE)

        living = self._float(living_e)
        if living is None:
            living = self._attr(climate, "current_temperature")
            living = float(living) if living is not None else 72.0

        outdoor = await self._async_outdoor(outdoor_e)
        self._living_samples = [
            (ts, temp) for ts, temp in self._living_samples if now_ts - ts <= 20 * 60
        ]
        self._living_samples.append((now_ts, living))
        past = next((temp for ts, temp in self._living_samples if now_ts - ts >= 10 * 60), None)
        rising = past is not None and living - past >= 0.3
        threshold = self._float("input_number.thermostat_ai_emergency_below", 35) or 35
        if not self._on("input_boolean.thermostat_ai_emergency_heat"):
            emergency = "off"
        elif outdoor > threshold:
            emergency = "too warm"
        elif rising:
            emergency = "rising"
        else:
            emergency = "ready"
        bed1_t = self._float(bed1)
        bed2_t = self._float(bed2)
        office_t = self._float(office) if office else None
        bedroom_ids = [row["entity"] for row in named if row["room"] == "Bedroom"]
        bed_avg = self._avg(bedroom_ids or [bed1, bed2])
        home_ids = [living_e] + [row["entity"] for row in named]
        home_avg = self._avg(home_ids)
        if home_avg is None:
            home_avg = round(living, 1)

        bed_ready = any(self._float(row["entity"]) is not None for row in named)
        wfh_sel = self._raw("input_select.thermostat_ai_wfh_bedroom") or self._raw("select.thermostat_ai_wfh_bedroom")
        sleep_sel = self._raw("input_select.thermostat_ai_sleep_bedroom") or self._raw("select.thermostat_ai_sleep_bedroom") or "Average"

        def _picked(sel):
            if not sel or sel in ("Average", "Bedroom average"):
                return bed_avg
            match = next((row for row in named if row["name"] == sel), None)
            if match is None and named:
                match = named[0]
            return self._float(match["entity"]) if match else bed1_t

        wfh_bed = _picked(wfh_sel)
        sleep_bed = _picked(sleep_sel)

        phones = [(self._raw(item) or "unknown").lower() for item in trackers]
        phone = "home" if any(item == "home" for item in phones) else (
            "not_home" if phones and all(item in ("not_home", "away") for item in phones) else "unknown"
        )
        occ_states = [self._raw(item) for item in occ_ids]
        occ_state = "on" if any(item == "on" for item in occ_states) else (
            "off" if occ_states and all(item == "off" for item in occ_states) else None
        )
        stale_m = int(self._float("input_number.thermostat_ai_occupancy_stale_minutes", OCC_STALE_S / 60) or (OCC_STALE_S / 60))
        stale_s = max(300.0, min(7200.0, stale_m * 60.0))
        if occ_state is None:
            occ_raw = bool(self._occ_seen)
        else:
            occ_raw = occ_state == "on"
            if not occ_raw:
                self._occ_since = None
            elif self._occ_seen is False:
                self._occ_since = now_ts
            elif self._occ_since is None:
                # Empty store after a restart flicker: don't treat boot as a new detect.
                self._occ_since = now_ts - stale_s
            self._occ_seen = occ_raw
        occ_age = (now_ts - self._occ_since) if occ_raw and self._occ_since else 0.0
        occ_fresh = bool(occ_raw and self._occ_since and occ_age < stale_s)
        occ = occ_fresh
        guest = self._on("input_boolean.thermostat_ai_guest_home")
        stay_trip = self._on("input_boolean.thermostat_ai_stay_home_this_trip")
        phone_known = phone not in ("unknown", "unavailable", "")
        gone = phone in ("not_home", "away")
        if phone == "home":
            self._phone_gone_since = None
            self._phone_seen = False
        elif gone:
            if self._phone_seen is False:
                self._phone_gone_since = now_ts
            elif self._phone_gone_since is None:
                self._phone_gone_since = now_ts - AWAY_GRACE_WEEKDAY_S
            self._phone_seen = True
        away_s = (now_ts - self._phone_gone_since) if self._phone_gone_since else 0.0
        if gone and self._phone_gone_since:
            away_s = now_ts - self._phone_gone_since
        elif not phone_known and self._phone_gone_since:
            away_s = now_ts - self._phone_gone_since
            gone = True

        day = now.strftime("%A").lower()
        work_day = self._on(f"input_boolean.thermostat_ai_work_{day}")
        work_sat = self._on("input_boolean.thermostat_ai_work_saturday")
        prev_sat = (self.data or {}).get("work_saturday")
        sat_secs = now.hour * 3600 + now.minute * 60 + now.second
        sat_wfh_window = bool(
            work_sat and day == "saturday" and 9 * 3600 <= sat_secs < 12 * 3600
        )
        prev_window = (self.data or {}).get("sat_wfh_window")
        if (not work_sat) and prev_sat is True:
            from .writes import async_set_bool

            await async_set_bool(self.hass, "input_boolean.thermostat_ai_wfh", False)
            await self._sync_saturday(False)
        elif sat_wfh_window and not prev_window:
            from .writes import async_set_bool

            await async_set_bool(self.hass, "input_boolean.thermostat_ai_wfh", True)
        elif prev_window and not sat_wfh_window:
            from .writes import async_set_bool

            await async_set_bool(self.hass, "input_boolean.thermostat_ai_wfh", False)
        if work_sat != prev_sat and prev_sat is not None:
            await self._sync_saturday(work_sat)
        grace = AWAY_GRACE_WEEKDAY_S if work_day else AWAY_GRACE_S

        if stay_trip or phone in ("home", "unknown", "unavailable"):
            someone = True
        elif occ:
            someone = True
        elif guest:
            someone = True
        elif gone and away_s >= grace:
            someone = False
        elif gone:
            someone = True
        else:
            someone = False

        vac_manual = self._on(self._id(CONF_VACATION))
        v_start = self._ts(self._id(CONF_VACATION_START))
        v_end = self._ts(self._id(CONF_VACATION_END))
        vacation = vac_manual or (bool(v_start) and bool(v_end) and v_start <= now_ts < v_end)

        hold = self._ts("input_datetime.thermostat_ai_manual_hold_until") > now_ts
        ov = self._raw("input_select.thermostat_ai_override") or "Auto"
        ov_on = ov != "Auto" and self._ts("input_datetime.thermostat_ai_manual_mode_until") > now_ts

        sched = self._state(schedule_e)
        raw_preset = "Home"
        if sched and sched.state == "on":
            raw_preset = sched.attributes.get("preset") or "Home"
        if raw_preset in ("WFH", "Away"):
            if not work_day:
                block = "Home"
            elif someone:
                block = "WFH"
            else:
                block = "Away"
        else:
            block = raw_preset or "Home"

        wfh_auto = (
            self._on("input_boolean.thermostat_ai_wfh_detection")
            and someone
            and block == "WFH"
        )
        force_wfh = self._on("input_boolean.thermostat_ai_wfh")
        ai_on = self._on("input_boolean.thermostat_ai_enabled")
        comfort = self._on("input_boolean.thermostat_ai_home_comfort_lock")
        stay_away = self._on("input_boolean.thermostat_ai_stay_away_tonight")
        arrival = self._on("input_boolean.thermostat_ai_arrival_prediction")
        skip_prep = self._on(H_SKIP_PREP)
        sleeping = block == "Sleep"

        return_t = self._raw("input_datetime.thermostat_ai_typical_away_return") or "17:00:00"
        try:
            return_min = int(return_t[0:2]) * 60 + int(return_t[3:5])
        except (TypeError, ValueError):
            return_min = 17 * 60
        home_cool = self._float("input_number.thermostat_ai_home_cool", 74) or 74
        home_heat = self._float("input_number.thermostat_ai_home_heat", 70) or 70
        cap = float(self._float("input_number.thermostat_ai_max_lead_minutes", PRE_LEAD_CAP_M) or PRE_LEAD_CAP_M)
        cap = max(30.0, min(120.0, cap))
        # Lead = gap to target / net capacity, stretched by how far the target
        # sits from the outdoor temperature. Capacity and drift are measured by
        # the sampler; the half-capacity floor keeps the divisor sane when the
        # two are close, which they are in mild weather.
        heat_rate = self._float(H_HEAT_RATE, 0.015) or 0.015
        cool_rate = self._float(H_COOL_RATE, 0.032) or 0.032
        drift_down = self._float(H_DRIFT_DOWN, 0.02) or 0.02
        drift_up = self._float(H_DRIFT_UP, 0.02) or 0.02
        net_heat = max(heat_rate - drift_down, 0.5 * heat_rate)
        net_cool = max(cool_rate - drift_up, 0.5 * cool_rate)
        heat_gap = max(0.0, home_heat - living)
        cool_gap = max(0.0, living - home_cool)
        heat_scale = min(1.6, max(0.6, (home_heat - outdoor) / 25.0))
        cool_scale = min(1.6, max(0.6, (outdoor - home_cool) / 25.0))
        lead_heat = min(max(heat_gap / net_heat * heat_scale, 15.0), cap)
        lead_cool = min(max(cool_gap / net_cool * cool_scale, 15.0), cap)
        cur_min = now.hour * 60 + now.minute
        in_band = (home_heat - 0.5) <= living <= (home_cool + 0.5)
        # Distance beats the clock when the phone is actually heading home:
        # start when ETA fits inside the lead. Parked-still phones return
        # None and the typical-return clock takes over as before.
        eta_min = self._eta_minutes(trackers, now_ts) if (arrival and not someone) else None
        clock_cool = (return_min - lead_cool) <= cur_min < return_min
        clock_heat = (return_min - lead_heat) <= cur_min < return_min
        in_precool = (
            arrival
            and not skip_prep
            and not in_band
            and living > home_cool + 0.5
            and ((eta_min is not None and eta_min <= lead_cool) or (eta_min is None and clock_cool))
        )
        in_preheat = (
            arrival
            and not skip_prep
            and not in_band
            and living < home_heat - 0.5
            and ((eta_min is not None and eta_min <= lead_heat) or (eta_min is None and clock_heat))
        )
        if in_band:
            prep_kind = None
        elif living < home_heat - 0.5:
            prep_kind = "heat"
        elif living > home_cool + 0.5:
            prep_kind = "cool"
        else:
            prep_kind = None

        if not ai_on:
            mode = "Manual"
        elif vacation:
            mode = "Vacation"
        elif hold:
            mode = "Hold"
        elif ov_on:
            mode = ov
        elif comfort:
            mode = "Keep Home"
        elif sleeping and not stay_away:
            mode = "Sleep"
        elif not someone and in_precool:
            mode = "Precool"
        elif not someone and in_preheat:
            mode = "Preheat"
        elif not someone:
            mode = "Away"
        elif wfh_auto or force_wfh:
            mode = "WFH"
        else:
            mode = "Home"

        bases = {
            "WFH": (
                self._float("input_number.thermostat_ai_wfh_cool", 76) or 76,
                self._float("input_number.thermostat_ai_wfh_heat", 70) or 70,
            ),
            "Sleep": (
                self._float("input_number.thermostat_ai_sleep_cool", 67) or 67,
                self._float("input_number.thermostat_ai_sleep_heat", 66) or 66,
            ),
            "Away": (
                self._float("input_number.thermostat_ai_away_cool", 78) or 78,
                self._float("input_number.thermostat_ai_away_heat", 64) or 64,
            ),
            "Vacation": (
                self._float("input_number.thermostat_ai_vacation_cool", 80) or 80,
                self._float("input_number.thermostat_ai_vacation_heat", 60) or 60,
            ),
        }
        cool_base, heat_base = bases.get(mode, (home_cool, home_heat))
        if mode in ("Precool", "Preheat", "Keep Home"):
            cool_base, heat_base = home_cool, home_heat

        ctrl = self._on("input_boolean.thermostat_ai_bedroom_control")
        skip = mode in ("Away", "Vacation", "Precool", "Preheat", "Hold", "Manual")
        can = ctrl and not skip and (
            (mode == "WFH" and wfh_bed is not None)
            or (mode != "WFH" and bed_ready and bed_avg is not None)
        )
        if can:
            if mode == "Sleep":
                felt = sleep_bed
            elif mode == "WFH":
                felt = (living + wfh_bed) / 2
            else:
                felt = (living + bed_avg) / 2
            cool_err = max(-BEDROOM_CLAMP, min(BEDROOM_CLAMP, felt - cool_base))
            heat_err = max(-BEDROOM_CLAMP, min(BEDROOM_CLAMP, heat_base - felt))
            cool_adj = cool_base - cool_err
            heat_adj = heat_base + heat_err
            # Slew-limit the bedroom adjustment: the bed sensors swing a
            # couple of degrees as people come and go, and chasing every move
            # made the AI rewrite the band every ~20 minutes during Sleep.
            # At most 0.5° per 15 minutes per mode: sensor jitter produces no
            # writes, and a real change settles within the hour.
            adj_state = self._bed_adj.setdefault(mode, {})
            prev_heat = adj_state.get("heat")
            prev_cool = adj_state.get("cool")
            prev_ts = float(adj_state.get("ts") or 0)
            if prev_heat is None or prev_cool is None:
                adj_state.update({"heat": heat_adj, "cool": cool_adj, "ts": now_ts})
            elif now_ts - prev_ts < 15 * 60:
                heat_adj = prev_heat
                cool_adj = prev_cool
            else:
                heat_adj = prev_heat + max(-0.5, min(0.5, heat_adj - prev_heat))
                cool_adj = prev_cool + max(-0.5, min(0.5, cool_adj - prev_cool))
                adj_state.update({"heat": heat_adj, "cool": cool_adj, "ts": now_ts})
        else:
            cool_adj, heat_adj = cool_base, heat_base

        target_cool = round(max(heat_adj + 1, min(85, cool_adj)), 1)
        target_heat = round(max(50, min(cool_adj - 1, heat_adj)), 1)
        eco_status = "off"
        if self._on("input_boolean.thermostat_ai_eco") and mode not in ("Manual", "Hold"):
            eco_status = "on"
            if mode == "Sleep" and living > target_cool + 0.5:
                if outdoor <= target_cool:
                    target_cool = round(max(target_cool, living + 0.5), 1)
                    eco_status = "coasting"
                else:
                    rate = max(0.02, self._float("input_number.thermostat_ai_cool_rate", 0.1) or 0.1)
                    need = (living - cool_adj) / rate
                    ready = self._raw("input_datetime.thermostat_ai_sleep_ready") or "22:30:00"
                    try:
                        ready_min = int(ready[0:2]) * 60 + int(ready[3:5])
                    except (TypeError, ValueError):
                        ready_min = 22 * 60 + 30
                    if cur_min >= ready_min - need:
                        eco_status = "cooling for bed"
                    else:
                        target_cool = round(max(target_cool, living + 0.5), 1)
                        eco_status = "holding for bed"
            elif living > target_cool + 0.5 and outdoor <= target_cool:
                target_cool = round(max(target_cool, living + 0.5), 1)
                eco_status = "coasting"
            elif living < target_heat - 0.5 and outdoor >= target_heat:
                target_heat = round(min(target_heat, living - 0.5), 1)
                eco_status = "coasting"
            if target_cool <= target_heat:
                target_cool = round(target_heat + 1, 1)

        season = (
            self._raw("select.thermostat_ai_season")
            or self._raw("input_select.thermostat_ai_season")
            or self._stats.get("season")
            or "Auto"
        )
        if season in ("Auto", "Cool only", "Heat only"):
            self._stats["season"] = season
        if mode in ("Manual", "Hold"):
            hvac_mode = "off"
        else:
            # Every season is written as a heat_cool pair (unused side
            # pinned), so the reported mode matches what the unit rests in.
            hvac_mode = "heat_cool"

        action = self._attr(climate, "hvac_action")
        fan_mode = self._attr(climate, "fan_mode")
        fan_on = fan_mode == "on" or action in ("fan", "circulating")
        await self._tick_stats(now, action, fan_on)
        n_beds = sum(self._float(row["entity"]) is not None for row in named if row["room"] == "Bedroom")
        n_all = len(named)
        if n_all == 0:
            bed_status = "Waiting for Sensors"
        elif not ctrl:
            bed_status = f"{n_beds} bedroom · {n_all} named · control off"
        else:
            bed_status = f"{n_beds} bedroom · avg {bed_avg}°F · sleep {sleep_sel} · WFH {wfh_sel}"

        hold_raw = self._raw("input_datetime.thermostat_ai_manual_hold_until")
        if mode == "Manual":
            status = "AI Disabled"
        elif mode == "Hold":
            status = f"Hold until {hold_raw}"
        else:
            status = f"1.0.0 | {mode} • Cool {target_cool}°F • Heat {target_heat}°F"

        hum_ids = [self._id(CONF_LIVING_HUM)]
        for row in named:
            if row.get("humidity"):
                hum_ids.append(row["humidity"])
        bed_hum_ids = [row["humidity"] for row in named if row.get("humidity") and row.get("room") == "Bedroom"]
        bed_hum = self._avg(bed_hum_ids)
        home_hum = self._avg(hum_ids)

        climate_st = self._raw(climate)
        exec_ready = (
            self._on(H_EXEC)
            and not self._on(H_SIM)
            and climate_st not in (None, "unknown", "unavailable")
        )
        if self._on(H_SIM):
            exec_status = "Simulation Only"
        elif not self._on(H_EXEC):
            exec_status = "Disabled"
        elif mode in ("Manual", "Hold"):
            exec_status = "Held"
        else:
            exec_status = "Ready"

        if not self._on(H_WHATIF):
            sim_mode = "Disabled"
            sim_cool = None
            sim_heat = None
            sim_decision = "Simulation Disabled"
            sim_action = "Simulation Disabled"
            sim_summary = "OFF"
            sim_status = "Disabled"
            sim_hvac = "off"
            sim_cmd = "Simulation Disabled"
        else:
            picked = self._raw(H_WHATIF_MODE) or "Normal"
            sim_mode = mode if picked == "Normal" else picked
            sim_cool, sim_heat = self._sim_targets(
                sim_mode, home_cool, home_heat, target_cool, target_heat
            )
            sim_decision = f"Would use {sim_mode}"
            sim_action = f"Would send {season} {sim_cool}/{sim_heat}"
            sim_summary = f"{sim_mode} | cool {sim_cool} | heat {sim_heat}"
            sim_status = f"Testing {sim_mode}"
            # Actual commands are always heat_cool pairs now (unused side
            # pinned per season), so the what-if shows the same.
            sim_hvac = "heat_cool"
            sim_cmd = "What-if only — will not write the thermostat"

        week = self._schedule_week()
        if all(v == "—" for v in week.values()):
            week = await self._async_schedule_week()
        week = self._overlay_work_switches(week)

        return {
            "current_mode": mode,
            "season": season,
            "status": status,
            "schedule_preset": block,
            "week_grid": week.get(now.strftime("%A").lower(), "—"),
            "week_monday": week.get("monday"),
            "week_tuesday": week.get("tuesday"),
            "week_wednesday": week.get("wednesday"),
            "week_thursday": week.get("thursday"),
            "week_friday": week.get("friday"),
            "week_saturday": week.get("saturday"),
            "week_sunday": week.get("sunday"),
            "office_days": ", ".join(
                item[:3].title() for item in (self.cfg.get("office_days") or ["tuesday", "thursday"])
            ),
            "target_cooling": target_cool,
            "target_heating": target_heat,
            "living_temperature": round(living, 1),
            "outdoor_temperature": round(float(outdoor), 1),
            "bedroom_average": bed_avg,
            "home_average": home_avg,
            "felt_temperature": None if not can else round(felt, 1),
            "bedroom_humidity": None if bed_hum is None else round(bed_hum, 0),
            "home_humidity": None if home_hum is None else round(home_hum, 0),
            "bedroom_status": bed_status,
            "hvac_mode": hvac_mode,
            "hvac_action": mode,
            "hvac_running": action,
            "command_summary": f"{mode} | Cool {target_cool}°F | Heat {target_heat}°F | Outside {outdoor}°F" + (f" | ETA {round(eta_min)}m" if eta_min is not None else ""),
            "eco_status": eco_status,
            "emergency_status": emergency,
            "someone_home": someone,
            "phone_state": phone,
            "occupancy_raw": occ_raw,
            "occupancy_fresh": occ_fresh,
            "occupancy_age_s": int(occ_age),
            "phone_gone_s": int(away_s),
            "eta_minutes": None if eta_min is None else round(eta_min, 1),
            "typical_return_minutes": return_min,
            "preheat_lead_minutes": round(lead_heat, 1),
            "precool_lead_minutes": round(lead_cool, 1),
            "arrival_prep_kind": prep_kind,
            "hold_active": hold,
            "override_active": ov_on,
            "override": ov,
            "vacation_active": vacation,
            "bedroom_ready": bed_ready,
            "wfh_active": wfh_auto,
            "work_saturday": work_sat,
            "sat_wfh_window": sat_wfh_window,
            "fan_running": fan_on,
            "execution_ready": exec_ready,
            "execution_status": exec_status,
            "cooling_today_hours": round(self._stats.get("cool", 0), 3),
            "heating_today_hours": round(self._stats.get("heat", 0), 3),
            "fan_today_hours": round(self._stats.get("fan", 0), 3),
            "cooling_week_hours": self._week_hours("cool"),
            "heating_week_hours": self._week_hours("heat"),
            "cooling_today": round(self._stats.get("cool", 0) * 60),
            "heating_today": round(self._stats.get("heat", 0) * 60),
            "cooling_week": round(self._week_hours("cool") * 60),
            "heating_week": round(self._week_hours("heat") * 60),
            "simulated_mode": sim_mode,
            "simulated_cooling": sim_cool,
            "simulated_heating": sim_heat,
            "simulation_decision": sim_decision,
            "simulated_action": sim_action,
            "simulation_summary": sim_summary,
            "simulation_status": sim_status,
            "simulated_hvac_mode": sim_hvac,
            "simulated_hvac_action": sim_action,
            "simulated_requested_cooling": sim_cool,
            "simulated_requested_heating": sim_heat,
            "simulated_command_status": sim_cmd,
            "simulated_command_summary": sim_summary,
        }