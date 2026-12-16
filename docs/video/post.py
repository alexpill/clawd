"""Overlays, crossfades and encoding of the Clawd promo.

    python3 post.py <fr|en> <render_dir> <out.mp4> [W H]
"""
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FPS = 24
ORDER = ["boot", "hero", "working", "waiting", "done", "quota", "sleep", "outro"]
XF = 8  # crossfade frames

# Font folders: Debian/Ubuntu packages by default, or CLAWD_INTER / CLAWD_MONO (e.g. a Nix store path's share/fonts/truetype).
F = os.environ.get("CLAWD_INTER", "/usr/share/fonts/opentype/inter/").rstrip("/") + "/"
MONO_DIR = Path(os.environ.get("CLAWD_MONO", "/usr/share/fonts/truetype/jetbrains-mono"))
MONO = str(MONO_DIR / "JetBrainsMono-Bold.ttf")
if not Path(MONO).exists():
    MONO = next(str(p) for p in MONO_DIR.glob("*.ttf"))

ORANGE = (255, 122, 40)
CREAM = (242, 236, 226)

TXT = {
    "fr": dict(
        hero=("Clawd", "Le compagnon de bureau de Claude Code"),
        working=("Claude travaille ?", "Clawd tape avec lui."),
        waiting=("Claude a une question ?", "Clawd te fait signe."),
        done=("C'est terminé ?", "Clawd rayonne."),
        quota=("Ton quota sur 5 heures,", "toujours sous les yeux."),
        sleep=("Ordi en veille ?", "Clawd fait dodo."),
        code="Code affiché sur Clawd : 482913",
        ok="Appairé. Tout est prêt !",
        bullets=["USB ou Bluetooth", "Appairage par code à l'écran", "Rien ne quitte ton ordi"],
        legal="Projet perso, non officiel. Claude est une marque d'Anthropic.",
    ),
    "en": dict(
        hero=("Clawd", "Claude Code's little desk buddy"),
        working=("Claude is working?", "Clawd types along."),
        waiting=("Claude has a question?", "Clawd waves at you."),
        done=("All done?", "Clawd beams."),
        quota=("Your 5-hour quota,", "always in sight."),
        sleep=("Computer away?", "Clawd takes a nap."),
        code="Code shown on Clawd: 482913",
        ok="Paired. All set!",
        bullets=["USB or Bluetooth", "Pairing with an on-screen code", "Nothing leaves your computer"],
        legal="Personal, unofficial project. Claude is a trademark of Anthropic.",
    ),
}


def font(name, size):
    if Path(F + name).exists():
        return ImageFont.truetype(F + name, size)
    # Inter.ttc (one file, every face): "InterDisplay-Bold.otf" -> ("Inter Display", "Bold")
    stem = name.rsplit(".", 1)[0]
    fam, style = stem.split("-", 1)
    fam = fam.replace("InterDisplay", "Inter Display")
    for i in range(64):
        f = ImageFont.truetype(F + "Inter.ttc", size, index=i)
        if f.getname() == (fam, style):
            return f
    raise FileNotFoundError(name)


def smooth(u):
    u = min(1, max(0, u))
    return u * u * (3 - 2 * u)


def shadow_text(base, xy, s, fnt, fill, alpha=1.0, shadow=150):
    if alpha <= 0:
        return
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((xy[0] + 2, xy[1] + 3), s, font=fnt, fill=(0, 0, 0, int(shadow * alpha)))
    layer = layer.filter(ImageFilter.GaussianBlur(5))
    d = ImageDraw.Draw(layer)
    d.text(xy, s, font=fnt, fill=fill + (int(255 * alpha),))
    base.alpha_composite(layer)


def caption(im, title, sub, u, n, big=False):
    """Bottom-left caption, slides up and fades in, fades out at the end."""
    W, H = im.size
    k = W / 1920
    fin = smooth((u - 10) / 12)
    fout = 1 - smooth((u - (n - 16)) / 12)
    a = fin * fout
    if a <= 0:
        return
    dy = int((1 - fin) * 24 * k)
    x = int(110 * k)
    if big:
        tf, sf = font("InterDisplay-Bold.otf", int(150 * k)), font("Inter-Medium.otf", int(44 * k))
        y = int(H - 330 * k)
    else:
        tf, sf = font("InterDisplay-Bold.otf", int(76 * k)), font("Inter-Medium.otf", int(48 * k))
        y = int(H - 250 * k)
    # accent bar
    bar = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(bar).rectangle([x - int(28 * k), y + dy + int(14 * k), x - int(18 * k),
                                   y + dy + (int(250 * k) if big else int(160 * k))], fill=ORANGE + (int(255 * a),))
    im.alpha_composite(bar)
    shadow_text(im, (x, y + dy), title, tf, (255, 255, 255), a)
    sh = int((170 if big else 92) * k)
    shadow_text(im, (x, y + dy + sh), sub, sf, CREAM, a)


def outro_panel(im, T, f, n):
    W, H = im.size
    k = W / 1920
    a = smooth((f - 4) / 12) * (1 - smooth((f - (n - 4)) / 6))
    if a <= 0:
        return
    px, py, pw, ph = int(930 * k), int(230 * k), int(860 * k), int(270 * k)
    panel = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(panel)
    d.rounded_rectangle([px, py, px + pw, py + ph], radius=int(22 * k), fill=(18, 14, 12, int(225 * a)))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        cx = px + int((34 + i * 30) * k)
        d.ellipse([cx - int(8 * k), py + int(26 * k), cx + int(8 * k), py + int(42 * k)], fill=c + (int(255 * a),))
    im.alpha_composite(panel)
    mf = ImageFont.truetype(MONO, int(40 * k))
    sf = ImageFont.truetype(MONO, int(30 * k))
    d = ImageDraw.Draw(im)
    al = int(255 * a)
    cmd = "clawd setup"
    typed = cmd[:max(0, int((f - 14) / 2.2))]
    y0 = py + int(80 * k)
    d.text((px + int(40 * k), y0), "$ ", font=mf, fill=ORANGE + (al,))
    d.text((px + int(90 * k), y0), typed, font=mf, fill=(255, 255, 255, al))
    if len(typed) < len(cmd) or (f // 12) % 2 == 0:
        cw = mf.getlength(typed)
        if f < 62:
            d.rectangle([px + int(92 * k) + cw, y0 + int(6 * k), px + int(114 * k) + cw, y0 + int(48 * k)],
                        fill=(255, 255, 255, al))
    if f > 44:
        d.text((px + int(40 * k), y0 + int(80 * k)), "› " + T["code"], font=sf, fill=CREAM + (al,))
    if f > 66:
        d.text((px + int(40 * k), y0 + int(130 * k)), "✓ " + T["ok"], font=sf, fill=(110, 220, 120, al))
    bf = font("Inter-SemiBold.otf", int(40 * k))
    # dark backing for the bullets and the bottom lines: the keyboard behind them is light
    ba0 = smooth((f - 70) / 10) * a
    la = smooth((f - 80) / 12) * a
    if ba0 > 0 or la > 0:
        back = Image.new("RGBA", im.size, (0, 0, 0, 0))
        bd = ImageDraw.Draw(back)
        by = py + ph + int(36 * k)
        bw = max(bf.getlength(b) for b in T["bullets"]) + int(80 * k)
        bd.rounded_rectangle([px - int(14 * k), by, px + int(26 * k) + bw, by + int(3 * 62 * k + 40 * k)],
                             radius=int(18 * k), fill=(18, 14, 12, int(190 * ba0)))
        top = H - int(150 * k)
        for y in range(top, H):
            bd.line([(0, y), (W, y)], fill=(12, 9, 8, int(200 * la * (y - top) / (H - top))))
        im.alpha_composite(back)
        d = ImageDraw.Draw(im)
    for i, b in enumerate(T["bullets"]):
        ba = smooth((f - 70 - i * 6) / 10) * a
        if ba > 0:
            yy = py + ph + int((60 + i * 62) * k)
            d.rectangle([px + int(6 * k), yy + int(16 * k), px + int(20 * k), yy + int(30 * k)], fill=ORANGE + (int(255 * ba),))
            shadow_text(im, (px + int(40 * k), yy), b, bf, (255, 255, 255), ba)
    shadow_text(im, (px + int(6 * k), H - int(70 * k)), "github.com/alexpill/clawd", font("Inter-Medium.otf", int(30 * k)),
                CREAM, la)
    shadow_text(im, (int(60 * k), H - int(56 * k)), T["legal"], font("Inter-Regular.otf", int(20 * k)), (200, 190, 180), la * 0.8)


def shot_frames(lang, root, name, size):
    T = TXT[lang]
    fs = sorted((root / name).glob("f_*.png"))
    n = len(fs)
    for i, p in enumerate(fs):
        im = Image.open(p).convert("RGB").resize(size, Image.LANCZOS).convert("RGBA")
        if name in T and isinstance(T[name], tuple):
            caption(im, *T[name], i, n, big=(name == "hero"))
        if name == "outro":
            outro_panel(im, T, i, n)
        yield im.convert("RGB")


def main():
    lang, root, out = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
    size = (int(sys.argv[4]), int(sys.argv[5])) if len(sys.argv) > 5 else (1920, 1080)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{size[0]}x{size[1]}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p",
                           "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    tail = []
    total = 0
    for si, name in enumerate(ORDER):
        frames = shot_frames(lang, root, name, size)
        first = True
        buf = []
        for im in frames:
            if first and tail:
                buf.append(im)
                if len(buf) < len(tail):
                    continue
                for j, (a, b) in enumerate(zip(tail, buf)):
                    ff.stdin.write(Image.blend(a, b, smooth((j + 1) / (len(tail) + 1))).tobytes()); total += 1
                first, buf = False, []
                continue
            first = False
            buf.append(im)
            if len(buf) > XF:
                f0 = buf.pop(0)
                if si == 0 and total < 10:  # fade from black
                    f0 = Image.blend(Image.new("RGB", size), f0, total / 10)
                ff.stdin.write(f0.tobytes()); total += 1
        tail = buf if si < len(ORDER) - 1 else []
        if si == len(ORDER) - 1:
            for j, im in enumerate(buf):
                ff.stdin.write(im.tobytes()); total += 1
            last = buf[-1] if buf else None
            for j in range(18):  # fade to black
                ff.stdin.write(Image.blend(last, Image.new("RGB", size), (j + 1) / 18).tobytes()); total += 1
    ff.stdin.close()
    ff.wait()
    print("frames", total, "seconds", round(total / FPS, 1))


if __name__ == "__main__":
    main()
