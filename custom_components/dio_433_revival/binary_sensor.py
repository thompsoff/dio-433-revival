"""Detectors, door contacts and doorbells that only transmit."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.helpers.event import async_call_later

from .const import CONF_AUTO_OFF, CONF_SENSOR_CLASS, TYPE_SENSOR
from .entity import SelfLearningEntity, async_add_devices
from .protocol import Frame


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_devices(
        entry,
        async_add_entities,
        {TYPE_SENSOR},
        lambda hub, subentry: [SelfLearningSensor(hub, subentry)],
    )


class SelfLearningSensor(SelfLearningEntity, BinarySensorEntity):
    """On when the ON code is heard, off on the OFF code or after a delay."""

    receive_only = True
    _attr_name = None

    def __init__(self, hub, subentry) -> None:
        super().__init__(hub, subentry)
        self._attr_device_class = BinarySensorDeviceClass(self.data[CONF_SENSOR_CLASS])
        self._auto_off = self.data.get(CONF_AUTO_OFF, 0)
        self._attr_is_on = False
        self._cancel_timer: CALLBACK_TYPE | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._async_cancel_timer)

    @callback
    def _async_cancel_timer(self) -> None:
        if self._cancel_timer:
            self._cancel_timer()
            self._cancel_timer = None

    @callback
    def async_handle_frame(self, frame: Frame) -> None:
        self._async_cancel_timer()
        self._attr_is_on = frame.on is not False
        if self._attr_is_on and self._auto_off:
            self._cancel_timer = async_call_later(self.hass, self._auto_off, self._async_off)
        self.async_write_ha_state()

    @callback
    def _async_off(self, _now) -> None:
        self._cancel_timer = None
        self._attr_is_on = False
        self.async_write_ha_state()
