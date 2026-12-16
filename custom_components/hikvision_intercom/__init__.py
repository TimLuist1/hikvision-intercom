"""The Hikvision Intercom (2-Wire) integration."""

from __future__ import annotations

from aiohikvision import BadCredentials, HikvisionError
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady

from .coordinator import IntercomCoordinator

PLATFORMS: list[Platform] = [
    Platform.CAMERA,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.LOCK,
]

type HikvisionConfigEntry = ConfigEntry[IntercomCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: HikvisionConfigEntry) -> bool:
    """Set up Hikvision Intercom from a config entry."""
    coordinator = IntercomCoordinator(hass, entry)
    try:
        await coordinator.async_start()
    except BadCredentials as err:
        # Not retried: a few refused logins lock the account on the device.
        raise ConfigEntryError("The door station refused the account") from err
    except HikvisionError as err:
        raise ConfigEntryNotReady(f"The door station does not answer: {err}") from err
    entry.runtime_data = coordinator

    async def _async_log_out(_event: Event) -> None:
        """End the session, which the device would otherwise keep for a while."""
        await coordinator.async_stop()

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_log_out)
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HikvisionConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_stop()
    return unload_ok


async def _async_update_listener(
    hass: HomeAssistant, entry: HikvisionConfigEntry
) -> None:
    """Reload the entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
