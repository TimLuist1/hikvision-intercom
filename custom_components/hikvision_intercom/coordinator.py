"""Coordinator: the session with the door station, on its port 8000.

aiohikvision speaks the protocol of that port in Python, so Home Assistant talks to
the door station itself. This coordinator keeps the alarm channel open, forwards its
events to the entities via the dispatcher, and sends the commands.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from aiohikvision import BadCredentials, HikvisionClient, HikvisionError
from aiohikvision.device import Device
from aiohikvision.sdk.alarms import PortAlarm
from aiohikvision.services.intercom import Intercom
from aiohikvision.services.intercom.indoor import Indoor
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_SDK_PORT,
    CONF_USERNAME,
    DOMAIN,
    SIGNAL_CONNECTION,
    SIGNAL_EVENT,
)
from .events import describe, event_of

_LOGGER = logging.getLogger(__name__)

RECONNECT_MIN = 2
RECONNECT_MAX = 30

# Some firmwares send alarms of hours ago among the new ones. Those stamped earlier
# than this before the channel opened are left out: nobody is at the door anymore.
REPLAY_TOLERANCE = timedelta(seconds=5)


class IntercomCoordinator:
    """Owns the session with one intercom device."""

    device: Device
    """The door station, once async_start logged in."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.connected = False
        self._client = HikvisionClient(async_get_clientsession(hass))
        self._task: asyncio.Task | None = None

    # ---- lifecycle -------------------------------------------------------

    async def async_start(self) -> None:
        """Log in, and listen in the background; raises HikvisionError."""
        data = self.entry.data
        self.device = await self._client.connect(
            data[CONF_HOST],
            data[CONF_USERNAME],
            data[CONF_PASSWORD],
            port=data[CONF_SDK_PORT],
            sdk=True,
        )
        # Made here, not taken from the device: kits differ in which of the two their
        # capabilities show, and a command the device lacks raises by itself.
        self._intercom = Intercom(self.device.link, self.device.behaviours)
        self._call = Indoor(self.device.link)
        self._task = self.entry.async_create_background_task(
            self.hass, self._run(), name=f"{DOMAIN}_alarms_{self.entry.entry_id}"
        )

    async def async_stop(self) -> None:
        """Stop listening, and end the session on the device."""
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        await self._client.close()

    # ---- alarm channel ---------------------------------------------------

    async def _run(self) -> None:
        delay = RECONNECT_MIN
        while True:
            try:
                clock_ahead = await self._read_clock_ahead()
                async with self._intercom.alarms() as alarms:
                    opened = datetime.now(UTC)
                    self._set_connected(True)
                    delay = RECONNECT_MIN
                    async for alarm in alarms:
                        self._handle_alarm(alarm, opened, clock_ahead)
            except BadCredentials as err:
                # Trying again would lock the account on the device.
                _LOGGER.error(
                    "The door station refused the account (%s); reload the integration "
                    "once it is fixed",
                    err,
                )
                return
            except HikvisionError as err:
                _LOGGER.debug("Alarm channel error: %s", err)
            finally:
                self._set_connected(False)

            await asyncio.sleep(delay)
            delay = min(delay * 2, RECONNECT_MAX)

    async def _read_clock_ahead(self) -> timedelta | None:
        """Return how far the clock of the alarms is ahead of UTC; None when unknown.

        The alarms carry the device's local time without a zone, read as UTC.
        """
        clock = await self.device.system.clock()
        if clock is None or clock.local_time is None:
            return None
        return clock.local_time.replace(tzinfo=UTC) - datetime.now(UTC)

    @callback
    def _handle_alarm(
        self, alarm: PortAlarm, opened: datetime, clock_ahead: timedelta | None
    ) -> None:
        event = event_of(alarm)
        if event is None:
            _LOGGER.debug("Alarm without an entity: %s", describe(alarm))
            return
        if _is_replay(alarm, opened, clock_ahead):
            _LOGGER.debug("Alarm of before, left out: %s", describe(alarm))
            return
        _LOGGER.debug("Intercom event: %s, from %s", event, describe(alarm))
        async_dispatcher_send(
            self.hass, SIGNAL_EVENT.format(entry_id=self.entry.entry_id), event
        )

    @callback
    def _set_connected(self, state: bool) -> None:
        if state == self.connected:
            return
        self.connected = state
        async_dispatcher_send(
            self.hass, SIGNAL_CONNECTION.format(entry_id=self.entry.entry_id), state
        )

    # ---- commands: each raises HikvisionError when the device refuses ------

    async def async_unlock(self, door: int) -> None:
        """Pulse the relay of a door."""
        await self._intercom.open_door(door)

    async def async_answer(self) -> None:
        """Answer the call that rings."""
        await self._call.answer_call()

    async def async_reject(self) -> None:
        """Refuse the call that rings."""
        await self._call.reject_call()

    async def async_hangup(self) -> None:
        """End the call in progress."""
        await self._call.hang_up()

    async def async_reboot(self) -> None:
        """Restart the station."""
        await self.device.system.reboot()


def _is_replay(alarm: Any, opened: datetime, clock_ahead: timedelta | None) -> bool:
    """Tell whether an alarm happened before the channel opened, by the device's clock."""
    frame = getattr(alarm, "event", None)
    if frame is not None and frame.replayed:
        return True
    stamp = frame.device_time if frame is not None else getattr(alarm, "time", None)
    if stamp is None or clock_ahead is None:
        return False
    return stamp.replace(tzinfo=UTC) - clock_ahead < opened - REPLAY_TOLERANCE
