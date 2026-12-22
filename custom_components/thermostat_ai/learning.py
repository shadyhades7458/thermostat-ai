"""Arrival learning — YAML math (rates, typical return) in Python."""

from __future__ import annotations

import logging

from datetime import time

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CLIMATE,
    CONF_LIVING_TEMP,
    CONF_VACATION,
    H_ARRIVAL,
    H_AWAY_STARTED,
    H_COOL_RATE,
    H_GUEST,
    H_HEAT_RATE,
    H_LAST_COOL,
    H_LAST_HEAT,
    H_LAST_PULL,
    H_LEARN,
    H_PRE_STARTED,
    H_RETURN,
    H_SESS_COOL,
    H_SESS_HEAT,
    H_START_TEMP,
    H_VACATION,
    LEARN_TS,
)
from .coordinator import ThermostatAICoordinator
from .writes import async_set_bool, async_set_datetime, async_set_number

_LOGGER = logging.getLogger(__name__)

MIN_AWAY_S = 20 * 60
LONG_AWAY_MIN = 180
RATE_MIN, RATE_MAX = 0.01, 0.5


def _clamp_rate(value: float) -> float:
    return round(max(RATE_MIN, min(RATE_MAX, value)), 3)


async def _log(hass: HomeAssistant, message: str, entity_id: str | None = None) -> None:
    data = {"name": "Thermostat AI", "message": message}
    if entity_id:
        data["entity_id"] = entity_id
    await hass.services.async_call("logbook", "log", data, blocking=False)


def _skip_learn(coord: ThermostatAICoordinator) -> bool:
    if not coord._on(H_ARRIVAL):
        return True
    if coord._on(coord._id(CONF_VACATION)) or coord._on("binary_sensor.thermostat_ai_vacation_active"):
        return True
    if coord._on(H_GUEST):
        return True
    return False


def _living(coord: ThermostatAICoordinator) -> float | None:
    data = coord.data or {}
    living = data.get("living_temperature")
    if living is not None:
        return float(living)
    living = coord._float(coord._id(CONF_LIVING_TEMP))
    if living is not None:
        return living
    st = coord.hass.states.get(coord._id(CONF_CLIMATE))
    if st is None:
        return None
    try:
        return float(st.attributes.get("current_temperature"))
    except (TypeError, ValueError):
        return None


async def async_mark_away(hass: HomeAssistant, coord: ThermostatAICoordinator) -> None:
    if _skip_learn(coord):
        return
    now = dt_util.now()
    hass.data[LEARN_TS] = now.timestamp()
    living = _living(coord)
    await async_set_datetime(hass, H_AWAY_STARTED, now)
    if living is not None:
        await async_set_number(hass, H_START_TEMP, living)
    await async_set_number(hass, H_SESS_COOL, 0)
    await async_set_number(hass, H_SESS_HEAT, 0)
    await async_set_bool(hass, H_LEARN, True)
    _LOGGER.debug("Away session started for learning")

async def async_mark_precondition(hass: HomeAssistant, coord: ThermostatAICoordinator) -> None:
    living = _living(coord)
    await async_set_datetime(hass, H_PRE_STARTED, dt_util.now())
    if living is not None:
        await async_set_number(hass, H_START_TEMP, living)


async def async_learn_arrival(hass: HomeAssistant, coord: ThermostatAICoordinator) -> None:
    climate = coord._id(CONF_CLIMATE)
    learning = coord._on(H_LEARN)
    await async_set_bool(hass, H_LEARN, False)
    if not learning or _skip_learn(coord):
        hass.data.pop(LEARN_TS, None)
        return

    now = dt_util.now()
    away_ts = coord._ts(H_AWAY_STARTED) or hass.data.pop(LEARN_TS, 0) or 0
    if not away_ts or (now.timestamp() - away_ts) < MIN_AWAY_S:
        await _log(hass, "Skipped learn — away under 20 min.", climate)
        hass.data.pop(LEARN_TS, None)
        return

    away_min_early = int((now.timestamp() - away_ts) / 60)
    weekday = now.weekday() < 5
    if weekday and away_min_early < 120:
        await async_set_bool(hass, H_LEARN, False)
        hass.data.pop(LEARN_TS, None)
        await _log(hass, f"Skipped learn — weekday short trip ({away_min_early} min).", climate)
        return

    await coord.async_request_refresh()
    living = _living(coord)
    outdoor = (coord.data or {}).get("outdoor_temperature")
    if living is None:
        await _log(hass, "Skipped learn — no indoor temp.", climate)
        return

    away_min = int((now.timestamp() - away_ts) / 60)
    cool_run = int(coord._float(H_SESS_COOL, 0) or 0)
    heat_run = int(coord._float(H_SESS_HEAT, 0) or 0)
    pre_ts = coord._ts(H_PRE_STARTED)
    if pre_ts and pre_ts >= away_ts:
        clock_elapsed = int((now.timestamp() - pre_ts) / 60)
    else:
        clock_elapsed = away_min
    start_temp = coord._float(H_START_TEMP, living) or living
    old_cool_rate = coord._float(H_COOL_RATE, 0.05) or 0.05
    old_heat_rate = coord._float(H_HEAT_RATE, 0.05) or 0.05
    moved = abs(start_temp - living)
    cool_elapsed = cool_run if cool_run >= 10 else clock_elapsed
    heat_elapsed = heat_run if heat_run >= 10 else clock_elapsed
    instant_cool = max(0.01, moved / max(1, cool_elapsed))
    instant_heat = max(0.01, moved / max(1, heat_elapsed))
    new_cool_rate = _clamp_rate((old_cool_rate * 2 + instant_cool) / 3)
    new_heat_rate = _clamp_rate((old_heat_rate * 2 + instant_heat) / 3)

    await async_set_number(hass, H_LAST_COOL, cool_run)
    await async_set_number(hass, H_LAST_HEAT, heat_run)
    await async_set_number(
        hass, H_LAST_PULL, min(180, max(cool_run, heat_run, clock_elapsed))
    )

    return_txt = coord._raw(H_RETURN) or "17:00:00"
    piece = return_txt.split()[-1]
    # Only work-commute trips belong in the typical return clock: left in the
    # 6–10 AM morning window, arrived back between 4 and 7 PM, and stayed away
    # at least three hours. Trips that start midday or overnight (or end
    # outside the evening window) still teach the rates above but must not
    # drag the return time around.
    away_local = dt_util.as_local(dt_util.utc_from_timestamp(away_ts))
    left_morning = 6 * 60 <= away_local.hour * 60 + away_local.minute <= 10 * 60
    in_window = 16 * 60 <= now.hour * 60 + now.minute <= 19 * 60
    if away_min >= LONG_AWAY_MIN and left_morning and in_window:
        arrive_min = now.hour * 60 + now.minute
        try:
            old_min = int(piece[0:2]) * 60 + int(piece[3:5])
        except (TypeError, ValueError):
            old_min = 17 * 60
        new_min = (old_min * 2 + arrive_min) // 3
        await async_set_datetime(hass, H_RETURN, time(new_min // 60, new_min % 60))
        return_txt = f"{new_min // 60:02d}:{new_min % 60:02d}:00"

    # Rates are learned continuously by the sampler in runtime.py; a trip only
    # settles the typical return clock above.
    hass.data.pop(LEARN_TS, None)
    await _log(
        hass,
        (
            f"Learned trip. Away={away_min}m Cool run={cool_run} Heat run={heat_run} "
            f"Moved={round(moved, 1)} In={living}° Outside={outdoor}° "
            f"CoolRate={coord._float(H_COOL_RATE, new_cool_rate)} "
            f"HeatRate={coord._float(H_HEAT_RATE, new_heat_rate)} Return={return_txt}."
        ),
        climate,
    )


async def async_reset_learning(hass: HomeAssistant, coord: ThermostatAICoordinator) -> None:
    """April move / new envelope — wipe learned rates and return clock."""
    climate = coord._id(CONF_CLIMATE)
    await async_set_number(hass, H_COOL_RATE, 0.1)
    await async_set_number(hass, H_HEAT_RATE, 0.1)
    await async_set_datetime(hass, H_RETURN, time(17, 0))
    await async_set_number(hass, H_LAST_COOL, 0)
    await async_set_number(hass, H_LAST_HEAT, 0)
    await async_set_number(hass, H_LAST_PULL, 0)
    await async_set_number(hass, H_SESS_COOL, 0)
    await async_set_number(hass, H_SESS_HEAT, 0)
    await async_set_bool(hass, H_LEARN, False)
    hass.data.pop(LEARN_TS, None)
    await _log(
        hass,
        "Learning reset: rates 0.1°F/min, typical return 17:00.",
        climate,
    )