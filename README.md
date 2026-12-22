# Thermostat AI

A Home Assistant custom integration that turns a thermostat into a self-managing one: it decides Home / Away / Sleep / WFH / Vacation / Preheat / Precool from presence, a week schedule, learned equipment capacity and drift, bedroom sensors, and weather — then drives the thermostat so the house is right when you get home and not burning energy when you're gone.

**Version 1.0.0** · Works with any Home Assistant thermostat entity (designed and tested with Ecobee) · Local control, no cloud dependency beyond your existing thermostat integration.

---

## What it does

- **Modes on its own.** Home, WFH, Sleep, Away, Vacation, Preheat, Precool and Hold are chosen by the integration from presence and your schedule. You can always force any of them with a helper switch or the Manual Mode select.
- **Preheats / precools before you get home.** It learns how fast your house heats and cools, how much the temperature drifts when the equipment is off, and when you usually come home — then starts conditioning the house early enough to be comfortable at your arrival. If you start driving home, its phone-ETA logic takes over from the clock.
- **Learns your real equipment.** A built-in sampler measures the actual °F/minute your heat pump or AC moves the house while it runs, and the passive drift when it doesn't. Learning refines itself continuously; a reset service exists for moves or new equipment.
- **Watches the bedrooms.** With bedroom sensors configured, it folds their average into the target so the bedrooms are comfortable, not just the thermostat's room.
- **Asks before assuming.** Prompts to your phone (with action buttons): "Keep Home instead of Away?", "Stay on Away tonight?", "Occupancy still on — someone there?", "Heat isn't keeping up — turn on emergency heat?", "About to preheat for your usual return — skip if you're not heading home?" Ignore a prompt and the sensible default happens; answer it and it adjusts.
- **Safety rails.** Execution switch + simulation mode make every write opt-in and testable; a minimum-runtime gate protects the compressor; low/high house-temperature alerts; emergency-heat assist with an auto-off once the house is at target.

## Install

1. Copy `custom_components/thermostat_ai/` into your Home Assistant `config/custom_components/` folder.
2. Restart Home Assistant fully.
3. Settings → Devices & services → Add integration → **Thermostat AI**.

## Configure (all through the UI — no YAML)

The setup dialog asks for:

| Field | Meaning |
|---|---|
| Thermostat | The climate entity to control (e.g. your Ecobee) |
| Living temperature / humidity | The thermostat's own room sensors |
| Phone tracker | A `device_tracker` (phone) used for presence, away detection and arrival ETA. Multiple trackers can be added later — anyone home counts. |
| Occupancy | A motion/occupancy binary sensor (e.g. the Ecobee's). Counts as "someone home" for a configurable freshness window. Multiple can be added. |
| Week schedule | A HA `schedule.*` entity with presets Home / WFH / Sleep / Away per time block |
| Notify | Where house events go (a `notify.*` phone target and/or a feed). A fallback target is supported. |
| Weather / outdoor temperature | Used for eco coasting, lead-time scaling and emergency-heat gating |
| Vacation helpers | A boolean + start/end datetimes for house vacations |
| Bedroom / office sensors | Named temperature (+ optional humidity) sensors, tagged with their room. Bedroom-tagged sensors feed the bedroom average; all feed the house average. |
| Aux heat switch | Optional — the thermostat's "Auxiliary heat" switch, for emergency-heat assist |

After setup, **Configure** on the integration opens a menu: add/remove trackers, occupancy, sensors and humidity, set office days (in-office → Away blocks), pick the aux switch, or edit the base entities. Everything else lives on the Thermostat AI **device page** as regular helpers.

## The helpers (your preferences — all UI-editable)

**Comfort targets** (`Home cooling/heating`, `WFH …`, `Sleep …`, `Away …`, `Vacation …`): per-mode °F targets the AI drives toward.

**Season** (`Auto / Cool only / Heat only`): what the equipment is allowed to do this season. Internally the AI always writes a heat/cool *pair* and pins the unused side out of reach (Heat only → cool pinned at 90°F), so it never has to switch the thermostat's mode. Your thermostat will rest in its native Auto/band state showing the AI's pair — that is expected and is what makes control stable. See *Why the wall shows Auto* below.

**Presence & behavior:** `Occupancy stale after` (min), `Max arrival lead` (min cap on preheat/precool lead), `Arrival prediction` (enable ETA+clock preheating), `Skip arrival preheat/cool` (briefly auto-set when you dismiss the preheat prompt), `Home comfort lock` (hold Home targets), `Force WFH`, `Guest home` (continuous someone-home; auto-clears when you're back), `Stay home this trip` / `Stay away tonight`, `WFH detection`, `Emergency heat`.

**Learning:** `Heat rate` / `Cool rate` (learned °F/min), `Drift up/down` (passive drift), `Typical away return` (learned arrival time; only work-shaped trips update it — left 6–10 AM, returned 4–7 PM, ≥3h away), `Session/Last cool/heat minutes`, `Last pull-down minutes`.

**Comfort details:** `Bedroom temperature control` + `Bedroom sleep target`/`temp tolerance`, `Sleep ready` (when the bed should be cool by — drives eco's cooling-for-bed logic), `Fan optimization` + sleep/WFH fan minutes, `Eco` (coast when outdoor air can do the work).

**Safety:** `Alert low/high temp`, `HA Write Gate` (min minutes between writes while equipment runs), `Emergency heat below` (outdoor °F gating), `HVAC Execution Enabled`, `HVAC command simulation`, `What-if` + `What-if mode` (test any mode's targets without writing), `AI internal write` (diagnostic — on during its own writes).

## Services

- `thermostat_ai.execute` (`force: true` to ignore gates) — send current targets
- `thermostat_ai.apply_schedule` / `clear_hold` / `start_hold` / `clear_manual_mode`
- `thermostat_ai.run_fan` (`minutes`) / `clear_fan`
- `thermostat_ai.mark_away` / `thermostat_ai.learn_arrival` — usually automatic
- `thermostat_ai.reset_learning` — wipe learned rates/return time (move or new equipment)

## Notifications & prompts

Configure a phone notify target and you'll get actionable prompts; every prompt's *ignore* is a safe default:

| Prompt | Ignore means | Buttons |
|---|---|---|
| "Keep Home instead of Away?" (~30 min after leaving) | away setback proceeds | Keep Home / Allow Away |
| "Stay on Away tonight?" (bedtime while away) | Sleep applies | Stay Away / Use Sleep |
| "Occupancy still on — someone there?" | 30-min freshness window applies | Guest Home on / Ignore (reminder repeats once if the house falls to Away again) |
| "About to preheat for your usual return…" (~15 min before) | preheat proceeds | Skip for now / Preheat now |
| "Heat isn't warming the house" (20 min, ≤ threshold outside) | nothing (re-prompts in 3 h) | Emergency heat on / Ignore |

All events are also logged to the logbook and (if configured) the notification feed.

## Why the wall shows Auto (design note)

Most thermostats accept mode switches, but on Ecobee every HVAC **mode switch reloads the program setpoints** (confirmed by Ecobee as non-customizable) — a script that re-asserts Heat mode after every setpoint write ends up resetting its own targets, looping until the thermostat wedges. Thermostat AI therefore **never calls set_hvac_mode**. It writes a heat/cool pair in the thermostat's native Auto state, with the unused side pinned out of reach per Season (90°F cool in Heat only, 50°F heat in Cool only). Same single-sided behavior, zero mode switching, nothing to fight.

## Behavior reference

- **Someone home** = any phone tracker home, or occupancy fresh (on within the stale window), or Guest home, or "unknown" phone state (fails safe), else Away after a grace period (1 h weekdays, 2 h otherwise).
- **Preheat/Precool lead** = gap to target ÷ learned net rate (rate − drift, floored at half rate), scaled by outdoor temperature (0.6–1.6×), clamped 15…`Max arrival lead` minutes. Starts when your phone's ETA (from consecutive GPS fixes, closing ≥3 mph or within 0.75 mi) fits the lead; otherwise the learned typical-return clock minus lead, only when you're away and outside the comfort band.
- **Trip learning** updates the return clock only for work-shaped trips; rates/drift update continuously from the sampler, weighted by sample size.
- **Occupancy freshness** survives restarts (last on-stamp is persisted), so a reboot isn't a new "detection".
- **Weekday trips under 2 h** don't train the return clock.

## Bring your own dashboard

The integration ships no dashboard. Everything it provides — helpers, sensors, buttons and services — is fully usable from the default UI, and a few minutes with any dashboard editor gives you a cleaner result than a bundled one that hardcodes room names and card plugins. A reasonable minimal card set:

- A climate card for your thermostat entity
- Markdown/Entities cards for `sensor.thermostat_ai_current_mode`, `…_hvac_command_summary` (shows mode, targets, outdoor, ETA), `…_hvac_execution_status`, `…_emergency_status`
- The mode selects you care about (`Season`, `Manual mode`, `What-if mode`) and the switches (`Eco`, `Bedroom temperature control`, `Arrival prediction`, `HVAC Execution Enabled`)
- The learning numbers (`Heat/Cool rate`, `Drift up/down`, `Typical away return`) on a diagnostics view

## Safety summary

- `HVAC Execution Enabled` **off**, or `HVAC command simulation` **on**, means nothing is written to the thermostat. `What-if` is display-only.
- The AI respects wall/manual holds (your setpoint wins until the next schedule block) and records them.
- Compressor protection: min-runtime gate plus a write tolerance (±0.6°F) so it never rewrites pointlessly.

## Troubleshooting

- **Nothing writes** — check `HVAC Execution Enabled` is on and `HVAC command simulation` is off (`sensor.thermostat_ai_hvac_execution_status` should read *Ready*).
- **House not conditioning** — read `sensor.thermostat_ai_hvac_command_summary`: it shows mode, targets, outdoor temp and ETA. If the thermostat's band differs, the AI will correct on its next tick.
- **Preheat never starts** — confirm `Arrival prediction` is on, you're marked Away, the house is outside the comfort band, and (for the clock path) you've had qualifying work trips; the ETA path needs a moving phone.
- **Wrong typical return** — it only learns from 6 AM–10 AM departures returning 4–7 PM. Delete nothing; it recenters on the next qualifying commute. Reset with the `reset_learning` service if it's far off.
- **Thermostat stuck / wrong band** — power-cycle the thermostat at its breaker. The AI re-writes its pair on the next tick.

## Credits & versioning

Version **1.0.0**. Changelog highlights: 0.9.8 notification feed; 0.9.96 measured lead math, sampler rework (per-run capacity anchors, 45-min idle drift windows), ETA from phone GPS fixes; 1.0.0 pair-writes (no mode switching), phone-only trip learning with work-window filtering, arrival check-in prompt, guest-occupancy reminder with capped re-ask, emergency-heat stall prompt with auto-off, bedroom-adjustment slew damping, restore-state for the mode sensor, no bundled dashboard.
