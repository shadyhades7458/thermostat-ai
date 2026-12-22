DOMAIN = "thermostat_ai"
PLATFORMS = [
    "switch",
    "number",
    "select",
    "text",
    "datetime",
    "time",
    "button",
    "sensor",
    "binary_sensor",
]

CONF_CLIMATE = "climate_entity"
CONF_TRACKER = "tracker_entity"
CONF_OCCUPANCY = "occupancy_entity"
CONF_BEDROOM_1 = "bedroom_1_temp"
CONF_BEDROOM_2 = "bedroom_2_temp"
CONF_BEDROOM_1_HUM = "bedroom_1_humidity"
CONF_BEDROOM_2_HUM = "bedroom_2_humidity"
CONF_BEDROOM_1_NAME = "bedroom_1_name"
CONF_BEDROOM_1_ROOM = "bedroom_1_room"
CONF_BEDROOM_2_NAME = "bedroom_2_name"
CONF_BEDROOM_2_ROOM = "bedroom_2_room"
CONF_OFFICE = "office_temp"
CONF_OFFICE_HUM = "office_humidity"
CONF_OFFICE_NAME = "office_name"
CONF_OFFICE_ROOM = "office_room"
CONF_LIVING_TEMP = "living_temp"
CONF_LIVING_HUM = "living_humidity"
CONF_OUTDOOR = "outdoor_temp"
CONF_SCHEDULE = "schedule_entity"
CONF_NOTIFY = "notify_entity"
CONF_NOTIFY_FALLBACK = "notify_fallback"
CONF_WEATHER = "weather_entity"
CONF_VACATION = "vacation_entity"
CONF_VACATION_START = "vacation_start_entity"
CONF_VACATION_END = "vacation_end_entity"
CONF_AUX = "aux_switch"

DEFAULTS = {
    CONF_CLIMATE: "climate.living_room_ecobee_thermostat",
    CONF_TRACKER: "",
    CONF_OCCUPANCY: "",
    CONF_BEDROOM_1: "",
    CONF_BEDROOM_2: "",
    CONF_BEDROOM_1_HUM: "",
    CONF_BEDROOM_2_HUM: "",
    CONF_BEDROOM_1_NAME: "Sensor 1",
    CONF_BEDROOM_1_ROOM: "Bedroom",
    CONF_BEDROOM_2_NAME: "Sensor 2",
    CONF_BEDROOM_2_ROOM: "Bedroom",
    CONF_OFFICE: "",
    CONF_OFFICE_HUM: "",
    CONF_OFFICE_NAME: "Office",
    CONF_OFFICE_ROOM: "Office",
    CONF_LIVING_TEMP: "sensor.living_room_ecobee_thermostat_current_temperature",
    CONF_LIVING_HUM: "sensor.living_room_ecobee_thermostat_current_humidity",
    CONF_OUTDOOR: "",
    CONF_SCHEDULE: "schedule.thermostat_ai",
    CONF_NOTIFY: "notification_feed.add",
    CONF_NOTIFY_FALLBACK: "",
    CONF_WEATHER: "weather.forecast_home",
    CONF_VACATION: "input_boolean.vacation",
    CONF_VACATION_START: "input_datetime.vacation_start",
    CONF_VACATION_END: "input_datetime.vacation_end",
    CONF_AUX: "switch.living_room_thermostat_ecobeecloud_auxiliary_heat_only",
}

AWAY_GRACE_S = 7200
AWAY_GRACE_WEEKDAY_S = 3600
OCC_STALE_S = 1800
PRE_LEAD_CAP_M = 60
BEDROOM_CLAMP = 3.0
DUMMY_COOL = 90.0
DUMMY_HEAT = 50.0

H_SIM = "input_boolean.thermostat_ai_hvac_simulation"
H_WHATIF = "input_boolean.thermostat_ai_simulation"
H_WHATIF_MODE = "input_select.thermostat_ai_simulation_mode"
H_EXEC = "input_boolean.thermostat_ai_hvac_execution_enabled"
H_INTERNAL = "input_boolean.thermostat_ai_internal_write"
H_HOLD_UNTIL = "input_datetime.thermostat_ai_manual_hold_until"
H_LAST_CMD = "input_datetime.thermostat_ai_last_command"
H_LAST_MODE = "input_text.thermostat_ai_last_sent_mode"
H_LAST_SEASON = "input_text.thermostat_ai_last_sent_season"
H_MIN_RUNTIME = "input_number.thermostat_ai_min_runtime_minutes"
H_SEASON = "input_select.thermostat_ai_season"
H_OVERRIDE = "input_select.thermostat_ai_override"
H_FAN_MINUTES = "input_number.thermostat_ai_fan_minutes"
H_FAN_HOURS = "input_number.thermostat_ai_fan_hours"
H_ALERT_LOW = "input_number.thermostat_ai_alert_low"
H_ALERT_HIGH = "input_number.thermostat_ai_alert_high"
FAN_TASK = f"{DOMAIN}_fan_task"
H_LEARN = "input_boolean.thermostat_ai_learn_this_away"
H_ARRIVAL = "input_boolean.thermostat_ai_arrival_prediction"
H_SKIP_PREP = "input_boolean.thermostat_ai_skip_arrival_prep"
H_VACATION = "input_boolean.vacation"
H_GUEST = "input_boolean.thermostat_ai_guest_home"
H_KEEP_HOME = "input_boolean.thermostat_ai_home_comfort_lock"
H_HOME_COOL = "input_number.thermostat_ai_home_cool"
H_HOME_HEAT = "input_number.thermostat_ai_home_heat"
H_COOL_RATE = "input_number.thermostat_ai_cool_rate"
H_HEAT_RATE = "input_number.thermostat_ai_heat_rate"
H_DRIFT_UP = "input_number.thermostat_ai_drift_up"
H_DRIFT_DOWN = "input_number.thermostat_ai_drift_down"
H_RETURN = "input_datetime.thermostat_ai_typical_away_return"
H_AWAY_STARTED = "input_datetime.thermostat_ai_away_started"
H_PRE_STARTED = "input_datetime.thermostat_ai_precondition_started"
H_START_TEMP = "input_number.thermostat_ai_precool_start_temp"
H_SESS_COOL = "input_number.thermostat_ai_session_cool_min"
H_SESS_HEAT = "input_number.thermostat_ai_session_heat_min"
H_LAST_COOL = "input_number.thermostat_ai_last_cool_min"
H_LAST_HEAT = "input_number.thermostat_ai_last_heat_min"
H_LAST_PULL = "input_number.thermostat_ai_last_pulldown_minutes"
H_ENABLED = "input_boolean.thermostat_ai_enabled"
H_FAN_OPT = "input_boolean.thermostat_ai_fan_optimization"
H_WFH_FAN = "input_boolean.thermostat_ai_wfh_fan"
H_SLEEP_FAN_MINUTES = "input_number.thermostat_ai_sleep_fan_minutes"
H_WFH_FAN_MINUTES = "input_number.thermostat_ai_wfh_fan_minutes"
H_STAY_HOME = "input_boolean.thermostat_ai_stay_home_this_trip"
H_STAY_AWAY = "input_boolean.thermostat_ai_stay_away_tonight"
H_WFH = "input_boolean.thermostat_ai_wfh"
H_EMERGENCY = "input_boolean.thermostat_ai_emergency_heat"
H_MODE_UNTIL = "input_datetime.thermostat_ai_manual_mode_until"
H_WORK_END = "input_datetime.thermostat_ai_work_end_time"
H_SAT_END = "input_datetime.thermostat_ai_saturday_end_time"
H_SUN_END = "input_datetime.thermostat_ai_sunday_end_time"
LEARN_TS = f"{DOMAIN}_away_started"
