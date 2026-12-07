"""Remote/device model tests: default names and finding remotes by code."""

import importlib.util
from pathlib import Path
import sys
import types
import unittest

_PKG = Path(__file__).parents[1] / "custom_components" / "dio_433_revival"


def _load_package():
    """Load const, protocol and model without Home Assistant installed."""
    if "homeassistant.const" not in sys.modules:
        homeassistant = types.ModuleType("homeassistant")
        const = types.ModuleType("homeassistant.const")
        const.Platform = types.SimpleNamespace(
            BINARY_SENSOR="binary_sensor", BUTTON="button", COVER="cover", EVENT="event",
            LIGHT="light", SELECT="select", SWITCH="switch",
        )
        homeassistant.const = const
        sys.modules["homeassistant"] = homeassistant
        sys.modules["homeassistant.const"] = const
    package = types.ModuleType("sl433")
    package.__path__ = [str(_PKG)]
    sys.modules["sl433"] = package
    for name in ("const", "protocol", "model"):
        spec = importlib.util.spec_from_file_location(f"sl433.{name}", _PKG / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    return sys.modules["sl433.model"]


model = _load_package()


class Subentry:
    def __init__(self, title, remote_id, devices, subentry_type="remote"):
        self.title = title
        self.subentry_type = subentry_type
        self.data = {"remote_id": remote_id, "virtual": False, "devices": devices}


class Entry:
    def __init__(self, **subentries):
        self.subentries = subentries


def device(name, remote_id, unit, kind="switch"):
    return {"name": name, "remote_id": remote_id, "unit": unit, "type": kind}


class DefaultNames(unittest.TestCase):
    def test_button_name_in_french(self):
        name = model.default_device_name("fr", "Salon", "switch", 1, set())
        self.assertEqual(name, "Salon – bouton 2")

    def test_regional_language_falls_back_to_its_base(self):
        self.assertEqual(model.default_device_name("pt-BR", "Sala", "light", 0, set()), "Sala – botão 1")

    def test_unknown_language_uses_english(self):
        self.assertEqual(model.default_device_name("xx", "Hall", "switch", 2, set()), "Hall – button 3")

    def test_whole_remote_types_take_the_remote_name(self):
        self.assertEqual(model.default_device_name("fr", "Salon", "remote", 0, set()), "Salon")
        self.assertEqual(model.default_device_name("fr", "Porte", "sensor", 0, set()), "Porte")
        self.assertEqual(model.default_device_name("fr", "Salon", "group", 0, set()), "Salon – G")

    def test_taken_names_get_a_number(self):
        taken = {"Salon – bouton 1", "Salon – bouton 1 (2)"}
        self.assertEqual(
            model.default_device_name("fr", "Salon", "switch", 0, taken), "Salon – bouton 1 (3)"
        )

    def test_remote_name_shows_the_masked_code(self):
        self.assertEqual(model.default_remote_name("fr", 0x1A4F6A6), "Télécommande ••F6A6")


class FindingRemotes(unittest.TestCase):
    def setUp(self):
        self.entry = Entry(
            a=Subentry("Salon", 0x1A4F6A6, {"d1": device("Lampe", 0x1A4F6A6, 0)}),
            b=Subentry("Mixte", 0x111, {"d2": device("Prise", 0x1A4F6A6, 1)}),
            c=Subentry("Garage", 0x222, {}),
            x=Subentry("Old", 0x1A4F6A6, {}, subentry_type="device"),
        )

    def test_remotes_using_a_code_include_their_devices_codes(self):
        self.assertEqual(model.remotes_with_code(self.entry, 0x1A4F6A6), ["a", "b"])
        self.assertEqual(model.remotes_with_code(self.entry, 0x222), ["c"])
        self.assertEqual(model.remotes_with_code(self.entry, 0x333), [])

    def test_devices_listed_once_with_their_remote(self):
        devices = {d.device_id: d.subentry_id for d in model.iter_devices(self.entry)}
        self.assertEqual(devices, {"d1": "a", "d2": "b"})

    def test_devices_at_an_address(self):
        self.assertEqual(model.devices_at(self.entry, 0x1A4F6A6, 0), ["Lampe"])
        self.assertEqual(model.devices_at(self.entry, 0x1A4F6A6, 0, exclude="d1"), [])

    def test_known_ids_cover_remotes_and_devices(self):
        self.assertEqual(model.known_remote_ids(self.entry), {0x1A4F6A6, 0x111, 0x222})


if __name__ == "__main__":
    unittest.main()
