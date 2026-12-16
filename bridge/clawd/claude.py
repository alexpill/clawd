"""What Claude Code is doing: session states and the 5-hour quota."""
import json
import os
import time
from datetime import datetime
from pathlib import Path

CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
SESSIONS_DIR = CLAUDE_DIR / "sessions"
QUOTA_FILE = CLAUDE_DIR / "clawd" / "quota.json"  # written by the Claude Code plugin
# Claude Desktop runs each Cowork session in a VM with its own config dir under these.
DESKTOP_DIRS = [Path.home() / ".config" / "Claude", Path.home() / "Library" / "Application Support" / "Claude"]
COWORK_GLOB = "local-agent-mode-sessions/*/*/local_*/.claude/sessions/*.json"
# ponytail: a VM pid cannot be checked from the host, so a Cowork file left by a crash
# counts until this age; check the VM process if that ever matters.
COWORK_STALE_SECS = 6 * 3600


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


def read_sessions(now=None):
    """Live sessions, from the same registry as `claude agents --json`, plus Claude Desktop's
    Cowork sessions. A file can outlive a killed process, so the pid is checked."""
    now = now or time.time()
    sessions = []
    for f in SESSIONS_DIR.glob("*.json"):
        data = _load(f)
        pid = data and data.get("pid")
        if data and not (isinstance(pid, int) and not pid_alive(pid)):
            sessions.append(data)
    for base in DESKTOP_DIRS:
        for f in base.glob(COWORK_GLOB):
            data = _load(f)
            seen = data and (data.get("statusUpdatedAt") or data.get("updatedAt") or 0) / 1000
            if data and now - seen < COWORK_STALE_SECS:
                sessions.append(data)
    return sessions


def _load(f):
    try:
        data = json.loads(f.read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def aggregate(sessions):
    """A waiting session wins, then a working one."""
    statuses = {s.get("status") for s in sessions}
    if "waiting" in statuses:
        return "waiting"
    if statuses & {"busy", "shell"}:
        return "working"
    return "idle"


class Mood:
    """Clawd's state; `done` is the end of some activity, held for `done_secs`."""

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
    """The 5-hour quota in %, or None if unknown. A past window starts again at 0."""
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
