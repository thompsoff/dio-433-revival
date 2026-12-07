"""Heating modules: ON and OFF each select a mode (pilot wire)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import callback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import CONF_MODE_OFF, CONF_MODE_ON, TYPE_HEATER
from .entity import SelfLearningEntity, async_add_devices
from .protocol import Frame


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_devices(
        entry,
        async_add_entities,
        {TYPE_HEATER},
        lambda hub, subentry: [SelfLearningHeater(hub, subentry)],
    )


class SelfLearningHeater(SelfLearningEntity, SelectEntity, RestoreEntity):
    """Two-mode heater control."""

    _attr_translation_key = "heating_mode"

    def __init__(self, hub, subentry) -> None:
        super().__init__(hub, subentry)
        self._modes = {True: self.data[CONF_MODE_ON], False: self.data[CONF_MODE_OFF]}
        self._attr_options = list(self._modes.values())
        self._attr_current_option = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) and last.state in self.options:
            self._attr_current_option = last.state

    @callback
    def async_handle_frame(self, frame: Frame) -> None:
        if frame.on is not None:
            self._attr_current_option = self._modes[frame.on]
            self.async_write_ha_state()

    async def async_select_option(self, option: str) -> None:
        await self.async_send(on=option == self._modes[True])
        self._attr_current_option = option
        self.async_write_ha_state()
