"""Domain-aware helper writes. Prefers native platforms, falls back to input_*."""

from __future__ import annotations

from datetime import datetime, time, timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

_SWAP = {
    "input_boolean": ("switch", "input_boolean"),
    "switch": ("switch", "input_boolean"),
    "input_number": ("number", "input_number"),
    "number": ("number", "input_number"),
    "input_select": ("select", "input_select"),
    "select": ("select", "input_select"),
    "input_text": ("text", "input_text"),
    "text": ("text", "input_text"),
    "input_button": ("button", "input_button"),
    "button": ("button", "input_button"),
    "input_datetime": ("datetime", "time", "input_datetime"),
    "datetime": ("datetime", "input_datetime"),
    "time": ("time", "input_datetime"),
}


def resolve(hass: HomeAssistant, entity_id: str) -> str:
    if not entity_id or "." not in entity_id:
        return entity_id
    domain, oid = entity_id.split(".", 1)
    for alt_domain in _SWAP.get(domain, (domain,)):
        alt = f"{alt_domain}.{oid}"
        if hass.states.get(alt) is not None:
            return alt
    return entity_id


async def async_set_bool(hass: HomeAssistant, entity_id: str, on: bool) -> None:
    eid = resolve(hass, entity_id)
    if hass.states.get(eid) is None:
        return
    domain = eid.split(".", 1)[0]
    await hass.services.async_call(
        domain,
        "turn_on" if on else "turn_off",
        {"entity_id": eid},
        blocking=True,
    )


async def async_set_number(hass: HomeAssistant, entity_id: str, value: float) -> None:
    eid = resolve(hass, entity_id)
    if hass.states.get(eid) is None:
        return
    domain = eid.split(".", 1)[0]
    await hass.services.async_call(
        domain,
        "set_value",
        {"entity_id": eid, "value": value},
        blocking=True,
    )


async def async_set_select(hass: HomeAssistant, entity_id: str, option: str) -> None:
    eid = resolve(hass, entity_id)
    if hass.states.get(eid) is None:
        return
    domain = eid.split(".", 1)[0]
    await hass.services.async_call(
        domain,
        "select_option",
        {"entity_id": eid, "option": option},
        blocking=True,
    )


async def async_set_text(hass: HomeAssistant, entity_id: str, value: str) -> None:
    eid = resolve(hass, entity_id)
    if hass.states.get(eid) is None:
        return
    domain = eid.split(".", 1)[0]
    await hass.services.async_call(
        domain,
        "set_value",
        {"entity_id": eid, "value": str(value)[:100]},
        blocking=True,
    )


async def async_set_datetime(hass: HomeAssistant, entity_id: str, when) -> None:
    eid = resolve(hass, entity_id)
    if hass.states.get(eid) is None:
        return
    domain = eid.split(".", 1)[0]
    if isinstance(when, str):
        parsed = dt_util.parse_datetime(when) or dt_util.parse_datetime(
            f"{dt_util.now().date()} {when}"
        )
        when = parsed or dt_util.now()
    if isinstance(when, datetime) and when.tzinfo is None:
        when = dt_util.as_local(when)
    if domain == "time":
        stamp = when.strftime("%H:%M:%S") if isinstance(when, datetime) else str(when)
        await hass.services.async_call(
            "time", "set_value", {"entity_id": eid, "time": stamp}, blocking=True
        )
        return
    if domain == "datetime":
        await hass.services.async_call(
            "datetime",
            "set_value",
            {"entity_id": eid, "datetime": dt_util.as_local(when).isoformat()},
            blocking=True,
        )
        return
    payload = {"entity_id": eid}
    if isinstance(when, time):
        payload["time"] = when.strftime("%H:%M:%S")
    elif isinstance(when, datetime):
        payload["datetime"] = when.strftime("%Y-%m-%d %H:%M:%S")
    else:
        payload["datetime"] = str(when)
    await hass.services.async_call("input_datetime", "set_datetime", payload, blocking=True)


async def async_expire(hass: HomeAssistant, entity_id: str, minutes: int = 1) -> None:
    await async_set_datetime(hass, entity_id, dt_util.now() - timedelta(minutes=minutes))
