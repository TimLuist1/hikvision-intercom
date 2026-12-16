"""Buttons: answer / reject / hang up a call, reboot the station."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from collections.abc import Awaitable, Callable

from aiohikvision import HikvisionError
from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import HikvisionConfigEntry
from .const import CONF_HOST
from .coordinator import IntercomCoordinator
from .entity import HikvisionIntercomEntity

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class IntercomButtonDescription(ButtonEntityDescription):
    """Describes an intercom button."""

    press_fn: Callable[[IntercomCoordinator], Awaitable[None]]


BUTTONS: tuple[IntercomButtonDescription, ...] = (
    IntercomButtonDescription(
        key="answer",
        translation_key="answer",
        icon="mdi:phone",
        press_fn=IntercomCoordinator.async_answer,
    ),
    IntercomButtonDescription(
        key="reject",
        translation_key="reject",
        icon="mdi:phone-hangup",
        press_fn=IntercomCoordinator.async_reject,
    ),
    IntercomButtonDescription(
        key="hangup",
        translation_key="hangup",
        icon="mdi:phone-off",
        press_fn=IntercomCoordinator.async_hangup,
    ),
    IntercomButtonDescription(
        key="reboot",
        translation_key="reboot",
        icon="mdi:restart",
        press_fn=IntercomCoordinator.async_reboot,
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HikvisionConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up call-control buttons."""
    coordinator = entry.runtime_data
    async_add_entities(IntercomButton(coordinator, desc) for desc in BUTTONS)


class IntercomButton(HikvisionIntercomEntity, ButtonEntity):
    """A call-control action."""

    entity_description: IntercomButtonDescription

    def __init__(
        self,
        coordinator: IntercomCoordinator,
        description: IntercomButtonDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        host = coordinator.entry.data[CONF_HOST]
        self._attr_unique_id = f"{host}_button_{description.key}"

    async def async_press(self) -> None:
        try:
            await self.entity_description.press_fn(self.coordinator)
        except HikvisionError as err:
            raise HomeAssistantError(
                f"command failed on the intercom: {err}"
            ) from err
