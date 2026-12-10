"""Pre-render a seamless loop of moving flames (a sprite sheet) for the login logo."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# The logo's original picture: extract it from the PDF first, e.g.
#   pdfimages -png Bapus_Oven_Logo.pdf logo   →   logo-000.png (1536 × 1536)
SOURCE = sys.argv[1] if len(sys.argv) > 1 else "logo-000.png"

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

SRC = np.asarray(Image.open(SOURCE).convert("RGB")).astype(np.float32)
OUT = str(HERE.parents[1] / "src/assets/brand/logo-anim")
FRAMES, PERIOD = 20, 240          # frames in the loop; vertical noise period (source px)
X0, X1, Y0, Y1 = 590, 952, 376, 624  # the oven mouth, in source pixels
CX, CY, RADIUS = 770, 560, 176      # the round mouth (flames + dark interior)
# top edge of the bread (source px), traced by hand: the flames move only above it
BREAD = [(560, 640), (600, 612), (620, 597), (660, 573), (700, 559), (740, 549), (770, 541),
         (800, 538), (840, 544), (880, 563), (910, 583), (940, 612), (960, 640)]

h, w = Y1 - Y0, X1 - X0
yy, xx = np.mgrid[Y0:Y1, X0:X1].astype(np.float32)
bread_y = np.interp(xx[0], *zip(*BREAD))[None, :]            # per column
above = bread_y - yy                                           # px above the crust
r = np.hypot(xx - CX, yy - CY)

# where the animated layer shows (feathered): inside the mouth, above the crust
mask = np.clip((RADIUS - r) / 14, 0, 1) * np.clip((above - 8) / 14, 0, 1)
# how much it may move: nothing at the crust or the walls, most at the flame tips
strength = np.clip((above - 12) / 110, 0, 1) ** 1.3 * np.clip((RADIUS - 12 - r) / 60, 0, 1)

rng = np.random.default_rng(7)
def periodic_noise(sy, sx):
    n = ndi.gaussian_filter(rng.standard_normal((PERIOD, w)), (sy, sx), mode="wrap")
    return n / np.abs(n).max()
N1, N2, N3 = periodic_noise(16, 9), periodic_noise(12, 14), periodic_noise(30, 30)

frames = []
for k in range(FRAMES):
    shift = k * PERIOD / FRAMES                        # the pattern rises one period per loop
    rows = ((yy - Y0 + shift) % PERIOD).astype(int)
    cols = (xx - X0).astype(int)
    dx = 9.0 * strength * N1[rows, cols]
    dy = 6.0 * strength * N2[rows, cols] - 3.0 * strength  # a little lift: flames lick upward
    coords = [yy + dy, xx + dx]
    frame = np.dstack([ndi.map_coordinates(SRC[..., c], coords, order=1, mode="nearest") for c in range(3)])
    # gentle flicker: brighter / dimmer patches drifting upward, only on the flames
    flame = np.clip((frame.max(axis=2) - 90) / 120, 0, 1)[..., None]
    glow = 1 + 0.10 * strength[..., None] * N3[rows, cols][..., None] * flame
    frame = np.clip(frame * glow, 0, 255)
    frames.append(np.dstack([frame, mask * 255]))

# to the 880×880 canvas used by the other layers: canvas = (source − 52) × 880 / 1432
scale = 880 / 1432
cw, ch = round(w * scale), round(h * scale)
sheet = Image.new("RGBA", (cw * FRAMES, ch))
for k, f in enumerate(frames):
    sheet.paste(Image.fromarray(f.astype(np.uint8), "RGBA").resize((cw, ch), Image.LANCZOS), (k * cw, 0))
sheet.save(f"{OUT}/fire.webp", "WEBP", quality=86, method=6)
left, top = (X0 - 52) * scale, (Y0 - 52) * scale
print(f"fire sheet {sheet.size}, frame {cw}x{ch}; position on canvas: left {left/880*100:.3f}% "
      f"top {top/880*100:.3f}% width {cw/880*100:.3f}% height {ch/880*100:.3f}%")
