"""Two daily local-time pause windows, driven by HA timers, not chip polling."""
from homeassistant.components import persistent_notification
from homeassistant.const import EVENT_CORE_CONFIG_UPDATE
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from .const import CONF_CONTROL, CONF_SCHEDULE, DEFAULT_PAUSES, PAUSE_KEYS
from .mining import async_set_mining


def pause_times(config):
    values = tuple(config.get(key, default) for key, default in zip(PAUSE_KEYS, DEFAULT_PAUSES))
    times = tuple(dt_util.parse_time(value) if isinstance(value, str) else None for value in values)
    if (any(value is None or value.tzinfo is not None for value in times)
            or times[0] == times[1] or times[2] == times[3]):
        raise ValueError("Each daily pause must have valid, different start and end times")
    return times


def in_pause(now, times):
    current = now.time().replace(tzinfo=None)
    return any((start <= current < end if start < end else current >= start or current < end)
               for start, end in (times[:2], times[2:]))


class MiningSchedule:
    def __init__(self, coordinator):
        self.coordinator = coordinator
        self.hass = coordinator.hass
        self._unsubs = []
        self._generation = 0
        self._last_target = None
        self._active = False
        self.last_error = None
        self._task = None
        self._times = ()

    @callback
    def stop(self):
        self._active = False
        self._generation += 1
        for cancel in self._unsubs:
            cancel()
        self._unsubs.clear()

    @callback
    def configure(self):
        self.stop()
        self._last_target = None
        config = self.coordinator.config
        if not (config.get(CONF_CONTROL) and config.get(CONF_SCHEDULE)):
            return
        try:
            self._times = pause_times(config)
        except ValueError as err:
            self.last_error = str(err)
            return
        self._active = True
        generation = self._generation

        @callback
        def request(_):
            self.request(generation)

        # HA owns timezone/DST conversion and cancellation of these local-time timers.
        for at in set(self._times):
            self._unsubs.append(async_track_time_change(
                self.hass, request, hour=at.hour, minute=at.minute, second=at.second))

        @callback
        def timezone_changed(event):
            if "time_zone" in event.data:
                self.configure()

        self._unsubs.append(self.hass.bus.async_listen(EVENT_CORE_CONFIG_UPDATE, timezone_changed))
        self._unsubs.append(async_at_started(self.hass, request))

    @callback
    def request(self, generation=None):
        if generation is None:
            generation = self._generation
        if not self._active or generation != self._generation:
            return
        self._task = self.coordinator.entry.async_create_background_task(
            self.hass, self.async_apply(generation), "WhatsMiner daily schedule")

    async def async_apply(self, generation):
        target = not in_pause(dt_util.now(), self._times)

        def guard():
            # Recheck after the shared command lock: a manual command may have
            # disabled/reconfigured the scheduler while this task was waiting.
            if (not self._active or generation != self._generation or target == self._last_target
                    or target != (not in_pause(dt_util.now(), self._times))):
                return False
            # Remember attempted state, including failures: no retry on telemetry
            # polling or overlapping window boundaries with the same target.
            self._last_target = target
            return True

        notification_id = f"whatsminer_schedule_{self.coordinator.entry.entry_id}"
        try:
            applied = await async_set_mining(self.coordinator, target, source="schedule", guard=guard)
        except HomeAssistantError as err:
            self.last_error = str(err)
            persistent_notification.async_create(
                self.hass, f"Scheduled {'resume' if target else 'suspend'} could not be acknowledged. "
                "Check actual miner power/hash and command diagnostics. No command was retried.",
                "WhatsMiner schedule needs attention", notification_id)
        else:
            if applied:
                self.last_error = None
                persistent_notification.async_dismiss(self.hass, notification_id)
        self.coordinator.async_update_listeners()
