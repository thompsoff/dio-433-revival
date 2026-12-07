"""Configuration screens: radios, devices (learned, virtual or typed) and virtual remotes."""

from __future__ import annotations

import asyncio
from types import MappingProxyType
from typing import Any

import voluptuous as vol

from homeassistant.components.radio_frequency import (
    ModulationType,
    async_get_receivers,
    async_get_transmitters,
)
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentry,
    ConfigSubentryFlow,
    SubentryFlowResult,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector

from .const import (
    CONF_AUTO_OFF,
    CONF_INVERT,
    CONF_MODE_OFF,
    CONF_MODE_ON,
    CONF_RECEIVERS,
    CONF_REMOTE_ID,
    CONF_REPEATS,
    CONF_SENSOR_CLASS,
    CONF_TRANSMITTER,
    CONF_TRANSMITTERS,
    CONF_TRAVEL_DOWN,
    CONF_TRAVEL_UP,
    CONF_TYPE,
    CONF_UNIT,
    CONF_VIRTUAL,
    DEFAULT_REPEATS,
    DEVICE_TYPES,
    DOMAIN,
    FREQUENCY,
    HEATER_MODES,
    LISTEN_SECONDS,
    PAIRING_REPEATS,
    RECEIVE_ONLY_TYPES,
    SENSOR_CLASSES,
    SUBENTRY_DEVICE,
    SUBENTRY_REMOTE,
    TYPE_COVER,
    TYPE_GROUP,
    TYPE_HEATER,
    TYPE_SENSOR,
    TYPE_SWITCH,
)
from .protocol import Frame, generate_remote_id, mask, parse_remote_id

NEW_REMOTE = "new"


def _radios(hass: HomeAssistant, getter) -> list[str]:
    try:
        return getter(hass, FREQUENCY, ModulationType.OOK)
    except HomeAssistantError:
        return []


def _select(options: list, translation_key: str | None = None, **kwargs) -> selector.SelectSelector:
    config = selector.SelectSelectorConfig(options=options, **kwargs)
    if translation_key:
        config["translation_key"] = translation_key
    return selector.SelectSelector(config)


def _number(minimum: int, maximum: int, unit: str | None = None) -> vol.All:
    config = selector.NumberSelectorConfig(
        min=minimum, max=maximum, step=1, mode=selector.NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return vol.All(selector.NumberSelector(config), vol.Coerce(int))


class SelfLearningConfigFlow(ConfigFlow, domain=DOMAIN):
    """Choose which radios to use."""

    VERSION = 1

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_DEVICE: DeviceFlow, SUBENTRY_REMOTE: VirtualRemoteFlow}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._async_radios("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._async_radios("reconfigure", user_input)

    async def _async_radios(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        transmitters = _radios(self.hass, async_get_transmitters)
        receivers = _radios(self.hass, async_get_receivers)
        if not transmitters:
            return self.async_abort(reason="no_transmitter")
        errors: dict[str, str] = {}
        current = (
            self._get_reconfigure_entry().data if self.source == SOURCE_RECONFIGURE else {}
        )
        if user_input is not None:
            if not user_input[CONF_TRANSMITTERS]:
                errors[CONF_TRANSMITTERS] = "required"
            elif self.source == SOURCE_RECONFIGURE:
                return self.async_update_and_abort(
                    self._get_reconfigure_entry(), data=user_input
                )
            else:
                return self.async_create_entry(title="DiO 433 Revival", data=user_input)

        def entities(include: list[str]):
            return selector.EntitySelector(
                selector.EntitySelectorConfig(include_entities=include, multiple=True)
            )

        return self.async_show_form(
            step_id=step_id,
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_TRANSMITTERS,
                        default=current.get(CONF_TRANSMITTERS, transmitters),
                    ): entities(transmitters),
                    vol.Optional(
                        CONF_RECEIVERS, default=current.get(CONF_RECEIVERS, receivers)
                    ): entities(receivers),
                }
            ),
        )


class DeviceFlow(ConfigSubentryFlow):
    """Add or change one device."""

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._title = ""
        self._new_remote = False
        self._counts: dict[Frame, int] = {}
        self._task: asyncio.Task | None = None

    @property
    def _hub(self):
        return self._get_entry().runtime_data

    @property
    def _receive_only(self) -> bool:
        return self._data[CONF_TYPE] in RECEIVE_ONLY_TYPES

    # --- Start ---------------------------------------------------------------

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if not hasattr(self._get_entry(), "runtime_data"):
            return self.async_abort(reason="not_loaded")
        if user_input is not None:
            self._data[CONF_TYPE] = user_input[CONF_TYPE]
            method = user_input["method"]
            if method == "virtual" and self._receive_only:
                method = "learn"
            if method == "learn":
                return await self.async_step_listen()
            return await getattr(self, f"async_step_{method}")()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TYPE, default=TYPE_SWITCH): _select(
                        DEVICE_TYPES, "device_type"
                    ),
                    vol.Required("method", default="learn"): _select(
                        ["learn", "virtual", "manual"],
                        "method",
                        mode=selector.SelectSelectorMode.LIST,
                    ),
                }
            ),
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        subentry = self._get_reconfigure_subentry()
        self._data = dict(subentry.data)
        self._title = subentry.title
        return self.async_show_menu(step_id="reconfigure", menu_options=["details", "listen"])

    # --- Learning ------------------------------------------------------------

    async def _async_listen(self) -> None:
        """Collect frames until a signal is confirmed or time runs out."""

        @callback
        def heard(frame: Frame) -> None:
            self._counts[frame] = self._counts.get(frame, 0) + 1

        loop = self.hass.loop
        unsubscribe = self._hub.async_listen_frames(heard)
        start = loop.time()
        confirmed_at: float | None = None
        try:
            while (elapsed := loop.time() - start) < LISTEN_SECONDS:
                await asyncio.sleep(0.25)
                self.async_update_progress(elapsed / LISTEN_SECONDS)
                # Two identical frames rule out a decoding accident
                if confirmed_at is None and any(n >= 2 for n in self._counts.values()):
                    confirmed_at = loop.time()
                if confirmed_at is not None and loop.time() - confirmed_at > 1.5:
                    break
        finally:
            unsubscribe()

    @callback
    def async_remove(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()

    async def async_step_listen(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if self._task is None:
            self._counts = {}
            self._task = self.hass.async_create_task(self._async_listen(), eager_start=False)
        if not self._task.done():
            return self.async_show_progress(
                step_id="listen", progress_action="listening", progress_task=self._task
            )
        self._task = None
        return self.async_show_progress_done(next_step_id="heard")

    def _candidates(self) -> dict[tuple[int, int], int]:
        """Addresses heard at least twice, most frequent first."""
        found: dict[tuple[int, int], int] = {}
        group = self._data[CONF_TYPE] == TYPE_GROUP
        for frame, count in self._counts.items():
            if count < 2 or (group and not frame.group):
                continue
            unit = 0 if group else frame.unit
            key = (frame.remote_id, unit)
            found[key] = found.get(key, 0) + count
        return dict(sorted(found.items(), key=lambda item: -item[1]))

    async def async_step_heard(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        candidates = self._candidates()
        if not candidates:
            return self.async_show_menu(step_id="heard", menu_options=["listen", "manual"])
        if len(candidates) > 1:
            return await self.async_step_pick()
        self._set_address(*next(iter(candidates)))
        return await self.async_step_details()

    def _set_address(self, remote_id: int, unit: int, virtual: bool = False) -> None:
        self._data[CONF_REMOTE_ID] = remote_id
        self._data[CONF_UNIT] = unit
        self._data[CONF_VIRTUAL] = virtual
        self._new_remote = False

    async def async_step_pick(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if user_input is not None:
            remote_id, unit = user_input["signal"].split(":")
            self._set_address(int(remote_id), int(unit))
            return await self.async_step_details()
        options = [
            selector.SelectOptionDict(
                value=f"{remote_id}:{unit}",
                label=f"{mask(remote_id)} · {unit + 1} · ×{count}",
            )
            for (remote_id, unit), count in self._candidates().items()
        ]
        return self.async_show_form(
            step_id="pick",
            data_schema=vol.Schema(
                {
                    vol.Required("signal", default=options[0]["value"]): _select(
                        options, mode=selector.SelectSelectorMode.LIST
                    )
                }
            ),
        )

    # --- Virtual remote and manual entry --------------------------------------

    def _virtual_remotes(self) -> dict[str, tuple[str, int]]:
        return {
            subentry_id: (subentry.title, subentry.data[CONF_REMOTE_ID])
            for subentry_id, subentry in self._get_entry().subentries.items()
            if subentry.subentry_type == SUBENTRY_REMOTE
        }

    async def async_step_virtual(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        remotes = self._virtual_remotes()
        errors: dict[str, str] = {}
        if user_input is not None:
            unit = int(user_input["button"]) - 1
            new = user_input["remote"] == NEW_REMOTE
            if new:
                remote_id = generate_remote_id(self._hub.known_remote_ids())
            else:
                remote_id = remotes[user_input["remote"]][1]
            self._set_address(remote_id, unit, virtual=True)
            self._new_remote = new
            return await self.async_step_details()
        options = [selector.SelectOptionDict(value=NEW_REMOTE, label="＋")]
        options += [
            selector.SelectOptionDict(value=key, label=f"{name} ({mask(remote_id)})")
            for key, (name, remote_id) in remotes.items()
        ]
        return self.async_show_form(
            step_id="virtual",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required("remote", default=options[-1]["value"]): _select(
                        options, "virtual_remote"
                    ),
                    vol.Required("button", default=1): _number(1, 16),
                }
            ),
        )

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                remote_id = parse_remote_id(user_input[CONF_REMOTE_ID])
            except ValueError:
                errors[CONF_REMOTE_ID] = "invalid_remote_id"
            else:
                self._set_address(remote_id, int(user_input["button"]) - 1)
                return await self.async_step_details()
        return self.async_show_form(
            step_id="manual",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_REMOTE_ID): selector.TextSelector(),
                    vol.Required("button", default=1): _number(1, 16),
                }
            ),
        )

    # --- Details, test, save ---------------------------------------------------

    def _used_by(self) -> str:
        current = (
            self._get_reconfigure_subentry().subentry_id
            if self.source == SOURCE_RECONFIGURE
            else None
        )
        names = [
            subentry.title
            for subentry_id, subentry in self._get_entry().subentries.items()
            if subentry_id != current
            and subentry.subentry_type == SUBENTRY_DEVICE
            and subentry.data[CONF_REMOTE_ID] == self._data[CONF_REMOTE_ID]
            and subentry.data[CONF_UNIT] == self._data[CONF_UNIT]
        ]
        return ", ".join(names) or "—"

    async def async_step_details(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        kind = self._data[CONF_TYPE]
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = dict(user_input)
            self._title = user_input.pop("name").strip()
            self._data.pop(CONF_TRANSMITTER, None)
            self._data.update(user_input)
            if not self._title:
                errors["name"] = "required"
            elif kind == TYPE_HEATER and user_input[CONF_MODE_ON] == user_input[CONF_MODE_OFF]:
                errors[CONF_MODE_OFF] = "same_mode"
            elif self.source == SOURCE_RECONFIGURE or self._receive_only:
                return self._save()
            elif self._data.get(CONF_VIRTUAL):
                return await self.async_step_pair()
            else:
                return await self.async_step_test()

        data = self._data
        schema: dict[Any, Any] = {
            vol.Required(
                "name", description={"suggested_value": self._title}
            ): selector.TextSelector()
        }

        def field(key: str, default: Any, validator: Any) -> None:
            schema[vol.Required(key, default=data.get(key, default))] = validator

        if not self._receive_only:
            field(CONF_REPEATS, DEFAULT_REPEATS, _number(3, 15))
            if len(self._hub.transmitters) > 1:
                schema[
                    vol.Optional(
                        CONF_TRANSMITTER,
                        description={"suggested_value": data.get(CONF_TRANSMITTER)},
                    )
                ] = selector.EntitySelector(
                    selector.EntitySelectorConfig(include_entities=self._hub.transmitters)
                )
        if kind == TYPE_COVER:
            field(CONF_TRAVEL_UP, 25, _number(3, 300, "s"))
            field(CONF_TRAVEL_DOWN, 25, _number(3, 300, "s"))
            field(CONF_INVERT, False, selector.BooleanSelector())
        if kind == TYPE_HEATER:
            field(CONF_MODE_ON, "comfort", _select(HEATER_MODES, "heater_mode"))
            field(CONF_MODE_OFF, "frost_protection", _select(HEATER_MODES, "heater_mode"))
        if kind == TYPE_SENSOR:
            field(CONF_SENSOR_CLASS, "motion", _select(SENSOR_CLASSES, "sensor_class"))
            field(CONF_AUTO_OFF, 30, _number(0, 3600, "s"))

        return self.async_show_form(
            step_id="details",
            errors=errors,
            data_schema=vol.Schema(schema),
            description_placeholders={
                "remote": mask(data[CONF_REMOTE_ID]),
                "button": str(data[CONF_UNIT] + 1),
                "used_by": self._used_by(),
            },
        )

    async def _async_send(self, on: bool, repeats: int | None = None) -> None:
        await self._hub.async_send(
            self._data[CONF_REMOTE_ID],
            self._data[CONF_UNIT],
            on=on,
            group=self._data[CONF_TYPE] == TYPE_GROUP,
            repeats=repeats or self._data[CONF_REPEATS],
            transmitter=self._data.get(CONF_TRANSMITTER),
        )

    async def async_step_pair(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        return self.async_show_menu(step_id="pair", menu_options=["pair_send", "test"])

    async def async_step_pair_send(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        await self._async_send(True, PAIRING_REPEATS)
        return await self.async_step_test()

    async def async_step_test(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        options = ["test_on", "test_off", "save"]
        options.append("pair" if self._data.get(CONF_VIRTUAL) else "listen")
        return self.async_show_menu(
            step_id="test",
            menu_options=options,
            description_placeholders={"name": self._title},
        )

    async def async_step_test_on(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        await self._async_send(True)
        return await self.async_step_test()

    async def async_step_test_off(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        await self._async_send(False)
        return await self.async_step_test()

    async def async_step_save(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        return self._save()

    def _save(self) -> SubentryFlowResult:
        if self.source == SOURCE_RECONFIGURE:
            return self.async_update_and_abort(
                self._get_entry(),
                self._get_reconfigure_subentry(),
                title=self._title,
                data=self._data,
            )
        if self._new_remote:
            # Keep the remote, named after its first device, so others can use it
            self.hass.config_entries.async_add_subentry(
                self._get_entry(),
                ConfigSubentry(
                    data=MappingProxyType({CONF_REMOTE_ID: self._data[CONF_REMOTE_ID]}),
                    subentry_type=SUBENTRY_REMOTE,
                    title=self._title,
                    unique_id=None,
                ),
            )
        return self.async_create_entry(title=self._title, data=self._data)


class VirtualRemoteFlow(ConfigSubentryFlow):
    """Create (or restore) a remote that only exists in Home Assistant."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            taken = {
                subentry.data.get(CONF_REMOTE_ID)
                for subentry in self._get_entry().subentries.values()
            }
            typed = user_input.get(CONF_REMOTE_ID, "").strip()
            try:
                remote_id = parse_remote_id(typed) if typed else generate_remote_id(taken)
            except ValueError:
                errors[CONF_REMOTE_ID] = "invalid_remote_id"
            else:
                return self.async_create_entry(
                    title=user_input["name"], data={CONF_REMOTE_ID: remote_id}
                )
        return self.async_show_form(
            step_id="user",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required("name"): selector.TextSelector(),
                    vol.Optional(CONF_REMOTE_ID): selector.TextSelector(),
                }
            ),
        )
