# Clawd: "finished product" spec

A Secret Santa gift, due **December 15, 2026**.

## Setup flow

A single command, `clawd setup`, that guides step by step:

1. **Pairing**, always, over USB as well as Bluetooth. Clawd shows a 6-digit code that you type into the tool. Clawd then remembers this computer.
2. **Claude Code plugin** (for the quota): the tool asks for consent before installing it.
3. **Autostart**: the tool asks for consent, then installs it for the system:
   - Linux: systemd user service;
   - macOS: LaunchAgent;
   - Nix (home-manager or NixOS module): the service is declared in the config, and the tool detects it instead of installing it.
4. **Welcome**: an animation on Clawd, and "all set".

## Principles

- **Settings are changed from the tool** (`clawd config`). Clawd keeps its own in flash: brightness, orange, timings.
- **Factory reset over USB only** (`clawd reset`). No need to open the case, and nobody can reset it remotely over Bluetooth.
- **Open-space security**:
  - Clawd only obeys paired computers;
  - Bluetooth is encrypted;
  - pairing uses a code shown on the screen.
- **Nothing breaks silently.** If some data is missing (the quota, say), its display disappears and the rest keeps going. `clawd doctor` explains what is wrong.
- One command layer on Clawd, whatever the transport (USB, Bluetooth).

## Tool commands

| Command | Role |
|---|---|
| `clawd setup` | setup and pairing wizard |
| `clawd run` | the background service (started by autostart) |
| `clawd status` | what Clawd shows and why |
| `clawd config [key] [value]` | show or change settings |
| `clawd reset` | factory reset (USB only) |
| `clawd doctor` | diagnostics |
| `clawd uninstall` | removes the service and the plugin |

## Priorities until the 15th

- **Must have**:
  - pairing;
  - Bluetooth;
  - `setup` with consent prompts;
  - Linux and Nix autostart;
  - Claude states;
  - basic settings;
  - USB reset;
  - welcome animation;
  - quota through the plugin.
- **If time allows**:
  - `doctor` and `uninstall`;
  - macOS LaunchAgent;
  - firmware updates from the tool.
- **Later**: the PDF guide.
