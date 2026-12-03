"""Détoure les poses de la Chatte (fond vert) : source/chatte_<pose>.jpg -> chatte_<pose>.png (RGBA 1024²).

`python motion/docteur/art/detourer.py` (depuis la racine du dépôt) ; affiche le décalage de la tête par rapport à la
pose neutre (doit rester de quelques pixels pour que les poses alternent sans saut).
"""
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent


def detour(src):
    im = np.asarray(Image.open(src).convert("RGB")).astype(float)
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    d = g - np.maximum(r, b)                                  # vert dominant = fond
    alpha = np.clip(1 - (d - 25) / 45, 0, 1)
    g2 = np.where(d > 0, np.minimum(g, np.maximum(r, b) + d * alpha * .3), g)   # débordement vert sur les bords
    o = Image.fromarray(np.dstack([r, g2, b, alpha * 255]).astype(np.uint8), "RGBA")
    o.putalpha(o.getchannel("A").filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(.7)))
    return o


def head(o):  # profil de la tête (lignes 100–430) : bord gauche et haut des oreilles
    a = np.asarray(o.getchannel("A"))[100:430] > 128
    rows = np.where(a.any(1))[0]; cols = np.where(a[60:260].any(0))[0]
    return rows.min() + 100, cols.min(), cols.max()


ref = head(detour(HERE / "source" / "chatte_neutre.jpg"))
for f in sorted((HERE / "source").glob("chatte_*.jpg")):
    o = detour(f); o.save(HERE / (f.stem + ".png"))
    h = head(o); print(f"{f.stem:22} haut {h[0]-ref[0]:+3d}  gauche {h[1]-ref[1]:+3d}  droite {h[2]-ref[2]:+3d}")
