"""Explicit suspend/resume commands; no guessed mining or sleep state."""
from homeassistant.components.button import ButtonEntity
from homeassistant.const import CONF_PASSWORD
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .api import APIError, CommandTransportError, WhatsminerError
from .const import CONF_ACCOUNT, CONF_CONTROL, DOMAIN
from .entity import WhatsminerEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if coordinator.config.get(CONF_CONTROL):
        async_add_entities([WhatsminerMining(coordinator, False), WhatsminerMining(coordinator, True)])


class WhatsminerMining(WhatsminerEntity, ButtonEntity):
    """A button acknowledgement is not proof of actual power consumption."""

    _unrecorded_attributes = frozenset({"last_command"})

    def __init__(self, coordinator, enabled):
        super().__init__(coordinator, "resume-mining" if enabled else "suspend-mining",
                         "Resume mining" if enabled else "Suspend mining")
        self._mining_enabled = enabled
        self._attr_icon = "mdi:play" if enabled else "mdi:power-sleep"

    @property
    def available(self):
        # A stopped btminer may not return a summary. Keep explicit resume/stop
        # accessible; the authenticated command still probes the controller first.
        return bool(self.coordinator.config.get(CONF_CONTROL))

    @property
    def extra_state_attributes(self):
        return {"last_command": self.coordinator.last_mining_command}

    async def async_press(self):
        coordinator = self.coordinator
        config = coordinator.config
        async with coordinator.command_lock:
            if not self.available:
                raise HomeAssistantError("Mining control is disabled")
            command = {"operation": "start" if self._mining_enabled else "stop",
                       "requested_at": dt_util.utcnow().isoformat(), "status": "sending"}
            coordinator.last_mining_command = command
            try:
                await coordinator.client.set_mining(self._mining_enabled, config[CONF_ACCOUNT], config[CONF_PASSWORD])
            except APIError as err:
                command.update(status="rejected", api_code=err.code, reason=err.reason)
                self.async_write_ha_state()
                explanation = f" Miner reported: {err.reason}." if err.reason else ""
                raise HomeAssistantError(
                    f"Mining {command['operation']} command rejected: code {err.code}."
                    + explanation + " Check API Write and the selected API account/password.") from err
            except WhatsminerError as err:
                stage = err.stage if isinstance(err, CommandTransportError) else "write"
                command.update(status="not_sent" if stage == "authentication" else "unknown",
                               transport_stage=stage, reason=str(err))
                self.async_write_ha_state()
                if stage != "authentication":
                    await coordinator.async_request_refresh()  # GET only, never repeat an ambiguous write.
                raise HomeAssistantError(
                    f"Mining command {'was not sent' if stage == 'authentication' else 'has no confirmed acknowledgement'}. "
                    "Check measured power and current hash rate before retrying. The command was not retried.") from err
            command.update(status="accepted")
            self.async_write_ha_state()
            await coordinator.async_request_refresh()
