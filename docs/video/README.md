# Clawd promo video

A ~33 s product video: the real case (clawd-mochi STL) rendered in Blender on a desk, with the screen
playing the firmware's own animations (`screen.py` is a port of `sketches/clawd/scenes.cpp`).

Shots: boot + "Hello!", hero orbit, working, waiting, done, quota filling up, sleep, outro with `clawd setup`.
Captions are added afterwards (`post.py`), in French and English.

## Run

```sh
# the case model (MIT, clawd-mochi), into the git-ignored upstream/ folder
git clone --depth 1 https://github.com/yousifamanuel/clawd-mochi upstream/clawd-mochi
# Blender as a Python module (needs Python 3.13), plus Pillow
python3 -m venv /tmp/bpy && /tmp/bpy/bin/pip install bpy==5.1.2 pillow
# Linux without a GPU: sudo apt install libegl1 libgl1-mesa-dri
mkdir -p docs/video/work
PY=/tmp/bpy/bin/python docs/video/render.sh            # 1280x720, 12 samples: ~16 s a frame on 4 CPU cores
PY=/tmp/bpy/bin/python docs/video/render.sh 480 270 6  # quick low-res check
```

On an NVIDIA GPU, set `CLAWD_DEVICE=OPTIX` (or `CUDA`; `HIP` for AMD): the full 1920x1080 / 64 samples render
then takes about 30 min on an RTX 5060 laptop, against ~16 s a frame at 720p on the CPU.

```sh
CLAWD_DEVICE=OPTIX PY=/tmp/bpy/bin/python docs/video/render.sh 1920 1080 64
```

Fonts live in Debian's folders by default; point `CLAWD_INTER` and `CLAWD_MONO` elsewhere if needed. With Nix,
on any Linux (the single `Inter.ttc` file works too):

```sh
export CLAWD_INTER=$(nix build --no-link --print-out-paths nixpkgs#inter)/share/fonts/truetype
export CLAWD_MONO=$(nix build --no-link --print-out-paths nixpkgs#jetbrains-mono)/share/fonts/truetype
```

Needs ffmpeg and the Inter / JetBrains Mono fonts for `post.py`, which runs with the same `$PY`. Output: `docs/video/clawd-promo-{fr,en}.mp4`, committed along with the `clawd-promo.jpg` poster used by the main README.
The render resumes where it stopped: frames already in `work/frames` are skipped.
