# Clawd : cahier des charges « produit fini »

Cadeau du Père Noël secret, à livrer le **15 décembre 2026**.

## Parcours d'installation

Une seule commande, `clawd setup`, qui guide pas à pas :

1. **Appairage**, toujours, en USB comme en Bluetooth. Clawd affiche un code à 6 chiffres, qu'on tape dans l'outil. Clawd retient ensuite cet ordinateur.
2. **Plugin Claude Code** (pour le quota) : l'outil demande l'accord avant de l'installer.
3. **Démarrage automatique** : l'outil demande l'accord, puis l'installe selon le système :
   - Linux : service systemd utilisateur ;
   - macOS : LaunchAgent ;
   - Nix (module home-manager ou NixOS) : le service est déclaré dans la config, et l'outil le détecte au lieu de l'installer.
4. **Bienvenue** : une animation sur Clawd, et « c'est prêt ».

## Principes

- **Les réglages se changent depuis l'outil** (`clawd config`). Clawd garde les siens en mémoire : luminosité, orange, délais.
- **Réinitialisation par USB uniquement** (`clawd reset`). Pas besoin d'ouvrir le boîtier, et personne ne peut le réinitialiser à distance en Bluetooth.
- **Sécurité en open space** :
  - Clawd n'obéit qu'aux ordinateurs appairés ;
  - le Bluetooth est chiffré ;
  - l'appairage se fait par un code affiché sur l'écran.
- **Rien ne casse en silence.** Si une info manque (le quota par exemple), son affichage disparaît et le reste continue. `clawd doctor` explique ce qui ne va pas.
- Une même couche de commandes côté Clawd, quel que soit le transport (USB, Bluetooth).

## Commandes de l'outil

| Commande | Rôle |
|---|---|
| `clawd setup` | assistant d'installation et d'appairage |
| `clawd run` | le service en fond (lancé par le démarrage automatique) |
| `clawd status` | ce que Clawd affiche et pourquoi |
| `clawd config [clé] [valeur]` | voir ou changer les réglages |
| `clawd reset` | réinitialisation d'usine (USB seulement) |
| `clawd doctor` | diagnostic |
| `clawd uninstall` | retire le service et le plugin |

## Priorités jusqu'au 15

- **Indispensable** :
  - appairage ;
  - Bluetooth ;
  - `setup` avec les demandes d'accord ;
  - démarrage automatique Linux et Nix ;
  - états de Claude ;
  - réglages de base ;
  - reset USB ;
  - animation de bienvenue ;
  - quota via le plugin.
- **Si le temps le permet** :
  - `doctor` et `uninstall` ;
  - LaunchAgent macOS ;
  - mise à jour du firmware depuis l'outil.
- **Après** : le tuto PDF.
