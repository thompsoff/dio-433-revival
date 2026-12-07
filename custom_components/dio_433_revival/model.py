"""How remotes and their devices are stored in the config entry.

Each sub-entry is one remote: {"remote_id": int, "virtual": bool, "devices": {id: device}}.
A device keeps its own remote id and unit, so a remote can also gather devices
learned from other codes. Device ids never change: entity unique ids derive from them.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from .const import (
    BUTTON_NAME,
    CONF_DEVICES,
    CONF_NAME,
    CONF_REMOTE_ID,
    CONF_TYPE,
    CONF_UNIT,
    REMOTE_NAME,
    SUBENTRY_REMOTE,
    TYPE_GROUP,
    TYPE_REMOTE,
    TYPE_SENSOR,
)
from .protocol import mask


@dataclass(frozen=True, slots=True)
class DeviceConfig:
    """One device of a remote sub-entry."""

    device_id: str
    subentry_id: str
    data: Mapping[str, Any]

    @property
    def name(self) -> str:
        return self.data[CONF_NAME]


def remote_subentries(entry) -> dict[str, Any]:
    """Remote sub-entries of a config entry, by sub-entry id."""
    return {
        subentry_id: subentry
        for subentry_id, subentry in entry.subentries.items()
        if subentry.subentry_type == SUBENTRY_REMOTE
    }


def iter_devices(entry) -> Iterator[DeviceConfig]:
    for subentry_id, subentry in remote_subentries(entry).items():
        for device_id, data in subentry.data.get(CONF_DEVICES, {}).items():
            yield DeviceConfig(device_id, subentry_id, data)


def known_remote_ids(entry) -> set[int]:
    ids = {subentry.data[CONF_REMOTE_ID] for subentry in remote_subentries(entry).values()}
    ids.update(device.data[CONF_REMOTE_ID] for device in iter_devices(entry))
    return ids


def _language(language: str | None) -> str:
    return (language or "en").split("-")[0]


def default_remote_name(language: str | None, remote_id: int) -> str:
    template = REMOTE_NAME.get(_language(language), REMOTE_NAME["en"])
    return template.format(code=mask(remote_id))


def default_device_name(
    language: str | None, remote_name: str, kind: str, unit: int, taken: set[str]
) -> str:
    """Name of a device left unnamed: its remote, plus its button when it has one."""
    if kind in (TYPE_REMOTE, TYPE_SENSOR):
        name = remote_name
    elif kind == TYPE_GROUP:
        name = f"{remote_name} – G"
    else:
        template = BUTTON_NAME.get(_language(language), BUTTON_NAME["en"])
        name = template.format(remote=remote_name, button=unit + 1)
    candidate, number = name, 2
    while candidate in taken:
        candidate = f"{name} ({number})"
        number += 1
    return candidate


def remotes_with_code(entry, remote_id: int) -> list[str]:
    """Sub-entry ids of the remotes that already use this code."""
    return [
        subentry_id
        for subentry_id, subentry in remote_subentries(entry).items()
        if subentry.data[CONF_REMOTE_ID] == remote_id
        or any(
            device[CONF_REMOTE_ID] == remote_id
            for device in subentry.data.get(CONF_DEVICES, {}).values()
        )
    ]


def devices_at(entry, remote_id: int, unit: int, exclude: str | None = None) -> list[str]:
    """Names of the devices answering to this code and button."""
    return [
        device.name
        for device in iter_devices(entry)
        if device.device_id != exclude
        and device.data[CONF_REMOTE_ID] == remote_id
        and device.data[CONF_UNIT] == unit
        and device.data[CONF_TYPE] != TYPE_REMOTE
    ]
