"""The `clawd` command."""
import argparse
import asyncio
import os
import socket
import sys
import time

from . import __version__, claude, config, daemon, device, plugin, service, udev

OK, KO, DOT = "✓", "✗", "·"


class Abort(Exception):
    """The user quit (Ctrl-C, Ctrl-D)."""


async def prompt(question):
    """input() without blocking the loop, so the Bluetooth link stays alive."""
    try:
        return (await asyncio.to_thread(input, question)).strip()
    except EOFError:
        print()
        raise Abort()


def ask_yes(question, default=True):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        try:
            a = input(f"{question} {hint} ").strip().lower()
        except EOFError:
            return default
        if not a:
            return default
        if a in ("y", "yes", "o", "oui"):
            return True
        if a in ("n", "no", "non"):
            return False


# ── Reaching Clawd: through the service if it runs, directly otherwise ──────

class Remote:
    """Same interface as device.Clawd, but through the background service."""

    def __init__(self, transport):
        self.transport = transport

    async def cmd(self, line):
        r = await daemon.ask(line)
        if not r or not r.get("ok"):
            raise device.ClawdError((r or {}).get("error", "the service is not answering"))
        return r["lines"]

    async def close(self):
        pass


async def open_clawd(cfg, need_usb=False):
    st = await daemon.ask("@status")
    if st and st.get("connected") and (not need_usb or st.get("transport") == "usb"):
        return Remote(st["transport"])
    if need_usb:
        return await device.find_usb()
    return await device.connect(cfg)


# ── setup ────────────────────────────────────────────────────────────────────

async def find_any():
    print(f"{DOT} Looking for Clawd over USB…")
    c = await device.find_usb()
    if c:
        return c
    if device.usb_problem and "permission denied" in device.usb_problem:
        print(f"{DOT} Clawd is plugged in, but its USB port is not open to you.")
    elif device.usb_problem:
        print(f"{KO} Clawd seems plugged in but does not answer over USB:")
        print(f"  {device.usb_problem}")
    print(f"{DOT} Not on USB. Looking over Bluetooth (10 s)…")
    found = await device.scan_ble(10)
    if not found:
        return None
    if len(found) == 1:
        dev = found[0][0]
    else:
        for i, (_, name) in enumerate(found, 1):
            print(f"  {i}. {name}")
        while True:
            a = await prompt("Which one? ")
            if a.isdigit() and 1 <= int(a) <= len(found):
                dev = found[int(a) - 1][0]
                break
    return await device.open_ble(dev)


async def pair(c, cfg):
    await c.cmd("pair start")
    host = socket.gethostname().split(".")[0][:20] or "computer"
    for _ in range(5):
        try:
            code = (await prompt("6-digit code shown on Clawd: ")).replace(" ", "")
        except Abort:
            await c.cmd("pair cancel")
            raise
        try:
            lines = await c.cmd(f"pair {code} {host}")
        except device.ClawdError as e:
            print(f"  {KO} {e}")
            if "cancelled" in str(e) or "no pairing" in str(e):
                print(f"  {DOT} New code…")
                await c.cmd("pair start")
            continue
        _, host_id, key = lines[-1].split()
        cfg.update(host_id=host_id, key=key, name=c.info.get("name"), paired_at=int(time.time()))
        config.save(cfg)
        return True
    await c.cmd("pair cancel")
    return False


async def welcome_via_service(wait=20):
    """The service just started: wait until it finds Clawd, then say hello."""
    for _ in range(wait):
        st = await daemon.ask("@status")
        if st and st.get("connected"):
            await daemon.ask("welcome")
            return True
        await asyncio.sleep(1)
    print(f"{DOT} The service is still looking for Clawd; run `clawd status` to follow along.")
    return False


async def usb_access_step():
    """Offer the udev rule when Linux keeps us from opening Clawd's USB port."""
    ports = udev.clawd_ports()
    if not ports:
        print(f"{DOT} Clawd is not plugged in: it will use Bluetooth. To use the cable too")
        print("  (faster to reconnect, needed for a factory reset), plug it in and run clawd setup again.")
        return
    if len(ports) > 1:
        print(f"{DOT} Several ESP32 boards are plugged in: unplug the others, then run clawd setup again.")
        return
    path, serial = ports[0]
    if udev.port_accessible(path) and not udev.only_this_terminal(path):
        print(f"{OK} USB works as is.")
        return
    if udev.port_accessible(path):
        print("  USB works in this terminal through the dialout group, but the background service")
        print("  started before you joined it: it only gets the group after a reboot.")
    else:
        print("  Clawd is plugged in, but Linux only lets root and the dialout group use its port.")
    print("  A udev rule can let you, the person logged in at this screen, use this Clawd only")
    print("  (standard `uaccess` tag, as for webcams or security keys). It also keeps ModemManager")
    print("  from probing Clawd as a modem. Without it, Clawd works over Bluetooth only.")
    if udev.nixos():
        print("  On NixOS, add this to your configuration, then rebuild:\n")
        print("    " + udev.nixos_snippet(serial).replace("\n", "\n    ") + "\n")
        return
    print(f"\n  It would write {udev.RULE_FILE}:\n")
    print("    " + udev.rule_text(serial).rstrip().replace("\n", "\n    "))
    print("\n  with these commands (sudo asks for your password, clawd never sees it):")
    print(udev.show(udev.INSTALL_CMDS) + "\n")
    if not ask_yes("Install the USB rule?", False):
        print(f"{DOT} No rule: Clawd will use Bluetooth. Run clawd setup again to change your mind.")
        return
    ok, err = await asyncio.to_thread(udev.install, serial)
    if not ok:
        print(f"{KO} {err}. Nothing else was changed.")
        return
    await asyncio.sleep(1)
    print(f"{OK} USB rule installed." if udev.port_accessible(path)
          else f"{DOT} Rule installed: unplug and plug Clawd back in to apply it.")


async def setup(_args):
    print("\n🦀 Clawd setup\n")
    cfg = config.load()

    restart = False
    if await daemon.ask("@status") is not None:
        if service.is_active():
            print(f"{DOT} Pausing the background service during setup.")
            service.stop()
            restart = True
            await asyncio.sleep(1)
        else:
            print(f"{KO} `clawd run` is already running in a terminal: stop it, then run clawd setup again.")
            return 1

    c = None
    try:
        step = 1
        if udev.applies():
            print(f"{step}. USB cable (optional, Linux).")
            step += 1
            await usb_access_step()
            print()

        # Pairing
        print(f"{step}. Pairing. Plug Clawd in over USB, or power it on next to the computer.")
        step += 1
        c = await find_any()
        if not c:
            print(f"{KO} Clawd not found. Check that it is on (logo, then a face)")
            print("  and that Bluetooth is enabled on this computer. Then run `clawd setup` again.")
            return 1
        where = "over USB" if c.link.kind == "usb" else "over Bluetooth"
        print(f"{OK} Found {c.info.get('name')} {where} (firmware {c.info.get('fw')})")
        already = cfg.get("host_id") and await c.auth(cfg["host_id"], cfg["key"])
        if already and not ask_yes("This computer is already paired. Pair again?", False):
            print(f"{OK} Keeping the current pairing.")
        else:
            print("  Clawd now shows a code.")
            if not await pair(c, cfg):
                print(f"{KO} Pairing abandoned.")
                return 1
            await c.auth(cfg["host_id"], cfg["key"])
            print(f"{OK} Paired! Clawd will only answer paired computers.")

        # Quota plugin
        print(f"\n{step}. Claude 5-hour quota.")
        step += 1
        if not plugin.claude_available():
            print(f"{DOT} Claude Code not found: quota bar disabled. Run clawd setup again later.")
        elif plugin.is_installed():
            print(f"{OK} Claude Code plugin `clawd` already installed.")
        else:
            print("  A small Claude Code plugin reads the quota Claude already receives and writes it")
            print("  to ~/.claude/clawd/quota.json. No network, no credentials.")
            if ask_yes("Install the plugin?"):
                try:
                    ok, err = plugin.install()
                except OSError as e:
                    ok, err = False, str(e)
                print(f"{OK} Plugin installed (active in new Claude sessions)." if ok
                      else f"{KO} Failed: {err}")
            else:
                print(f"{DOT} Without the plugin there is no quota bar.")

        # Autostart
        print(f"\n{step}. Autostart.")
        if service.nix_managed():
            print(f"{OK} Managed by your Nix config.")
            restart = True
        elif service.installed():
            print(f"{OK} Already installed.")
            restart = True
        elif service.kind() is None:
            print(f"{DOT} No systemd or launchd here: run `clawd run` yourself.")
        elif not service.executable():
            print(f"{DOT} clawd is running from a temporary path (nix run, nix develop):")
            print("  install it first, then run clawd setup again:")
            print("    nix profile add github:alexpill/clawd#clawd")
            print('    or: uv tool install "git+https://github.com/alexpill/clawd#subdirectory=bridge"')
            print("  (or with home-manager: services.clawd.enable = true)")
        elif ask_yes("Start Clawd automatically when you log in?"):
            await c.close()
            c = None
            ok, err = service.install()
            restart = False
            if ok:
                print(f"{OK} Service installed and started.")
                await welcome_via_service()
            else:
                print(f"{KO} Failed: {err}")
        else:
            print(f"{DOT} Remember to run `clawd run` so Clawd follows Claude.")

        # Welcome
        if c:
            await c.cmd("welcome")
            await c.close()
            c = None
        print("\n🎉 All set! Clawd now follows your Claude.")
        print("   clawd status   what it shows and why")
        print("   clawd config   brightness, color, timings\n")
        return 0
    finally:
        if c:
            await c.close()
        if restart:
            service.start()


# ── status, config, demo, reset, uninstall, doctor ──────────────────────────

async def status(_args):
    cfg = config.load()
    sessions = claude.read_sessions()
    print("Claude Code sessions:")
    for s in sessions:
        print(f"  {s.get('status', '?'):8} {s.get('name') or s.get('cwd', '?')}")
    if not sessions:
        print("  none")
    q = claude.read_quota()
    print(f"5-hour quota: {'unknown' if q is None else f'{q}%'}")
    print(f"Paired with: {cfg.get('name') or 'nobody (run clawd setup)'}")
    st = await daemon.ask("@status")
    if st is None:
        print("Service: stopped")
    elif st.get("connected"):
        print(f"Service: connected to {st['name']} over {st['transport'].upper()}, showing `{st['state']}`")
    else:
        print("Service: running, looking for Clawd")
    return 0


# Setting names accepted on the command line → keys on the device.
SETTINGS = {
    "brightness": "light", "light": "light", "luminosite": "light",
    "color": "bg", "colour": "bg", "bg": "bg", "couleur": "bg",
    "sleep": "sleep", "sommeil": "sleep",
    "done": "done", "fini": "done",
    "quota": "quotabar", "quotabar": "quotabar",
    "touch": "touch", "caresse": "touch",
}
LABELS = {"light": ("brightness", "%"), "bg": ("color", ""), "sleep": ("sleep after", " s"),
          "done": ("`done` shown for", " min"), "quotabar": ("quota bar", ""),
          "touch": ("feels a hand", "")}
NAMES = "brightness, color, sleep, done, quota, touch"


async def configure(args):
    cfg = config.load()
    c = await open_clawd(cfg)
    if not c:
        print(f"{KO} Can't reach Clawd. Run `clawd status` to see why.")
        return 1
    try:
        if not args.key:
            line = (await c.cmd("get"))[-1]
            for k, v in device.parse_kv(line).items():
                label, unit = LABELS.get(k, (k, ""))
                print(f"  {label:18} {'#' + v if k == 'bg' else v}{unit}")
            print(f"\n  clawd config <setting> <value>, settings: {NAMES}")
            return 0
        key = SETTINGS.get(args.key.lower())
        if not key:
            print(f"{KO} Unknown setting. Choose from: {NAMES}")
            return 1
        if key == "bg" and not args.value:
            return await pick_color(c)
        if not args.value:
            print(f"{KO} Missing value: clawd config {args.key} <value>")
            return 1
        await c.cmd(f"set {key} {args.value}")
        print(f"{OK} {LABELS[key][0]}: {args.value}")
        return 0
    except device.ClawdError as e:
        print(f"{KO} {e}")
        return 1
    finally:
        await c.close()


async def pick_color(c):
    lines = await c.cmd("swatch")
    print("Clawd shows 9 numbered oranges. Put it next to its case:")
    for l in lines[:-1]:
        _, n, hexa = l.split()
        print(f"  {n}. #{hexa}")
    try:
        a = await prompt("Closest number (or a #RRGGBB code, Enter to cancel): ")
    except Abort:
        a = ""
    if not a:
        await c.cmd(f"set bg {device.parse_kv((await c.cmd('get'))[-1])['bg']}")
        return 0
    await c.cmd(f"swatch {a}" if a.isdigit() else f"set bg {a.lstrip('#')}")
    print(f"{OK} Color saved.")
    return 0


async def demo(_args):
    c = await open_clawd(config.load())
    if not c:
        print(f"{KO} Can't reach Clawd.")
        return 1
    await c.cmd("demo")
    await c.close()
    print(f"{OK} Demo started: the states cycle for a minute.")
    return 0


async def reset(_args):
    print("Factory reset: Clawd will forget every paired computer and its settings.")
    if not ask_yes("Continue?", False):
        return 0
    cfg = config.load()
    c = await open_clawd(cfg, need_usb=True)
    if not c:
        print(f"{KO} Plug Clawd in over USB: a reset only works through the cable.")
        return 1
    try:
        await c.cmd("reset")
    except device.ClawdError as e:
        if "USB only" not in str(e):
            print(f"{KO} {e}")
            return 1
    finally:
        await c.close()
    name = cfg.get("name") or getattr(c, "info", {}).get("name")
    config.forget_pairing(cfg)
    if name and await device.bluez_forget(name):
        print(f"{OK} This computer's Bluetooth forgot {name} too.")
    print(f"{OK} Clawd is as good as new. Run `clawd setup` to pair it again.")
    return 0


async def uninstall(_args):
    print("Remove Clawd from this computer: service, Claude Code plugin, pairing, USB rule and files.")
    if not ask_yes("Continue?", False):
        return 0
    cfg = config.load()
    c = await open_clawd(cfg) if cfg.get("host_id") else None
    if c:
        try:
            await c.cmd(f"forget {cfg['host_id']}")
            print(f"{OK} Clawd forgot this computer.")
        except device.ClawdError:
            pass
        await c.close()
    ok, err = service.uninstall()
    print(f"{OK} Service removed." if ok else f"{DOT} Service: {err}")
    plugin.uninstall()
    print(f"{OK} Claude Code plugin removed.")
    if udev.applies() and udev.installed():
        print(f"{DOT} Removing the USB rule {udev.RULE_FILE} (sudo asks for your password):")
        print(udev.show(udev.REMOVE_CMDS))
        ok, err = udev.remove()
        print(f"{OK} USB rule removed." if ok else f"{KO} {err}")
    if cfg.get("name") and await device.bluez_forget(cfg["name"]):
        print(f"{OK} This computer's Bluetooth forgot {cfg['name']}.")
    leftovers = [config.CONFIG_DIR, config.DATA_DIR, config.STATE_DIR, claude.QUOTA_FILE.parent,
                 service.LAUNCHD_LOG]
    for path in leftovers:
        try:
            if path.is_dir():
                plugin.remove_tree(path)
            else:
                path.unlink(missing_ok=True)
        except OSError as e:
            print(f"{KO} Could not delete {path}: {e}")
    print(f"{OK} Configuration, quota and logs deleted.")
    if sys.platform == "darwin" and cfg.get("name"):
        print(f"{DOT} If {cfg['name']} is listed in System Settings > Bluetooth, remove it there.")
    return 0


async def doctor(_args):
    cfg = config.load()
    checks = [
        ("Claude Code installed", plugin.claude_available()),
        ("Claude sessions readable", claude.SESSIONS_DIR.exists()),
        ("Quota plugin installed", plugin.is_installed()),
        ("Quota received", claude.read_quota() is not None),
        ("Paired", bool(cfg.get("host_id"))),
        ("Autostart", service.installed()),
        ("Service running", service.is_active()),
    ]
    ports = device.usb_ports()
    if ports:
        checks.append(("USB port accessible", all(os.access(p, os.R_OK | os.W_OK) for p in ports)))
    st = await daemon.ask("@status")
    checks.append(("Clawd connected", bool(st and st.get("connected"))))
    for label, good in checks:
        print(f"  {OK if good else KO} {label}")
    hints = {
        "Paired": "run `clawd setup`",
        "Quota plugin installed": "run `clawd setup` again and accept the plugin",
        "Quota received": "open a new Claude session and send a message",
        "Service running": "`clawd setup` or `clawd run`",
        "Clawd connected": "is Clawd on? Is Bluetooth enabled?",
        "USB port accessible": "run `clawd setup`, which offers a udev rule for this Clawd",
    }
    for label, good in checks:
        if not good and label in hints:
            print(f"  → {label}: {hints[label]}")
    return 0


def main():
    p = argparse.ArgumentParser(prog="clawd", description="Clawd, the desk buddy for Claude Code.")
    p.add_argument("--version", action="version", version=f"clawd {__version__}")
    sub = p.add_subparsers(dest="cmd", metavar="command")
    sub.add_parser("setup", help="step-by-step setup and pairing")
    sub.add_parser("run", help="the background service (started automatically)")
    sub.add_parser("status", help="what Clawd shows and why")
    pc = sub.add_parser("config", help="show or change settings")
    pc.add_argument("key", nargs="?")
    pc.add_argument("value", nargs="?")
    sub.add_parser("demo", help="cycle through the states")
    sub.add_parser("reset", help="factory reset (USB only)")
    sub.add_parser("doctor", help="diagnostics")
    sub.add_parser("uninstall", help="remove everything from this computer")
    args = p.parse_args()
    if args.cmd == "run":
        sys.exit(daemon.run())
    handlers = {"setup": setup, "status": status, "config": configure, "demo": demo,
                "reset": reset, "doctor": doctor, "uninstall": uninstall}
    if args.cmd not in handlers:
        p.print_help()
        sys.exit(0)
    try:
        sys.exit(asyncio.run(handlers[args.cmd](args)))
    except (KeyboardInterrupt, Abort):
        print("\nCancelled.")
        sys.exit(130)
