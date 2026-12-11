"""Test Bluetooth de bout en bout : appairage par code, authentification, commandes.

    nix develop -c python3 bridge/dev/ble_test.py
"""
import asyncio, hmac, hashlib
from bleak import BleakScanner, BleakClient

SVC = "4c415744-0001-4b1d-9e7f-c1a3d0c0ffee"
RX = "4c415744-0002-4b1d-9e7f-c1a3d0c0ffee"
TX = "4c415744-0003-4b1d-9e7f-c1a3d0c0ffee"


async def main():
    print("Recherche de Clawd en Bluetooth…")
    dev = await BleakScanner.find_device_by_filter(
        lambda d, ad: SVC in [u.lower() for u in ad.service_uuids], timeout=15)
    if not dev:
        print("Clawd introuvable."); return
    print("Trouvé :", dev.name, dev.address)
    q, buf = asyncio.Queue(), bytearray()

    def on_notify(_, data):
        buf.extend(data)
        while b"\n" in buf:
            i = buf.index(b"\n"); q.put_nowait(buf[:i].decode()); del buf[:i + 1]

    async with BleakClient(dev) as c:
        await c.start_notify(TX, on_notify)

        async def tx(line, hide=False):
            await c.write_gatt_char(RX, (line + "\n").encode(), response=True)
            r = await asyncio.wait_for(q.get(), 5)
            print(" >", "auth …" if hide else line, "|", r)
            return r

        await tx("pair start")
        code = input("Code affiché sur Clawd : ").strip()
        r = await tx(f"pair {code} test-ble")
        if not r.startswith("ok "):
            return
        _, host_id, key = r.split()
        nonce = (await tx("hello")).split("nonce=")[1]
        mac = hmac.new(bytes.fromhex(key), nonce.encode(), hashlib.sha256).hexdigest()
        await tx(f"auth {host_id} {mac}", hide=True)
        for cmd in ["quota 42", "state working", "info", "reset"]:
            await tx(cmd)
        print("Le dernier « reset » doit être refusé : il n'est permis qu'en USB.")

asyncio.run(main())
