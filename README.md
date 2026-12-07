# DiO 433 Revival

[![Validate](https://github.com/thompsoff/dio-433-revival/actions/workflows/validate.yaml/badge.svg)](https://github.com/thompsoff/dio-433-revival/actions/workflows/validate.yaml)
![Home Assistant 2026.12+](https://img.shields.io/badge/Home%20Assistant-2026.12%2B-41BDF5)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Bring your old **433.92 MHz self-learning** plugs, lights, shutters and remotes back to life in
Home Assistant. DiO 433 Revival speaks the protocol used by Chacon DiO 1.0, KlikAanKlikUit (KAKU),
Nexa and compatible devices, and sends it through any radio Home Assistant knows through its
`radio_frequency` integration, for example a 10 € ESP32-C3 + CC1101 board running ESPHome.

- **One press to add a device**: press a button of its remote, the integration recognizes it.
- **No remote anymore?** Home Assistant creates its own code and pairs it with the receiver.
- **Everything in the UI**: no YAML, the integration is set up and its devices are added from Settings.
- **Two-way**: presses on a physical remote update the entities and can trigger automations.

> [!IMPORTANT]
> Unofficial community project, not affiliated with or endorsed by Chacon, KlikAanKlikUit or Nexa.
> Brand names only describe compatibility; compatibility has not been checked brand by brand.
> Non-commercial hobby project, provided without warranty. Wi-Fi DiO products are covered by the
> official "Chacon DiO" integration, not by this one.

## Contents

- [Supported devices](#supported-devices)
- [Requirements](#requirements)
- [Installation](#installation)
- [Build the radio: ESP32-C3 + CC1101](#build-the-radio-esp32-c3--cc1101)
- [Configuration](#configuration)
- [Actions](#actions)
- [Limitations and safety](#limitations-and-safety)
- [Troubleshooting](#troubleshooting)
- [Development](#development)

## Supported devices

Only devices that use the **self-learning** 433.92 MHz protocol (the receiver learns the code of
the remote; there are no code wheels or DIP switches). Other 433 MHz protocols are not supported.

| Device type in the UI | Home Assistant entities | Settings |
| --- | --- | --- |
| Plug / switch | `switch` | Frames per command |
| Light | `light` (on/off) | Frames per command |
| Dimmable light | `light` with brightness | Frames per command |
| Roller shutter | `cover` with an estimated position | Time to open, time to close, reversed wiring |
| Heater (pilot wire) | `select` with two heating modes | Mode set by ON, mode set by OFF |
| All devices of a remote (G button) | `switch` sending the group command | Frames per command |
| Remote used to trigger automations | `event` (button 1–16 or group, ON/OFF/dim) | — |
| Detector / door contact | `binary_sensor` (motion, door, window, presence) | Return to idle after N seconds |

Devices that transmit also get **Pair** and **Unpair** buttons (enabled by default only for devices
on a virtual remote) to teach or remove the code while the receiver is in learning mode.

The user interface is available in English, French, German, Dutch, Spanish, Italian and Portuguese.

## Requirements

- **Home Assistant 2026.12 or newer.**
- **A 433.92 MHz radio** exposed through `radio_frequency` (OOK modulation):
  - a *transmitter* to control devices;
  - a *receiver* to learn remotes, follow physical remotes, and use remotes and detectors.

  An ESPHome device with the `ir_rf_proxy` platform provides both. If you do not have one yet,
  [build one](#build-the-radio-esp32-c3--cc1101) for about 10 €.

## Installation

### Marketplace (recommended)

1. [![Open your Home Assistant instance and add this repository.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=thompsoff&repository=dio-433-revival&category=integration)
2. Install **DiO 433 Revival**, then restart Home Assistant.

### Manual

1. Copy the [`custom_components/dio_433_revival`](custom_components/dio_433_revival) folder into
   `/config/custom_components/` on your Home Assistant.
2. Restart Home Assistant.

## Build the radio: ESP32-C3 + CC1101

Skip this section if Home Assistant already has a 433.92 MHz radio.

### Parts

| Part | Notes |
| --- | --- |
| **ESP32-C3 Super Mini** | Wi-Fi microcontroller, 18 × 23 mm, USB-C. |
| **CC1101 module, 433 MHz** | 15 × 28 mm, 8-pin header, with its SMA antenna. Buy the **433 MHz** version: the same board exists for 315, 868 and 915 MHz with different components, and works poorly at 433 MHz. |
| 8 female-to-female jumper wires | Or solder the wires directly. |
| USB-C data cable and 5 V USB power supply | The cable must carry data for the first flash. |

### Wiring

![Wiring between the CC1101 module and the ESP32-C3 Super Mini](docs/images/wiring.svg)

| CC1101 pin | Signal | ESP32-C3 pin | Role |
| :---: | --- | :---: | --- |
| 1 | GND | **G** | Ground |
| 2 | VCC | **3.3** | Power supply, **3.3 V only, never 5 V** |
| 3 | GDO0 | **GPIO1** | Data sent (transmission) |
| 4 | CSN | **GPIO7** | SPI chip select |
| 5 | SCK | **GPIO4** | SPI clock |
| 6 | MOSI | **GPIO6** | SPI data to the CC1101 |
| 7 | MISO | **GPIO5** | SPI data from the CC1101 |
| 8 | GDO2 | **GPIO0** | Data received (reception) |

- Both boards are drawn to scale, component side up, with the ESP32-C3 USB-C port at the top.
- Pin numbers are printed next to the CC1101 header (1 and 2 at one end, 7 and 8 at the other).
  Some clones use another layout: always follow the labels printed on your board.
- Keep the antenna screwed on: without it the range drops to a few centimetres.
- Place the radio high and central in your home, antenna vertical, away from metal and from the
  Wi-Fi router.

### Flash the firmware

The firmware is [`firmware/esp32c3-cc1101-rf-proxy.yaml`](firmware/esp32c3-cc1101-rf-proxy.yaml).
It needs **ESPHome 2026.11 or newer**. The steps below use ESPHome Device Builder inside Home
Assistant; the ESPHome command line works too.

1. **Install ESPHome Device Builder** from the Home Assistant add-on store and open it.
2. **Add the secrets.** Click **Secrets** (top right) and add the four entries listed in
   [`firmware/secrets.yaml.example`](firmware/secrets.yaml.example): `wifi_ssid`,
   `wifi_password`, `api_encryption_key` and `fallback_ap_password`.
   `api_encryption_key` must be your own random key (32 bytes, base64); generate one with:

   ```sh
   python -c "import base64, secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"
   ```

   Keep the key: Home Assistant asks for it in step 6.
3. **Create the device.** Click **+ New device**, name it `rf-bridge`, choose **ESP32-C3**, then
   **Edit** it, replace the whole content with the firmware file, and **Save**.
4. **First install, over USB.** Plug the ESP32-C3 into the computer running your browser (Chrome or
   Edge), click **Install** › **Plug into this computer**, and pick its serial port. If no port shows
   up, unplug the board, hold its **BOOT** button while plugging it back in, and try again.
5. **Check the logs.** After the reboot, the board joins your Wi-Fi. Its logs must show the CC1101
   being set up, without errors. Later updates are sent over Wi-Fi.
6. **Add it to Home Assistant.** Go to **Settings › Devices & services**: the new ESPHome device
   **RF Bridge** appears under *Discovered*. Click **Add** and enter the API encryption key.
   It brings two entities, *CC1101 RF Transmitter* and *CC1101 RF Receiver*.

To give the board another name, change `name` and `friendly_name` under `substitutions:` at the top
of the YAML.

> [!NOTE]
> The `lambda` under `on_transmit` works around ESPHome 2026.11, where `cc1101.begin_tx` detaches
> the pulse generator from GDO0 and nothing is transmitted. Keep it until ESPHome fixes this.

## Configuration

### Set up the integration

1. **Settings › Devices & services › Add integration**, search for **DiO 433 Revival**.
2. Choose the transmitters and receivers to use. All 433.92 MHz radios found are selected.

To change the radios later, open the integration and choose **Reconfigure**.

### Remotes and devices

The integration page shows one card per **remote**, listing the devices it controls (one per
button). A remote is either a real one, learned by pressing its buttons, or a **virtual remote**
that only exists in Home Assistant, for receivers whose remote was lost.

### Add a device

On the integration page, click **Add a device**, choose the device type, then how to find its code:

- **Press its remote (recommended).** The integration listens for 30 seconds. Press a button of the
  remote once, ON or OFF, close to the radio: ON and OFF are both deduced from one press. If several
  signals are heard, pick yours from the list (the most frequent one is usually right).
- **Virtual remote (lost remote).** Home Assistant uses a code of its own: create a new virtual
  remote or reuse one, and pick a button number. Put the receiver in learning mode (its learn button,
  or unplug it and plug it back in; see its manual) and click **Send the pairing code** within a few
  seconds.
- **Type the code.** Enter a remote id (0 to 67108863, decimal or `0x…` hexadecimal) and a button
  number (1 to 16), found for example with the [`listen` action](#actions).

Then choose the remote that receives the device: a remote already using this code (listed first),
another remote, or a new one, which you name. Name the device, adjust its settings, and test it:
**Send ON** and **Send OFF** really operate the device. Save once it reacts.

A device left unnamed is called after its remote and button, for example *Living room – button 2*.
A new remote left unnamed is called after its code, for example *Remote ••F6A6*.

### Manage a remote

Click the cog of a remote card to:

- **add a device** to this remote: press its button, choose one of its 16 buttons, or type a code;
- **change a device**: its name and settings, or learn its button again;
- **remove devices**;
- **rename the remote**.

A device can also be deleted from its own device page. To restore a virtual remote after a
reinstall, add a device with **Type the code** and its old id (from the [`export` action](#actions)):
receivers that learned it obey again without pairing.

## Actions

These actions are reserved for administrators.

| Action | What it does |
| --- | --- |
| `dio_433_revival.send` | Sends a command: `remote_id`, `button` (1–16), `command` (`on`, `off`, `dim`), `level` (0–100 %, for `dim`), `group`, `repeats` (1–15 frames). |
| `dio_433_revival.listen` | Listens for `duration` seconds (1–30) and returns the signals heard: remote id, button, group, ON/OFF or dim level, number of frames. |
| `dio_433_revival.export` | Returns every remote with its devices and their settings, to keep a backup of the codes. |

```yaml
action: dio_433_revival.send
data:
  remote_id: "0x1A2B3C"
  button: 2
  command: dim
  level: 40
```

```yaml
action: dio_433_revival.listen
data:
  duration: 10
response_variable: heard
```

## Limitations and safety

- **No security.** The protocol has no encryption or authentication: anyone nearby can record and
  replay a command. Do not use it for locks, gates, garage doors or alarms.
- **Assumed states.** Receivers never confirm anything. Entity states follow the commands sent and
  the physical remote presses heard; a lost frame or a press out of range leaves them wrong.
- **Shared airtime.** At most 300 commands per hour are sent, to stay a polite user of the band.
- **Test coverage.** Every screen and device type was tested on Home Assistant 2026.12.0, but only
  a plug was tried on real hardware. Shutters, dimmers, pilot-wire heaters and detectors were not;
  reports are welcome in the [issues](https://github.com/thompsoff/dio-433-revival/issues).

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| "No 433.92 MHz radio found" when adding the integration | The ESPHome device is not added to Home Assistant, is offline, or its YAML has no `radio_frequency` / `ir_rf_proxy` section. |
| "Nothing received" while learning | Remote battery; press during the 30 seconds, close to the radio; a receiver is selected in the integration; the remote really is self-learning. |
| The device does not react | Antenna screwed on; radio closer; raise *Frames per command*; for a virtual remote, pair again while the receiver is in learning mode. |
| Nothing is transmitted at all | The `on_transmit` lambda is missing from the firmware (see the note in [Flash the firmware](#flash-the-firmware)). |
| The board is not seen over USB | Use a data cable; hold **BOOT** while plugging it in; use Chrome or Edge. |

## Development

```text
custom_components/dio_433_revival/   the integration
firmware/                            ESPHome firmware for the ESP32-C3 + CC1101 radio
docs/images/                         wiring diagram used in this README
tests/                               unit tests (protocol, translations)
tools/                               generators for the manifest, translations and icon
```

```sh
python -m unittest discover tests
```

Texts, translations, `manifest.json`, `services.yaml` and `hacs.json` are generated: edit
[`tools/build_meta.py`](tools/build_meta.py) (English and French) and
[`tools/more_languages.py`](tools/more_languages.py) (other languages), then run:

```sh
python tools/build_meta.py
```

## License

[MIT](LICENSE). DiO is a trademark of its owner; this project is not affiliated with it.
