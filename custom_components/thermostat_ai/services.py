"""Thermostat AI HVAC write services."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import (
    CONF_AUX,
    CONF_CLIMATE,
    CONF_SCHEDULE,
    DOMAIN,
    FAN_TASK,
    H_EXEC,
    H_EMERGENCY,
    H_FAN_MINUTES,
    H_FAN_HOURS,
    H_HOLD_UNTIL,
    H_INTERNAL,
    H_LAST_CMD,
    H_LAST_MODE,
    H_LAST_SEASON,
    H_MIN_RUNTIME,
    H_MODE_UNTIL,
    H_OVERRIDE,
    H_SEASON,
    H_SIM,
)
from .coordinator import ThermostatAICoordinator
from .learning import async_learn_arrival, async_mark_away, async_reset_learning
from .writes import async_expire, async_set_bool, async_set_datetime, async_set_number, async_set_select, async_set_text

_LOGGER = logging.getLogger(__name__)

SERVICE_EXECUTE = "execute"
SERVICE_APPLY = "apply_schedule"
SERVICE_CLEAR = "clear_hold"
SERVICE_RUN_FAN = "run_fan"
SERVICE_CLEAR_FAN = "clear_fan"
SERVICE_MARK_AWAY = "mark_away"
SERVICE_LEARN = "learn_arrival"
SERVICE_START_HOLD = "start_hold"
SERVICE_CLEAR_MANUAL = "clear_manual_mode"
SERVICE_RESET_LEARN = "reset_learning"

# The thermostat stores setpoints in 0.5°F steps. A 0.4°F tolerance made a
# correctly rounded setpoint look "different", so it was rewritten every
# cycle; that redundant write can make the HomeKit copy flash through Auto.
_CLOSE = 0.6


def _coord(hass: HomeAssistant) -> ThermostatAICoordinator | None:
    data = hass.data.get(DOMAIN) or {}
    if not data:
        return None
    return next(iter(data.values()))


def _close(a, b) -> bool:
    try:
        return abs(float(a) - float(b)) < _CLOSE
    except (TypeError, ValueError):
        return False


async def _set_mode(hass: HomeAssistant, climate: str, hvac_mode: str) -> None:
    st = hass.states.get(climate)
    if st is None or st.state in ("unknown", "unavailable") or st.state == hvac_mode:
        return
    try:
        await hass.services.async_call(
            "climate",
            "set_hvac_mode",
            {"entity_id": climate, "hvac_mode": hvac_mode},
            blocking=True,
        )
    except Exception:
        _LOGGER.debug("set_hvac_mode %s failed for %s", hvac_mode, climate, exc_info=True)


def _clear_hold_button(climate_id: str) -> str:
    return "button." + climate_id.split(".", 1)[1] + "_clear_hold"


def _aux_switches(hass: HomeAssistant, climate: str) -> list[str]:
    from homeassistant.helpers import entity_registry as er

    out = []
    coord = _coord(hass)
    picked = coord._id(CONF_AUX) if coord is not None else ""
    if picked and hass.states.get(picked) is not None:
        out.append(picked)
    ent = er.async_get(hass).async_get(climate)
    device_id = ent.device_id if ent is not None else None
    for item in er.async_get(hass).entities.values():
        if item.domain != "switch" or item.entity_id in out:
            continue
        text = f"{item.entity_id} {item.original_name or ''}".lower()
        same_device = device_id and item.device_id == device_id
        if "auxiliary_heat" in text or (same_device and ("aux" in text or "emergency" in text)):
            out.append(item.entity_id)
    return out


async def _apply_emergency(hass: HomeAssistant, climate: str, want: bool) -> str:
    switches = _aux_switches(hass, climate)
    if not switches:
        return "unsupported"
    sent = False
    for switch in switches:
        try:
            await hass.services.async_call(
                "switch",
                "turn_on" if want else "turn_off",
                {"entity_id": switch},
                blocking=True,
            )
            sent = True
        except Exception:
            _LOGGER.debug("aux switch %s failed", switch, exc_info=True)
    if sent:
        return "on" if want else "off"
    return "unsupported"


async def _log(hass: HomeAssistant, message: str, entity_id: str | None = None) -> None:
    data = {"name": "Thermostat AI", "message": message}
    if entity_id:
        data["entity_id"] = entity_id
    await hass.services.async_call("logbook", "log", data, blocking=False)


async def async_execute(
    hass: HomeAssistant,
    coord: ThermostatAICoordinator,
    *,
    ignore_min_runtime: bool = False,
    ignore_same: bool = False,
) -> None:
    await coord.async_request_refresh()
    data = coord.data or {}
    climate = coord._id(CONF_CLIMATE)
    mode = data.get("current_mode")
    hvac_mode = data.get("hvac_mode")
    cool = data.get("target_cooling")
    heat = data.get("target_heating")
    season = (
        coord._raw("select.thermostat_ai_season")
        or coord._raw(H_SEASON)
        or (coord.data or {}).get("season")
    )
    if season not in ("Auto", "Cool only", "Heat only"):
        await _log(hass, "HVAC command skipped — season not ready.", climate)
        return
    # Write strategy: the unit rests in Auto (heat_cool) holding a band, and
    # every ecobee mode switch reloads the program setpoints (documented,
    # non-customizable), so set_hvac_mode is never used to steer the season.
    # Instead the pair is always written with the unused side pinned out of
    # reach: Heat only -> cool pinned at 90 (can never call cooling), Cool
    # only -> heat pinned at 50.
    if season == "Cool only":
        pair_cool, pair_heat = cool, 50.0
    elif season == "Heat only":
        pair_cool, pair_heat = 90.0, heat
    else:
        pair_cool, pair_heat = cool, heat

    if coord._on(H_SIM):
        await _log(
            hass,
            f"HVAC command blocked by simulation mode. Mode={mode}, Cool={cool}°F, Heat={heat}°F.",
            climate,
        )
        return
    if not coord._on(H_EXEC):
        await _log(hass, "HVAC command blocked — execution off.", climate)
        return
    st = hass.states.get(climate)
    if st is None or st.state in ("unknown", "unavailable"):
        await _log(hass, "HVAC command blocked — climate unavailable.", climate)
        return
    if mode in ("Manual", "Hold") or hvac_mode == "off":
        await _log(hass, f"HVAC command skipped — {mode}.", climate)
        return
    if cool is None or heat is None:
        return

    action = st.attributes.get("hvac_action")
    min_run = coord._float(H_MIN_RUNTIME, 5) or 5
    last_ts = coord._ts(H_LAST_CMD)
    now_ts = dt_util.now().timestamp()
    if (
        not ignore_min_runtime
        and action in ("cooling", "heating")
        and last_ts
        and (now_ts - last_ts) < min_run * 60
    ):
        _LOGGER.debug("Skip write — min runtime %.0fs left", min_run * 60 - (now_ts - last_ts))
        return

    want_aux = data.get("emergency_status") == "ready" and hvac_mode in ("heat", "heat_cool")
    last_aux = hass.data.get(f"{DOMAIN}_aux_sent")
    aux_changed = last_aux is not want_aux

    cur_high = st.attributes.get("target_temp_high")
    cur_low = st.attributes.get("target_temp_low")
    # Ecobee/HomeKit flash signature: placeholder 50/90 pair. Never write
    # against it — the unit re-reports the real setpoints within seconds.
    # Only treated as a placeholder when BOTH sides sit at the Ecobee
    # defaults (50/90); a genuine band at other values is real and gets a
    # normal correction.
    placeholders = cur_high is None or (_close(cur_low, 50.0) and _close(cur_high, 90.0))
    pair_close = _close(cur_high, pair_cool) and _close(cur_low, pair_heat)
    same = st.state == "heat_cool" and (pair_close or placeholders)
    if same and not ignore_same and not aux_changed:
        return

    busy_key = f"{DOMAIN}_exec_busy"
    # A hung HomeKit call inside an execute must not block future executes
    # forever: the busy flag expires after 20 seconds.
    busy_ts = float(hass.data.get(f"{DOMAIN}_exec_busy_ts") or 0)
    if hass.data.get(busy_key) and dt_util.now().timestamp() - busy_ts < 20:
        return

    await async_set_bool(hass, H_INTERNAL, True)
    hass.data[busy_key] = True
    hass.data[f"{DOMAIN}_exec_busy_ts"] = dt_util.now().timestamp()
    try:
        # Wrong resting mode (heat/cool/off while we want the Auto band):
        # recover by selecting the band mode, then immediately write the
        # pair so the mode switch's setpoint reset is overwritten by our
        # write. After this one-time recovery the unit rests in heat_cool
        # and no mode calls ever happen again.
        if st.state != "heat_cool":
            if st.state in ("unknown", "unavailable"):
                return
            await _set_mode(hass, climate, "heat_cool")
            await asyncio.sleep(2)
            st = hass.states.get(climate)
            if st is None or st.state in ("unknown", "unavailable"):
                return
            cur_high = st.attributes.get("target_temp_high")
            cur_low = st.attributes.get("target_temp_low")
        placeholders = cur_high is None or (_close(cur_low, 50.0) and _close(cur_high, 90.0))
        pair_close = _close(cur_high, pair_cool) and _close(cur_low, pair_heat)
        if (not pair_close and not placeholders) or ignore_same:
            payload: dict = {"entity_id": climate}
            payload["target_temp_high"] = pair_cool
            payload["target_temp_low"] = pair_heat
            await hass.services.async_call("climate", "set_temperature", payload, blocking=True)
            hass.data[f"{DOMAIN}_sent_setpoints"] = {
                "cool": pair_cool,
                "heat": pair_heat,
                "mode": "heat_cool",
                "ts": dt_util.now().timestamp(),
            }
            # Let the bridge settle after the write. No mode correction is
            # ever issued after a write: that is what reset setpoints.

        aux_result = await _apply_emergency(hass, climate, want_aux)
        hass.data[f"{DOMAIN}_aux_sent"] = want_aux
        await async_set_text(hass, H_LAST_MODE, str(mode))
        await async_set_text(hass, H_LAST_SEASON, str(season))
        await async_set_datetime(hass, H_LAST_CMD, dt_util.now())
        aux_note = " · emergency heat" if want_aux else ""
        if aux_result == "unsupported" and want_aux:
            aux_note = " · emergency heat unsupported on this thermostat"
        await _log(
            hass,
            f"Sent heat_cool · Cool {pair_cool}°F · Heat {pair_heat}°F · {mode}{aux_note}",
            climate,
        )
    finally:
        hass.data[f"{DOMAIN}_exec_busy"] = False
        await async_set_bool(hass, H_INTERNAL, False)


async def async_apply_schedule(hass: HomeAssistant, coord: ThermostatAICoordinator) -> None:
    ov = coord._raw(H_OVERRIDE) or "Auto"
    ov_on = ov != "Auto" and coord._ts(H_MODE_UNTIL) > dt_util.now().timestamp()
    if not ov_on:
        await async_set_select(hass, H_OVERRIDE, "Auto")
    await async_expire(hass, H_HOLD_UNTIL, 1)
    hass.data.pop(f"{DOMAIN}_hold", None)
    await async_set_text(hass, "text.thermostat_ai_hold_detail", "")
    await coord.async_request_refresh()
    await async_execute(hass, coord, ignore_min_runtime=True, ignore_same=True)


async def async_clear_hold(hass: HomeAssistant, coord: ThermostatAICoordinator) -> None:
    await async_apply_schedule(hass, coord)


async def _cancel_fan(hass: HomeAssistant) -> None:
    task = hass.data.pop(FAN_TASK, None)
    if task is None or task.done():
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


async def _fan_restore(hass: HomeAssistant, climate: str, minutes: int) -> None:
    try:
        await asyncio.sleep(minutes * 60)
        await hass.services.async_call(
            "climate",
            "set_fan_mode",
            {"entity_id": climate, "fan_mode": "auto"},
            blocking=True,
        )
        await async_set_number(hass, H_FAN_MINUTES, 0)
        await _log(hass, f"Fan auto after {minutes} min.", climate)
    except asyncio.CancelledError:
        raise


async def async_run_fan(
    hass: HomeAssistant,
    coord: ThermostatAICoordinator,
    minutes: int | None = None,
) -> None:
    climate = coord._id(CONF_CLIMATE)
    st = hass.states.get(climate)
    if st is None or st.state in ("unknown", "unavailable"):
        await _log(hass, "Fan skipped — climate unavailable.", climate)
        return
    if minutes is None:
        hours = int(coord._float(H_FAN_HOURS, 0) or 0)
        mins = int(coord._float(H_FAN_MINUTES, 15) or 0)
        minutes = hours * 60 + mins
    minutes = max(1, min(240, minutes))
    await _cancel_fan(hass)
    await hass.services.async_call(
        "climate",
        "set_fan_mode",
        {"entity_id": climate, "fan_mode": "on"},
        blocking=True,
    )
    await _log(hass, f"Fan on for {minutes} min.", climate)
    hass.data[FAN_TASK] = hass.async_create_task(_fan_restore(hass, climate, minutes))


async def async_clear_fan(hass: HomeAssistant, coord: ThermostatAICoordinator) -> None:
    climate = coord._id(CONF_CLIMATE)
    await _cancel_fan(hass)
    st = hass.states.get(climate)
    if st is not None and st.state not in ("unknown", "unavailable"):
        await hass.services.async_call(
            "climate",
            "set_fan_mode",
            {"entity_id": climate, "fan_mode": "auto"},
            blocking=True,
        )
    await async_set_number(hass, H_FAN_HOURS, 0)
    await async_set_number(hass, H_FAN_MINUTES, 0)
    await _log(hass, "Fan cleared to auto.", climate)


def _next_hold_until(coord: ThermostatAICoordinator):
    raw = coord._attr(coord._id(CONF_SCHEDULE), "next_event")
    if raw:
        parsed = dt_util.parse_datetime(str(raw))
        if parsed is not None:
            return dt_util.as_local(parsed)
    return dt_util.now() + timedelta(hours=2)


async def async_start_hold(hass: HomeAssistant, coord: ThermostatAICoordinator) -> None:
    when = _next_hold_until(coord)
    await async_set_datetime(hass, H_HOLD_UNTIL, when)
    await _log(
        hass,
        f"Hold until {when.strftime('%Y-%m-%d %H:%M:%S')}.",
        coord._id(CONF_CLIMATE),
    )


async def async_clear_manual(hass: HomeAssistant, coord: ThermostatAICoordinator) -> None:
    await async_set_select(hass, H_OVERRIDE, "Auto")
    await async_expire(hass, H_MODE_UNTIL, 1)
    await async_apply_schedule(hass, coord)


async def async_setup_services(hass: HomeAssistant) -> None:
    if hass.data.get(f"{DOMAIN}_services"):
        return
    hass.data[f"{DOMAIN}_services"] = True

    async def _handle_execute(call: ServiceCall) -> None:
        coord = _coord(hass)
        if coord is None:
            return
        await async_execute(
            hass,
            coord,
            ignore_min_runtime=bool(call.data.get("force")),
            ignore_same=bool(call.data.get("force")),
        )

    async def _wrap(handler):
        async def _inner(call: ServiceCall) -> None:
            coord = _coord(hass)
            if coord is None:
                return
            if handler is async_run_fan:
                await handler(hass, coord, call.data.get("minutes"))
            else:
                await handler(hass, coord)

        return _inner

    hass.services.async_register(
        DOMAIN,
        SERVICE_EXECUTE,
        _handle_execute,
        schema=vol.Schema({vol.Optional("force", default=False): cv.boolean}),
    )
    hass.services.async_register(DOMAIN, SERVICE_APPLY, await _wrap(async_apply_schedule), schema=vol.Schema({}))
    hass.services.async_register(DOMAIN, SERVICE_CLEAR, await _wrap(async_clear_hold), schema=vol.Schema({}))
    hass.services.async_register(
        DOMAIN,
        SERVICE_RUN_FAN,
        await _wrap(async_run_fan),
        schema=vol.Schema({vol.Optional("minutes"): cv.positive_int}),
    )
    hass.services.async_register(DOMAIN, SERVICE_CLEAR_FAN, await _wrap(async_clear_fan), schema=vol.Schema({}))
    hass.services.async_register(DOMAIN, SERVICE_MARK_AWAY, await _wrap(async_mark_away), schema=vol.Schema({}))
    hass.services.async_register(DOMAIN, SERVICE_LEARN, await _wrap(async_learn_arrival), schema=vol.Schema({}))
    hass.services.async_register(DOMAIN, SERVICE_START_HOLD, await _wrap(async_start_hold), schema=vol.Schema({}))
    hass.services.async_register(DOMAIN, SERVICE_CLEAR_MANUAL, await _wrap(async_clear_manual), schema=vol.Schema({}))
    hass.services.async_register(DOMAIN, SERVICE_RESET_LEARN, await _wrap(async_reset_learning), schema=vol.Schema({}))


async def async_unload_services(hass: HomeAssistant) -> None:
    await _cancel_fan(hass)
    hass.data.pop(f"{DOMAIN}_services", None)
    for svc in (
        SERVICE_EXECUTE,
        SERVICE_APPLY,
        SERVICE_CLEAR,
        SERVICE_RUN_FAN,
        SERVICE_CLEAR_FAN,
        SERVICE_MARK_AWAY,
        SERVICE_LEARN,
        SERVICE_START_HOLD,
        SERVICE_CLEAR_MANUAL,
        SERVICE_RESET_LEARN,
    ):
        if hass.services.has_service(DOMAIN, svc):
            hass.services.async_remove(DOMAIN, svc)
