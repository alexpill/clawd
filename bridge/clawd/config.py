"""Fichiers de clawd : configuration (appairage), état, socket de contrôle."""
import json
import os
from pathlib import Path


def _xdg(var, default):
    return Path(os.environ.get(var) or Path.home() / default)


CONFIG_DIR = _xdg("XDG_CONFIG_HOME", ".config") / "clawd"
CONFIG_FILE = CONFIG_DIR / "config.json"
DATA_DIR = _xdg("XDG_DATA_HOME", ".local/share") / "clawd"
STATE_DIR = _xdg("XDG_STATE_HOME", ".local/state") / "clawd"
SOCKET = STATE_DIR / "clawd.sock"


def load():
    try:
        return json.loads(CONFIG_FILE.read_text())
    except (OSError, ValueError):
        return {}


def save(cfg):
    """La clé d'appairage est un secret : fichier lisible par toi seul."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CONFIG_FILE)


def forget_pairing(cfg):
    for k in ("host_id", "key", "name"):
        cfg.pop(k, None)
    save(cfg)
