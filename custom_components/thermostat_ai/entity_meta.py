"""Native helper entity definitions. object_id stays thermostat_ai_*."""

from homeassistant.const import UnitOfTemperature, UnitOfTime
from homeassistant.helpers.entity import EntityCategory

from .const import DOMAIN


def device_info(coordinator):
    return {
        "identifiers": {(DOMAIN, coordinator.entry.entry_id)},
        "name": "Thermostat AI",
        "manufacturer": "shadyhades7458",
        "model": "Thermostat AI",
        "sw_version": "1.0.0",
    }


SWITCHES = (
    ("enabled", "Thermostat AI", "mdi:robot-thermostat", True, None),
    ("home_comfort_lock", "Home comfort lock", "mdi:home-thermometer", False, None),
    ("wfh", "Force WFH", "mdi:briefcase", False, None),
    ("guest_home", "Guest home", "mdi:account-plus", False, None),
    ("stay_away_tonight", "Stay away tonight", "mdi:home-export-outline", False, None),
    ("stay_home_this_trip", "Stay home this trip", "mdi:home-account", False, None),
    ("arrival_prediction", "Arrival prediction", "mdi:map-marker-path", True, None),
    ("skip_arrival_prep", "Skip arrival preheat/cool", "mdi:timer-off-outline", False, None),
    ("bedroom_control", "Bedroom temperature control", "mdi:bed", True, None),
    ("fan_optimization", "Sleep fan", "mdi:fan", True, None),
    ("eco", "Eco", "mdi:leaf", True, None),
    ("emergency_heat", "Emergency heat", "mdi:radiator", False, None),
    ("wfh_fan", "WFH fan", "mdi:fan", False, None),
    ("wfh_detection", "WFH detection", "mdi:laptop", True, None),
    ("learn_this_away", "Learn this away session", "mdi:school", False, EntityCategory.DIAGNOSTIC),
    ("internal_write", "AI internal write", "mdi:upload", False, EntityCategory.DIAGNOSTIC),
    ("hvac_execution_enabled", "HVAC execution enabled", "mdi:hvac", False, None),
    ("hvac_simulation", "HVAC command simulation", "mdi:test-tube", True, None),
    ("simulation", "Thermostat AI what-if", "mdi:test-tube", False, None),
    ("work_monday", "Monday", "mdi:calendar", True, EntityCategory.CONFIG),
    ("work_tuesday", "Tuesday", "mdi:calendar", True, EntityCategory.CONFIG),
    ("work_wednesday", "Wednesday", "mdi:calendar", True, EntityCategory.CONFIG),
    ("work_thursday", "Thursday", "mdi:calendar", True, EntityCategory.CONFIG),
    ("work_friday", "Friday", "mdi:calendar", True, EntityCategory.CONFIG),
    ("work_saturday", "Saturday", "mdi:calendar", False, EntityCategory.CONFIG),
    ("work_sunday", "Sunday", "mdi:calendar", False, EntityCategory.CONFIG),
)

NUMBERS = (
    ("home_cool", "Home cooling", 60, 85, 0.5, UnitOfTemperature.FAHRENHEIT, 74, "mdi:snowflake"),
    ("home_heat", "Home heating", 55, 80, 0.5, UnitOfTemperature.FAHRENHEIT, 70, "mdi:fire"),
    ("wfh_cool", "WFH cooling", 60, 85, 0.5, UnitOfTemperature.FAHRENHEIT, 76, "mdi:snowflake"),
    ("wfh_heat", "WFH heating", 55, 80, 0.5, UnitOfTemperature.FAHRENHEIT, 70, "mdi:fire"),
    ("sleep_cool", "Sleep cooling", 60, 80, 0.5, UnitOfTemperature.FAHRENHEIT, 67, "mdi:weather-night"),
    ("sleep_heat", "Sleep heating", 55, 75, 0.5, UnitOfTemperature.FAHRENHEIT, 66, "mdi:weather-night"),
    ("away_cool", "Away cooling", 65, 88, 0.5, UnitOfTemperature.FAHRENHEIT, 78, "mdi:snowflake"),
    ("away_heat", "Away heating", 50, 75, 0.5, UnitOfTemperature.FAHRENHEIT, 64, "mdi:fire"),
    ("vacation_cool", "Vacation cooling", 65, 90, 0.5, UnitOfTemperature.FAHRENHEIT, 80, "mdi:airplane"),
    ("vacation_heat", "Vacation heating", 50, 75, 0.5, UnitOfTemperature.FAHRENHEIT, 60, "mdi:airplane"),
    ("bedroom_target", "Bedroom sleep target", 60, 80, 0.5, UnitOfTemperature.FAHRENHEIT, 67, "mdi:bed"),
    ("bedroom_tolerance", "Bedroom temp tolerance", 0.5, 5, 0.5, UnitOfTemperature.FAHRENHEIT, 1.5, "mdi:plus-minus"),
    ("max_lead_minutes", "Max arrival lead", 30, 120, 5, UnitOfTime.MINUTES, 60, "mdi:timer-stop"),
    ("occupancy_stale_minutes", "Occupancy stale after", 5, 120, 5, UnitOfTime.MINUTES, 30, "mdi:motion-sensor-off"),
    ("precool_start_temp", "Precondition start temp", 40, 100, 0.5, UnitOfTemperature.FAHRENHEIT, 78, "mdi:thermometer"),
    ("min_runtime_minutes", "HA write gate (min)", 3, 30, 1, UnitOfTime.MINUTES, 5, "mdi:timer-sand"),
    ("last_pulldown_minutes", "Last pull-down minutes", 0, 180, 1, UnitOfTime.MINUTES, 0, "mdi:timer"),
    ("cool_rate", "Cool rate", 0.01, 0.5, 0.001, "°F/min", 0.1, "mdi:speedometer"),
    ("heat_rate", "Heat rate", 0.01, 0.5, 0.001, "°F/min", 0.1, "mdi:speedometer"),
    ("drift_up", "Drift up (idle)", 0, 1, 0.001, "°F/min", 0.02, "mdi:thermometer-chevron-up"),
    ("drift_down", "Drift down (idle)", 0, 1, 0.001, "°F/min", 0.02, "mdi:thermometer-chevron-down"),
    ("session_cool_min", "Session cool minutes", 0, 180, 1, UnitOfTime.MINUTES, 0, "mdi:snowflake"),
    ("session_heat_min", "Session heat minutes", 0, 180, 1, UnitOfTime.MINUTES, 0, "mdi:fire"),
    ("last_cool_min", "Last cool minutes", 0, 180, 1, UnitOfTime.MINUTES, 0, "mdi:snowflake"),
    ("last_heat_min", "Last heat minutes", 0, 180, 1, UnitOfTime.MINUTES, 0, "mdi:fire"),
    ("fan_hours", "Fan hours", 0, 4, 1, UnitOfTime.HOURS, 0, "mdi:timer-outline"),
    ("fan_minutes", "Fan minutes", 0, 55, 5, UnitOfTime.MINUTES, 15, "mdi:timer-outline"),
    ("sleep_fan_minutes", "Sleep fan minutes", 0, 55, 5, UnitOfTime.MINUTES, 15, "mdi:weather-night"),
    ("wfh_fan_minutes", "WFH fan minutes", 0, 55, 5, UnitOfTime.MINUTES, 15, "mdi:briefcase"),
    ("alert_low", "Alert low temp", 50, 75, 0.5, UnitOfTemperature.FAHRENHEIT, 65, "mdi:thermometer-low"),
    ("alert_high", "Alert high temp", 70, 95, 0.5, UnitOfTemperature.FAHRENHEIT, 78, "mdi:thermometer-high"),
    ("emergency_below", "Emergency heat below", 0, 50, 1, UnitOfTemperature.FAHRENHEIT, 35, "mdi:snowflake-thermometer"),
)

SELECTS = (
    ("season", "Season", "mdi:sun-snowflake", ("Auto", "Cool only", "Heat only"), "Auto"),
    ("override", "Manual mode", "mdi:target", ("Auto", "Home", "Away", "Sleep"), "Auto"),
    ("wfh_bedroom", "WFH sensor", "mdi:desk", ("Bedroom 1", "Bedroom 2", "Office", "Average"), "Bedroom 1"),
    ("sleep_bedroom", "Bedroom sleep sensor", "mdi:bed", ("Bedroom average",), "Bedroom average"),
    (
        "simulation_mode",
        "What-if mode",
        "mdi:flask-outline",
        (
            "Normal",
            "Home",
            "WFH",
            "Sleep",
            "Late Sleep",
            "Away",
            "Precool",
            "Preheat",
            "Vacation",
            "Keep Home",
            "Hold",
        ),
        "Normal",
    ),
)

TEXTS = (
    ("last_sent_mode", "Last sent mode"),
    ("last_sent_season", "Last sent season"),
    ("hold_detail", "Hold detail"),
)

DATETIMES = (
    ("away_started", "Away started"),
    ("manual_hold_until", "Manual hold until"),
    ("manual_mode_until", "Manual mode until"),
    ("last_command", "Last HVAC command"),
    ("precondition_started", "Precondition started"),
)

TIMES = (
    ("typical_away_return", "Typical away return", 17, 0),
    ("sleep_ready", "Sleep ready by", 22, 30),
    ("work_end_time", "Weekday work end", 17, 0),
    ("saturday_end_time", "Saturday work end", 12, 0),
    ("sunday_end_time", "Sunday work end", 12, 0),
)

BUTTONS = (
    ("run_fan", "Run fan", "mdi:fan", "run_fan"),
    ("clear_fan", "Clear fan", "mdi:fan-off", "clear_fan"),
    ("apply_schedule", "Apply schedule", "mdi:calendar-refresh", "apply_schedule"),
    ("execute", "Send HVAC now", "mdi:send", "execute"),
    ("clear_manual_mode", "Clear manual mode", "mdi:restore", "clear_manual_mode"),
    ("start_hold", "Hold until next block", "mdi:hand-back-right", "start_hold"),
)

SEED_DOMAINS = {
    "switch": "input_boolean",
    "number": "input_number",
    "select": "input_select",
    "text": "input_text",
    "datetime": "input_datetime",
    "time": "input_datetime",
    "button": "input_button",
}


def seed_state(hass, platform: str, object_id: str):
    old = hass.states.get(f"{SEED_DOMAINS[platform]}.thermostat_ai_{object_id}")
    return None if old is None or old.state in ("unknown", "unavailable", "") else old
