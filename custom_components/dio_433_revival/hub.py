"""Radio hub: receives, decodes and sends through Home Assistant radio_frequency entities."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
import logging

from rf_protocols.commands.kaku import KakuCommand

from homeassistant.components.radio_frequency import (
    RadioFrequencyReceivedSignal,
    async_send_command,
    async_subscribe_receiver,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import CALLBACK_TYPE, Context, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event

from .const import (
    CONF_RECEIVERS,
    CONF_REMOTE_ID,
    CONF_TRANSMITTERS,
    DEFAULT_REPEATS,
    DOMAIN,
    MAX_COMMANDS_PER_HOUR,
    TIMEBASE_US,
)
from .protocol import Frame, PressFilter, decode, mask

_LOGGER = logging.getLogger(__name__)

FrameListener = Callable[[Frame], None]

_ECHO_SECONDS = 1.0
_SPACING_SECONDS = 0.15


class RadioHub:
    """Shared access to the radios for all devices of the config entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.transmitters: list[str] = list(entry.data[CONF_TRANSMITTERS])
        self.receivers: list[str] = list(entry.data[CONF_RECEIVERS])
        self.counters = {"received": 0, "decoded": 0, "sent": 0}
        self.journal: deque[dict] = deque(maxlen=100)
        self._presses = PressFilter()
        self._press_listeners: list[FrameListener] = []
        self._frame_listeners: list[FrameListener] = []
        self._subscriptions: dict[str, CALLBACK_TYPE] = {}
        self._remove_tracker: CALLBACK_TYPE | None = None
        self._recently_sent: dict[Frame, float] = {}
        self._send_times: deque[float] = deque()
        self._lock = asyncio.Lock()

    @callback
    def async_start(self) -> None:
        if self.receivers:
            self._remove_tracker = async_track_state_change_event(
                self.hass, self.receivers, self._async_sync_receivers
            )
        self._async_sync_receivers()

    @callback
    def async_stop(self) -> None:
        if self._remove_tracker:
            self._remove_tracker()
            self._remove_tracker = None
        for unsubscribe in self._subscriptions.values():
            unsubscribe()
        self._subscriptions.clear()

    def is_available(self, entity_id: str) -> bool:
        state = self.hass.states.get(entity_id)
        return state is not None and state.state != STATE_UNAVAILABLE

    @callback
    def _async_sync_receivers(self, _event: Event | None = None) -> None:
        """Subscribe to available receivers, drop subscriptions to missing ones."""
        for entity_id in self.receivers:
            available = self.is_available(entity_id)
            if available and entity_id not in self._subscriptions:
                try:
                    self._subscriptions[entity_id] = async_subscribe_receiver(
                        self.hass, entity_id, self._async_signal
                    )
                except HomeAssistantError as err:
                    _LOGGER.debug("Receiver %s not ready: %s", entity_id, err)
            elif not available and entity_id in self._subscriptions:
                self._subscriptions.pop(entity_id)()

    @callback
    def _async_signal(self, signal: RadioFrequencyReceivedSignal) -> None:
        self.counters["received"] += 1
        if (frame := decode(list(signal.timings))) is None:
            return
        self.counters["decoded"] += 1
        now = self.hass.loop.time()
        if now - self._recently_sent.get(frame, -_ECHO_SECONDS) < _ECHO_SECONDS:
            return
        for listener in list(self._frame_listeners):
            listener(frame)
        if not self._presses.is_new(frame, now):
            return
        _LOGGER.debug(
            "Press: remote %s unit %s group=%s on=%s dim=%s",
            mask(frame.remote_id),
            frame.unit + 1,
            frame.group,
            frame.on,
            frame.dim,
        )
        self.journal.append(
            {
                "direction": "rx",
                "remote": mask(frame.remote_id),
                "unit": frame.unit + 1,
                "group": frame.group,
                "on": frame.on,
                "dim": frame.dim,
            }
        )
        for listener in list(self._press_listeners):
            listener(frame)

    @callback
    def async_listen_presses(self, listener: FrameListener) -> CALLBACK_TYPE:
        """Call `listener` once per button press."""
        self._press_listeners.append(listener)
        return lambda: self._press_listeners.remove(listener)

    @callback
    def async_listen_frames(self, listener: FrameListener) -> CALLBACK_TYPE:
        """Call `listener` for every decoded frame, repeats included."""
        self._frame_listeners.append(listener)
        return lambda: self._frame_listeners.remove(listener)

    def pick_transmitter(self, preferred: str | None = None) -> str:
        if preferred:
            return preferred
        for entity_id in self.transmitters:
            if self.is_available(entity_id):
                return entity_id
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_transmitter")

    async def async_send(
        self,
        remote_id: int,
        unit: int,
        *,
        on: bool | None = None,
        dim_percent: int | None = None,
        group: bool = False,
        repeats: int = DEFAULT_REPEATS,
        transmitter: str | None = None,
        context: Context | None = None,
    ) -> None:
        """Send one command. `repeats` is the total number of frames on air."""
        command = KakuCommand(
            id=remote_id,
            group=group,
            channel=unit + 1,
            on=on,
            dimlevel=dim_percent,
            frame_repeats=max(repeats, 1) - 1,
            timebase_us=TIMEBASE_US,
        )
        async with self._lock:
            now = self.hass.loop.time()
            while self._send_times and now - self._send_times[0] > 3600:
                self._send_times.popleft()
            if len(self._send_times) >= MAX_COMMANDS_PER_HOUR:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="rate_limited"
                )
            entity_id = self.pick_transmitter(transmitter)
            dim = None if dim_percent is None else round(dim_percent * 15 / 100)
            self._recently_sent[Frame(remote_id, unit, group, on, dim)] = now
            await async_send_command(self.hass, entity_id, command, context=context)
            self._send_times.append(now)
            self.counters["sent"] += 1
            self.journal.append(
                {
                    "direction": "tx",
                    "remote": mask(remote_id),
                    "unit": unit + 1,
                    "group": group,
                    "on": on,
                    "dim": dim,
                }
            )
            await asyncio.sleep(_SPACING_SECONDS)

    def known_remote_ids(self) -> set[int]:
        return {
            subentry.data[CONF_REMOTE_ID]
            for subentry in self.entry.subentries.values()
            if CONF_REMOTE_ID in subentry.data
        }
