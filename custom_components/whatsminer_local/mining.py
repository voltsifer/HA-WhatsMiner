"""One serialized command path for manual buttons and the opt-in scheduler."""
import asyncio

from homeassistant.const import CONF_PASSWORD
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .api import APIError, CommandTransportError, WhatsminerError
from .const import CONF_ACCOUNT, CONF_CONTROL


async def async_set_mining(coordinator, enabled, *, source="manual", guard=None):
    async with coordinator.command_lock:
        if not coordinator.config.get(CONF_CONTROL):
            raise HomeAssistantError("Mining control is disabled")
        if guard is not None and not guard():
            return False
        if source == "manual":
            coordinator.set_schedule_enabled(False)
        command = {"operation": "start" if enabled else "stop", "source": source,
                   "requested_at": dt_util.utcnow().isoformat(), "status": "sending"}
        coordinator.last_mining_command = command
        config = coordinator.config
        try:
            await coordinator.client.set_mining(enabled, config[CONF_ACCOUNT], config[CONF_PASSWORD])
        except APIError as err:
            command.update(status="rejected", api_code=err.code, reason=err.reason)
            explanation = f" Miner reported: {err.reason}." if err.reason else ""
            raise HomeAssistantError(
                f"Mining {command['operation']} command rejected: code {err.code}."
                + explanation + " Check API Write and the selected API account/password.") from err
        except WhatsminerError as err:
            stage = err.stage if isinstance(err, CommandTransportError) else "write"
            command.update(status="not_sent" if stage == "authentication" else "unknown",
                           transport_stage=stage, reason=str(err))
            if stage != "authentication":
                await coordinator.async_request_refresh()  # GET only, never repeat an ambiguous write.
            raise HomeAssistantError(
                f"Mining command {'was not sent' if stage == 'authentication' else 'has no confirmed acknowledgement'}. "
                "Check measured power and current hash rate before retrying. The command was not retried.") from err
        except asyncio.CancelledError:
            command.update(status="unknown", reason="Command task cancelled; check actual miner state before retrying")
            raise
        command.update(status="accepted")
        await coordinator.async_request_refresh()
        return True
