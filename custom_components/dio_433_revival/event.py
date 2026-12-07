"""A remote or wall switch used to trigger automations."""

from __future__ import annotations

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.core import callback

from .const import TYPE_REMOTE
from .entity import SelfLearningEntity, async_add_devices
from .protocol import Frame


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_devices(
        entry,
        async_add_entities,
        {TYPE_REMOTE},
        lambda hub, subentry: [RemoteEvent(hub, subentry)],
    )


class RemoteEvent(SelfLearningEntity, EventEntity):
    """Every button of one remote."""

    receive_only = True
    _attr_device_class = EventDeviceClass.BUTTON
    _attr_translation_key = "remote"
    _attr_event_types = [
        *(f"button_{unit}_{state}" for unit in range(1, 17) for state in ("on", "off", "dim")),
        "group_on",
        "group_off",
        "group_dim",
    ]

    def __init__(self, hub, subentry) -> None:
        super().__init__(hub, subentry)

    @callback
    def _async_press(self, frame: Frame) -> None:
        if frame.remote_id != self.remote_id:
            return
        action = "dim" if frame.dim is not None else ("on" if frame.on else "off")
        prefix = "group" if frame.group else f"button_{frame.unit + 1}"
        self._trigger_event(
            f"{prefix}_{action}", {"button": frame.unit + 1, "group": frame.group}
        )
        self.async_write_ha_state()
