"""Plugs and whole-remote group commands."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.const import STATE_ON
from homeassistant.core import callback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import CONF_TYPE, TYPE_GROUP, TYPE_SWITCH
from .entity import SelfLearningEntity, async_add_devices
from .protocol import Frame


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_devices(
        entry,
        async_add_entities,
        {TYPE_SWITCH, TYPE_GROUP},
        lambda hub, subentry: [SelfLearningSwitch(hub, subentry)],
    )


class SelfLearningSwitch(SelfLearningEntity, SwitchEntity, RestoreEntity):
    """Optimistic switch, corrected when the physical remote is heard."""

    _attr_assumed_state = True
    _attr_name = None

    def __init__(self, hub, subentry) -> None:
        super().__init__(hub, subentry)
        self._group = subentry.data[CONF_TYPE] == TYPE_GROUP
        if not self._group:
            self._attr_device_class = SwitchDeviceClass.OUTLET

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if last := await self.async_get_last_state():
            self._attr_is_on = last.state == STATE_ON

    @callback
    def async_handle_frame(self, frame: Frame) -> None:
        if frame.on is None or (self._group and not frame.group):
            return
        self._attr_is_on = frame.on
        self.async_write_ha_state()

    async def _async_set(self, on: bool) -> None:
        await self.async_send(on=on, group=self._group)
        self._attr_is_on = on
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set(False)
