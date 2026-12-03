"""Persistent automatic-schedule toggle attached to the miner device."""
from homeassistant.components.switch import SwitchEntity

from .const import CONF_CONTROL, CONF_SCHEDULE, DOMAIN
from .entity import WhatsminerEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if coordinator.config.get(CONF_CONTROL):
        async_add_entities([WhatsminerAutomaticSchedule(coordinator)])


class WhatsminerAutomaticSchedule(WhatsminerEntity, SwitchEntity):
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, coordinator):
        super().__init__(coordinator, "automatic-schedule", "Automatic schedule")

    @property
    def available(self):
        return bool(self.coordinator.config.get(CONF_CONTROL))

    @property
    def is_on(self):
        return bool(self.coordinator.config.get(CONF_SCHEDULE, False))

    @property
    def extra_state_attributes(self):
        schedule = self.coordinator.scheduler
        return {"schedule_error": schedule.last_error if schedule else None}

    async def async_turn_on(self, **kwargs):
        self.coordinator.set_schedule_enabled(True)

    async def async_turn_off(self, **kwargs):
        self.coordinator.set_schedule_enabled(False)
