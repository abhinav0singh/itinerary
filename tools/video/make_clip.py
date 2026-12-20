"""Build the 11.25 s cold-open clip from the Gemini Varanasi Jn footage.

- strips audio, removes the Gemini sparkle (delogo)
- inserts a pause between the departing train and the arriving one:
  source 0-4.33 s plays as is; source 4.33-4.875 s is slowed to 1.833 s
  (motion-interpolated, so the camera keeps creeping forward) while local
  fog thickens over the departing train until it is gone; source 4.917-10 s
  then plays with the fog thinning as the new headlight comes through.
  Total = 104 + 44 + 122 frames = 270 frames @ 24 fps = 11.25 s.
Usage: python3 make_clip.py SRC OUT_MASTER
"""
import subprocess, sys
import numpy as np
from PIL import Image, ImageFilter

SRC, OUT = sys.argv[1], sys.argv[2]
W, H, FPS = 1280, 720, 24
LOGO = "null"


def frames(vf, ss=None, t=None):
    cmd = ["ffmpeg", "-v", "error"]
    if ss is not None:
        cmd += ["-ss", str(ss)]
    cmd += ["-i", SRC]
    if t is not None:
        cmd += ["-t", str(t)]
    cmd += ["-an", "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)


allf = frames(LOGO)
assert len(allf) == 240, len(allf)
A = allf[:104]
B = allf[118:240]
# slow segment: source frames 104..116 (13 frames) -> 44 frames
seg = frames(f"{LOGO},select='between(n\\,104\\,116)',setpts=N/(24*TB),"
             f"setpts=PTS*{44/13:.6f},minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1")
seg = seg[:44]
if len(seg) < 44:
    seg = np.concatenate([seg, np.repeat(seg[-1:], 44 - len(seg), 0)])
out = np.concatenate([A, seg, B]).copy()

# Gemini sparkle (x 1136-1183, y 575-623): clone gravel from 64 px left,
# 32 px up (along the rails' slope) with a feathered mask.
LX, LY, LW, LH, DX, DY = 1124, 563, 72, 72, -64, -32
gy, gx = np.mgrid[0:LH, 0:LW].astype(np.float32)
edge = np.minimum.reduce([gx, gy, LW - 1 - gx, LH - 1 - gy])
lm = np.clip(edge / 10.0, 0, 1)[..., None]
for fr in out:
    dst = fr[LY:LY + LH, LX:LX + LW].astype(np.float32)
    src = fr[LY + DY:LY + DY + LH, LX + DX:LX + DX + LW].astype(np.float32)
    fr[LY:LY + LH, LX:LX + LW] = (dst * (1 - lm) + src * lm).astype(np.uint8)
assert len(out) == 270, len(out)

# soft elliptical mask over the far end of the platform where both trains sit
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
cx, cy, rx, ry = 618, 392, 150, 118
d = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
mask = np.clip((1.25 - d) / 0.65, 0, 1) ** 1.5          # 1 inside, feathered edge
ring = (d > 1.25) & (d < 1.6) & (yy < 520)


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def alpha(f):
    t = f / FPS
    if t < 3.6:
        return 0.0
    if t < 104 / FPS:                       # end of A: fog starts to gather
        return 0.35 * smooth((t - 3.6) / (104 / FPS - 3.6))
    if t < 148 / FPS:                       # slow segment: train swallowed
        return 0.35 + 0.62 * smooth((t - 104 / FPS) / (1.15))
    # B: fog thins, headlight glows through first
    return 0.9 * (1 - smooth((t - 148 / FPS - 0.12) / 0.95))


res = []
for f, fr in enumerate(out):
    a = alpha(f)
    if a <= 0:
        res.append(fr)
        continue
    x = fr.astype(np.float32)
    # fog colour per row from the open fog just right of the trains
    rows = np.median(x[:, 700:980], axis=1)            # (H, 3)
    rows = np.asarray(Image.fromarray(np.clip(rows, 0, 255).astype(np.uint8)[:, None, :].repeat(8, 1))
                      .filter(ImageFilter.GaussianBlur(12)), np.float32)[:, :1, :]
    fogc = rows * 1.02
    blur = np.asarray(Image.fromarray(fr).filter(ImageFilter.GaussianBlur(28)), np.float32)
    fog = 0.8 * fogc + 0.2 * blur
    m = (mask * a)[..., None]
    y = x * (1 - m) + fog * m
    # let very bright light (a headlight) bloom through the fog
    glow = np.clip(blur - 200, 0, None) * 1.6 * m
    y = np.clip(y + glow, 0, 255)
    res.append(y.astype(np.uint8))

enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                        "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p", "-an",
                        "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)
for fr in res:
    enc.stdin.write(fr.tobytes())
enc.stdin.close()
enc.wait()
print("ok", OUT, len(res), "frames")
