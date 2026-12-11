"""`clawd run`: the background service that keeps Clawd up to date.

It holds the link to Clawd (USB or Bluetooth) and opens a small local socket
that the other commands (`clawd config`…) go through, since only one program
at a time can talk to Clawd.
"""
import asyncio
import json
import sys
import time

from . import claude, config, device

PING_SECS = 30


def log(*parts):
    print(time.strftime("%H:%M:%S"), *parts, file=sys.stderr, flush=True)


class Daemon:
    def __init__(self, cfg):
        self.cfg = cfg
        self.clawd = None
        self.lock = asyncio.Lock()
        self.mood = claude.Mood()
        self.state = "idle"
        self.quota = None
        self.paused_until = 0.0
        self._reset_sent()

    def _reset_sent(self):
        self.sent_state = None
        self.sent_quota = "?"
        self.next_ping = 0.0

    # ── Control socket ────────────────────────────────────────────────

    def status(self):
        c = self.clawd
        return {
            "connected": bool(c),
            "transport": c.link.kind if c else None,
            "name": (c.info.get("name") if c else None) or self.cfg.get("name"),
            "fw": c.info.get("fw") if c else None,
            "state": self.state,
            "quota": self.quota,
        }

    async def handle(self, reader, writer):
        try:
            line = (await reader.readline()).decode().strip()
            if line == "@status":
                reply = {"ok": True, **self.status()}
            elif not self.clawd:
                reply = {"ok": False, "error": "Clawd is not connected"}
            else:
                async with self.lock:
                    try:
                        reply = {"ok": True, "transport": self.clawd.link.kind,
                                 "lines": await self.clawd.cmd(line, timeout=6)}
                    except device.LinkLost as e:
                        reply = {"ok": False, "error": f"link lost: {e}"}
                    except device.ClawdError as e:
                        reply = {"ok": False, "error": str(e)}
                # Demo and swatches: leave the screen alone for a while, then
                # take over again by resending the state.
                if line == "demo":
                    self.paused_until = time.time() + 60
                elif line == "swatch":
                    self.paused_until = time.time() + 180
                elif line.startswith(("swatch ", "set bg", "state")):
                    self.paused_until = 0
                self._reset_sent()
            writer.write((json.dumps(reply) + "\n").encode())
            await writer.drain()
        finally:
            writer.close()

    # ── Loop ────────────────────────────────────────────────────────────

    async def tick(self):
        now = time.time()
        self.state = self.mood.update(claude.aggregate(claude.read_sessions()), now)
        self.quota = claude.read_quota()
        async with self.lock:
            if now < self.paused_until:
                if now >= self.next_ping:
                    await self.clawd.cmd("ping")
                    self.next_ping = now + PING_SECS
                return
            if self.state != self.sent_state:
                await self.clawd.cmd(f"state {self.state}")
                if self.sent_state is not None:
                    log("state:", self.state)
                self.sent_state = self.state
            if self.quota != self.sent_quota:
                await self.clawd.cmd(f"quota {'off' if self.quota is None else self.quota}")
                self.sent_quota = self.quota
            if now >= self.next_ping:
                await self.clawd.cmd("ping")
                self.next_ping = now + PING_SECS
        if not self.clawd.link.alive:
            raise device.LinkLost("link closed")

    async def main(self):
        config.STATE_DIR.mkdir(parents=True, exist_ok=True)
        config.SOCKET.unlink(missing_ok=True)
        server = await asyncio.start_unix_server(self.handle, path=str(config.SOCKET))
        config.SOCKET.chmod(0o600)
        log("clawd started, looking for", self.cfg.get("name", "Clawd"))
        backoff = 5
        usb_logged = None
        async with server:
            while True:
                if not self.clawd:
                    # Reread on every attempt: `clawd setup` or `reset` may have changed the pairing.
                    self.cfg = config.load()
                    if not self.cfg.get("host_id"):
                        await asyncio.sleep(10)
                        continue
                    try:
                        self.clawd = await device.connect(self.cfg)
                    except Exception as e:
                        log("cannot connect:", e)
                    if device.usb_problem and device.usb_problem != usb_logged:
                        log("USB:", device.usb_problem)
                    usb_logged = device.usb_problem
                    if not self.clawd:
                        await asyncio.sleep(backoff)
                        backoff = min(15, backoff * 2)  # scanning is cheap; Clawd should come back fast
                        continue
                    backoff = 5
                    self._reset_sent()
                    log(f"connected to {self.clawd.info.get('name')} over {self.clawd.link.kind.upper()}")
                try:
                    await self.tick()
                except (device.ClawdError, OSError) as e:
                    log("link lost:", e)
                    await self.clawd.close()
                    self.clawd = None
                    continue
                await asyncio.sleep(1)


def run():
    cfg = config.load()
    if not cfg.get("host_id"):
        log("Clawd is not paired: run `clawd setup` first.")
        return 1
    try:
        asyncio.run(Daemon(cfg).main())
    except KeyboardInterrupt:
        pass
    return 0


# ── Client side: go through the service if it runs ──────────────────────────

async def ask(line, timeout=10):
    """Send a line to the service; None if it is not running."""
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_unix_connection(str(config.SOCKET)), 2)
    except (OSError, asyncio.TimeoutError):
        return None
    writer.write((line + "\n").encode())
    await writer.drain()
    try:
        raw = await asyncio.wait_for(reader.readline(), timeout)
    finally:
        writer.close()
    return json.loads(raw) if raw else None
