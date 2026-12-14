"""Prépare l'art de « La Compo du jour » (le Coach panda, vestiaire) à partir de source/.

`python motion/deck/art/detourer.py` (depuis la racine du dépôt) :
- `vestiaire.jpg` : décor agrandi en 1080 × 1920 depuis source/vestiaire.jpg (756 × 1344).
- `panda_<pose>.png` : RGBA 1024², fond vert détouré. La pose neutre vient de source/panda_neutre.jpg (1024²) ; les autres
  sont les 4 images de chaque planche source/planche_<nom>.jpg (2048 × 512), agrandies ×2 puis recalées sur la tête de la
  pose neutre par comparaison des pixels de la tête (échelle et décalage affichés : la tête reste immobile d'une pose à l'autre).
"""
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent
SRC = HERE / "source"
# Planches : 4 poses chacune, de gauche à droite.
PLANCHES = {
    "parle": ["p_repos", "parle1", "parle2", "parle3"],
    "montre": ["montre1", "montre2", "index1", "index2"],
    "lit": ["lit1", "lit2", "lit3", "lit4"],
    "pouce": ["content1", "content2", "pouce1", "pouce2"],
    "reflechit": ["r_repos", "reflechit1", "reflechit2", "reflechit3"],
    "sifflet": ["s_repos", "sifflet1", "sifflet2", "sifflet3"],
    "salut": ["sa_repos", "salut1", "salut2", "salut3"],
}


def detour(im):
    a = np.asarray(im.convert("RGB")).astype(float)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    d = g - np.maximum(r, b)                                    # vert dominant = fond
    alpha = np.clip(1 - (d - 25) / 45, 0, 1)
    g2 = np.where(d > 0, np.minimum(g, np.maximum(r, b) + d * alpha * .3), g)   # débordement vert sur les bords
    o = Image.fromarray(np.dstack([r, g2, b, alpha * 255]).astype(np.uint8), "RGBA")
    o.putalpha(o.getchannel("A").filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(.7)))
    return o


BOX = (330, 130, 700, 470)                                       # tête de la pose neutre (oreilles comprises)


def gris(o, k=1):
    """Luminance sur fond gris moyen (le fond vert détouré ne compte pas), réduite d'un facteur k."""
    bg = Image.new("RGBA", o.size, (128, 128, 128, 255)); bg.alpha_composite(o)
    im = bg.convert("L")
    return np.asarray(im.resize((o.width // k, o.height // k), Image.BILINEAR)).astype(float)


def place(o, ref):
    """Échelle et décalage qui superposent la tête de o à celle de la pose neutre (comparaison de pixels, recherche
    grossière au quart de la taille puis fine en pleine taille)."""
    def score(img, tpl, x, y):
        h, w = tpl.shape; p = img[y:y + h, x:x + w]
        if p.shape != tpl.shape: return 1e18
        return (((p - p.mean()) - (tpl - tpl.mean())) ** 2).mean()
    best = None
    for s in np.arange(.80, 1.21, .02):
        o2 = o.resize((round(1024 * s), round(1024 * s)), Image.LANCZOS)
        img = gris(o2, 4); tpl = gris(ref, 4)[BOX[1] // 4:BOX[3] // 4, BOX[0] // 4:BOX[2] // 4]
        cx, cy = round(BOX[0] * s / 4), round(BOX[1] * s / 4)
        for y in range(max(0, cy - 30), cy + 31):
            for x in range(max(0, cx - 30), cx + 31):
                v = score(img, tpl, x, y)
                if best is None or v < best[0]: best = (v, s, x * 4, y * 4)
    _, s, x0, y0 = best
    best = None
    for s2 in np.arange(s - .015, s + .016, .005):
        o2 = o.resize((round(1024 * s2), round(1024 * s2)), Image.LANCZOS); img = gris(o2, 2)
        tpl = gris(ref, 2)[BOX[1] // 2:BOX[3] // 2, BOX[0] // 2:BOX[2] // 2]
        for y in range(y0 // 2 - 6, y0 // 2 + 7):
            for x in range(x0 // 2 - 6, x0 // 2 + 7):
                v = score(img, tpl, x, y)
                if best is None or v < best[0]: best = (v, s2, x * 2, y * 2)
    _, s, x, y = best
    o2 = o.resize((round(1024 * s), round(1024 * s)), Image.LANCZOS)
    out = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    out.paste(o2, (BOX[0] - x, BOX[1] - y), o2)
    return out, s, BOX[0] - x, BOX[1] - y


Image.open(SRC / "vestiaire.jpg").convert("RGB").resize((1080, 1920), Image.LANCZOS).save(HERE / "vestiaire.jpg", quality=92)
ref_img = detour(Image.open(SRC / "panda_neutre.jpg")); ref_img.save(HERE / "panda_neutre.png")
for planche, noms in PLANCHES.items():
    im = Image.open(SRC / f"planche_{planche}.jpg").convert("RGB")
    w = im.width // 4
    for i, nom in enumerate(noms):
        o = detour(im.crop((i * w, 0, (i + 1) * w, im.height)).resize((1024, 1024), Image.LANCZOS))
        out, sc, dx, dy = place(o, ref_img); out.save(HERE / f"panda_{nom}.png")
        print(f"{nom:12} échelle {sc:.3f}  décalage {dx:+4d} {dy:+4d}")
