#!/usr/bin/env python3
"""Découpe une planche 2×2 de poses (fond vert), détoure chaque case et la recale sur une pose de
référence (RGBA 1024²), pour que le personnage ne saute pas quand on passe d'une pose à l'autre.

  python3 motion/bourse/art/decouper.py <planche.jpg> <perso> <nom1> <nom2> <nom3> <nom4> \
      [--ref <pose.png>] [--out <dossier>] [--cadre] [--caler]

Cases lues de gauche à droite, de haut en bas ; « - » saute une case.
--caler : le générateur décale parfois une case de quelques pixels (l'ours « vibrait » en parlant) ;
chaque case est recalée sur la première par la silhouette de la tête. Pour les planches où seul le visage change
(bouche, cligne, émotions), pas pour les gestes.

Une seule transformation pour toute la planche (le générateur place le personnage au même endroit
dans les 4 cases ; un geste ou un affaissement reste ainsi visible au lieu d'être « corrigé ») :
- échelle : largeur oreille à oreille (cornes comprises) de la référence / médiane des cases ;
  avec --cadre : hauteur sommet de la tête → bas des pattes (pour caler la première planche sur
  l'ancien cadrage, quand les proportions tête/corps ont changé) ;
- position : sommet et centre de la tête, médianes des cases, posés sur ceux de la référence.
Les médianes écartent les cases où une main passe à hauteur des oreilles.

Procédure : 1) planche « bouche » avec --cadre et --ref <ancienne pose neutre> ;
2) les autres planches avec --ref <nouvelle pose neutre>.
"""
import sys, pathlib
import numpy as np
from PIL import Image, ImageFilter

ART = pathlib.Path(__file__).resolve().parent
BANDE = 0.14   # hauteur de la bande « oreilles », en fraction de la hauteur du personnage


def alpha_vert(rgb):
    """Alpha à partir de la « verdeur » g − max(r, b), plus suppression du débordement vert."""
    r, g, b = (rgb[..., i].astype(float) for i in range(3))
    vert = g - np.maximum(r, b)
    a = np.clip(1 - (vert - 25) / (90 - 25), 0, 1)          # ≤ 25 : opaque, ≥ 90 : transparent
    out = rgb.astype(float).copy()
    out[..., 1] = np.minimum(g, np.maximum(r, b) + 8)       # despill sur les bords
    return out, a


def nettoyer(a, marge=10, ep=5):
    """Efface ce qui n'appartient pas au personnage : bord de la case (traits de la grille) et traits fins
    posés sur le vert (ligne de bureau dessinée sous les pattes), c.-à-d. tout pixel opaque qui a du vert
    à ep px au-dessus ET au-dessous (ou à gauche ET à droite). Un contour du personnage, lui, a du
    personnage d'un côté et reste."""
    a = a.copy()
    a[:marge] = a[-marge:] = 0; a[:, :marge] = a[:, -marge:] = 0
    for _ in range(2):
        vide = a < 0.2
        h = np.zeros_like(vide); h[ep:-ep] = vide[:-2 * ep] & vide[2 * ep:]
        v = np.zeros_like(vide); v[:, ep:-ep] = vide[:, :-2 * ep] & vide[:, 2 * ep:]
        a[h | v] = 0
    return a


def decaler(x, dx, dy):
    """Décale un tableau (H, W[, C]) de (dx, dy) pixels, en remplissant de zéros."""
    out = np.zeros_like(x)
    H, W = x.shape[:2]
    ys, yd = (slice(0, H - dy), slice(dy, H)) if dy >= 0 else (slice(-dy, H), slice(0, H + dy))
    xs, xd = (slice(0, W - dx), slice(dx, W)) if dx >= 0 else (slice(-dx, W), slice(0, W + dx))
    out[yd, xd] = x[ys, xs]
    return out


def caler(a_ref, a, rayon=30):
    """Décalage entier qui superpose au mieux la tête (silhouette du haut) de a sur celle de a_ref ; la
    bouche et les yeux, à l'intérieur de la silhouette, ne comptent pas."""
    R, A = a_ref > 0.5, a > 0.5
    # tête seulement (haut de la silhouette) : c'est le visage qui doit rester immobile quand la bouche bouge
    rows = np.where(R.sum(1) > 6)[0]
    R = R.copy(); R[rows[0] + int(0.40 * (rows[-1] - rows[0])):] = False
    best = (-1, 0, 0)
    for dy in range(-rayon, rayon + 1):
        for dx in range(-rayon, rayon + 1):
            score = (R & decaler(A, dx, dy)).sum()
            if score > best[0]:
                best = (score, dx, dy)
    return best[1], best[2]


def mesure(alpha):
    """(sommet, bas, centre x de la tête, largeur de la tête)."""
    m = alpha > 0.5
    rows = np.where(m.sum(1) > 6)[0]
    top, bot = rows[0], rows[-1]
    bande = m[top:top + int(BANDE * (bot - top))]
    cols = np.where(bande.sum(0) > 0)[0]
    return top, bot, (cols[0] + cols[-1]) / 2, cols[-1] - cols[0]


def main():
    args = sys.argv[1:]
    cadre = "--cadre" in args
    if cadre:
        args.remove("--cadre")
    cal = "--caler" in args
    if cal:
        args.remove("--caler")
    opts = {}
    for o in ("--ref", "--out"):
        if o in args:
            i = args.index(o); opts[o] = args[i + 1]; del args[i:i + 2]
    planche, perso, noms = args[0], args[1], args[2:6]
    sortie = pathlib.Path(opts.get("--out", ART))
    ref = pathlib.Path(opts.get("--ref", ART / f"{perso}_neutre.png"))
    rtop, rbot, rcx, rlarg = mesure(np.array(Image.open(ref))[..., 3] / 255)

    im = np.array(Image.open(planche).convert("RGB"))
    H, W = im.shape[:2]
    cases = []
    for k in range(4):
        y0, x0 = (k // 2) * H // 2, (k % 2) * W // 2
        rgb, a = alpha_vert(im[y0:y0 + H // 2, x0:x0 + W // 2])
        a = nettoyer(a)
        if cal and cases:   # cases du même cadrage : recaler sur la première (silhouette)
            dx, dy = caler(cases[0][1], a)
            if dx or dy:
                print(f"  case {k + 1} recalée de ({dx}, {dy})")
                rgb, a = decaler(rgb, dx, dy), decaler(a, dx, dy)
        cases.append((rgb, a, mesure(a)))
    med = lambda i: float(np.median([c[2][i] for c in cases]))
    top, bot, cx, larg = (med(i) for i in range(4))
    s = (rbot - rtop) / (bot - top) if cadre else rlarg / larg
    dx, dy = round(rcx - cx * s), round(rtop - top * s)
    print(f"{pathlib.Path(planche).name}: échelle ×{s:.2f}, décalage ({dx}, {dy})")

    for k, nom in enumerate(noms):
        if nom == "-":
            continue
        rgb, a, _ = cases[k]
        pim = Image.fromarray(np.dstack([rgb, a * 255]).clip(0, 255).astype(np.uint8), "RGBA")
        big = pim.resize((round(pim.width * s), round(pim.height * s)), Image.LANCZOS)
        out = Image.new("RGBA", (1024, 1024))
        out.paste(big, (dx, dy))
        out.putalpha(out.getchannel("A").filter(ImageFilter.GaussianBlur(0.6)))  # bord sans escalier
        dest = sortie / f"{perso}_{nom}.png"
        out.save(dest)
        print(f"  {dest.name}")


if __name__ == "__main__":
    main()
