# Clawd desk buddy

Un petit Clawd orange (ESP32-C3 Super Mini + écran ST7789 1,54") qui montre ce que fait Claude Code :
il tape quand Claude travaille, il attend ta réponse, il est content quand c'est fini, il dort quand
l'ordinateur est loin. En bas, le quota Claude sur 5 h.

## Installer l'outil `clawd`

Avec Nix (Linux ou macOS) :

```sh
nix profile add github:alexpill/clawd#clawd     # ou: nix profile install …
clawd setup
```

`clawd setup` guide tout, pas à pas :

1. **Appairage** : Clawd branché en USB ou allumé à côté (Bluetooth). Il affiche un code à 6 chiffres,
   tu le tapes. Sans appairage, Clawd ne répond à personne.
2. **Quota** : propose d'installer un petit plugin Claude Code qui écrit le quota 5 h dans
   `~/.claude/clawd/quota.json`. Pas de réseau, pas d'identifiant. Tu peux refuser.
3. **Démarrage automatique** : propose un service (systemd utilisateur sous Linux, LaunchAgent sous
   macOS). Tu peux refuser et lancer `clawd run` toi-même.

### Avec home-manager

```nix
{
  inputs.clawd.url = "github:alexpill/clawd";
  # …
  imports = [ inputs.clawd.homeManagerModules.default ];
  services.clawd.enable = true;
}
```

Le service est alors géré par ta config ; `clawd setup` le voit et ne fait plus que l'appairage et le plugin.

## Commandes

| Commande | Rôle |
|---|---|
| `clawd setup` | installation et appairage, pas à pas |
| `clawd status` | sessions Claude, quota, ce que Clawd affiche |
| `clawd config` | voir les réglages |
| `clawd config luminosite 60` | luminosité en % |
| `clawd config couleur` | choisir l'orange qui va avec le boîtier (mire à l'écran) |
| `clawd config sommeil 90` | secondes sans ordinateur avant de dormir |
| `clawd config fini 15` | minutes d'affichage de « fini » |
| `clawd config quota off` | cacher la barre de quota |
| `clawd demo` | fait défiler les états pendant une minute |
| `clawd doctor` | diagnostic, avec des pistes |
| `clawd reset` | réinitialisation d'usine, **par câble USB seulement** |
| `clawd uninstall` | retire service, plugin et appairage de cet ordinateur |

`clawd run` est le service lui-même. Un seul programme parle à Clawd ; les autres commandes passent par lui.

## Linux : accès au port USB

- Ubuntu/Kubuntu : `sudo usermod -aG dialout $USER`, puis déconnexion/reconnexion.
- NixOS : `users.users.<toi>.extraGroups = [ "dialout" ];`

Le Bluetooth passe par BlueZ : il doit être activé (`bluetoothctl power on`).

## Développement (firmware)

```sh
nix develop          # shell avec arduino-cli, Python et la commande clawd du dépôt
clawd-setup          # 1re fois : core esp32 + bibliothèques (dans ./.arduino)
clawd-flash clawd    # compile et téléverse sketches/clawd
clawd-monitor        # moniteur série à 115200 bauds
```

Dans ce shell, `clawd` lance le code de `bridge/` tel quel. Le port est détecté tout seul ; sinon
`PORT=/dev/ttyACM0 clawd-flash clawd`. Tout (core, toolchain, bibliothèques) va dans `./.arduino`.

Si le téléversement échoue : maintiens BOOT, appuie puis relâche RESET, relâche BOOT, relance.

Protocole (USB et Bluetooth, une commande par ligne) : `hello`, `pair start`, `pair <code> <nom>`,
`auth <id> <hmac>`, puis `state idle|working|waiting|done|sleep`, `quota <0-100|off>`, `set`, `get`,
`mire`, `welcome`, `demo`, `hosts`, `forget <id>`, `info`. `reset` n'est accepté qu'en USB.

## Crédits

Le boîtier, le logo (`sketches/clawd/logo.h`) et le firmware d'origine (`sketches/clawd_mochi/`) viennent de
[clawd-mochi](https://github.com/yousifamanuel/clawd-mochi) de Yousuf Amanuel, sous licence MIT
(voir [LICENSE-clawd-mochi](LICENSE-clawd-mochi)). Claude et Claude Code sont des produits d'Anthropic ;
ce projet est perso et non officiel.

Le guide de démarrage illustré est dans [docs/guide/clawd-guide.pdf](docs/guide/clawd-guide.pdf)
(`python3 docs/guide/make_guide.py` pour le régénérer).
