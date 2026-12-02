#!/usr/bin/env python3
"""Visage animé à partir d'UNE pose de référence (<perso>_neutre.png) : seules la bouche et les yeux changent,
le reste du personnage ne bouge jamais (le générateur redessine un peu le corps d'une case à l'autre, ce qui
faisait « scintiller » le personnage quand il parlait).

  python3 motion/bourse/art/visage.py <perso> --yeux <y0> <y1> --bouche <y0> <y1> [--dir <dossier>]

- Bouche : <perso>_parle_{eh,ah,oh}.png sont réécrites = pose neutre + ellipse de la bouche (bords fondus) prise
  dans la case correspondante de la planche « bouche ».
- Yeux : calques <perso>_paupiere_mi.png et <perso>_paupiere.png = bande des yeux des cases « mi-clos » et
  « fermé » de la planche « cligne » (<perso>_cligne_mi / _cligne), à poser par-dessus n'importe quelle bouche.
Chaque bande est d'abord recalée (décalage entier qui rend la case la plus proche de la pose neutre juste
au-dessus de la bouche, ou dans la bande des yeux pour « yeux ouverts »), puis remise à la teinte de la
pose neutre (gain par canal).
Entrée : le dossier de sortie de decouper.py (<perso>_{neutre,parle_eh,parle_ah,parle_oh,yeux_ouverts,
cligne_mi,cligne}.png). Bandes en pixels de la pose 1024² ; x entre 300 et 724.
"""
import sys, pathlib
import numpy as np
from PIL import Image, ImageFilter, ImageChops

ART = pathlib.Path(__file__).resolve().parent
X0, X1 = 300, 724


def recaler(neutre, im, y0, y1, rayon=12):
    """(dx, dy) qui minimise l'écart entre im décalée et neutre dans la bande y0..y1."""
    N = np.asarray(neutre).astype(float)[y0:y1, X0:X1, :3]
    best = None
    for dy in range(-rayon, rayon + 1):
        for dx in range(-rayon, rayon + 1):
            O = np.asarray(ImageChops.offset(im, dx, dy)).astype(float)[y0:y1, X0:X1, :3]
            e = np.abs(O - N).mean()
            if best is None or e < best[0]:
                best = (e, dx, dy)
    return best[1], best[2]


def gain(neutre, im, y0, y1):
    O = np.asarray(im).astype(float)[y0:y1, X0:X1]
    N = np.asarray(neutre).astype(float)[y0:y1, X0:X1]
    sel = (O[..., 3] > 250) & (N[..., 3] > 250)
    return N[sel][:, :3].mean(0) / O[sel][:, :3].mean(0)


def teinter(im, g):
    a = np.asarray(im).astype(float)
    a[..., :3] = np.clip(a[..., :3] * g, 0, 255)
    return Image.fromarray(a.astype(np.uint8), "RGBA")


def masque(y0, y1, flou=8, ellipse=False):
    """Bande y0..y1 (yeux) ou ellipse inscrite dans la bande, centrée en x = 512 (bouche : ne touche pas le
    contour de la tête, que le générateur redessine un peu différemment)."""
    if ellipse:
        yy, xx = np.mgrid[0:1024, 0:1024]
        cy, ry = (y0 + y1) / 2, (y1 - y0) / 2
        rx = 0.8 * (y1 - y0)
        m = ((((xx - 512) / rx) ** 2 + ((yy - cy) / ry) ** 2) <= 1).astype(np.uint8) * 255
    else:
        m = np.zeros((1024, 1024), np.uint8)
        m[y0:y1, X0:X1] = 255
    return Image.fromarray(m).filter(ImageFilter.GaussianBlur(flou))


def main():
    args = sys.argv[1:]
    d = ART
    if "--dir" in args:
        i = args.index("--dir"); d = pathlib.Path(args[i + 1]); del args[i:i + 2]
    perso = args[0]
    i = args.index("--yeux"); ey0, ey1 = int(args[i + 1]), int(args[i + 2])
    i = args.index("--bouche"); by0, by1 = int(args[i + 1]), int(args[i + 2])
    lire = lambda k: Image.open(d / f"{perso}_{k}.png").convert("RGBA")
    neutre = lire("neutre")

    # bouche : recalage sur le nez / haut du museau (bande de 60 px au-dessus de la bouche)
    mb = masque(by0, by1, flou=6, ellipse=True)
    for k in ("parle_eh", "parle_ah", "parle_oh"):
        im = lire(k)
        dx, dy = recaler(neutre, im, by0 - 60, by0)
        im = ImageChops.offset(im, dx, dy)
        g = gain(neutre, im, by0 - 60, by0)
        im = teinter(im, g)
        out = neutre.copy()
        # alpha de la bande : celui de la case (une mâchoire ouverte peut dépasser le menton de la pose neutre)
        out = Image.composite(im, out, mb)
        out.save(d / f"{perso}_{k}.png")
        print(f"{perso}_{k}: bouche recalée de ({dx}, {dy}), teinte ×{np.round(g, 3)}")

    # yeux : calques
    ouverts = lire("yeux_ouverts")
    dx, dy = recaler(neutre, ouverts, ey0, ey1)
    g = gain(neutre, ImageChops.offset(ouverts, dx, dy), ey0, ey1)
    me = masque(ey0, ey1)
    for src, nom in (("cligne_mi", "paupiere_mi"), ("cligne", "paupiere")):
        c = teinter(ImageChops.offset(lire(src), dx, dy), g)
        c.putalpha(ImageChops.multiply(c.getchannel("A"), me))
        c.save(d / f"{perso}_{nom}.png")
    print(f"{perso}: yeux recalés de ({dx}, {dy}), teinte ×{np.round(g, 3)}")


if __name__ == "__main__":
    main()
