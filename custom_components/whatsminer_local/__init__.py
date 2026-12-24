"""Local WhatsMiner API 3.x integration."""
from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration
from homeassistant.setup import async_when_setup

from .const import CARD_URL, DOMAIN, LEGACY_WEB_OPTIONS, CONF_CONTROL, SCHEDULE_KEYS
from .coordinator import WhatsminerCoordinator
from .schedule import MiningSchedule

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SELECT, Platform.BUTTON, Platform.SWITCH]


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Remove obsolete web endpoint/auth options without issuing device commands."""
    if entry.version != 1:
        return False
    if entry.minor_version < 2:
        hass.config_entries.async_update_entry(
            entry, minor_version=2,
            data={k: v for k, v in entry.data.items() if k not in LEGACY_WEB_OPTIONS},
            options={k: v for k, v in entry.options.items() if k not in LEGACY_WEB_OPTIONS},
        )
    return True


async def _register_heatmap(hass: HomeAssistant, _component: str) -> None:
    """Load the module once per HA startup, independent of miner count."""
    from homeassistant.components.frontend import add_extra_js_url

    # Keep the HTTP route stable but give each installed version a new module URL.
    integration = await async_get_integration(hass, DOMAIN)
    version = integration.version
    add_extra_js_url(hass, f"{CARD_URL}?v={version}" if version else CARD_URL)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    await hass.http.async_register_static_paths([
        StaticPathConfig(CARD_URL, str(Path(__file__).parent / "www" / "ha-whatsminer-heatmap-card.js"), False)
    ])
    async_when_setup(hass, "frontend", _register_heatmap)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = WhatsminerCoordinator(hass, entry)
    try:
        if coordinator.config.get(CONF_CONTROL):
            # Keep saved control entries loadable while asleep/offline so a
            # manual or explicitly enabled scheduled resume can reach the API.
            await coordinator.async_refresh()
        else:
            await coordinator.async_config_entry_first_refresh()
    except BaseException:
        if coordinator.web_client is not None:
            await coordinator.web_client.async_close()
        raise
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    coordinator.scheduler = MiningSchedule(coordinator)
    entry.async_on_unload(coordinator.scheduler.stop)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    coordinator.scheduler.configure()
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    updated = {**entry.data, **entry.options}
    if coordinator is not None:
        changed = {key for key in updated.keys() | coordinator.config.keys()
                   if updated.get(key) != coordinator.config.get(key)}
        if changed <= SCHEDULE_KEYS:
            if changed:
                coordinator.config = updated
                coordinator.scheduler.configure()
                coordinator.async_update_listeners()
            return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        coordinator = hass.data[DOMAIN].pop(entry.entry_id)
        coordinator.scheduler.stop()
        if coordinator.web_client is not None:
            await coordinator.web_client.async_close()
        return True
    return False
