"""Roller shutters with a time-based position estimate.

DiO shutter modules have no dedicated stop code: sending the current direction
again stops the motor. Stop is therefore only sent while a move is in progress.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.cover import (
    ATTR_CURRENT_POSITION,
    ATTR_POSITION,
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.restore_state import RestoreEntity

from .const import CONF_INVERT, CONF_TRAVEL_DOWN, CONF_TRAVEL_UP, TYPE_COVER
from .entity import SelfLearningEntity, async_add_devices
from .protocol import Frame


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_devices(
        entry,
        async_add_entities,
        {TYPE_COVER},
        lambda hub, subentry: [SelfLearningCover(hub, subentry)],
    )


class SelfLearningCover(SelfLearningEntity, CoverEntity, RestoreEntity):
    """Shutter. Position 100 is fully open."""

    _attr_assumed_state = True
    _attr_name = None
    _attr_device_class = CoverDeviceClass.SHUTTER

    def __init__(self, hub, subentry) -> None:
        super().__init__(hub, subentry)
        self._invert: bool = self.data.get(CONF_INVERT, False)
        self._travel = {
            1: float(self.data.get(CONF_TRAVEL_UP) or 30),
            -1: float(self.data.get(CONF_TRAVEL_DOWN) or 30),
        }
        self._position = 50.0
        self._direction = 0
        self._started = 0.0
        self._cancel_timer: CALLBACK_TYPE | None = None
        self._attr_supported_features = (
            CoverEntityFeature.OPEN
            | CoverEntityFeature.CLOSE
            | CoverEntityFeature.STOP
            | CoverEntityFeature.SET_POSITION
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) and (
            position := last.attributes.get(ATTR_CURRENT_POSITION)
        ) is not None:
            self._position = float(position)
        self.async_on_remove(self._async_cancel_timer)

    def _estimate(self) -> float:
        if not self._direction:
            return self._position
        elapsed = self.hass.loop.time() - self._started
        moved = elapsed * 100 / self._travel[self._direction]
        return min(100.0, max(0.0, self._position + self._direction * moved))

    @property
    def current_cover_position(self) -> int:
        return round(self._estimate())

    @property
    def is_closed(self) -> bool:
        return not self._direction and self.current_cover_position == 0

    @property
    def is_opening(self) -> bool:
        return self._direction == 1

    @property
    def is_closing(self) -> bool:
        return self._direction == -1

    @callback
    def _async_cancel_timer(self) -> None:
        if self._cancel_timer:
            self._cancel_timer()
            self._cancel_timer = None

    @callback
    def _async_halt(self) -> None:
        self._position = self._estimate()
        self._direction = 0
        self._async_cancel_timer()
        self.async_write_ha_state()

    @callback
    def _async_move(self, direction: int, target: int | None = None) -> None:
        """Record a move; send a stop only when `target` is mid-travel."""
        self._position = self._estimate()
        self._async_cancel_timer()
        self._direction = direction
        self._started = self.hass.loop.time()
        end = target if target is not None else (100 if direction == 1 else 0)
        stop_needed = 0 < end < 100
        distance = abs(end - self._position)
        if not stop_needed:
            # Run past the estimate so the end stop recalibrates the position
            distance += 10

        async def finished(_now) -> None:
            self._cancel_timer = None
            if stop_needed:
                await self.async_send(on=self._on_for(direction))
            self._position = float(end)
            self._direction = 0
            self.async_write_ha_state()

        self._cancel_timer = async_call_later(
            self.hass, distance * self._travel[direction] / 100, finished
        )
        self.async_write_ha_state()

    def _on_for(self, direction: int) -> bool:
        return (direction == 1) != self._invert

    @callback
    def async_handle_frame(self, frame: Frame) -> None:
        if frame.on is None:
            return
        direction = 1 if frame.on != self._invert else -1
        if self._direction == direction:
            self._async_halt()
        else:
            self._async_move(direction)

    async def _async_start(self, direction: int, target: int | None = None) -> None:
        # Sending the direction already running would stop the motor instead
        if self._direction != direction:
            await self.async_send(on=self._on_for(direction))
        self._async_move(direction, target)

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self._async_start(1)

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self._async_start(-1)

    async def async_stop_cover(self, **kwargs: Any) -> None:
        if self._direction:
            direction = self._direction
            self._async_halt()
            await self.async_send(on=self._on_for(direction))

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        target = kwargs[ATTR_POSITION]
        current = self.current_cover_position
        if target != current:
            await self._async_start(1 if target > current else -1, target)
