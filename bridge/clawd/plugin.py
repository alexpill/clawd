"""Le plugin Claude Code « clawd », qui écrit le quota 5 h pour `clawd run`."""
import shutil
import subprocess
from pathlib import Path

from . import config

SOURCE = Path(__file__).parent / "claude_plugin"
# Copie stable : sous Nix, SOURCE change de chemin à chaque mise à jour.
INSTALLED = config.DATA_DIR / "claude-plugin"
PLUGIN_ID = "clawd@clawd"


def claude_available():
    return shutil.which("claude") is not None


def _claude(*args):
    return subprocess.run(["claude", "plugin", *args], capture_output=True, text=True)


def is_installed():
    if not claude_available():
        return False
    return PLUGIN_ID in _claude("list").stdout


def install():
    if not claude_available():
        return False, "commande claude introuvable"
    if INSTALLED.exists():
        shutil.rmtree(INSTALLED)
    shutil.copytree(SOURCE, INSTALLED)
    r = _claude("marketplace", "add", str(INSTALLED))
    if r.returncode != 0 and "already" not in (r.stderr + r.stdout).lower():
        return False, (r.stderr or r.stdout).strip()
    _claude("marketplace", "update", "clawd")
    r = _claude("install", PLUGIN_ID)
    if r.returncode != 0 and not is_installed():
        return False, (r.stderr or r.stdout).strip()
    return True, ""


def uninstall():
    if not claude_available():
        return
    _claude("uninstall", PLUGIN_ID)
    _claude("marketplace", "remove", "clawd")
    shutil.rmtree(INSTALLED, ignore_errors=True)
