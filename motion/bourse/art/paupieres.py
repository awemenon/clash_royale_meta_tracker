#!/usr/bin/env python3
"""Calques de clignement superposables à une pose (même cadrage 1024²) : <perso>_paupiere_mi.png
(paupière à moitié baissée) et <perso>_paupiere.png (yeux fermés). Transparents hors des yeux, ils se
posent par-dessus n'importe quelle pose de la même planche (neutre, parle_eh/ah/oh), sans toucher la bouche.

  python3 motion/bourse/art/paupieres.py <perso> <x_oeil_gauche> <x_oeil_droit> <y_yeux> <rx> <ry> [--pose <png>]

Centres et demi-axes des yeux en pixels de la pose (mesurés sur <perso>_neutre.png).
La couleur de la paupière est la médiane du pelage autour des yeux.
"""
import sys, pathlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ART = pathlib.Path(__file__).resolve().parent
K = 4  # suréchantillonnage pour l'anticrénelage


def main():
    args = sys.argv[1:]
    pose = None
    if "--pose" in args:
        i = args.index("--pose"); pose = args[i + 1]; del args[i:i + 2]
    perso = args[0]
    xg, xd, y, rx, ry = (float(v) for v in args[1:6])
    pose = pathlib.Path(pose) if pose else ART / f"{perso}_neutre.png"
    src = np.array(Image.open(pose).convert("RGBA")).astype(float)
    H, W = src.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]

    # pelage : anneau autour des yeux, hors pixels sombres et hors museau clair (une couleur pour les deux)
    sel = np.zeros((H, W), bool)
    for cx in (xg, xd):
        ring = ((xx - cx) / (rx * 1.9)) ** 2 + ((yy - y) / (ry * 1.6)) ** 2
        sel |= (ring > 1) & (ring < 1.6)
    sel &= (src[..., 3] > 200) & (src[..., 0] > 110) & (src[..., 0] < 200)
    fur = tuple(int(v) for v in np.median(src[sel][:, :3], axis=0))

    for nom, ferme in (("paupiere_mi", 0.5), ("paupiere", 1.0)):
        big = Image.new("L", (W * K, H * K))          # masque du pelage (bord fondu)
        lig = Image.new("RGBA", (W * K, H * K), (40, 22, 12, 0))  # traits (nets)
        d, dl = ImageDraw.Draw(big), ImageDraw.Draw(lig)
        for cx in (xg, xd):
            e = [(cx - rx * 1.35) * K, (y - ry * 1.3) * K, (cx + rx * 1.35) * K, (y + ry * 1.3) * K]
            trait = (40, 22, 12, 255)
            if ferme == 1.0:
                d.ellipse(e, fill=255)
                # œil fermé : arc vers le bas (‿), comme la planche « cligne »
                dl.arc([(cx - rx) * K, (y - ry * .9) * K, (cx + rx) * K, (y + ry * .5) * K], 15, 165,
                      fill=trait, width=int(6 * K))
            else:
                # paupière supérieure : moitié haute de l'œil couverte, bord sombre
                bas = y + ry * 0.05
                d.pieslice(e, 180, 360, fill=255)
                d.rectangle([e[0], (y - ry * .05) * K, e[2], bas * K], fill=255)
                dl.line([(cx - rx * 1.05) * K, bas * K, (cx + rx * 1.05) * K, bas * K], fill=trait, width=int(6 * K))
        # couleur unie + masque flouté : pas de liseré sombre au bord
        out = Image.new("RGBA", (W, H), fur + (255,))
        out.putalpha(big.resize((W, H), Image.BILINEAR).filter(ImageFilter.GaussianBlur(2.5)))
        out.alpha_composite(lig.resize((W, H), Image.LANCZOS))
        dest = ART / f"{perso}_{nom}.png"
        out.save(dest)
        print(dest.name)


if __name__ == "__main__":
    main()
