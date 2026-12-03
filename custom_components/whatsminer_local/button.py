"""Explicit suspend/resume commands; no guessed mining or sleep state."""
from homeassistant.components.button import ButtonEntity
from .const import CONF_CONTROL, DOMAIN
from .entity import WhatsminerEntity
from .mining import async_set_mining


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
        try:
            await async_set_mining(self.coordinator, self._mining_enabled)
        finally:
            self.async_write_ha_state()
