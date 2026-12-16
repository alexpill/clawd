"""Clawd's 240x240 screen, frame by frame: a port of sketches/clawd/scenes.cpp to PIL.

Every scene takes t (ms since boot) and e (ms since the state began), like the firmware.
"""
import math
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "docs/guide"))
from make_guide import GLYPHS  # noqa: E402  (5x7 Adafruit-style font)

GLYPHS = dict(GLYPHS)
GLYPHS.setdefault("P", "####.|#...#|#...#|####.|#....|#....|#....")


def hexc(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def scale(c, f):
    return tuple(min(255, int(v * f)) for v in c)


BG = hexc("FF6A00")
PAL = dict(bg=BG, deep=scale(BG, .82), off=scale(BG, .89), ink=hexc("17110D"), on=hexc("5A2810"),
           cream=hexc("F2ECE2"), hot=hexc("FFF4E6"), white=(255, 255, 255))
EY = 60


def q4(v):
    return int(round(v / 4.0)) * 4


class FB:
    def __init__(self, bg):
        self.im = Image.new("RGB", (240, 240), bg)
        self.d = ImageDraw.Draw(self.im)

    def rect(self, x, y, w, h, c):
        if w <= 0 or h <= 0:
            return
        self.d.rectangle([x, y, x + w - 1, y + h - 1], fill=c)

    def text(self, s, x, y, size, c):
        for i, ch in enumerate(s):
            for r, row in enumerate(GLYPHS[ch].split("|")):
                for k, px in enumerate(row):
                    if px == "#":
                        self.rect(x + (i * 6 + k) * size, y + r * size, size, size, c)


def hash01(n, mod):
    M = 0xFFFFFFFF
    n = ((n ^ 0x9e3779b9) * 0x85ebca6b) & M
    n ^= n >> 13
    n = (n * 0xc2b2ae35) & M
    n ^= n >> 16
    return n % mod


def blinkH(t, per, off):
    H = [44, 20, 8, 20, 44]
    ph = (t + off) % per
    return 64 if ph >= 200 else H[ph // 40]


def eyes(fb, dx, dy, h, y, c):
    h = max(8, q4(h))
    cy = y + 32 + q4(dy)
    fb.rect(32 + q4(dx), cy - h // 2, 32, h, c)
    fb.rect(176 + q4(dx), cy - h // 2, 32, h, c)


def chevron(fb, x, y, flip, c):
    for r in range(7):
        k = r if r <= 3 else 6 - r
        if flip:
            k = 3 - k
        fb.rect(x + k * 8, y + r * 8, 16, 8, c)


def spark(fb, x, y, r, c):
    fb.rect(x - 2, y - 2, 4, 4, c)
    for i in range(1, r + 1):
        fb.rect(x - 2 + i * 4, y - 2, 4, 4, c)
        fb.rect(x - 2 - i * 4, y - 2, 4, 4, c)
        fb.rect(x - 2, y - 2 + i * 4, 4, 4, c)
        fb.rect(x - 2, y - 2 - i * 4, 4, 4, c)


def bubble(fb, x, y):
    fb.rect(x, y, 52, 44, PAL["cream"])
    fb.rect(x + 4, y - 4, 44, 52, PAL["cream"])
    fb.rect(x + 8, y + 48, 8, 8, PAL["cream"])
    fb.rect(x + 4, y + 56, 4, 4, PAL["cream"])
    fb.text("?", x + 16, y + 6, 4, PAL["ink"])


def quota(fb, pct):
    if pct is None:
        return
    y = 216
    hot = pct >= 80
    n = (pct + 5) // 10
    for i in range(10):
        fb.rect(16 + i * 16, y, 13, 10, (PAL["hot"] if hot else PAL["on"]) if i < n else PAL["off"])
    s = f"{pct}%"
    fb.text(s, 224 - len(s) * 12 + 2, y - 3, 2, PAL["hot"] if hot else PAL["on"])


def idle(t, e, q):
    fb = FB(PAL["bg"])
    g, ph = (t // 5200) % 3, t % 5200
    dx = [-12, 12, 0][g] if 2600 < ph < 3600 else 0
    eyes(fb, dx, 0, blinkH(t, 3700, 0), EY, PAL["ink"])
    quota(fb, q)
    return fb.im


def working(t, e, q):
    fb = FB(PAL["bg"])
    eyes(fb, 0, 10, min(48, blinkH(t, 4700, 300)), EY - 8, PAL["ink"])
    tick = t // 90
    a, b = hash01(tick * 2, 27), hash01(tick * 2 + 1, 27)
    for r in range(3):
        for k in range(10 - r):
            i = r * 10 + k
            down = i in (a, b)
            fb.rect(32 + r * 8 + k * 18, 158 + r * 16 + (2 if down else 0), 14, 10,
                    PAL["hot"] if down else PAL["deep"])
    quota(fb, q)
    return fb.im


def waiting(t, e, q):
    fb = FB(PAL["bg"])
    bounce = abs(math.sin(t / 260))
    h = min(blinkH(t, 2200, 0), blinkH(t, 2200, 260))
    eyes(fb, 0, -bounce * 6, h, EY, PAL["ink"])
    bubble(fb, 180, EY - 50 + q4(abs(math.sin(t / 300)) * -6))
    w = 4 + q4(abs(math.sin(t / 400)) * 8)
    W = PAL["white"]
    fb.rect(0, 0, 240, w, W)
    fb.rect(0, 240 - w, 240, w, W)
    fb.rect(0, 0, w, 240, W)
    fb.rect(240 - w, 0, w, 240, W)
    quota(fb, q)
    return fb.im


def done(t, e, q):
    fb = FB(PAL["bg"])
    k = 1 - e / 2400 if e < 2400 else 0
    dy = -q4(abs(math.sin(e / 150)) * 12 * k)
    chevron(fb, 28, EY + 4 + dy, False, PAL["ink"])
    chevron(fb, 172, EY + 4 + dy, True, PAL["ink"])
    R = [0, 1, 2, 1, 0, 0]
    for x, y, o in ((118, 8, 0), (100, 58, 500), (150, 88, 1000), (206, -14, 1500)):
        spark(fb, x, EY + y, R[((t + o) // 140) % 6], PAL["hot"])
    quota(fb, q)
    return fb.im


def sleep(t, e, q):
    fb = FB(PAL["bg"])
    eyes(fb, 0, 12, 8, EY, PAL["ink"])
    for i in range(3):
        p = math.fmod(t / 2600 + i / 3, 1)
        fb.text("z", q4(168 + p * 36), q4(70 - p * 56), 2 if p < .5 else 3, PAL["ink"])
    return fb.im


def welcome(t, e, q):
    fb = FB(PAL["bg"])
    dy = -q4(abs(math.sin(e / 140)) * 10)
    chevron(fb, 28, EY + 4 + dy, False, PAL["ink"])
    chevron(fb, 172, EY + 4 + dy, True, PAL["ink"])
    R = [0, 1, 2, 3, 2, 1, 0, 0]
    for x, y, o in ((120, 0, 0), (16, 20, 300), (224, 30, 600), (96, 76, 900), (150, 96, 1200)):
        spark(fb, x, EY + y, R[((t + o) // 110) % 8], PAL["hot"])
    fb.text("Hello!", 120 - 6 * 9, 176, 3, PAL["cream"])
    return fb.im


def pairing(t, e, q, code="482913"):
    fb = FB(PAL["bg"])
    eyes(fb, 0, 8, min(40, blinkH(t, 3900, 0)), 16, PAL["ink"])
    fb.text("CODE", 120 - 4 * 6, 100, 1, PAL["on"])
    fb.text(code[:3], 18, 120, 5, PAL["ink"])
    fb.text(code[3:], 132, 120, 5, PAL["ink"])
    n = math.ceil((1 - e / 60000) * 10)
    for i in range(10):
        fb.rect(40 + i * 16, 196, 12, 8, PAL["on"] if i < n else PAL["off"])
    return fb.im


# ── Boot splash: the logo drawn segment by segment, as bootSplash() does ──
_logo = (REPO / "sketches/clawd/logo.h").read_text()
_tris_txt = _logo.split("LOGO_TRIS")[1].split("};")[0]
_segs_txt = _logo.split("LOGO_SEGS")[1].split("};")[0]
TRIS = [tuple(map(int, m)) for m in re.findall(r"\{(-?\d+),(-?\d+),(-?\d+),(-?\d+),(-?\d+),(-?\d+)\}", _tris_txt)]
SEGS = [tuple(map(int, m)) for m in re.findall(r"\{(-?\d+),(-?\d+),(-?\d+),(-?\d+)\}", _segs_txt)]


def boot(t, e, q):
    """e in ms: segments appear over ~330 ms (8 ms per 4), then fill; hold."""
    fb = FB(PAL["bg"])
    n = min(len(SEGS), int(e / 8 * 4 / 1.6))  # slowed a touch for the camera
    for x1, y1, x2, y2 in SEGS[:n]:
        fb.d.line([x1, y1, x2, y2], fill=PAL["white"], width=2)
    if n >= len(SEGS):
        for a in TRIS:
            fb.d.polygon(a, fill=PAL["white"])
    return fb.im


SCENES = dict(idle=idle, working=working, waiting=waiting, done=done, sleep=sleep,
              welcome=welcome, pairing=pairing, boot=boot)


def render(name, t, e, q=None, gain=1.0, up=4):
    im = SCENES[name](int(t), int(e), q)
    if gain != 1.0:
        im = im.point(lambda v: int(v * gain))
    return im.resize((240 * up, 240 * up), Image.NEAREST)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for i, n in enumerate(SCENES):
        render(n, 1234 + i * 777, 900 if n != "boot" else 5000, 64).save(out / f"{n}.png")
