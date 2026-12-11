"""Talking to Clawd over USB or Bluetooth, with the same text protocol."""
import asyncio
import errno
import glob
import hashlib
import hmac
import sys
import threading

SVC_UUID = "4c415744-0001-4b1d-9e7f-c1a3d0c0ffee"
RX_UUID = "4c415744-0002-4b1d-9e7f-c1a3d0c0ffee"
TX_UUID = "4c415744-0003-4b1d-9e7f-c1a3d0c0ffee"
USB_PATTERNS = ["/dev/ttyACM*", "/dev/cu.usbmodem*"]


class ClawdError(Exception):
    pass


class LinkLost(ClawdError):
    pass


def is_last(line):
    """`host …` and `swatch …` lines come before a final `ok`."""
    return not line.startswith(("host ", "swatch "))


def parse_kv(line):
    return dict(p.split("=", 1) for p in line.split() if "=" in p)


class Link:
    kind = "?"
    label = "?"

    def __init__(self):
        self.lines = asyncio.Queue()
        self.alive = True

    async def write(self, data: bytes):
        raise NotImplementedError

    async def close(self):
        self.alive = False

    async def request(self, line, until=is_last, timeout=4.0):
        """Send a line and return the reply lines, the last one included."""
        while not self.lines.empty():
            self.lines.get_nowait()
        await self.write((line + "\n").encode())
        out = []
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            left = deadline - loop.time()
            if left <= 0 or not self.alive:
                raise LinkLost(f"no reply to `{line.split()[0]}`")
            try:
                got = await asyncio.wait_for(self.lines.get(), left)
            except asyncio.TimeoutError:
                continue
            out.append(got)
            if until(got):
                return out


class UsbLink(Link):
    kind = "usb"

    def __init__(self, ser):
        super().__init__()
        self.ser = ser
        self.label = ser.port
        loop = asyncio.get_running_loop()

        def reader():
            buf = b""
            while self.alive:
                try:
                    chunk = ser.read(256)
                except Exception:
                    break
                buf += chunk
                while b"\n" in buf:
                    raw, buf = buf.split(b"\n", 1)
                    text = raw.decode(errors="replace").strip()
                    if text:
                        loop.call_soon_threadsafe(self.lines.put_nowait, text)
            self.alive = False

        threading.Thread(target=reader, daemon=True).start()

    @classmethod
    async def open(cls, path):
        import serial

        def _open():
            # Default open: touching DTR/RTS reboots the ESP32-C3.
            return serial.Serial(path, 115200, timeout=0.2)

        ser = await asyncio.to_thread(_open)
        # Flush whatever another program left half-written (ModemManager
        # probes new /dev/ttyACM* ports with binary frames that have no
        # newline): an empty line ends it, then its reply is dropped.
        await asyncio.to_thread(ser.write, b"\n")
        await asyncio.sleep(0.3)
        ser.reset_input_buffer()
        return cls(ser)

    async def write(self, data):
        try:
            await asyncio.to_thread(self.ser.write, data)
        except Exception as e:
            self.alive = False
            raise LinkLost(str(e))

    async def close(self):
        await super().close()
        try:
            self.ser.close()
        except Exception:
            pass


class BleLink(Link):
    kind = "ble"

    def __init__(self, client, label):
        super().__init__()
        self.client = client
        self.label = label
        self.buf = bytearray()

    def _on_notify(self, _, data):
        self.buf.extend(data)
        while b"\n" in self.buf:
            i = self.buf.index(b"\n")
            text = self.buf[:i].decode(errors="replace").strip()
            del self.buf[: i + 1]
            if text:
                self.lines.put_nowait(text)

    @classmethod
    async def open(cls, device):
        from bleak import BleakClient

        link = None

        def lost(_):
            if link:
                link.alive = False

        client = BleakClient(device, disconnected_callback=lost)
        await client.connect(timeout=10)
        link = cls(client, device.name or device.address)
        await client.start_notify(TX_UUID, link._on_notify)
        return link

    async def write(self, data):
        try:
            await self.client.write_gatt_char(RX_UUID, data, response=True)
        except Exception as e:
            self.alive = False
            raise LinkLost(str(e))

    async def close(self):
        await super().close()
        try:
            await self.client.disconnect()
        except Exception:
            pass


class Clawd:
    """A conversation with Clawd over an open link."""

    def __init__(self, link: Link):
        self.link = link
        self.info = {}

    async def hello(self):
        lines = await self.link.request("hello", until=lambda l: "nonce=" in l)
        self.info = parse_kv(lines[-1])
        return self.info

    async def auth(self, host_id, key):
        nonce = (await self.hello())["nonce"]
        mac = hmac.new(bytes.fromhex(key), nonce.encode(), hashlib.sha256).hexdigest()
        return (await self.link.request(f"auth {host_id} {mac}"))[-1] == "ok"

    async def cmd(self, line, timeout=4.0):
        lines = await self.link.request(line, timeout=timeout)
        if lines[-1].startswith("err"):
            raise ClawdError(lines[-1][4:])
        return lines

    async def close(self):
        await self.link.close()


# ── Discovery ────────────────────────────────────────────────────────────────

def usb_ports():
    return sorted(p for pat in USB_PATTERNS for p in glob.glob(pat))


# Why the last USB search found no Clawd although a port was there (None if
# there was no port or it worked): shown by `clawd setup` and the service log.
usb_problem = None


async def find_usb():
    """The first Clawd plugged in over USB, or None."""
    global usb_problem
    problems = []
    for path in usb_ports():
        try:
            link = await UsbLink.open(path)
        except Exception as e:
            if getattr(e, "errno", None) == errno.EACCES:  # pyserial wraps it, not a PermissionError
                problems.append(f"{path}: permission denied (run `clawd setup` to allow USB access)")
            else:
                problems.append(f"{path}: cannot open ({e})")
            continue
        clawd = Clawd(link)
        try:
            await clawd.hello()
            usb_problem = None
            return clawd
        except Exception as e:
            problems.append(f"{path}: no answer to hello ({e or type(e).__name__})")
            await link.close()
    usb_problem = "; ".join(problems) or None
    return None


async def bluez_known():
    """Clawds BlueZ (Linux) already knows: a list of (device, name, connected).

    BlueZ keeps bonded devices and can connect to them by address, without
    waiting for a scan to report them (it often does not report known devices
    twice). It may also already hold a link to Clawd, which then stops advertising."""
    if not sys.platform.startswith("linux"):
        return []
    try:
        from bleak.backends.device import BLEDevice
        from dbus_fast import BusType
        from dbus_fast.aio import MessageBus

        bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        try:
            intro = await bus.introspect("org.bluez", "/")
            om = bus.get_proxy_object("org.bluez", "/", intro).get_interface(
                "org.freedesktop.DBus.ObjectManager")
            objects = await om.call_get_managed_objects()
        finally:
            bus.disconnect()
    except Exception:
        return []
    out = []
    for path, ifaces in objects.items():
        dev = ifaces.get("org.bluez.Device1")
        if not dev:
            continue
        props = {k: v.value for k, v in dev.items()}
        if SVC_UUID in [u.lower() for u in props.get("UUIDs", [])]:
            name = props.get("Name") or props.get("Alias")
            out.append((BLEDevice(props["Address"], name, {"path": path, "props": props}), name,
                        bool(props.get("Connected"))))
    return out


async def bluez_forget(name):
    """Make BlueZ (Linux) forget the Clawd called `name`: its bond keys are
    useless once Clawd is reset, and would only make reconnecting fail.
    Returns how many entries were removed."""
    known = [d for d, n, _ in await bluez_known() if n == name]
    if not known:
        return 0
    try:
        from dbus_fast import BusType
        from dbus_fast.aio import MessageBus

        bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        try:
            for d in known:
                path = d.details["path"]
                adapter = path.rsplit("/", 1)[0]
                intro = await bus.introspect("org.bluez", adapter)
                await bus.get_proxy_object("org.bluez", adapter, intro).get_interface(
                    "org.bluez.Adapter1").call_remove_device(path)
        finally:
            bus.disconnect()
    except Exception:
        return 0
    return len(known)


async def scan_ble(timeout=8.0):
    """Clawds reachable over Bluetooth: a list of (device, name)."""
    from bleak import BleakScanner

    known = await bluez_known()
    linked = [(d, n) for d, n, connected in known if connected]
    if linked:
        return linked
    found = await BleakScanner.discover(timeout=timeout, return_adv=True, service_uuids=[SVC_UUID])
    out = []
    for dev, adv in found.values():
        if SVC_UUID in [u.lower() for u in adv.service_uuids]:
            out.append((dev, adv.local_name or dev.name))
    # then the known ones the scan missed: BlueZ connects as soon as they advertise
    seen = {d.address for d, _ in out}
    out += [(d, n) for d, n, _ in known if d.address not in seen]
    return out


async def open_ble(device):
    link = await BleLink.open(device)
    clawd = Clawd(link)
    try:
        await clawd.hello()
        return clawd
    except Exception:
        await link.close()
        raise


async def connect(cfg, allow_ble=True, ble_timeout=8.0):
    """Connect to the paired Clawd (USB first, then Bluetooth) and authenticate."""
    global usb_problem
    clawd = await find_usb()
    if clawd:
        if cfg.get("host_id") and await clawd.auth(cfg["host_id"], cfg["key"]):
            return clawd
        usb_problem = f"{clawd.link.label}: Clawd does not know this computer (run clawd setup)"
        await clawd.close()
    if not allow_ble or not cfg.get("host_id"):
        return None
    # First the Clawds BlueZ already knows (Linux), straight by address; then a scan.
    # A first connection attempt sometimes times out on BlueZ: the scan round retries it.
    for scan in (False, True):
        if scan:
            candidates = await scan_ble(ble_timeout)
        else:
            candidates = [(d, n) for d, n, _ in await bluez_known()]
        # the paired Clawd first, then the others (authentication decides)
        candidates.sort(key=lambda c: c[1] != cfg.get("name"))
        for dev, _ in candidates:
            try:
                clawd = await open_ble(dev)
            except Exception:
                continue
            if await clawd.auth(cfg["host_id"], cfg["key"]):
                return clawd
            await clawd.close()
    return None
