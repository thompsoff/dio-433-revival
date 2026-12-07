"""Pairing and unpairing buttons on every controllable device."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory

from .const import (
    CONF_TYPE,
    CONF_VIRTUAL,
    DEVICE_TYPES,
    PAIRING_REPEATS,
    RECEIVE_ONLY_TYPES,
    TYPE_GROUP,
)
from .entity import SelfLearningEntity, async_add_devices


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_devices(
        entry,
        async_add_entities,
        set(DEVICE_TYPES) - RECEIVE_ONLY_TYPES - {TYPE_GROUP},
        lambda hub, subentry: [
            PairingButton(hub, subentry, "pair", True),
            PairingButton(hub, subentry, "unpair", False),
        ],
    )


class PairingButton(SelfLearningEntity, ButtonEntity):
    """Send the code while the receiver is in learning mode.

    Outside learning mode this simply switches the device, so the buttons are
    disabled by default for devices that already have a physical remote.
    """

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, hub, subentry, key: str, on: bool) -> None:
        super().__init__(hub, subentry, f"_{key}")
        self._attr_translation_key = key
        self._on = on
        self._attr_entity_registry_enabled_default = self.data.get(CONF_VIRTUAL, False)
        assert self.data[CONF_TYPE] not in RECEIVE_ONLY_TYPES

    async def async_press(self) -> None:
        await self.async_send(on=self._on, repeats=PAIRING_REPEATS)
