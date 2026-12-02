#!/usr/bin/env python3
"""Calques de clignement tirés de la planche « cligne » : <perso>_paupiere_mi.png et <perso>_paupiere.png.
Seuls les yeux de <perso>_cligne_mi / <perso>_cligne sont gardés (bande horizontale des yeux, masque fondu) ;
le calque se pose sur n'importe quelle pose de la planche « bouche » (neutre, parle_eh/ah/oh) sans toucher
la bouche.

  python3 motion/bourse/art/clignement.py <perso> <y_haut> <y_bas> [--dir <dossier>]

<y_haut>, <y_bas> : bande des yeux (sourcils compris, nez exclu) en pixels de la pose 1024².
Le dossier contient <perso>_{neutre,yeux_ouverts,cligne_mi,cligne}.png (sortie de decouper.py).
La planche « cligne » est d'abord recalée sur la pose neutre (décalage de quelques pixels qui rend
« yeux ouverts » le plus proche de « neutre » dans la bande), pour que les yeux ne sautent pas.
"""
import sys, pathlib
import numpy as np
from PIL import Image, ImageFilter, ImageChops

ART = pathlib.Path(__file__).resolve().parent


def main():
    args = sys.argv[1:]
    d = ART
    if "--dir" in args:
        i = args.index("--dir"); d = pathlib.Path(args[i + 1]); del args[i:i + 2]
    perso, y0, y1 = args[0], int(args[1]), int(args[2])
    lire = lambda k: Image.open(d / f"{perso}_{k}.png").convert("RGBA")
    neutre, ouverts = lire("neutre"), lire("yeux_ouverts")

    # recalage : décalage entier qui minimise l'écart dans la bande des yeux
    N = np.asarray(neutre).astype(float)[y0:y1, 300:724, :3]
    best = None
    for dy in range(-10, 11):
        for dx in range(-10, 11):
            O = np.asarray(ImageChops.offset(ouverts, dx, dy)).astype(float)[y0:y1, 300:724, :3]
            e = np.abs(O - N).mean()
            if best is None or e < best[0]:
                best = (e, dx, dy)
    _, dx, dy = best
    print(f"{perso}: planche « cligne » décalée de ({dx}, {dy})")

    # masque : bande des yeux, bords fondus (pas de coupure visible sur le pelage)
    m = np.zeros((1024, 1024), np.uint8)
    m[y0:y1, 300:724] = 255
    masque = Image.fromarray(m).filter(ImageFilter.GaussianBlur(8))
    # teinte : la planche « cligne » peut être un peu plus claire ou plus foncée ; gain par canal pour que
    # « yeux ouverts » ait la couleur de « neutre » dans la bande
    O = np.asarray(ImageChops.offset(ouverts, dx, dy)).astype(float)[y0:y1, 300:724]
    Nn = np.asarray(neutre).astype(float)[y0:y1, 300:724]
    sel = (O[..., 3] > 250) & (Nn[..., 3] > 250)
    gain = Nn[sel][:, :3].mean(0) / O[sel][:, :3].mean(0)
    print(f"  gain de teinte {np.round(gain, 3)}")
    for src, nom in (("cligne_mi", "paupiere_mi"), ("cligne", "paupiere")):
        c = ImageChops.offset(lire(src), dx, dy)
        a = np.asarray(c).astype(float)
        a[..., :3] = np.clip(a[..., :3] * gain, 0, 255)
        c = Image.fromarray(a.astype(np.uint8), "RGBA")
        c.putalpha(ImageChops.multiply(c.getchannel("A"), masque))
        dest = d / f"{perso}_{nom}.png"
        c.save(dest)
        print(f"  {dest.name}")


if __name__ == "__main__":
    main()
