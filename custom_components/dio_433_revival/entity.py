"""Base entity shared by all device types."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from .const import (
    CONF_REMOTE_ID,
    CONF_REPEATS,
    CONF_TRANSMITTER,
    CONF_TYPE,
    CONF_UNIT,
    DEFAULT_REPEATS,
    DOMAIN,
)
from .hub import RadioHub
from .model import DeviceConfig, iter_devices
from .protocol import Frame, mask


@callback
def async_add_devices(
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    types: set[str],
    factory: Callable[[RadioHub, DeviceConfig], list[Entity]],
) -> None:
    """Create the entities of every device whose type is in `types`, remote by remote."""
    by_remote: dict[str, list[Entity]] = {}
    for device in iter_devices(entry):
        if device.data[CONF_TYPE] in types:
            by_remote.setdefault(device.subentry_id, []).extend(
                factory(entry.runtime_data, device)
            )
    for subentry_id, entities in by_remote.items():
        async_add_entities(entities, config_subentry_id=subentry_id)


class SelfLearningEntity(Entity):
    """An entity bound to one (remote id, unit) address."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    receive_only = False

    def __init__(self, hub: RadioHub, device: DeviceConfig, key: str = "") -> None:
        self.hub = hub
        self.data = device.data
        self.remote_id: int = device.data[CONF_REMOTE_ID]
        self.unit: int = device.data[CONF_UNIT]
        self._attr_unique_id = f"{device.device_id}{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device.device_id)},
            name=device.name,
            manufacturer="DiO 433 Revival",
            model=f"{mask(self.remote_id)} / {self.unit + 1}",
        )

    @property
    def _radios(self) -> list[str]:
        if self.receive_only:
            return self.hub.receivers
        if preferred := self.data.get(CONF_TRANSMITTER):
            return [preferred]
        return self.hub.transmitters

    @property
    def available(self) -> bool:
        return any(self.hub.is_available(entity_id) for entity_id in self._radios)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def radio_changed(event: Event) -> None:
            old, new = event.data["old_state"], event.data["new_state"]
            # The radio state is a timestamp: only react to availability changes
            if old is None or new is None or (old.state == "unavailable") != (
                new.state == "unavailable"
            ):
                self.async_write_ha_state()

        self.async_on_remove(
            async_track_state_change_event(self.hass, self._radios, radio_changed)
        )
        self.async_on_remove(self.hub.async_listen_presses(self._async_press))

    @callback
    def _async_press(self, frame: Frame) -> None:
        if frame.matches(self.remote_id, self.unit):
            self.async_handle_frame(frame)

    @callback
    def async_handle_frame(self, frame: Frame) -> None:
        """Update from a press heard on a physical remote."""

    async def async_send(
        self,
        *,
        on: bool | None = None,
        dim_percent: int | None = None,
        group: bool = False,
        repeats: int | None = None,
    ) -> None:
        await self.hub.async_send(
            self.remote_id,
            self.unit,
            on=on,
            dim_percent=dim_percent,
            group=group,
            repeats=repeats or self.data.get(CONF_REPEATS, DEFAULT_REPEATS),
            transmitter=self.data.get(CONF_TRANSMITTER),
            context=self._context,
        )
