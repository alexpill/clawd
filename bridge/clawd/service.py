"""Autostart for `clawd run`: systemd (Linux), launchd (macOS), or Nix."""
import os
import platform
import shutil
import subprocess
from pathlib import Path

LABEL = "fr.clawd.agent"
SYSTEMD_UNIT = Path.home() / ".config/systemd/user/clawd.service"
LAUNCHD_PLIST = Path.home() / f"Library/LaunchAgents/{LABEL}.plist"
LAUNCHD_LOG = Path.home() / "Library/Logs/clawd.log"


def kind():
    if platform.system() == "Darwin":
        return "launchd"
    if shutil.which("systemctl"):
        return "systemd"
    return None


def _file():
    return {"systemd": SYSTEMD_UNIT, "launchd": LAUNCHD_PLIST}.get(kind())


MARKER = "CLAWD_MANAGED_BY"  # set by the flake's home-manager module


def nix_managed():
    """Service declared by home-manager or NixOS (not by `clawd setup`)."""
    f = _file()
    if f and f.exists():
        if f.is_symlink() and str(f.resolve()).startswith("/nix/store"):
            return True
        try:
            if MARKER in f.read_text():
                return True
        except OSError:
            pass
    if kind() == "systemd":
        r = subprocess.run(["systemctl", "--user", "show", "-p", "FragmentPath", "clawd.service"],
                           capture_output=True, text=True)
        return "/nix/store" in r.stdout or "/etc/systemd/user" in r.stdout
    return False


def installed():
    f = _file()
    return bool(f and f.exists()) or nix_managed()


def executable():
    """A lasting path to the clawd command, for the service; None otherwise.

    A bare /nix/store path (`nix develop` shell, `nix run`) can vanish at the
    next Nix garbage collection, so a profile path is preferred."""
    user = os.environ.get("USER", "")
    candidates = [
        Path.home() / ".nix-profile/bin/clawd",
        Path.home() / ".local/state/nix/profiles/profile/bin/clawd",
        Path(f"/etc/profiles/per-user/{user}/bin/clawd"),
        Path("/run/current-system/sw/bin/clawd"),
        Path.home() / ".local/bin/clawd",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    w = shutil.which("clawd")
    if w and not os.path.realpath(w).startswith("/nix/store"):
        return w
    return None


def _run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def is_active():
    k = kind()
    if k == "systemd":
        return _run("systemctl", "--user", "is-active", "clawd.service").stdout.strip() == "active"
    if k == "launchd":
        return _run("launchctl", "print", f"gui/{os.getuid()}/{LABEL}").returncode == 0
    return False


def install():
    exe = executable()
    if not exe:
        return False, ("clawd is not installed permanently; "
                       "install it first: nix profile add github:alexpill/clawd#clawd, "
                       "or uv tool install (see the README)")
    k = kind()
    if k == "systemd":
        SYSTEMD_UNIT.parent.mkdir(parents=True, exist_ok=True)
        SYSTEMD_UNIT.write_text(
            "[Unit]\nDescription=Clawd, desk buddy for Claude Code\n\n"
            f"[Service]\nExecStart={exe} run\nRestart=always\nRestartSec=5\n\n"
            "[Install]\nWantedBy=default.target\n")
        _run("systemctl", "--user", "daemon-reload")
        r = _run("systemctl", "--user", "enable", "--now", "clawd.service")
        return r.returncode == 0, r.stderr.strip()
    if k == "launchd":
        LAUNCHD_PLIST.parent.mkdir(parents=True, exist_ok=True)
        LAUNCHD_PLIST.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key><array><string>{exe}</string><string>run</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardErrorPath</key><string>{LAUNCHD_LOG}</string>
</dict></plist>
""")
        _run("launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}")
        r = _run("launchctl", "bootstrap", f"gui/{os.getuid()}", str(LAUNCHD_PLIST))
        return r.returncode == 0, r.stderr.strip()
    return False, "neither systemd nor launchd on this system"


def stop():
    k = kind()
    if k == "systemd":
        _run("systemctl", "--user", "stop", "clawd.service")
    elif k == "launchd":
        _run("launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}")


def start():
    k = kind()
    if k == "systemd":
        _run("systemctl", "--user", "start", "clawd.service")
    elif k == "launchd" and LAUNCHD_PLIST.exists():
        _run("launchctl", "bootstrap", f"gui/{os.getuid()}", str(LAUNCHD_PLIST))


def uninstall():
    if nix_managed():
        return False, "managed by your Nix config: remove it there"
    k = kind()
    if k == "systemd":
        _run("systemctl", "--user", "disable", "--now", "clawd.service")
        SYSTEMD_UNIT.unlink(missing_ok=True)
        _run("systemctl", "--user", "daemon-reload")
    elif k == "launchd":
        stop()
        LAUNCHD_PLIST.unlink(missing_ok=True)
    return True, ""
