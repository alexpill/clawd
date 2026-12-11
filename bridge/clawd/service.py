"""Démarrage automatique de `clawd run` : systemd (Linux), launchd (macOS), ou Nix."""
import os
import platform
import shutil
import subprocess
from pathlib import Path

LABEL = "fr.clawd.agent"
SYSTEMD_UNIT = Path.home() / ".config/systemd/user/clawd.service"
LAUNCHD_PLIST = Path.home() / f"Library/LaunchAgents/{LABEL}.plist"


def kind():
    if platform.system() == "Darwin":
        return "launchd"
    if shutil.which("systemctl"):
        return "systemd"
    return None


def _file():
    return {"systemd": SYSTEMD_UNIT, "launchd": LAUNCHD_PLIST}.get(kind())


MARKER = "CLAWD_MANAGED_BY"  # posé par le module home-manager du flake


def nix_managed():
    """Service déclaré par home-manager ou NixOS (pas par `clawd setup`)."""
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
    """Chemin durable de la commande clawd, pour le service ; None sinon.

    Un chemin direct dans /nix/store (shell `nix develop`, `nix run`) peut
    disparaître au prochain ménage de Nix : on préfère un profil."""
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
        return False, ("clawd n'est pas installé durablement ; "
                       "fais d'abord : nix profile add github:alexpill/clawd#clawd")
    k = kind()
    if k == "systemd":
        SYSTEMD_UNIT.parent.mkdir(parents=True, exist_ok=True)
        SYSTEMD_UNIT.write_text(
            "[Unit]\nDescription=Clawd, compagnon de bureau pour Claude Code\n\n"
            f"[Service]\nExecStart={exe} run\nRestart=always\nRestartSec=5\n\n"
            "[Install]\nWantedBy=default.target\n")
        _run("systemctl", "--user", "daemon-reload")
        r = _run("systemctl", "--user", "enable", "--now", "clawd.service")
        return r.returncode == 0, r.stderr.strip()
    if k == "launchd":
        LAUNCHD_PLIST.parent.mkdir(parents=True, exist_ok=True)
        log = Path.home() / "Library/Logs/clawd.log"
        LAUNCHD_PLIST.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key><array><string>{exe}</string><string>run</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardErrorPath</key><string>{log}</string>
</dict></plist>
""")
        _run("launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}")
        r = _run("launchctl", "bootstrap", f"gui/{os.getuid()}", str(LAUNCHD_PLIST))
        return r.returncode == 0, r.stderr.strip()
    return False, "ni systemd ni launchd sur ce système"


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
        return False, "géré par ta config Nix : retire-le de là"
    k = kind()
    if k == "systemd":
        _run("systemctl", "--user", "disable", "--now", "clawd.service")
        SYSTEMD_UNIT.unlink(missing_ok=True)
        _run("systemctl", "--user", "daemon-reload")
    elif k == "launchd":
        stop()
        LAUNCHD_PLIST.unlink(missing_ok=True)
    return True, ""
