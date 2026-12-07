"""DiO 433 Revival: control KAKU / Nexa / DiO devices through any HA radio."""

from __future__ import annotations

import asyncio
from types import MappingProxyType

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
)
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_DEVICES,
    CONF_NAME,
    CONF_REMOTE_ID,
    CONF_VIRTUAL,
    DEFAULT_REPEATS,
    DOMAIN,
    LISTEN_SECONDS,
    PLATFORMS,
    SUBENTRY_DEVICE,
    SUBENTRY_REMOTE,
)
from .hub import RadioHub
from .model import default_remote_name, iter_devices, remote_subentries
from .protocol import Frame, parse_remote_id

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SEND_SCHEMA = vol.Schema(
    {
        vol.Required("remote_id"): cv.string,
        vol.Optional("button", default=1): vol.All(vol.Coerce(int), vol.Range(1, 16)),
        vol.Required("command"): vol.In(["on", "off", "dim"]),
        vol.Optional("level"): vol.All(vol.Coerce(int), vol.Range(0, 100)),
        vol.Optional("group", default=False): cv.boolean,
        vol.Optional("repeats", default=DEFAULT_REPEATS): vol.All(
            vol.Coerce(int), vol.Range(1, 15)
        ),
    }
)
LISTEN_SCHEMA = vol.Schema(
    {
        vol.Optional("duration", default=10): vol.All(
            vol.Coerce(int), vol.Range(1, LISTEN_SECONDS)
        )
    }
)


def _hub(hass: HomeAssistant) -> RadioHub:
    if entries := hass.config_entries.async_loaded_entries(DOMAIN):
        return entries[0].runtime_data
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async def send(call: ServiceCall) -> None:
        try:
            remote_id = parse_remote_id(call.data["remote_id"])
        except ValueError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="invalid_remote_id"
            ) from err
        command = call.data["command"]
        await _hub(hass).async_send(
            remote_id,
            call.data["button"] - 1,
            on=None if command == "dim" else command == "on",
            dim_percent=call.data.get("level", 100) if command == "dim" else None,
            group=call.data["group"],
            repeats=call.data["repeats"],
            context=call.context,
        )

    async def listen(call: ServiceCall) -> ServiceResponse:
        counts: dict[Frame, int] = {}

        @callback
        def heard(frame: Frame) -> None:
            counts[frame] = counts.get(frame, 0) + 1

        unsubscribe = _hub(hass).async_listen_frames(heard)
        try:
            await asyncio.sleep(call.data["duration"])
        finally:
            unsubscribe()
        return {
            "signals": [
                {
                    "remote_id": frame.remote_id,
                    "button": frame.unit + 1,
                    "group": frame.group,
                    "on": frame.on,
                    "dim": frame.dim,
                    "frames": count,
                }
                for frame, count in counts.items()
            ]
        }

    async def export(call: ServiceCall) -> ServiceResponse:
        return {
            "remotes": [
                {
                    "name": subentry.title,
                    "remote_id": subentry.data[CONF_REMOTE_ID],
                    "virtual": subentry.data.get(CONF_VIRTUAL, False),
                    "devices": list(subentry.data.get(CONF_DEVICES, {}).values()),
                }
                for entry in hass.config_entries.async_entries(DOMAIN)
                for subentry in remote_subentries(entry).values()
            ]
        }

    async_register_admin_service(hass, DOMAIN, "send", send, SEND_SCHEMA)
    async_register_admin_service(
        hass, DOMAIN, "listen", listen, LISTEN_SCHEMA, SupportsResponse.ONLY
    )
    async_register_admin_service(
        hass, DOMAIN, "export", export, vol.Schema({}), SupportsResponse.ONLY
    )
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if entry.version > 2:
        return False
    if entry.version == 1:
        _async_group_devices_by_remote(hass, entry)
        hass.config_entries.async_update_entry(entry, version=2)
    return True


@callback
def _async_group_devices_by_remote(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Version 1 had one sub-entry per device: move each device into its remote.

    Device ids keep the old sub-entry ids, so entities and devices stay the same.
    """
    entries = hass.config_entries
    device_registry = dr.async_get(hass)
    entity_registry = er.async_get(hass)
    remotes: dict[int, str] = {}
    for subentry_id, subentry in list(entry.subentries.items()):
        if subentry.subentry_type == SUBENTRY_REMOTE:
            remote_id = subentry.data[CONF_REMOTE_ID]
            entries.async_update_subentry(
                entry,
                subentry,
                data={CONF_REMOTE_ID: remote_id, CONF_VIRTUAL: True, CONF_DEVICES: {}},
            )
            remotes.setdefault(remote_id, subentry_id)
    for subentry_id, subentry in list(entry.subentries.items()):
        if subentry.subentry_type != SUBENTRY_DEVICE:
            continue
        device = {**subentry.data, CONF_NAME: subentry.title}
        remote_id = device[CONF_REMOTE_ID]
        if (target_id := remotes.get(remote_id)) is None:
            target = ConfigSubentry(
                data=MappingProxyType(
                    {
                        CONF_REMOTE_ID: remote_id,
                        CONF_VIRTUAL: bool(device.get(CONF_VIRTUAL)),
                        CONF_DEVICES: {},
                    }
                ),
                subentry_type=SUBENTRY_REMOTE,
                title=default_remote_name(hass.config.language, remote_id),
                unique_id=None,
            )
            entries.async_add_subentry(entry, target)
            target_id = remotes[remote_id] = target.subentry_id
        target = entry.subentries[target_id]
        entries.async_update_subentry(
            entry,
            target,
            data={
                **target.data,
                CONF_DEVICES: {**target.data[CONF_DEVICES], subentry_id: device},
            },
        )
        for device_entry in dr.async_entries_for_config_entry(
            device_registry, entry.entry_id
        ):
            if device_entry.config_subentry_id == subentry_id:
                device_registry.async_update_device(
                    device_entry.id, new_config_subentry_id=target_id
                )
        for entity_entry in er.async_entries_for_config_entry(
            entity_registry, entry.entry_id
        ):
            if entity_entry.config_subentry_id == subentry_id:
                entity_registry.async_update_entity(
                    entity_entry.entity_id, config_subentry_id=target_id
                )
        entries.async_remove_subentry(entry, subentry_id)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: ConfigEntry, device_entry: dr.DeviceEntry
) -> bool:
    """Delete a device from the device page: drop it from its remote."""
    ids = {key for domain, key in device_entry.identifiers if domain == DOMAIN}
    for subentry in remote_subentries(entry).values():
        devices = dict(subentry.data.get(CONF_DEVICES, {}))
        if ids & devices.keys():
            for device_id in ids:
                devices.pop(device_id, None)
            hass.config_entries.async_update_subentry(
                entry, subentry, data={**subentry.data, CONF_DEVICES: devices}
            )
    return True


@callback
def _async_remove_stale_devices(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete devices (and their entities) no remote holds any more."""
    current = {device.device_id for device in iter_devices(entry)}
    device_registry = dr.async_get(hass)
    for device_entry in dr.async_entries_for_config_entry(device_registry, entry.entry_id):
        ids = {key for domain, key in device_entry.identifiers if domain == DOMAIN}
        if ids and not ids & current:
            device_registry.async_remove_device(device_entry.id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    _async_remove_stale_devices(hass, entry)
    entry.runtime_data = hub = RadioHub(hass, entry)
    hub.async_start()
    entry.async_on_unload(hub.async_stop)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Sub-entries were added, changed or removed."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
