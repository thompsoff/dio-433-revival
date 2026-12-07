"""DiO 433 Revival: control KAKU / Nexa / DiO devices through any HA radio."""

from __future__ import annotations

import asyncio

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.typing import ConfigType

from .const import DEFAULT_REPEATS, DOMAIN, LISTEN_SECONDS, PLATFORMS
from .hub import RadioHub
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
            "items": [
                {"name": subentry.title, "kind": subentry.subentry_type, **subentry.data}
                for entry in hass.config_entries.async_entries(DOMAIN)
                for subentry in entry.subentries.values()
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


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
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
