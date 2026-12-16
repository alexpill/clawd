# Clawd desk buddy

A little orange Clawd (ESP32-C3 Super Mini + 1.54" ST7789 screen) that shows what Claude Code is doing:
it types while Claude works, waves when Claude needs your answer, beams when it's done, and sleeps when
the computer is away. At the bottom, your Claude 5-hour quota.

<p align="center">
  <a href="docs/video/clawd-promo-en.mp4"><img src="docs/video/clawd-promo.jpg" width="720" alt="Clawd promo video: click to watch"></a><br>
  <a href="docs/video/clawd-promo-en.mp4">▶ Watch the video (32 s)</a> · <a href="docs/video/clawd-promo-fr.mp4">version française</a>
</p>

<p align="center"><a href="docs/guide/clawd-guide.pdf">📖 Illustrated getting-started guide (PDF)</a></p>

## Install the `clawd` tool

With Nix (Linux or macOS):

```sh
nix profile add github:alexpill/clawd#clawd     # or: nix profile install …
clawd setup
```

Without Nix, it's a regular Python package (Python 3.10+), installable with
[uv](https://docs.astral.sh/uv/) or [pipx](https://pipx.pypa.io/):

```sh
uv tool install "git+https://github.com/alexpill/clawd#subdirectory=bridge"
# or: pipx install "git+https://github.com/alexpill/clawd#subdirectory=bridge"
clawd setup
```

Nix is only required to build and flash the firmware (see [Development](#development-firmware)).

`clawd setup` walks you through everything:

1. **USB cable** (Linux only): if Clawd is plugged in but its port is not open to you, offers a udev
   rule for this Clawd (see [Linux: USB port access](#linux-usb-port-access)). Default: no, and Clawd
   then works over Bluetooth.
2. **Pairing**: Clawd plugged in over USB or powered on nearby (Bluetooth). It shows a 6-digit code,
   you type it. Without pairing, Clawd answers nobody.
3. **Quota**: offers to install a small Claude Code plugin that writes the 5-hour quota to
   `~/.claude/clawd/quota.json`. No network, no credentials. You can say no.
4. **Autostart**: offers a service (systemd user unit on Linux, LaunchAgent on macOS). You can say no
   and run `clawd run` yourself.

### With home-manager

```nix
{
  inputs.clawd.url = "github:alexpill/clawd";
  # …
  imports = [ inputs.clawd.homeManagerModules.default ];
  services.clawd.enable = true;
}
```

The service is then managed by your config; `clawd setup` notices and only handles pairing and the plugin.

## Commands

| Command | What it does |
|---|---|
| `clawd setup` | step-by-step setup and pairing |
| `clawd status` | Claude sessions, quota, what Clawd shows |
| `clawd config` | show the settings |
| `clawd config brightness 60` | brightness in % |
| `clawd config color` | pick the orange that matches the case (swatches on screen) |
| `clawd config sleep 90` | seconds without a computer before sleeping |
| `clawd config done 15` | minutes `done` stays on screen |
| `clawd config quota off` | hide the quota bar |
| `clawd config touch off` | stop feeling a hand on its head (experimental, see below) |
| `clawd demo` | cycle through the states for a minute |
| `clawd doctor` | diagnostics, with hints |
| `clawd reset` | factory reset, **over USB only** |
| `clawd uninstall` | remove service, plugin, pairing, USB rule and every file from this computer |

`clawd run` is the service itself. Only one program talks to Clawd; the other commands go through it.

## How it works

- **State** comes from Claude Code's own session registry (`~/.claude/sessions/`, the same data as
  `claude agents --json`), plus the sessions Claude Desktop runs in its Cowork VM: no hooks to configure. Several sessions? The most urgent wins: waiting, then working.
- **Quota** comes from the optional Claude Code plugin, which saves the `rateLimits` Claude Code already
  receives.
- **Link**: USB serial or Bluetooth LE, same line protocol. The service prefers USB and falls back to
  Bluetooth on its own.
- **Petting** (experimental): Clawd listens passively to the Wi-Fi traffic around it (no network
  joined, no password) and shows happy `^ ^` eyes and hearts when the signal of the nearby
  transmitters drops all at once, as a hand on its head makes it do. It depends on 2.4 GHz traffic
  near the desk and can miss or invent a caress. `sketches/clawd_csi` is the test bench.
- **Security**: code pairing shown on the screen, a per-computer secret key, an HMAC-SHA256 challenge on
  every connection, an encrypted BLE link. A factory reset is only accepted over USB, so nobody can reset
  it from across the open space.

## Linux: USB port access

Linux only lets root and the `dialout` group open `/dev/ttyACM*`. Without access, Clawd simply works over
Bluetooth. To use the cable too, `clawd setup` offers (default: no) a udev rule, shows it, and installs it
with `sudo` only if you agree:

```
SUBSYSTEM=="tty", ATTRS{idVendor}=="303a", ATTRS{idProduct}=="1001", ATTRS{serial}=="<your Clawd>", TAG+="uaccess", ENV{ID_MM_DEVICE_IGNORE}="1"
```

- It matches your Clawd only, by its USB serial number.
- `uaccess` is the standard tag Linux already uses for webcams, sound cards and security keys: only the
  person logged in at the screen gets access, and only while logged in. That is narrower than the
  `dialout` group, which opens every serial port, all the time, to remote sessions too.
- `ID_MM_DEVICE_IGNORE` keeps ModemManager from probing Clawd as a modem.
- `clawd uninstall` removes it.

On NixOS, `clawd setup` prints the configuration to add instead of writing to `/etc`. The `dialout` group
works too (`sudo usermod -aG dialout $USER`, then reboot: the background service keeps its old groups
until every session is closed).

Bluetooth goes through BlueZ and must be on (`bluetoothctl power on`).

## Development (firmware)

```sh
nix develop          # shell with arduino-cli, Python and the repo's clawd command
clawd-setup          # first time: esp32 core + libraries (into ./.arduino)
clawd-flash          # build and upload sketches/clawd
clawd-monitor        # serial monitor at 115200 baud
```

In this shell, `clawd` runs the code in `bridge/` as is. The port is detected automatically; otherwise
`PORT=/dev/ttyACM0 clawd-flash`. Everything (core, toolchain, libraries) goes into `./.arduino`.

If the upload fails: hold BOOT, press and release RESET, release BOOT, try again.

Protocol (USB and Bluetooth, one command per line): `hello`, `pair start`, `pair <code> <name>`,
`auth <id> <hmac>`, then `state idle|working|waiting|done|sleep`, `quota <0-100|off>`, `set`, `get`,
`swatch`, `welcome`, `demo`, `hosts`, `forget <id>`, `info`. `reset` is only accepted over USB.
See [sketches/clawd/protocol.h](sketches/clawd/protocol.h).

## Credits

The case, the logo (`sketches/clawd/logo.h`) and the original firmware (`sketches/clawd_mochi/`) come from
[clawd-mochi](https://github.com/yousifamanuel/clawd-mochi) by Yousuf Amanuel, under the MIT license
(see [LICENSE-clawd-mochi](LICENSE-clawd-mochi)). Claude and Claude Code are Anthropic products;
this is a personal, unofficial project.

The getting-started guide is generated by `python3 docs/guide/make_guide.py`
([English](docs/guide/clawd-guide.pdf), [français](docs/guide/clawd-guide-fr.pdf)).
