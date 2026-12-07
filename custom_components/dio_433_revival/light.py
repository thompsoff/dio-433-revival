"""On/off lights and dimmers."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.const import STATE_ON
from homeassistant.core import callback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import CONF_TYPE, TYPE_DIMMER, TYPE_LIGHT
from .entity import SelfLearningEntity, async_add_devices
from .protocol import Frame


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_devices(
        entry,
        async_add_entities,
        {TYPE_LIGHT, TYPE_DIMMER},
        lambda hub, subentry: [SelfLearningLight(hub, subentry)],
    )


class SelfLearningLight(SelfLearningEntity, LightEntity, RestoreEntity):
    """Optimistic light."""

    _attr_assumed_state = True
    _attr_name = None

    def __init__(self, hub, subentry) -> None:
        super().__init__(hub, subentry)
        mode = ColorMode.BRIGHTNESS if subentry.data[CONF_TYPE] == TYPE_DIMMER else ColorMode.ONOFF
        self._attr_color_mode = mode
        self._attr_supported_color_modes = {mode}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if last := await self.async_get_last_state():
            self._attr_is_on = last.state == STATE_ON
            self._attr_brightness = last.attributes.get(ATTR_BRIGHTNESS)

    @callback
    def async_handle_frame(self, frame: Frame) -> None:
        if frame.dim is not None:
            self._attr_is_on = True
            self._attr_brightness = max(1, round(frame.dim * 255 / 15))
        else:
            self._attr_is_on = frame.on
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        if brightness is not None and self._attr_color_mode == ColorMode.BRIGHTNESS:
            # 7 % is the lowest value that does not round down to dim level 0
            await self.async_send(dim_percent=max(7, round(brightness * 100 / 255)))
            self._attr_brightness = brightness
        else:
            await self.async_send(on=True)
        self._attr_is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.async_send(on=False)
        self._attr_is_on = False
        self.async_write_ha_state()
