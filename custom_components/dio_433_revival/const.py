"""Constants."""

from homeassistant.const import Platform

DOMAIN = "dio_433_revival"
FREQUENCY = 433_920_000
TIMEBASE_US = 250
DEFAULT_REPEATS = 6
PAIRING_REPEATS = 10
LISTEN_SECONDS = 30
MAX_COMMANDS_PER_HOUR = 300

# A sub-entry is one remote (learned, virtual or typed) holding its devices
SUBENTRY_REMOTE = "remote"
SUBENTRY_DEVICE = "device"  # version 1 only: one sub-entry per device

CONF_TRANSMITTERS = "transmitters"
CONF_RECEIVERS = "receivers"
CONF_TYPE = "type"
CONF_REMOTE_ID = "remote_id"
CONF_UNIT = "unit"
CONF_REPEATS = "repeats"
CONF_TRANSMITTER = "transmitter"
CONF_VIRTUAL = "virtual"
CONF_TRAVEL_UP = "travel_up"
CONF_TRAVEL_DOWN = "travel_down"
CONF_INVERT = "invert"
CONF_MODE_ON = "mode_on"
CONF_MODE_OFF = "mode_off"
CONF_SENSOR_CLASS = "sensor_class"
CONF_AUTO_OFF = "auto_off"
CONF_DEVICES = "devices"
CONF_NAME = "name"

TYPE_SWITCH = "switch"
TYPE_LIGHT = "light"
TYPE_DIMMER = "dimmer"
TYPE_COVER = "cover"
TYPE_HEATER = "heater"
TYPE_GROUP = "group"
TYPE_REMOTE = "remote"
TYPE_SENSOR = "sensor"

DEVICE_TYPES = [
    TYPE_SWITCH,
    TYPE_LIGHT,
    TYPE_DIMMER,
    TYPE_COVER,
    TYPE_HEATER,
    TYPE_GROUP,
    TYPE_REMOTE,
    TYPE_SENSOR,
]
RECEIVE_ONLY_TYPES = {TYPE_REMOTE, TYPE_SENSOR}
HEATER_MODES = ["comfort", "eco", "frost_protection", "off"]
SENSOR_CLASSES = ["motion", "door", "window", "occupancy"]

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.COVER,
    Platform.EVENT,
    Platform.LIGHT,
    Platform.SELECT,
    Platform.SWITCH,
]

# Names given when the user leaves them empty, by Home Assistant language
REMOTE_NAME = {
    "en": "Remote {code}",
    "fr": "Télécommande {code}",
    "nl": "Afstandsbediening {code}",
    "de": "Fernbedienung {code}",
    "es": "Mando {code}",
    "it": "Telecomando {code}",
    "pt": "Comando {code}",
}
BUTTON_NAME = {
    "en": "{remote} – button {button}",
    "fr": "{remote} – bouton {button}",
    "nl": "{remote} – knop {button}",
    "de": "{remote} – Taste {button}",
    "es": "{remote} – botón {button}",
    "it": "{remote} – tasto {button}",
    "pt": "{remote} – botão {button}",
}
