"""Split the logo into layers for the login animation (all on the same 880×880 canvas)."""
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
H, W, _ = SRC.shape
C = W // 2
CREAM = np.array([0xfd, 0xf0, 0xe0], np.float32)
OUT = str(HERE.parents[1] / "src/assets/brand/logo-anim")
dist = np.sqrt(((SRC - CREAM) ** 2).sum(axis=2))
lab, _ = ndi.label(dist > 28)

LETTERS = {
    "B": [120, 125, 129, 131, 156, 160, 161, 182, 196],
    "A": [144, 146, 157, 167, 178],
    "P": [137, 149, 151],
    "U": [139, 141, 143],
    "apostrophe": [123, 126],
    "S": [130, 136, 142, 166, 168, 169],
}
SHARED = {174: 690}  # the shadow under A and P: split at x = 690
OVEN = 34

def region(ids, extra=None):
    m = np.isin(lab, ids)
    if extra is not None:
        m |= extra
    grown = ndi.binary_dilation(m, iterations=7)
    others = (lab > 0) & ~m
    return grown & ~others, m

xs = np.arange(W)[None, :].repeat(H, 0)
shared_left = (lab == 174) & (xs < 690)
shared_right = (lab == 174) & (xs >= 690)

# Every piece inside the word's area belongs to the letter whose column it is in
# (the "OVEN" text, its ornaments and the badge rings are left on the badge).
COLUMNS = [("B", 0, 446), ("A", 446, 690), ("P", 690, 900), ("U", 900, 1134), ("S", 1134, W)]
objs = ndi.find_objects(lab)
ids_for = {name: [] for name in LETTERS}
for i, sl in enumerate(objs, start=1):
    if sl is None or i == 174:
        continue
    y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
    if y0 < 770 or y1 > 1216 or (y1 - y0) > 450 or (x1 - x0) > 600:
        continue
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if 480 < cx < 1080 and cy > 1110:  # OVEN
        continue
    # the thin ornament lines either side of OVEN ("—◆ OVEN ◆—") stay on the badge
    if (y1 - y0) < 40 and cy > 1150 and (380 < cx < 500 or 1040 < cx < 1200):
        continue
    if x0 >= 1120 and x1 <= 1200 and y1 <= 880:  # the apostrophe
        ids_for["apostrophe"].append(i)
        continue
    for name, lo, hi in COLUMNS:
        if lo <= cx < hi:
            ids_for[name].append(i)
            break
masks = {}
for name in LETTERS:
    extra = shared_left if name == "A" else shared_right if name == "P" else None
    masks[name] = region(ids_for[name], extra)[0]
    missing = set(LETTERS[name]) - set(ids_for[name])
    assert not missing, (name, missing)
oven_mask = region([OVEN])[0]

def layer(mask):
    """The original pixels in `mask`, on transparency, with soft edges (un-premultiplied from cream)."""
    a = np.clip((dist - 1.5) / 40, 0, 1) * mask
    safe = np.maximum(a, 1e-3)[..., None]
    rgb = np.clip(CREAM + (SRC - CREAM) / safe, 0, 255)
    return np.dstack([rgb, a * 255])

def badge_alpha():
    """The round badge: transparent outside the gold ring, as in the static logo."""
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.hypot(xx - C + 0.5, yy - C + 0.5)
    keyed = np.clip((dist - 6) / 40, 0, 1)
    return np.where(r < 650, 1.0, np.where(r < 716, keyed, 0.0))

def save(rgba, name):
    img = Image.fromarray(rgba.astype(np.uint8), "RGBA").crop((C - 716, C - 716, C + 716, C + 716))
    img = img.resize((880, 880), Image.LANCZOS)
    img.save(f"{OUT}/{name}.webp", "WEBP", quality=90, method=6)
    return img

import os
os.makedirs(OUT, exist_ok=True)
# base: letters and oven removed (filled with the cream background)
removed = oven_mask.copy()
for m in masks.values():
    removed |= m
base = SRC.copy()
base[removed] = CREAM
save(np.dstack([base, badge_alpha() * 255]), "base")
save(layer(oven_mask), "oven")
for name, m in masks.items():
    save(layer(m), f"letter-{name}")
print("layers written")
