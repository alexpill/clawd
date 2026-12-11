"""Ce que fait Claude Code : état des sessions et quota sur 5 h."""
import json
import os
import time
from datetime import datetime
from pathlib import Path

CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
SESSIONS_DIR = CLAUDE_DIR / "sessions"
QUOTA_FILE = CLAUDE_DIR / "clawd" / "quota.json"  # écrit par le plugin Claude Code


def pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def read_sessions():
    """Sessions vivantes, du même registre que `claude agents --json`.
    Un fichier peut survivre à un processus tué : on vérifie le pid."""
    sessions = []
    for f in SESSIONS_DIR.glob("*.json"):
        try:
            data = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        pid = data.get("pid")
        if isinstance(pid, int) and not pid_alive(pid):
            continue
        sessions.append(data)
    return sessions


def aggregate(sessions):
    """Une session qui attend l'emporte, puis une session qui travaille."""
    statuses = {s.get("status") for s in sessions}
    if "waiting" in statuses:
        return "waiting"
    if statuses & {"busy", "shell"}:
        return "working"
    return "idle"


class Mood:
    """État de Clawd ; « fini » = la fin d'une activité, pendant `done_secs`."""

    def __init__(self, done_secs=15 * 60):
        self.current = "idle"
        self.done_at = 0.0
        self.done_secs = done_secs

    def update(self, agg, now=None):
        now = now or time.time()
        if agg in ("working", "waiting"):
            self.current = agg
        elif self.current in ("working", "waiting"):
            self.current, self.done_at = "done", now
        elif self.current == "done" and now - self.done_at > self.done_secs:
            self.current = "idle"
        return self.current


def read_quota():
    """Le quota 5 h en %, ou None si inconnu. Une fenêtre passée repart à 0."""
    try:
        data = json.loads(QUOTA_FILE.read_text())
        pct = float(data["percentUsed"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    resets = data.get("resetsAt")
    if resets:
        try:
            if datetime.fromisoformat(resets.replace("Z", "+00:00")).timestamp() < time.time():
                return 0
        except ValueError:
            pass
    elif time.time() - data.get("savedAt", 0) / 1000 > 5 * 3600:
        return None
    return max(0, min(100, round(pct)))
