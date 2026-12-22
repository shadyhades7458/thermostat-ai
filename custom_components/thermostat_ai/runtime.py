"""Wall hold, sleep fan, notifies, execute triggers, runtime tick."""

from __future__ import annotations

import asyncio
import logging
import math
from datetime import timedelta

from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CLIMATE,
    CONF_LIVING_TEMP,
    CONF_NOTIFY,
    CONF_NOTIFY_FALLBACK,
    CONF_OCCUPANCY,
    CONF_SCHEDULE,
    CONF_TRACKER,
    CONF_VACATION,
    CONF_VACATION_START,
    CONF_VACATION_END,
    DOMAIN,
    DUMMY_COOL,
    DUMMY_HEAT,
    FAN_TASK,
    H_ARRIVAL,
    H_ENABLED,
    H_EMERGENCY,
    H_EXEC,
    H_ALERT_HIGH,
    H_ALERT_LOW,
    H_COOL_RATE,
    H_DRIFT_DOWN,
    H_DRIFT_UP,
    H_HEAT_RATE,
    H_FAN_OPT,
    H_SLEEP_FAN_MINUTES,
    H_WFH_FAN,
    H_WFH_FAN_MINUTES,
    H_GUEST,
    H_HOLD_UNTIL,
    H_INTERNAL,
    H_KEEP_HOME,
    H_MODE_UNTIL,
    H_OVERRIDE,
    H_SAT_END,
    H_SEASON,
    H_SESS_COOL,
    H_SESS_HEAT,
    H_SIM,
    H_SKIP_PREP,
    H_STAY_AWAY,
    H_STAY_HOME,
    H_SUN_END,
    H_VACATION,
    H_WFH,
    H_WORK_END,
)
from .coordinator import ThermostatAICoordinator
from .services import async_apply_schedule, async_clear_fan, async_execute, async_run_fan
from .writes import (
    async_set_bool as _set_bool,
    async_set_datetime as _set_datetime,
    async_set_number as _set_number,
    async_set_select,
    async_set_text as _set_text,
)

_LOGGER = logging.getLogger(__name__)

FLAGS = f"{DOMAIN}_runtime_flags"
APPLYING = f"{DOMAIN}_applying"
EXECUTE_TASK = f"{DOMAIN}_execute_deb"
WATCHDOG = f"{DOMAIN}_watchdog"
RESUME_CLOSE = 0.6

SKIP_HOLD = {
    "sensor.thermostat_ai_current_mode",
    "sensor.thermostat_ai_target_cooling",
    "sensor.thermostat_ai_target_heating",
    "sensor.thermostat_ai_schedule_preset",
    "input_select.thermostat_ai_season",
    "select.thermostat_ai_season",
}

NO_SKIP = {
    "binary_sensor.thermostat_ai_someone_home",
    "binary_sensor.thermostat_ai_wfh_active",
    "binary_sensor.thermostat_ai_vacation_active",
    H_GUEST,
    H_WFH,
    "switch.thermostat_ai_wfh",
    "switch.thermostat_ai_guest_home",
    "input_boolean.thermostat_ai_home_comfort_lock",
    "switch.thermostat_ai_home_comfort_lock",
    "input_boolean.thermostat_ai_stay_away_tonight",
    "switch.thermostat_ai_stay_away_tonight",
    "input_boolean.thermostat_ai_stay_home_this_trip",
    "switch.thermostat_ai_stay_home_this_trip",
    H_ARRIVAL,
    "switch.thermostat_ai_arrival_prediction",
    H_SKIP_PREP,
    "switch.thermostat_ai_skip_arrival_prep",
    H_VACATION,
    H_EXEC,
    H_EMERGENCY,
    H_SIM,
}


def _watch_ids(*entity_ids: str) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    swap = {
        "input_boolean": "switch",
        "switch": "input_boolean",
        "input_select": "select",
        "select": "input_select",
        "input_datetime": "datetime",
        "datetime": "input_datetime",
    }
    for eid in entity_ids:
        if not eid or eid in seen:
            continue
        seen.add(eid)
        out.append(eid)
        if "." not in eid:
            continue
        domain, oid = eid.split(".", 1)
        alt = swap.get(domain)
        if alt:
            other = f"{alt}.{oid}"
            if other not in seen:
                seen.add(other)
                out.append(other)
    return out


def _flags(hass: HomeAssistant) -> dict:
    return hass.data.setdefault(FLAGS, {})


def _clear_hold_button(climate_id: str) -> str:
    return "button." + climate_id.split(".", 1)[1] + "_clear_hold"


def _select_mode(climate_id: str) -> str:
    return "select." + climate_id.split(".", 1)[1] + "_current_mode"


def _attr_temp(st, *keys):
    if st is None:
        return None
    for key in keys:
        val = st.attributes.get(key)
        if val is not None:
            return val
    return None


def _is_resume(st) -> bool:
    if st is None:
        return False
    temp = _attr_temp(st, "temperature")
    high = _attr_temp(st, "target_temp_high", "target_temperature_high")
    low = _attr_temp(st, "target_temp_low", "target_temperature_low")
    try:
        if temp is not None and (
            abs(float(temp) - DUMMY_COOL) <= RESUME_CLOSE
            or abs(float(temp) - DUMMY_HEAT) <= RESUME_CLOSE
        ):
            return True
        if (
            high is not None
            and low is not None
            and abs(float(high) - DUMMY_COOL) <= RESUME_CLOSE
            and abs(float(low) - DUMMY_HEAT) <= RESUME_CLOSE
        ):
            return True
    except (TypeError, ValueError):
        return False
    return False


def _setpoints(st) -> tuple:
    if st is None:
        return (None, None, None)
    return (
        _attr_temp(st, "temperature"),
        _attr_temp(st, "target_temp_high", "target_temperature_high"),
        _attr_temp(st, "target_temp_low", "target_temperature_low"),
    )


def _is_our_write(hass: HomeAssistant, new) -> bool:
    sent = hass.data.get(f"{DOMAIN}_sent_setpoints")
    if not sent:
        return False
    age = dt_util.now().timestamp() - float(sent.get("ts") or 0)
    if age > 30:
        return False
    if new.state == sent.get("mode"):
        return True
    single, high, low = _setpoints(new)
    cool, heat = sent.get("cool"), sent.get("heat")

    def close(a, b) -> bool:
        try:
            return a is not None and b is not None and abs(float(a) - float(b)) <= 0.6
        except (TypeError, ValueError):
            return False

    if high is not None and low is not None:
        return close(high, cool) and close(low, heat)
    return close(single, cool) or close(single, heat)


def _hold_active(coord: ThermostatAICoordinator) -> bool:
    data = coord.data or {}
    if data.get("hold_active") or data.get("current_mode") == "Hold":
        return True
    until = coord._ts(H_HOLD_UNTIL)
    return bool(until and until > dt_util.now().timestamp())


def _vacation(coord: ThermostatAICoordinator) -> bool:
    return coord._on(coord._id(CONF_VACATION)) or coord._on("binary_sensor.thermostat_ai_vacation_active")


def _tracker_positions(hass: HomeAssistant, coord: ThermostatAICoordinator) -> dict[str, tuple[float, float]]:
    out: dict[str, tuple[float, float]] = {}
    for eid in coord._id_list("trackers", CONF_TRACKER):
        st = hass.states.get(eid)
        if st is None:
            continue
        try:
            lat = float(st.attributes.get("latitude"))
            lon = float(st.attributes.get("longitude"))
        except (TypeError, ValueError):
            continue
        out[eid] = (lat, lon)
    return out


def _miles_between(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = a
    lat2, lon2 = b
    r = 3958.8
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(h)))


def _fmt_minutes(minutes: float) -> str:
    total = int(round(minutes)) % 1440
    h, m = divmod(total, 60)
    suffix = "AM" if h < 12 else "PM"
    return f"{h % 12 or 12}:{m:02d} {suffix}"


async def _blend_rate(
    hass: HomeAssistant,
    coord: ThermostatAICoordinator,
    key: str,
    rate: float,
    weight: float,
    low: float,
    high: float,
) -> None:
    """Blend a measured °F/min rate, weighted by how large the sample was."""
    weight = max(0.05, min(1.0, weight))
    old = coord._float(key)
    base = rate if old is None else old
    new = round(max(low, min(high, base * (1.0 - weight) + rate * weight)), 3)
    if old is not None and abs(new - old) < 0.0005:
        return
    await _set_number(hass, key, new)


async def _sample_rates(hass: HomeAssistant, coord: ThermostatAICoordinator, local, data) -> None:
    """Learn capacity while equipment runs, passive drift while it idles."""
    try:
        living_now = float(hass.states.get(coord._id(CONF_LIVING_TEMP)).state)
    except (AttributeError, TypeError, ValueError):
        return
    state_now = data.get("hvac_running") or "idle"
    now_ts = local.timestamp()

    # Capacity: short windows, only while the equipment is actually running.
    # The anchor is set when a run starts and kept until a sample is taken;
    # overwriting it every minute made every window one minute long, so the
    # 4-minute minimum was never reached and capacity never learned.
    key = f"{DOMAIN}_rate_sample"
    prev = hass.data.get(key)
    if not prev or prev.get("state") != state_now:
        hass.data[key] = {"at": now_ts, "temp": living_now, "state": state_now}
    elif state_now in ("heating", "cooling"):
        try:
            dt_min = (now_ts - float(prev.get("at") or 0)) / 60
            dT = living_now - float(prev.get("temp") or living_now)
        except (TypeError, ValueError):
            dt_min, dT = 0.0, 0.0
        if dt_min > 20:
            # Window overran (minute ticker stalled). Start a fresh one instead
            # of skipping every remaining minute of this run.
            hass.data[key] = {"at": now_ts, "temp": living_now, "state": state_now}
        elif dt_min >= 4:
            if abs(dT) >= 0.3:
                rate = abs(dT) / dt_min
                weight = min(1.0, abs(dT) / 2.0)
                if state_now == "heating":
                    await _blend_rate(hass, coord, H_HEAT_RATE, rate, weight, 0.01, 0.5)
                else:
                    await _blend_rate(hass, coord, H_COOL_RATE, rate, weight, 0.01, 0.5)
            hass.data[key] = {"at": now_ts, "temp": living_now, "state": state_now}

    # Drift: long windows, only while nothing runs. Passive drift is slow and
    # the room sensor resolves 0.1°F, so a short window would never clear noise.
    dkey = f"{DOMAIN}_drift_sample"
    if state_now != "idle":
        hass.data.pop(dkey, None)
        return
    anchor = hass.data.get(dkey)
    if not anchor:
        hass.data[dkey] = {"at": now_ts, "temp": living_now}
        return
    try:
        d_dt = (now_ts - float(anchor.get("at") or 0)) / 60
        d_dT = living_now - float(anchor.get("temp") or living_now)
    except (TypeError, ValueError):
        hass.data.pop(dkey, None)
        return
    if d_dt < 45:
        return
    hass.data[dkey] = {"at": now_ts, "temp": living_now}
    if abs(d_dT) < 0.3:
        return
    rate = abs(d_dT) / d_dt
    weight = min(1.0, abs(d_dT) / 1.0)
    if d_dT > 0:
        await _blend_rate(hass, coord, H_DRIFT_UP, rate, weight, 0.0, 1.0)
    else:
        await _blend_rate(hass, coord, H_DRIFT_DOWN, rate, weight, 0.0, 1.0)


def _clock(coord: ThermostatAICoordinator, entity_id: str) -> str | None:
    raw = coord._raw(entity_id)
    if not raw:
        return None
    if " " in raw:
        raw = raw.split()[-1]
    return raw[:5]


async def _feed(hass: HomeAssistant, message: str, *, silent: bool = False) -> None:
    if hass.services.has_service("notification_feed", "add"):
        payload = {"message": message}
        if silent:
            payload["notify"] = False
        await hass.services.async_call(
            "notification_feed", "add", payload, blocking=False
        )
    elif hass.services.has_service("script", "notification_feed_add"):
        await hass.services.async_call(
            "script", "notification_feed_add", {"message": message}, blocking=False
        )
    await hass.services.async_call(
        "logbook",
        "log",
        {"name": "Thermostat AI", "message": message},
        blocking=False,
    )


def _notify_targets(coord: ThermostatAICoordinator) -> list[str]:
    raw = [
        (coord.cfg.get(CONF_NOTIFY) or "").strip(),
        (coord.cfg.get(CONF_NOTIFY_FALLBACK) or "").strip(),
    ]
    out: list[str] = []
    for item in raw:
        if item and item not in out:
            out.append(item)
    return out


def _notify_service_names(target: str) -> list[str]:
    name = target
    if "." in target:
        domain, name = target.split(".", 1)
        if domain != "notify":
            return []
    names = [name]
    if name.startswith("mobile_app_"):
        names.append(name.removeprefix("mobile_app_"))
    else:
        names.append(f"mobile_app_{name}")
    out: list[str] = []
    for item in names:
        if item and item not in out:
            out.append(item)
    return out


async def _call_target(hass: HomeAssistant, target: str, message: str, actions: list[dict] | None, tag: str | None) -> bool:
    if target in ("notification_feed.add", "script.notification_feed_add"):
        await _feed(hass, message)
        return hass.services.has_service("notification_feed", "add") or hass.services.has_service(
            "script", "notification_feed_add"
        )
    if not target.startswith("notify."):
        return False
    extra = {
        "actions": actions or [],
        "tag": tag or "thermostat_ai",
        "url": "/dashboard-home/home",
        "clickAction": "/dashboard-home/home",
    }
    payload = {"title": "Thermostat AI", "message": message, "data": extra}
    if hass.states.get(target) is not None and hass.services.has_service("notify", "send_message"):
        await hass.services.async_call(
            "notify",
            "send_message",
            {"entity_id": target, "title": payload["title"], "message": payload["message"], "data": extra},
            blocking=False,
        )
        return True
    for service in _notify_service_names(target):
        if hass.services.has_service("notify", service):
            await hass.services.async_call("notify", service, payload, blocking=False)
            return True
    return False


def _phone_targets(hass: HomeAssistant, coord: ThermostatAICoordinator) -> list[str]:
    out: list[str] = []
    for target in _notify_targets(coord):
        if target.startswith("notify.") and target not in out:
            out.append(target)
    for st in hass.states.async_all("notify"):
        if st.entity_id not in out:
            out.append(st.entity_id)
    for svc in sorted((hass.services.async_services().get("notify") or {})):
        if svc in ("send_message", "persistent_notification"):
            continue
        name = f"notify.{svc}"
        if name not in out:
            out.append(name)
    return out


async def _phone(
    hass: HomeAssistant,
    coord: ThermostatAICoordinator,
    message: str,
    actions: list[dict],
    tag: str,
    *,
    skip_feed: bool = False,
) -> None:
    for target in _phone_targets(hass, coord):
        if await _call_target(hass, target, message, actions, tag):
            return
    if skip_feed:
        return
    await _feed(hass, message)


async def _safe_apply(hass: HomeAssistant, coord: ThermostatAICoordinator) -> None:
    if hass.data.get(APPLYING):
        return
    hass.data[APPLYING] = True
    try:
        await async_apply_schedule(hass, coord)
    finally:
        hass.data[APPLYING] = False


def _next_block(coord: ThermostatAICoordinator):
    raw = coord._attr(coord._id(CONF_SCHEDULE), "next_event")
    if raw:
        try:
            when = dt_util.as_local(dt_util.parse_datetime(str(raw)))
            if when is not None:
                return when
        except (TypeError, ValueError):
            pass
    return dt_util.now() + timedelta(hours=4)


def _setpoint_label(st) -> str:
    single, high, low = _setpoints(st)
    if high is not None and low is not None:
        return f"cool {high:g}° / heat {low:g}°"
    if single is not None:
        return f"{single:g}°"
    return "setpoint"


async def _start_wall_hold(hass: HomeAssistant, coord: ThermostatAICoordinator, st, source: str, kind: str = "Temp") -> None:
    when = _next_block(coord)
    await _set_datetime(hass, H_HOLD_UNTIL, when)
    stamp = when.strftime("%-I:%M %p")
    single, high, low = _setpoints(st)
    cool = high if high is not None else single
    heat = low if low is not None else single
    detail = st.state if kind == "Mode" else _setpoint_label(st)
    hass.data[f"{DOMAIN}_hold"] = {
        "kind": kind,
        "source": source,
        "mode": st.state,
        "cool": cool,
        "heat": heat,
        "until": when.isoformat(),
    }
    await _set_text(hass, "text.thermostat_ai_hold_detail", f"{kind} · {source} · {detail} · until {stamp}")
    await _feed(hass, f"{kind} override — {source} · {detail} hold until {stamp}.")


def _cancel_execute(hass: HomeAssistant) -> None:
    task = hass.data.pop(EXECUTE_TASK, None)
    if task is not None and not task.done():
        task.cancel()


async def request_execute(
    hass: HomeAssistant,
    coord: ThermostatAICoordinator,
    delay: float = 1.5,
    skip_hold: bool = True,
) -> None:
    _cancel_execute(hass)

    async def _run() -> None:
        try:
            await asyncio.sleep(delay)
            await coord.async_request_refresh()
            mode = (coord.data or {}).get("current_mode")
            if skip_hold and mode in ("Manual", "Hold"):
                return
            await async_execute(hass, coord)
        except asyncio.CancelledError:
            raise

    hass.data[EXECUTE_TASK] = hass.async_create_task(_run())


async def async_setup_runtime(hass: HomeAssistant, coord: ThermostatAICoordinator):
    hass.data[f"{DOMAIN}_ready_at"] = dt_util.now().timestamp()
    climate = coord._id(CONF_CLIMATE)
    button = _clear_hold_button(climate)
    select = _select_mode(climate)
    tracker = coord._id(CONF_TRACKER)
    occupancy = coord._id(CONF_OCCUPANCY)
    schedule = coord._id(CONF_SCHEDULE)
    living = coord._id(CONF_LIVING_TEMP)
    fan_run = ("input_button.thermostat_ai_run_fan", "button.thermostat_ai_run_fan")
    fan_clear = ("input_button.thermostat_ai_clear_fan", "button.thermostat_ai_clear_fan")
    wall_watch = [climate, button, select, tracker, occupancy, H_HOLD_UNTIL]
    exec_watch = _watch_ids(
        *SKIP_HOLD,
        *NO_SKIP,
        tracker,
        occupancy,
        schedule,
        H_INTERNAL,
        H_OVERRIDE,
        coord._id(CONF_VACATION),
        coord._id(CONF_VACATION_START),
        coord._id(CONF_VACATION_END),
    )
    btn_watch = [*fan_run, *fan_clear]

    async def _on_wall(event: Event) -> None:
        entity = event.data.get("entity_id")
        old = event.data.get("old_state")
        new = event.data.get("new_state")
        if new is None:
            return
        if coord._on(H_INTERNAL) or hass.data.get(APPLYING):
            return

        if entity == climate:
            if not coord._on(H_ENABLED):
                return
            ready_at = float(hass.data.get(f"{DOMAIN}_ready_at") or 0)
            if ready_at and dt_util.now().timestamp() - ready_at < 180:
                return
            await coord.async_request_refresh()
            mode = (coord.data or {}).get("current_mode")
            ov = coord._raw(H_OVERRIDE) or "Auto"
            ov_on = ov != "Auto" and coord._ts(H_MODE_UNTIL) > dt_util.now().timestamp()
            if mode in ("Manual", "Vacation", "Hold") or ov_on:
                return
            if _is_resume(new):
                if _hold_active(coord):
                    await _safe_apply(hass, coord)
                return
            if old is None:
                return
            if old.state in ("unknown", "unavailable", ""):
                return
            source = "HA" if event.context.user_id else "thermostat"
            if old.state != new.state and new.state in ("heat", "cool"):
                sent = hass.data.get(f"{DOMAIN}_sent_setpoints") or {}
                recent = dt_util.now().timestamp() - float(sent.get("ts") or 0) <= 30
                if recent and sent.get("mode") == new.state:
                    return
                await _start_wall_hold(hass, coord, new, source, "Mode")    
                return
            if _setpoints(old) == _setpoints(new):
                return
            if _is_resume(old) or _is_our_write(hass, new):
                return
            await _start_wall_hold(
                hass,
                coord,
                new,
                source,
            )
            return

        if entity == button:
            await _safe_apply(hass, coord)
            return

        if entity == select and new.state in ("home", "sleep", "away"):
            await coord.async_request_refresh()
            if _hold_active(coord):
                await _safe_apply(hass, coord)

    async def _on_buttons(event: Event) -> None:
        entity = event.data.get("entity_id")
        if entity in fan_run:
            await async_run_fan(hass, coord)
        elif entity in fan_clear:
            await async_clear_fan(hass, coord)

    async def _on_exec(event: Event) -> None:
        entity = event.data.get("entity_id")
        old = event.data.get("old_state")
        new = event.data.get("new_state")
        if new is None or hass.data.get(APPLYING):
            return
        if old is not None and old.state == new.state:
            return

        if entity == H_INTERNAL:
            unsub = hass.data.pop(WATCHDOG, None)
            if unsub:
                unsub()
            if new.state == "on":

                def _clear(_now):
                    hass.data.pop(WATCHDOG, None)
                    return _set_bool(hass, H_INTERNAL, False)

                hass.data[WATCHDOG] = async_call_later(hass, 30, _clear)
            return

        if entity == H_OVERRIDE and new.state != "Auto":
            await _set_datetime(hass, H_MODE_UNTIL, _next_block(coord))
            return

        if entity == "binary_sensor.thermostat_ai_wfh_active" and new.state == "on":
            if coord._on(H_WFH):
                await _set_bool(hass, H_WFH, False)
                await _feed(hass, "Force WFH turned off — auto WFH window started.")

        skip = entity in SKIP_HOLD or entity == schedule
        if entity in SKIP_HOLD or entity in NO_SKIP or entity in (tracker, occupancy, schedule):
            await request_execute(hass, coord, delay=1.5, skip_hold=skip)

    async def _on_hour(now) -> None:
        await coord.async_request_refresh()
        data = coord.data or {}
        mode = data.get("current_mode")
        minutes = 0
        if mode == "Sleep" and coord._on(H_FAN_OPT):
            minutes = int(coord._float(H_SLEEP_FAN_MINUTES, 15) or 0)
        elif mode == "WFH" and coord._on(H_WFH_FAN):
            minutes = int(coord._float(H_WFH_FAN_MINUTES, 15) or 0)
        if minutes < 1:
            return
        task = hass.data.get(FAN_TASK)
        if task is not None and not task.done():
            return
        await async_run_fan(hass, coord, minutes)

    async def _arrival_prep_prompt(
        data: dict,
        flags: dict,
        local,
        *,
        reask: bool = False,
    ) -> bool:
        if not coord._on(H_ARRIVAL):
            return False
        if data.get("current_mode") != "Away":
            return False
        if data.get("someone_home") is not False:
            return False
        if _vacation(coord):
            return False
        kind = data.get("arrival_prep_kind")
        if kind not in ("heat", "cool"):
            return False
        try:
            return_min = float(data.get("typical_return_minutes"))
            lead_key = "preheat_lead_minutes" if kind == "heat" else "precool_lead_minutes"
            lead = float(data.get(lead_key))
        except (TypeError, ValueError):
            return False
        if not reask:
            if data.get("eta_minutes") is not None:
                return False
            cur_min = local.hour * 60 + local.minute + local.second / 60.0
            delta = (return_min - lead - cur_min) % 1440.0
            if not (0.0 < delta <= 15.0):
                return False
        key = f"{local.strftime('%Y-%m-%d')}:{int(round(return_min))}:{kind}"
        if not reask and flags.get("arrival_prompt") == key:
            return False
        flags["arrival_prompt"] = key
        flags["arrival_prep_kind"] = kind
        verb = "preheat" if kind == "heat" else "precool"
        if reask:
            message = f"Phone moving again — {verb} for arrival?"
        else:
            when = _fmt_minutes(return_min)
            message = f"About to {verb} for your usual {when} return. Tap Skip if you're not heading home."
        primary = "Preheat now" if kind == "heat" else "Precool now"
        await _feed(hass, message, silent=True)
        await _phone(
            hass,
            coord,
            message,
            [
                {"action": "THERMOSTAT_SKIP_ARRIVAL_PREP", "title": "Skip for now"},
                {"action": "THERMOSTAT_ARRIVAL_PREP_OK", "title": primary},
            ],
            "thermostat_ai_arrival_prep",
            skip_feed=True,
        )
        return True

    async def _on_minute(now) -> None:
        await coord.async_request_refresh()
        data = coord.data or {}
        flags = _flags(hass)
        home = data.get("someone_home")
        vac = _vacation(coord)
        local = dt_util.as_local(now)
        hm = local.strftime("%H:%M")

        running = data.get("hvac_running")
        if running == "cooling":
            cur = int(coord._float(H_SESS_COOL, 0) or 0)
            await _set_number(hass, H_SESS_COOL, min(180, cur + 1))
        elif running == "heating":
            cur = int(coord._float(H_SESS_HEAT, 0) or 0)
            await _set_number(hass, H_SESS_HEAT, min(180, cur + 1))

        await _sample_rates(hass, coord, local, data)

        if local.minute % 5 == 0:
            await request_execute(hass, coord, delay=0.2, skip_hold=True)

        living_st = hass.states.get(living)
        try:
            living_f = float(living_st.state) if living_st is not None else None
        except (TypeError, ValueError):
            living_f = None
        low = float(coord._float(H_ALERT_LOW, 65) or 65)
        high = float(coord._float(H_ALERT_HIGH, 78) or 78)
        if high <= low:
            high = low + 1
        if living_f is not None and (living_f < low or living_f > high):
            since = flags.get("temp_out_since")
            if since is None:
                flags["temp_out_since"] = local.timestamp()
            elif local.timestamp() - since >= 60 and flags.get("temp_alerted") != "on":
                flags["temp_alerted"] = "on"
                side = "low" if living_f < low else "high"
                await _feed(
                    hass,
                    f"‼️Home temperature at {living_f}° ({side} · {low:.0f}–{high:.0f})‼️",
                )
        else:
            flags.pop("temp_out_since", None)
            flags.pop("temp_alerted", None)

        # Heat may not be keeping up: anchor the coldest point and prompt if
        # the house has not warmed at all 20 minutes later. Anchoring instead
        # of counting running minutes means normal pump cycling does not
        # reset the check.
        target_heat = data.get("target_heating")
        heating_ish = (
            data.get("hvac_mode") in ("heat", "heat_cool")
            and data.get("hvac_running") != "cooling"
        )
        stall = flags.get("heat_stall")
        if (
            not heating_ish
            or living_f is None
            or target_heat is None
            or living_f >= float(target_heat) - 1.0
        ):
            flags.pop("heat_stall", None)
        elif not stall:
            flags["heat_stall"] = {"at": local.timestamp(), "temp": living_f}
        elif living_f >= float(stall.get("temp")) + 0.5:
            flags["heat_stall"] = {"at": local.timestamp(), "temp": living_f}
        else:
            elapsed = local.timestamp() - float(stall.get("at") or 0)
            last = float(flags.get("heat_stall_at") or 0)
            outside = data.get("outdoor_temperature")
            limit = coord._float("input_number.thermostat_ai_emergency_below", 30) or 30
            if (
                elapsed >= 20 * 60
                and local.timestamp() - last >= 3 * 3600
                and outside is not None
                and float(outside) <= limit
                and not coord._on(H_EMERGENCY)
            ):
                flags["heat_stall_at"] = local.timestamp()
                flags["heat_stall"] = {"at": local.timestamp(), "temp": living_f}
                msg = (
                    f"Heat has run 20 min without warming the house "
                    f"({living_f:.1f}° now, target {float(target_heat):.1f}°, "
                    f"outside {float(outside):.0f}°). Turn on emergency heat?"
                )
                await _feed(hass, msg, silent=True)
                await _phone(
                    hass,
                    coord,
                    msg,
                    [
                        {"action": "THERMOSTAT_EMERGENCY_ON", "title": "Emergency heat on"},
                        {"action": "THERMOSTAT_EMERGENCY_IGNORE", "title": "Ignore"},
                    ],
                    "thermostat_ai_emergency",
                    skip_feed=True,
                )

        # Disarm emergency heat once it is no longer needed: house at target,
        # or outside warm enough that the aux strips would not engage anyway.
        if coord._on(H_EMERGENCY):
            outside = data.get("outdoor_temperature")
            limit = coord._float("input_number.thermostat_ai_emergency_below", 30) or 30
            at_target = (
                living_f is not None
                and target_heat is not None
                and living_f >= float(target_heat) - 0.5
            )
            warm_out = outside is not None and float(outside) > limit
            if at_target or warm_out:
                await _set_bool(hass, H_EMERGENCY, False)
                reason = "house at target" if at_target else "outside above threshold"
                await _feed(hass, f"Emergency heat off — {reason}.")
                await request_execute(hass, coord, delay=0.2, skip_hold=True)

        if coord._on(H_WFH):
            day = local.strftime("%A").lower()
            work_on = coord._on(f"input_boolean.thermostat_ai_work_{day}")
            if day == "saturday" and hm == _clock(coord, H_SAT_END) and work_on:
                await _set_bool(hass, H_WFH, False)
            elif day == "sunday" and hm == _clock(coord, H_SUN_END) and work_on:
                await _set_bool(hass, H_WFH, False)
            elif day not in ("saturday", "sunday") and hm == _clock(coord, H_WORK_END) and work_on:
                await _set_bool(hass, H_WFH, False)

        ov = coord._raw(H_OVERRIDE)
        until = coord._ts(H_MODE_UNTIL)
        if ov and ov != "Auto" and until and local.timestamp() >= until:
            await async_set_select(hass, H_OVERRIDE, "Auto")

        phone_state = data.get("phone_state") or "unknown"
        prev_phone = flags.get("phone_state")
        flags["phone_state"] = phone_state
        skip_on = coord._on(H_SKIP_PREP)
        if phone_state == "home":
            if skip_on:
                await _set_bool(hass, H_SKIP_PREP, False)
                skip_on = False
            flags.pop("skip_prep_origin", None)
            flags.pop("arrival_prompt", None)
            flags.pop("arrival_prep_kind", None)
        elif prev_phone == "home" and phone_state == "not_home":
            if skip_on:
                await _set_bool(hass, H_SKIP_PREP, False)
                skip_on = False
            flags.pop("skip_prep_origin", None)
            flags.pop("arrival_prompt", None)
            flags.pop("arrival_prep_kind", None)
        elif skip_on:
            origin = flags.get("skip_prep_origin")
            now_pos = _tracker_positions(hass, coord)
            if not origin:
                if now_pos:
                    flags["skip_prep_origin"] = now_pos
                origin = now_pos or None
            if origin and now_pos:
                moved = any(
                    eid in now_pos and _miles_between(origin[eid], now_pos[eid]) > 0.2
                    for eid in origin
                )
                if moved:
                    await _set_bool(hass, H_SKIP_PREP, False)
                    skip_on = False
                    flags.pop("skip_prep_origin", None)
                    await _arrival_prep_prompt(data, flags, local, reask=True)

        if (
            not skip_on
            and not coord._on(H_SKIP_PREP)
            and phone_state == "not_home"
            and data.get("someone_home") is False
            and data.get("current_mode") == "Away"
        ):
            await _arrival_prep_prompt(data, flags, local)

        if home:
            if coord._on(H_STAY_HOME):
                await _set_bool(hass, H_STAY_HOME, False)
            flags.pop("away_soon", None)
        st_phone = hass.states.get(tracker)
        if st_phone is not None and st_phone.state == "home":
            flags.pop("guest", None)
            flags.pop("guest_away_seen", None)
            flags.pop("guest_reminder", None)
            flags.pop("guest_ignored", None)
            if coord._on(H_GUEST):
                await _set_bool(hass, H_GUEST, False)
                await _feed(hass, "Guest Home off — you're home.")
            if coord._on(H_KEEP_HOME):
                await _set_bool(hass, H_KEEP_HOME, False)
                await _feed(hass, "Keep Home off — you're home.")

        preset = data.get("schedule_preset")
        last_preset = flags.get("preset")
        if last_preset == "Sleep" and preset != "Sleep" and coord._on(H_STAY_AWAY):
            await _set_bool(hass, H_STAY_AWAY, False)
        flags["preset"] = preset

        occ_on = coord._on(occupancy)
        gone_ts = getattr(coord, "_phone_gone_since", None)
        guest_key = f"guest:{int(gone_ts)}" if gone_ts else None
        if (
            guest_key
            and flags.get("guest") == guest_key
            and data.get("current_mode") == "Away"
            and not coord._on(H_GUEST)
            and not vac
        ):
            # Remember that the house actually fell back to Away after the
            # first occupancy prompt. The single reminder waits for this.
            flags["guest_away_seen"] = guest_key
        if (
            gone_ts
            and not coord._on(H_GUEST)
            and occ_on
            and not vac
        ):
            age = dt_util.now().timestamp() - float(gone_ts)
            key = f"guest:{int(gone_ts)}"
            if age >= 600 and flags.get("guest") != key:
                flags["guest"] = key
                flags["guest_away_seen"] = None
                await _feed(hass, "Occupancy still on and you're away. Turn on Guest Home?", silent=True)
                await _phone(
                    hass,
                    coord,
                    "Occupancy still on. Turn on Guest Home if someone is there.",
                    [
                        {"action": "THERMOSTAT_GUEST_ON", "title": "Guest Home on"},
                        {"action": "THERMOSTAT_GUEST_IGNORE", "title": "Ignore"},
                    ],
                    "thermostat_ai_guest",
                    skip_feed=True,
                )
            elif (
                age >= 600
                and flags.get("guest_away_seen") == key
                and flags.get("guest_reminder") != key
                and flags.get("guest_ignored") != key
            ):
                flags["guest_reminder"] = key
                await _feed(
                    hass,
                    "House went Away, but occupancy is on. Turn on Guest Home to hold Home comfort?",
                    silent=True,
                )
                await _phone(
                    hass,
                    coord,
                    "Occupancy is on after the house went to Away. Turn on Guest Home to hold Home comfort?",
                    [
                        {"action": "THERMOSTAT_GUEST_ON", "title": "Guest Home on"},
                        {"action": "THERMOSTAT_GUEST_IGNORE", "title": "Ignore"},
                    ],
                    "thermostat_ai_guest",
                    skip_feed=True,
                )

        someone = hass.states.get("binary_sensor.thermostat_ai_someone_home")
        gone_ts_soon = getattr(coord, "_phone_gone_since", None)
        if (
            gone_ts_soon
            and someone is not None
            and someone.state == "off"
            and not coord._on(H_STAY_HOME)
            and not vac
            and not coord._on(H_GUEST)
        ):
            # Anchor on when the phone actually left, not on someone_home's
            # last flip: an occupancy re-report can reset that timestamp and
            # delay this nudge by hours.
            age = dt_util.now().timestamp() - float(gone_ts_soon)
            key = f"away_soon:{int(gone_ts_soon)}"
            day = dt_util.now().strftime("%A").lower()
            work_day = coord._on(f"input_boolean.thermostat_ai_work_{day}")
            soon_lo, soon_hi = (1800, 1920) if work_day else (5400, 5520)
            if soon_lo <= age < soon_hi and flags.get("away_soon") != key:
                flags["away_soon"] = key
                gone_min = int(age // 60)
                await _feed(hass, "Away in 30 minutes. Keep Home for this trip?", silent=True)
                await _phone(
                    hass,
                    coord,
                    f"You've been gone {gone_min} minutes. Keep Home instead of Away?",
                    [
                        {"action": "THERMOSTAT_STAY_HOME_TRIP", "title": "Keep Home"},
                        {"action": "THERMOSTAT_ALLOW_AWAY", "title": "Allow Away"},
                    ],
                    "thermostat_ai_away_soon",
                    skip_feed=True,
                )

        if (
            someone is not None
            and someone.state == "off"
            and not coord._on(H_STAY_AWAY)
            and not vac
        ):
            nxt = _next_block(coord)
            secs = (nxt - dt_util.now()).total_seconds()
            bedtime = preset == "Sleep"
            soon = (
                preset in ("Home", "WFH")
                and dt_util.now().hour >= 20
                and 0 < secs <= 900
            )
            daykey = dt_util.now().strftime("%Y-%m-%d")
            if (bedtime or soon) and flags.get("stay_away") != daykey:
                flags["stay_away"] = daykey
                await _feed(hass, "Sleep is starting and you're away. Stay on Away tonight?", silent=True)
                await _phone(
                    hass,
                    coord,
                    "You're away at bedtime. Stay on Away instead of Sleep?",
                    [
                        {"action": "THERMOSTAT_STAY_AWAY", "title": "Stay Away"},
                        {"action": "THERMOSTAT_USE_SLEEP", "title": "Use Sleep"},
                    ],
                    "thermostat_ai_stay_away",
                    skip_feed=True,
                )

        until_hold = coord._raw(H_HOLD_UNTIL)
        if _hold_active(coord) and until_hold:
            hu = hass.states.get(H_HOLD_UNTIL)
            if hu is not None:
                on_for = (dt_util.now() - hu.last_changed).total_seconds()
                if 7200 <= on_for < 7320 and flags.get("hold_prompt") != until_hold:
                    flags["hold_prompt"] = until_hold
                    await _feed(hass, "Wall hold has been on 2 hours. Revert to schedule?", silent=True)
                    await _phone(
                        hass,
                        coord,
                        "Hold still on. Revert to the AI schedule?",
                        [
                            {"action": "THERMOSTAT_REVERT_HOLD", "title": "Revert to schedule"},
                            {"action": "THERMOSTAT_KEEP_HOLD", "title": "Keep hold"},
                        ],
                        "thermostat_ai_hold",
                        skip_feed=True,
                    )

    async def _on_notify(event: Event) -> None:
        action = (event.data or {}).get("action")
        if action == "THERMOSTAT_GUEST_ON":
            await _set_bool(hass, H_GUEST, True)
        elif action == "THERMOSTAT_GUEST_IGNORE":
            flags = _flags(hass)
            gone_ts = getattr(coord, "_phone_gone_since", None)
            if gone_ts:
                flags["guest_ignored"] = f"guest:{int(gone_ts)}"
            await _feed(hass, "Guest Home reminder ignored for this trip.", silent=True)
        elif action == "THERMOSTAT_STAY_HOME_TRIP":
            await _set_bool(hass, H_STAY_HOME, True)
        elif action == "THERMOSTAT_ALLOW_AWAY":
            await _set_bool(hass, H_STAY_HOME, False)
            await _feed(hass, "Away allowed for this trip.")
        elif action == "THERMOSTAT_STAY_AWAY":
            await _set_bool(hass, H_STAY_AWAY, True)
        elif action == "THERMOSTAT_USE_SLEEP":
            await _set_bool(hass, H_STAY_AWAY, False)
            await _safe_apply(hass, coord)
            await _feed(hass, "Using Sleep even though you're away.")
        elif action == "THERMOSTAT_REVERT_HOLD":
            await _safe_apply(hass, coord)
        elif action == "THERMOSTAT_KEEP_HOLD":
            await _feed(hass, "Hold kept until the next schedule block.")
        elif action == "THERMOSTAT_SKIP_ARRIVAL_PREP":
            flags = _flags(hass)
            await _set_bool(hass, H_SKIP_PREP, True)
            pos = _tracker_positions(hass, coord)
            if pos:
                flags["skip_prep_origin"] = pos
            else:
                flags.pop("skip_prep_origin", None)
            kind = flags.get("arrival_prep_kind")
            if kind not in ("heat", "cool"):
                kind = (coord.data or {}).get("arrival_prep_kind")
            verb = "Precool" if kind == "cool" else "Preheat"
            await _feed(hass, f"{verb} skipped — I'll ask again if your phone moves.")
            await coord.async_request_refresh()
            await request_execute(hass, coord, delay=0.2, skip_hold=True)
        elif action == "THERMOSTAT_ARRIVAL_PREP_OK":
            flags = _flags(hass)
            kind = flags.get("arrival_prep_kind")
            if kind not in ("heat", "cool"):
                kind = (coord.data or {}).get("arrival_prep_kind")
            verb = "Precool" if kind == "cool" else "Preheat"
            await _feed(hass, f"{verb} confirmed — normal timing stands.")
        elif action == "THERMOSTAT_EMERGENCY_ON":
            await _set_bool(hass, H_EMERGENCY, True)
            await _feed(hass, "Emergency heat on.")
            await request_execute(hass, coord, delay=0.2, skip_hold=True)
        elif action == "THERMOSTAT_EMERGENCY_IGNORE":
            await _feed(hass, "Emergency heat prompt ignored for 3 hours.", silent=True)

    unsubs = [
        async_track_state_change_event(hass, wall_watch, _on_wall),
        async_track_state_change_event(hass, exec_watch, _on_exec),
        async_track_state_change_event(hass, btn_watch, _on_buttons),
        async_track_time_change(hass, _on_hour, minute=0, second=5),
        async_track_time_change(hass, _on_minute, second=5),
        hass.bus.async_listen("mobile_app_notification_action", _on_notify),
    ]

    def _unload() -> None:
        _cancel_execute(hass)
        wd = hass.data.pop(WATCHDOG, None)
        if wd:
            wd()
        for unsub in unsubs:
            unsub()

    return _unload