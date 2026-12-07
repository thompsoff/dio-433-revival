"""Configuration screens: radios, then remotes and the devices they control."""

from __future__ import annotations

import asyncio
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
from homeassistant.util.ulid import ulid_now

from .const import (
    CONF_AUTO_OFF,
    CONF_DEVICES,
    CONF_INVERT,
    CONF_MODE_OFF,
    CONF_MODE_ON,
    CONF_NAME,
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
    SUBENTRY_REMOTE,
    TYPE_COVER,
    TYPE_GROUP,
    TYPE_HEATER,
    TYPE_SENSOR,
    TYPE_SWITCH,
)
from .model import (
    default_device_name,
    default_remote_name,
    devices_at,
    remote_subentries,
    remotes_with_code,
)
from .protocol import Frame, generate_remote_id, mask, parse_remote_id

NEW = "new"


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


def _remote_label(subentry: ConfigSubentry) -> str:
    code = mask(subentry.data[CONF_REMOTE_ID])
    return subentry.title if code in subentry.title else f"{subentry.title} ({code})"


def _number(minimum: int, maximum: int, unit: str | None = None) -> vol.All:
    config = selector.NumberSelectorConfig(
        min=minimum, max=maximum, step=1, mode=selector.NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return vol.All(selector.NumberSelector(config), vol.Coerce(int))


class SelfLearningConfigFlow(ConfigFlow, domain=DOMAIN):
    """Choose which radios to use."""

    VERSION = 2

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_REMOTE: RemoteFlow}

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


class RemoteFlow(ConfigSubentryFlow):
    """Add a device to a new or existing remote, or manage one remote.

    "Add a device" (integration page) finds the code, then lets the user pick the
    remote: one already using that code, another one, or a new one. The cog of a
    remote card adds, changes or removes its devices, or renames it.
    """

    def __init__(self) -> None:
        self._device: dict[str, Any] = {}
        self._device_id: str | None = None  # set when changing an existing device
        self._target = NEW  # sub-entry id of the remote receiving the device
        self._remote_name = ""  # name of the remote to create
        self._counts: dict[Frame, int] = {}
        self._task: asyncio.Task | None = None

    @property
    def _hub(self):
        return self._get_entry().runtime_data

    @property
    def _loaded(self) -> bool:
        return hasattr(self._get_entry(), "runtime_data")

    @property
    def _receive_only(self) -> bool:
        return self._device[CONF_TYPE] in RECEIVE_ONLY_TYPES

    def _remotes(self) -> dict[str, ConfigSubentry]:
        return remote_subentries(self._get_entry())

    def _target_name(self) -> str:
        if self._target == NEW:
            return self._remote_name
        return self._remotes()[self._target].title

    def _target_devices(self) -> dict[str, Any]:
        if self._target == NEW:
            return {}
        return dict(self._remotes()[self._target].data.get(CONF_DEVICES, {}))

    def _type_and_method(self, methods: list[str], translation_key: str) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_TYPE, default=TYPE_SWITCH): _select(
                    DEVICE_TYPES, "device_type"
                ),
                vol.Required("method", default="learn"): _select(
                    methods, translation_key, mode=selector.SelectSelectorMode.LIST
                ),
            }
        )

    # --- Add a device, from the integration page ----------------------------------

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if not self._loaded:
            return self.async_abort(reason="not_loaded")
        if user_input is not None:
            self._device[CONF_TYPE] = user_input[CONF_TYPE]
            method = user_input["method"]
            if method == "learn" or (method == "virtual" and self._receive_only):
                return await self.async_step_listen()
            return await getattr(self, f"async_step_{method}")()
        return self.async_show_form(
            step_id="user",
            data_schema=self._type_and_method(["learn", "virtual", "manual"], "method"),
        )

    # --- Manage a remote, from the cog of its card -----------------------------------

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if not self._loaded:
            return self.async_abort(reason="not_loaded")
        subentry = self._get_reconfigure_subentry()
        self._target = subentry.subentry_id
        options = ["add"]
        if subentry.data.get(CONF_DEVICES):
            options += ["edit", "remove"]
        options.append("rename")
        return self.async_show_menu(
            step_id="reconfigure",
            menu_options=options,
            description_placeholders={"remote": subentry.title},
        )

    async def async_step_add(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if user_input is not None:
            self._device = {CONF_TYPE: user_input[CONF_TYPE]}
            method = user_input["method"]
            if method == "learn":
                return await self.async_step_listen()
            return await getattr(self, f"async_step_{method}")()
        return self.async_show_form(
            step_id="add",
            data_schema=self._type_and_method(["learn", "button", "manual"], "method_add"),
            description_placeholders={"remote": self._target_name()},
        )

    async def async_step_button(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        remote = self._get_reconfigure_subentry()
        if user_input is not None:
            self._set_address(
                remote.data[CONF_REMOTE_ID],
                int(user_input["button"]) - 1,
                virtual=remote.data.get(CONF_VIRTUAL, False),
            )
            return await self.async_step_details()
        return self.async_show_form(
            step_id="button",
            data_schema=vol.Schema({vol.Required("button", default=1): _number(1, 16)}),
            description_placeholders={
                "remote": remote.title,
                "code": mask(remote.data[CONF_REMOTE_ID]),
            },
        )

    def _device_options(self) -> list[selector.SelectOptionDict]:
        return [
            selector.SelectOptionDict(
                value=device_id,
                label=f"{device[CONF_NAME]} ({mask(device[CONF_REMOTE_ID])} · {device[CONF_UNIT] + 1})",
            )
            for device_id, device in self._target_devices().items()
        ]

    async def async_step_edit(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if user_input is not None:
            self._device_id = user_input["device"]
            self._device = dict(self._target_devices()[self._device_id])
            return await self.async_step_edit_menu()
        options = self._device_options()
        return self.async_show_form(
            step_id="edit",
            data_schema=vol.Schema(
                {
                    vol.Required("device", default=options[0]["value"]): _select(
                        options, mode=selector.SelectSelectorMode.LIST
                    )
                }
            ),
        )

    async def async_step_edit_menu(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        return self.async_show_menu(
            step_id="edit_menu",
            menu_options=["details", "listen"],
            description_placeholders={"name": self._device[CONF_NAME]},
        )

    async def async_step_remove(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        remote = self._get_reconfigure_subentry()
        if user_input is not None:
            devices = self._target_devices()
            for device_id in user_input["devices"]:
                devices.pop(device_id, None)
            return self.async_update_and_abort(
                self._get_entry(), remote, data={**remote.data, CONF_DEVICES: devices}
            )
        return self.async_show_form(
            step_id="remove",
            data_schema=vol.Schema(
                {
                    vol.Required("devices", default=[]): _select(
                        self._device_options(),
                        multiple=True,
                        mode=selector.SelectSelectorMode.LIST,
                    )
                }
            ),
        )

    async def async_step_rename(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        remote = self._get_reconfigure_subentry()
        errors: dict[str, str] = {}
        if user_input is not None:
            if name := user_input[CONF_NAME].strip():
                return self.async_update_and_abort(self._get_entry(), remote, title=name)
            errors[CONF_NAME] = "required"
        return self.async_show_form(
            step_id="rename",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_NAME, description={"suggested_value": remote.title}
                    ): selector.TextSelector()
                }
            ),
        )

    # --- Learning ------------------------------------------------------------------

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
            if self.source != SOURCE_RECONFIGURE:
                self._target = NEW  # the code may change: ask for its remote again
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
        group = self._device[CONF_TYPE] == TYPE_GROUP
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
        return await self._async_after_address()

    def _set_address(self, remote_id: int, unit: int, virtual: bool = False) -> None:
        self._device[CONF_REMOTE_ID] = remote_id
        self._device[CONF_UNIT] = unit
        self._device[CONF_VIRTUAL] = virtual

    async def _async_after_address(self) -> SubentryFlowResult:
        """Ask which remote receives the device, unless it is already known."""
        if self.source == SOURCE_RECONFIGURE or self._target != NEW:
            return await self.async_step_details()
        return await self.async_step_destination()

    async def async_step_pick(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if user_input is not None:
            remote_id, unit = user_input["signal"].split(":")
            self._set_address(int(remote_id), int(unit))
            return await self._async_after_address()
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

    # --- Virtual remote and manual entry ----------------------------------------------

    async def async_step_virtual(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        remotes = {
            subentry_id: subentry
            for subentry_id, subentry in self._remotes().items()
            if subentry.data.get(CONF_VIRTUAL)
        }
        if user_input is not None:
            unit = int(user_input["button"]) - 1
            if (choice := user_input["remote"]) == NEW:
                self._set_address(
                    generate_remote_id(self._hub.known_remote_ids()), unit, virtual=True
                )
                return await self.async_step_destination()
            self._target = choice
            self._set_address(remotes[choice].data[CONF_REMOTE_ID], unit, virtual=True)
            return await self.async_step_details()
        options = [selector.SelectOptionDict(value=NEW, label=NEW)]
        options += [
            selector.SelectOptionDict(
                value=subentry_id,
                label=_remote_label(subentry),
            )
            for subentry_id, subentry in remotes.items()
        ]
        return self.async_show_form(
            step_id="virtual",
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
                return await self._async_after_address()
        suggested = (
            hex(self._get_reconfigure_subentry().data[CONF_REMOTE_ID])
            if self.source == SOURCE_RECONFIGURE
            else None
        )
        return self.async_show_form(
            step_id="manual",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_REMOTE_ID, description={"suggested_value": suggested}
                    ): selector.TextSelector(),
                    vol.Required("button", default=1): _number(1, 16),
                }
            ),
        )

    # --- Which remote receives the device ------------------------------------------------

    async def async_step_destination(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        remote_id = self._device[CONF_REMOTE_ID]
        remotes = self._remotes()
        detected = remotes_with_code(self._get_entry(), remote_id)
        # A fresh virtual code belongs to no existing remote
        fresh_virtual = self._device[CONF_VIRTUAL] and not detected
        choices = [] if fresh_virtual else detected + [r for r in remotes if r not in detected]
        if user_input is not None:
            self._target = user_input.get("remote", NEW)
            if self._target == NEW:
                self._remote_name = user_input.get(CONF_NAME, "").strip() or (
                    default_remote_name(self.hass.config.language, remote_id)
                )
            return await self.async_step_details()
        schema: dict[Any, Any] = {}
        if choices:
            options = [
                selector.SelectOptionDict(
                    value=subentry_id,
                    label=_remote_label(remotes[subentry_id]),
                )
                for subentry_id in choices
            ]
            options.append(selector.SelectOptionDict(value=NEW, label=NEW))
            schema[vol.Required("remote", default=(detected or [NEW])[0])] = _select(
                options, "remote_target", mode=selector.SelectSelectorMode.LIST
            )
        schema[vol.Optional(CONF_NAME)] = selector.TextSelector()
        return self.async_show_form(
            step_id="destination",
            data_schema=vol.Schema(schema),
            description_placeholders={
                "code": mask(remote_id),
                "button": str(self._device[CONF_UNIT] + 1),
                "detected": ", ".join(remotes[r].title for r in detected) or "—",
                "default": default_remote_name(self.hass.config.language, remote_id),
            },
        )

    # --- Details, test, save ----------------------------------------------------------

    async def async_step_details(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        data = self._device
        kind = data[CONF_TYPE]
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = dict(user_input)
            name = user_input.pop(CONF_NAME, "").strip()
            if kind == TYPE_HEATER and user_input[CONF_MODE_ON] == user_input[CONF_MODE_OFF]:
                errors[CONF_MODE_OFF] = "same_mode"
            else:
                if not name:
                    taken = {
                        device[CONF_NAME]
                        for device_id, device in self._target_devices().items()
                        if device_id != self._device_id
                    }
                    name = default_device_name(
                        self.hass.config.language,
                        self._target_name(),
                        kind,
                        data[CONF_UNIT],
                        taken,
                    )
                data.pop(CONF_TRANSMITTER, None)
                data.update(user_input)
                data[CONF_NAME] = name
                if self._device_id is not None or self._receive_only:
                    return self._save()
                if data.get(CONF_VIRTUAL):
                    return await self.async_step_pair()
                return await self.async_step_test()

        schema: dict[Any, Any] = {
            vol.Optional(
                CONF_NAME, description={"suggested_value": data.get(CONF_NAME)}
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
                "remote": self._target_name(),
                "code": mask(data[CONF_REMOTE_ID]),
                "button": str(data[CONF_UNIT] + 1),
                "used_by": ", ".join(
                    devices_at(
                        self._get_entry(),
                        data[CONF_REMOTE_ID],
                        data[CONF_UNIT],
                        exclude=self._device_id,
                    )
                )
                or "—",
            },
        )

    async def _async_send(self, on: bool, repeats: int | None = None) -> None:
        await self._hub.async_send(
            self._device[CONF_REMOTE_ID],
            self._device[CONF_UNIT],
            on=on,
            group=self._device[CONF_TYPE] == TYPE_GROUP,
            repeats=repeats or self._device[CONF_REPEATS],
            transmitter=self._device.get(CONF_TRANSMITTER),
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
        options.append("pair" if self._device.get(CONF_VIRTUAL) else "listen")
        return self.async_show_menu(
            step_id="test",
            menu_options=options,
            description_placeholders={"name": self._device[CONF_NAME]},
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
        device = dict(self._device)
        if self._target == NEW:
            return self.async_create_entry(
                title=self._remote_name,
                data={
                    CONF_REMOTE_ID: device[CONF_REMOTE_ID],
                    CONF_VIRTUAL: device[CONF_VIRTUAL],
                    CONF_DEVICES: {ulid_now(): device},
                },
            )
        entry = self._get_entry()
        remote = self._remotes()[self._target]
        devices = self._target_devices()
        devices[self._device_id or ulid_now()] = device
        data = {**remote.data, CONF_DEVICES: devices}
        if self.source == SOURCE_RECONFIGURE:
            return self.async_update_and_abort(entry, remote, data=data)
        self.hass.config_entries.async_update_subentry(entry, remote, data=data)
        return self.async_abort(
            reason="device_added", description_placeholders={"remote": remote.title}
        )
