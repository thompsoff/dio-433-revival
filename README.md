# DiO 433 Revival

Home Assistant integration for **self-learning 433.92 MHz** devices (KAKU / Nexa /
Chacon DiO 1.0 and compatible), through any Home Assistant `radio_frequency` radio.
Requires Home Assistant 2026.12 or newer. Brand names only indicate compatibility;
compatibility has not been tested brand by brand.

> Unofficial community project, not affiliated with or endorsed by Chacon. DiO is a
> trademark of its owner. Non-commercial hobby project, provided without warranty.
> Projet communautaire non officiel, sans lien avec Chacon. DiO est une marque de
> son titulaire. Wi-Fi DiO products are handled by the official "Chacon DiO"
> integration, not by this one.

## En français

- Un appui sur la télécommande suffit pour ajouter un appareil (ON et OFF sont déduits).
- Prises, lampes, variateurs, volets, radiateurs fil pilote, détecteurs, télécommandes.
- Télécommandes virtuelles pour remplacer une télécommande perdue.

Installation : [ajoutez ce dépôt dans la Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=thompsoff&repository=dio-433-revival&category=integration)
de Home Assistant, installez-le, redémarrez, puis
Paramètres > Appareils et services > Ajouter une intégration > « DiO 433 Revival ».
Ensuite, « Ajouter un appareil ».

La radio : un ESP32 + CC1101 avec le firmware de [firmware/](firmware/).

**Limites.** Le protocole n'a aucune sécurité : ne l'utilisez pas pour une serrure,
un portail ou une alarme. Les états sont supposés (la radio ne confirme rien).
Seule une prise a été essayée sur du matériel réel ; les volets, variateurs, fils pilotes
et détecteurs ne l'ont pas été.

## Development

    python -m unittest discover tests
    python tools/build_meta.py   # manifest and translations
