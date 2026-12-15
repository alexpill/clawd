"""Renders one shot of the Clawd promo.

    python shots.py <shot> <out_dir> <w> <h> <samples> [step]
"""
import math
import os
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
sys.path.insert(0, str(D))
import screen  # noqa: E402

FPS = 24


def ease(u):
    u = min(1, max(0, u))
    return u * u * (3 - 2 * u)


def lerp(a, b, u):
    if isinstance(a, tuple):
        return tuple(lerp(x, y, u) for x, y in zip(a, b))
    return a + (b - a) * u


def orbit(az_deg, r, h, tgt=(0, 0, 0.026)):
    a = math.radians(az_deg)
    return (tgt[0] + r * math.sin(a), tgt[1] - r * math.cos(a), h)


# Each shot: seconds, and per-frame functions of (u in 0..1, t seconds into the shot)
# cam(u) -> (loc, target, lens, fstop, focus_point); scr(t) -> (scene, t_ms, e_ms, quota, gain); light(u) -> factor
SCREEN_C = (0, -0.0176, 0.0297)


def s_boot():
    def cam(u):
        k = ease(u)
        return (lerp((0, -0.38, 0.036), (0, -0.25, 0.031), k), (0, 0, 0.028), 70, 3.2, SCREEN_C)

    def scr(t):
        if t < 0.35:
            return ("boot", 0, 0, None, 0.0)
        if t < 1.7:
            return ("boot", 3000 + t * 1000, (t - 0.35) * 1000, None, min(1, (t - 0.35) * 4))
        return ("welcome", 9000 + t * 1000, (t - 1.7) * 1000, None, 1)

    return 3.6, cam, scr, lambda u: ease(min(1, u * 1.6))


def s_hero():
    def cam(u):
        k = ease(u)
        az = lerp(-42, 28, k)
        return (orbit(az, lerp(0.31, 0.28, k), lerp(0.075, 0.05, k)), (0, 0, 0.025), 60, 4.0, (0, -0.005, 0.026))

    return 4.6, cam, lambda t: ("idle", 2300 + t * 1000, 0, 42, 1), lambda u: 1


def s_working():
    def cam(u):
        k = ease(u)
        return (orbit(lerp(32, 16, k), lerp(0.235, 0.205, k), lerp(0.024, 0.028, k), (0, 0, 0.03)), (0, -0.01, 0.027),
                85, 3.5, SCREEN_C)

    return 4.4, cam, lambda t: ("working", 5000 + t * 1000, t * 1000, 57, 1), lambda u: 1


def s_waiting():
    def cam(u):
        k = ease(u)
        return (orbit(lerp(-36, -18, k), lerp(0.27, 0.215, k), lerp(0.066, 0.05, k)), (0, -0.005, 0.027), 75, 4.0, SCREEN_C)

    return 4.4, cam, lambda t: ("waiting", 8000 + t * 1000, t * 1000, 61, 1), lambda u: 1


def s_done():
    def cam(u):
        k = ease(u)
        return (orbit(lerp(-6, 6, k), 0.25, lerp(0.13, 0.042, k)), (0, 0, lerp(0.022, 0.028, k)), 65, 3.5, SCREEN_C)

    return 3.8, cam, lambda t: ("done", 12000 + t * 1000, 200 + t * 1000, 61, 1), lambda u: 1


def s_quota():
    qy = SCREEN_C[2] - (221 - 120) / 240 * 0.02772

    def cam(u):
        k = ease(u)
        tgt = (0.002, -0.0176, qy)
        return (orbit(lerp(12, 4, k), lerp(0.11, 0.095, k), qy + 0.008, (0, -0.0176, qy)), tgt, 100, 7.0, tgt)

    def scr(t):
        u = ease((t - 0.5) / 2.4)
        return ("idle", 15000 + t * 1000, 0, int(round(lerp(42, 86, u))), 1)

    return 3.6, cam, scr, lambda u: 1


def s_sleep():
    def cam(u):
        k = ease(u)
        return (orbit(lerp(22, 34, k), lerp(0.30, 0.34, k), 0.07), (0, 0, 0.026), 55, 4.0, (0, -0.005, 0.026))

    def scr(t):
        g = lerp(1, 0.28, ease(t / 1.2))
        if t < 0.6:
            return ("idle", 20000 + t * 1000, 0, 61, g)
        return ("sleep", 20000 + t * 1000, 0, None, g)

    return 4.0, cam, scr, lambda u: lerp(1, 0.35, ease(u * 1.8))


def s_outro():
    def cam(u):
        k = ease(u)
        tgt = (0.065, 0.0, 0.03)
        return (lerp((-0.11, -0.47, 0.15), (-0.06, -0.56, 0.16), k), tgt, 45, 5.6, (0, -0.01, 0.026))

    def scr(t):
        if t < 2.6:
            return ("pairing", 30000 + t * 1000, t * 1000 + 6000, None, 1)
        return ("welcome", 30000 + t * 1000, (t - 2.6) * 1000, None, 1)

    return 5.0, cam, scr, lambda u: 1


SHOTS = dict(boot=s_boot, hero=s_hero, working=s_working, waiting=s_waiting, done=s_done,
             quota=s_quota, sleep=s_sleep, outro=s_outro)


def main():
    name, out, w, h, samples = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
    step = int(sys.argv[6]) if len(sys.argv) > 6 else 1
    dur, cam_f, scr_f, light_f = SHOTS[name]()
    n = round(dur * FPS)
    sdir = Path(os.environ.get("CLAWD_WORK", D / "work")) / "screens" / name
    sdir.mkdir(parents=True, exist_ok=True)
    for f in range(1, n + 1):
        p = sdir / f"s_{f:04d}.png"
        if not p.exists():
            sname, t, e, q, g = scr_f((f - 1) / FPS)
            screen.render(sname, t, e, q, g, up=3).save(p)

    import bpy
    import scene
    hd = scene.build(str(sdir / "s_0001.png"), res=(w, h), samples=samples)
    sc = hd["scene"]
    iu = hd["screen_tex"].image_user
    iu.frame_duration = n
    iu.frame_start = 1
    iu.frame_offset = 0
    cam, focus = hd["cam"], hd["focus"]
    base = {k: hd[k].data.energy for k in ("key", "fill", "rim")}
    for f in range(1, n + 1):
        u = (f - 1) / max(1, n - 1)
        loc, tgt, lens, fstop, fp = cam_f(u)
        scene.look(cam, loc, tgt)
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        cam.data.lens = lens
        cam.data.keyframe_insert("lens", frame=f)
        cam.data.dof.aperture_fstop = fstop
        cam.data.dof.keyframe_insert("aperture_fstop", frame=f)
        focus.location = fp
        focus.keyframe_insert("location", frame=f)
        lf = light_f(u)
        for k, e0 in base.items():
            hd[k].data.energy = e0 * lf
            hd[k].data.keyframe_insert("energy", frame=f)
    sc.frame_start, sc.frame_end, sc.frame_step = 1, n, step
    out.mkdir(parents=True, exist_ok=True)
    sc.render.filepath = str(out / "f_")
    sc.render.use_overwrite = False
    sc.render.use_placeholder = True
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
