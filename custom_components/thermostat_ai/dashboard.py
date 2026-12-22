"""Dashboard setup is intentionally disabled.

Thermostat AI ships no dashboard: the integration's helpers, sensors and
services are fully usable from the default UI, Devices & Services, and
automations. Building a bundled dashboard would hardcode room names, card
plugins and unrelated devices, which does not generalize across installs.
See README.md ("Bring your own dashboard") for the recommended layout.
"""

import logging

_LOGGER = logging.getLogger(__name__)


async def async_setup_dashboard(hass) -> None:
    return None
