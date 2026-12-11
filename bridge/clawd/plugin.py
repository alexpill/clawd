"""The `clawd` Claude Code plugin, which writes the 5-hour quota for `clawd run`."""
import os
import shutil
import subprocess
from pathlib import Path

from . import config

SOURCE = Path(__file__).parent / "claude_plugin"
# Stable copy: under Nix, SOURCE moves on every update.
INSTALLED = config.DATA_DIR / "claude-plugin"
PLUGIN_ID = "clawd@clawd"


def claude_available():
    return shutil.which("claude") is not None


def _claude(*args):
    return subprocess.run(["claude", "plugin", *args], capture_output=True, text=True)


def _make_writable(path):
    # Copies from the read-only Nix store keep their read-only modes.
    for root, _dirs, files in os.walk(path):
        os.chmod(root, 0o755)
        for f in files:
            os.chmod(os.path.join(root, f), 0o644)


def remove_tree(path):
    if path.exists():
        _make_writable(path)
        shutil.rmtree(path)


def is_installed():
    if not claude_available():
        return False
    return PLUGIN_ID in _claude("list").stdout


def install():
    if not claude_available():
        return False, "claude command not found"
    remove_tree(INSTALLED)
    shutil.copytree(SOURCE, INSTALLED)
    _make_writable(INSTALLED)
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
    try:
        remove_tree(INSTALLED)
    except OSError:
        pass
