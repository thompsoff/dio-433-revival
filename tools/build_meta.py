"""Generate manifest, translations, services.yaml and icons. Run after editing texts."""

import json
from pathlib import Path

from more_languages import LANGUAGES, TEXTS

ROOT = Path(__file__).parents[1]
PKG = ROOT / "custom_components" / "dio_433_revival"
REPO = "https://github.com/thompsoff/dio-433-revival"


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = data if isinstance(data, str) else json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


write(PKG / "manifest.json", {
    "domain": "dio_433_revival",
    "name": "DiO 433 Revival",
    "after_dependencies": ["esphome"],
    "codeowners": ["@thompsoff"],
    "config_flow": True,
    "dependencies": ["radio_frequency"],
    "documentation": REPO,
    "integration_type": "hub",
    "iot_class": "assumed_state",
    "issue_tracker": REPO + "/issues",
    "requirements": [],
    "single_config_entry": True,
    "version": "0.1.0",
})
write(ROOT / "hacs.json", {"name": "DiO 433 Revival", "homeassistant": "2026.12.0"})


def texts(language: str) -> dict:
    def t(english: str, french: str) -> str:
        if language in LANGUAGES:
            return TEXTS[english][LANGUAGES.index(language)]
        return french if language == "fr" else english

    radios = {
        "title": t("Radios", "Radios"),
        "description": t(
            "Choose the 433 MHz radios to use. Works with KAKU, Nexa and Chacon DiO self-learning devices.",
            "Choisissez les radios 433 MHz à utiliser. Fonctionne avec les appareils auto-apprenants KAKU, Nexa et Chacon DiO.",
        ),
        "data": {
            "transmitters": t("Transmitters", "Émetteurs"),
            "receivers": t("Receivers (needed to learn remotes)", "Récepteurs (nécessaires pour apprendre les télécommandes)"),
        },
    }
    button_number = t("Button number (1 to 16)", "Numéro de bouton (1 à 16)")
    button_help = t(
        "A remote has 16 buttons, each with its own ON and OFF. Give each device its own number: devices sharing a number react together.",
        "Une télécommande a 16 boutons, chacun avec son ON et son OFF. Donnez à chaque appareil son propre numéro : les appareils qui partagent un numéro réagissent ensemble.",
    )
    device_steps = {
        "user": {
            "title": t("Add a device", "Ajouter un appareil"),
            "data": {"type": t("Device type", "Type d'appareil"), "method": t("How to find its code", "Comment trouver son code")},
        },
        "reconfigure": {
            "title": "{remote}",
            "menu_options": {
                "add": t("Add a device to this remote", "Ajouter un appareil à cette télécommande"),
                "edit": t("Change a device", "Modifier un appareil"),
                "remove": t("Remove devices", "Retirer des appareils"),
                "rename": t("Rename the remote", "Renommer la télécommande"),
            },
        },
        "add": {
            "title": t("Add a device to {remote}", "Ajouter un appareil à {remote}"),
            "data": {"type": t("Device type", "Type d'appareil"), "method": t("How to find its code", "Comment trouver son code")},
        },
        "button": {
            "title": t("Choose the button", "Choisir le bouton"),
            "description": t(
                "Remote {remote} (code {code}). Pick one of its 16 buttons.",
                "Télécommande {remote} (code {code}). Choisissez l'un de ses 16 boutons.",
            ),
            "data": {"button": button_number},
            "data_description": {"button": button_help},
        },
        "edit": {
            "title": t("Change a device", "Modifier un appareil"),
            "data": {"device": t("Device", "Appareil")},
        },
        "edit_menu": {
            "title": "{name}",
            "menu_options": {
                "details": t("Change name and settings", "Modifier le nom et les réglages"),
                "listen": t("Learn the remote button again", "Réapprendre le bouton de la télécommande"),
            },
        },
        "remove": {
            "title": t("Remove devices", "Retirer des appareils"),
            "description": t(
                "The selected devices and their entities are deleted. Receivers keep their pairing.",
                "Les appareils sélectionnés et leurs entités sont supprimés. Les récepteurs gardent leur appairage.",
            ),
            "data": {"devices": t("Devices to remove", "Appareils à retirer")},
        },
        "rename": {
            "title": t("Rename the remote", "Renommer la télécommande"),
            "data": {"name": t("Name", "Nom")},
        },
        "destination": {
            "title": t("Which remote?", "Quelle télécommande ?"),
            "description": t(
                "Code {code}, button {button}. Remotes already using this code: {detected}. Leave the name empty to call a new remote “{default}”.",
                "Code {code}, bouton {button}. Télécommandes utilisant déjà ce code : {detected}. Laissez le nom vide pour appeler une nouvelle télécommande « {default} ».",
            ),
            "data": {
                "remote": t("Add the device to", "Ajouter l'appareil à"),
                "name": t("Name of the new remote", "Nom de la nouvelle télécommande"),
            },
        },
        "heard": {
            "title": t("Nothing received", "Aucun signal reçu"),
            "description": t(
                "No self-learning signal was heard. Check the remote battery, move closer to the radio, and press the button during the listening step. Other 433 MHz protocols are not supported.",
                "Aucun signal auto-apprenant n'a été entendu. Vérifiez la pile de la télécommande, rapprochez-vous de la radio et appuyez pendant l'écoute. Les autres protocoles 433 MHz ne sont pas pris en charge.",
            ),
            "menu_options": {"listen": t("Listen again", "Réécouter"), "manual": t("Type the code", "Saisir le code")},
        },
        "pick": {
            "title": t("Several signals heard", "Plusieurs signaux entendus"),
            "description": t(
                "Pick your button (remote · button · number of frames). The most frequent is usually the right one.",
                "Choisissez votre bouton (télécommande · bouton · nombre de trames). Le plus fréquent est généralement le bon.",
            ),
            "data": {"signal": t("Signal", "Signal")},
        },
        "virtual": {
            "title": t("Virtual remote", "Télécommande virtuelle"),
            "description": t(
                "Home Assistant will use its own code, which you will then teach to the receiver. Create a new virtual remote or reuse one.",
                "Home Assistant utilisera son propre code, que vous apprendrez ensuite au récepteur. Créez une télécommande virtuelle ou reprenez-en une.",
            ),
            "data": {"remote": t("Virtual remote", "Télécommande virtuelle"), "button": button_number},
            "data_description": {"button": button_help},
        },
        "manual": {
            "title": t("Type the code", "Saisir le code"),
            "data": {"remote_id": t("Remote id (decimal or 0x…)", "Identifiant de télécommande (décimal ou 0x…)"), "button": button_number},
            "data_description": {"button": t(
                "Which ON/OFF pair of the remote to use. The first one is 1.",
                "La paire ON/OFF de la télécommande à utiliser. La première porte le numéro 1.",
            )},
        },
        "details": {
            "title": t("Settings", "Réglages"),
            "description": t(
                "Remote {remote} · code {code} · button {button}. ON and OFF are deduced automatically. Already used by: {used_by}",
                "Télécommande {remote} · code {code} · bouton {button}. ON et OFF sont déduits automatiquement. Déjà utilisé par : {used_by}",
            ),
            "data": {
                "name": t("Name (empty: remote name and button)", "Nom (vide : nom de la télécommande et bouton)"),
                "repeats": t("Frames per command", "Trames par commande"),
                "transmitter": t("Transmitter (empty: automatic)", "Émetteur (vide : automatique)"),
                "travel_up": t("Time to open", "Durée de montée"),
                "travel_down": t("Time to close", "Durée de descente"),
                "invert": t("OFF opens (reversed wiring)", "OFF fait monter (sens inversé)"),
                "mode_on": t("Mode set by ON", "Mode obtenu avec ON"),
                "mode_off": t("Mode set by OFF", "Mode obtenu avec OFF"),
                "sensor_class": t("Detector kind", "Genre de détecteur"),
                "auto_off": t("Return to idle after (0: wait for OFF)", "Retour au repos après (0 : attendre OFF)"),
            },
        },
        "pair": {
            "title": t("Pair the receiver", "Appairer le récepteur"),
            "description": t(
                "Put the receiver in learning mode (its learn button, or unplug and plug it back — see its manual), then send the code within a few seconds.",
                "Mettez le récepteur en mode apprentissage (son bouton d'apprentissage, ou débrancher puis rebrancher selon sa notice), puis envoyez le code dans les secondes qui suivent.",
            ),
            "menu_options": {"pair_send": t("Send the pairing code", "Envoyer le code d'appairage"), "test": t("Skip", "Passer")},
        },
        "test": {
            "title": t("Test {name}", "Tester {name}"),
            "description": t(
                "These buttons really operate the device. Check that it reacts, then save.",
                "Ces boutons actionnent réellement l'appareil. Vérifiez qu'il réagit, puis enregistrez.",
            ),
            "menu_options": {
                "test_on": t("Send ON", "Envoyer ON"),
                "test_off": t("Send OFF", "Envoyer OFF"),
                "save": t("Save", "Sauvegarder"),
                "pair": t("Pair again", "Recommencer l'appairage"),
                "listen": t("Listen again", "Réécouter"),
            },
        },
    }
    events = {}
    for state, label in (("on", "ON"), ("off", "OFF"), ("dim", t("dim", "variation"))):
        for unit in range(1, 17):
            events[f"button_{unit}_{state}"] = f"{t('Button', 'Bouton')} {unit} {label}"
        events[f"group_{state}"] = f"{t('All', 'Groupe')} {label}"
    modes = {
        "comfort": t("Comfort", "Confort"),
        "eco": t("Eco", "Éco"),
        "frost_protection": t("Frost protection", "Hors-gel"),
        "off": t("Off", "Arrêt"),
    }
    return {
        "config": {
            "step": {"user": radios, "reconfigure": radios},
            "error": {"required": t("Required", "Obligatoire")},
            "abort": {
                "no_transmitter": t(
                    "No 433.92 MHz radio found. Add an ESPHome device with ir_rf_proxy first.",
                    "Aucune radio 433,92 MHz trouvée. Ajoutez d'abord un appareil ESPHome avec ir_rf_proxy.",
                ),
                "reconfigure_successful": t("Saved", "Enregistré"),
                "single_instance_allowed": t("Already configured", "Déjà configuré"),
            },
        },
        "config_subentries": {
            "remote": {
                "entry_type": t("Remote", "Télécommande"),
                "initiate_flow": {"user": t("Add a device", "Ajouter un appareil"), "reconfigure": t("Manage", "Gérer")},
                "step": device_steps,
                "progress": {
                    "listening": t(
                        "Press the button of your remote now (ON or OFF), close to the radio. Listening for 30 seconds…",
                        "Appuyez maintenant sur le bouton de votre télécommande (ON ou OFF), près de la radio. Écoute pendant 30 secondes…",
                    )
                },
                "error": {
                    "required": t("Required", "Obligatoire"),
                    "invalid_remote_id": t("Number from 0 to 67108863", "Nombre de 0 à 67108863"),
                    "same_mode": t("Choose two different modes", "Choisissez deux modes différents"),
                },
                "abort": {
                    "reconfigure_successful": t("Saved", "Enregistré"),
                    "device_added": t("Device added to “{remote}”.", "Appareil ajouté à « {remote} »."),
                    "not_loaded": t("The integration is not running", "L'intégration n'est pas démarrée"),
                },
            },
        },
        "selector": {
            "virtual_remote": {"options": {"new": t("Create a new virtual remote…", "Créer une nouvelle télécommande…")}},
            "remote_target": {"options": {"new": t("A new remote", "Une nouvelle télécommande")}},
            "device_type": {"options": {
                "switch": t("Plug / switch", "Prise / interrupteur"),
                "light": t("Light", "Lampe"),
                "dimmer": t("Dimmable light", "Lampe à variateur"),
                "cover": t("Roller shutter", "Volet roulant"),
                "heater": t("Heater (pilot wire)", "Radiateur (fil pilote)"),
                "group": t("All devices of a remote (G button)", "Tous les appareils d'une télécommande (bouton G)"),
                "remote": t("Remote used to trigger automations", "Télécommande pour déclencher des automatisations"),
                "sensor": t("Detector / door contact", "Détecteur / contact d'ouverture"),
            }},
            "method": {"options": {
                "learn": t("Press its remote (recommended)", "Appuyer sur sa télécommande (recommandé)"),
                "virtual": t("Virtual remote (lost remote)", "Télécommande virtuelle (télécommande perdue)"),
                "manual": t("Type the code", "Saisir le code"),
            }},
            "method_add": {"options": {
                "learn": t("Press the button on the remote (recommended)", "Appuyer sur le bouton de la télécommande (recommandé)"),
                "button": t("Choose a button of this remote", "Choisir un bouton de cette télécommande"),
                "manual": t("Type the code", "Saisir le code"),
            }},
            "heater_mode": {"options": modes},
            "sensor_class": {"options": {
                "motion": t("Motion", "Mouvement"),
                "door": t("Door", "Porte"),
                "window": t("Window", "Fenêtre"),
                "occupancy": t("Presence / doorbell", "Présence / sonnette"),
            }},
        },
        "entity": {
            "select": {"heating_mode": {"name": t("Heating mode", "Mode de chauffage"), "state": modes}},
            "button": {
                "pair": {"name": t("Pair (send ON)", "Appairer (envoie ON)")},
                "unpair": {"name": t("Unpair (send OFF)", "Désappairer (envoie OFF)")},
            },
            "event": {"remote": {"name": t("Button", "Bouton"), "state_attributes": {"event_type": {"state": events}}}},
        },
        "services": {
            "send": {
                "name": t("Send a command", "Envoyer une commande"),
                "description": t("Sends a self-learning command.", "Émet une commande auto-apprenante."),
                "fields": {
                    "remote_id": {"name": t("Remote id", "Identifiant"), "description": t("Decimal or 0x…", "Décimal ou 0x…")},
                    "button": {"name": t("Button", "Bouton"), "description": "1-16"},
                    "command": {"name": t("Command", "Commande"), "description": "on, off, dim"},
                    "level": {"name": t("Level", "Niveau"), "description": t("For dim, in %", "Pour dim, en %")},
                    "group": {"name": t("Group", "Groupe"), "description": t("All buttons", "Tous les boutons")},
                    "repeats": {"name": t("Frames", "Trames"), "description": "1-15"},
                },
            },
            "listen": {
                "name": t("Listen", "Écouter"),
                "description": t("Returns the signals heard.", "Renvoie les signaux entendus."),
                "fields": {"duration": {"name": t("Duration", "Durée"), "description": t("Seconds", "Secondes")}},
            },
            "export": {
                "name": t("Export codes", "Exporter les codes"),
                "description": t(
                    "Returns all remotes with their devices, to keep a backup.",
                    "Renvoie toutes les télécommandes et leurs appareils, pour les sauvegarder.",
                ),
            },
        },
        "exceptions": {
            "no_transmitter": {"message": t("No radio transmitter is available", "Aucun émetteur radio disponible")},
            "rate_limited": {"message": t("Too many radio commands in one hour", "Trop de commandes radio en une heure")},
            "not_loaded": {"message": t("DiO 433 Revival is not set up", "DiO 433 Revival n'est pas configuré")},
            "invalid_remote_id": {"message": t("Invalid remote id", "Identifiant de télécommande invalide")},
        },
    }


for language in ("en", "fr", *LANGUAGES):
    write(PKG / "translations" / f"{language}.json", texts(language))
write(PKG / "icons.json", {
    "services": {
        "send": {"service": "mdi:radio-tower"},
        "listen": {"service": "mdi:ear-hearing"},
        "export": {"service": "mdi:export"},
    },
    "entity": {
        "button": {"pair": {"default": "mdi:link-variant"}, "unpair": {"default": "mdi:link-variant-off"}},
        "select": {"heating_mode": {"default": "mdi:radiator"}},
        "event": {"remote": {"default": "mdi:remote"}},
    },
})
write(PKG / "services.yaml", """send:
  fields:
    remote_id:
      required: true
      selector:
        text:
    button:
      default: 1
      selector:
        number:
          min: 1
          max: 16
    command:
      required: true
      selector:
        select:
          options: ["on", "off", "dim"]
    level:
      selector:
        number:
          min: 0
          max: 100
          unit_of_measurement: "%"
    group:
      default: false
      selector:
        boolean:
    repeats:
      default: 6
      selector:
        number:
          min: 1
          max: 15
listen:
  fields:
    duration:
      default: 10
      selector:
        number:
          min: 1
          max: 30
          unit_of_measurement: s
export:
""")
