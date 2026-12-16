"""Contrôles du son des voix (D164), communs à motion/voix.py et motion/voix_clone.py (numpy seulement).

Défaut connu de la voix clonée (Chatterbox) : au milieu d'une réplique, dans une pause, il produit parfois un grondement
très grave (énergie sous 80 Hz) et fort, qui dure 1 à 2 s (Compo du 15/12, 7e seconde). Une voix humaine n'en a pas :
la voix du Coach ne descend pas sous ~105 Hz ; la parole a moins de 2 % de son énergie sous 80 Hz.
"""
import numpy as np

COUPURE = 80.0     # Hz : sous cette fréquence, ce n'est pas de la voix
PASSE_HAUT = 70.0  # Hz : filtre appliqué à toutes les voix (rien de la parole dessous)


def grondements(a, sr, pas=0.05):
    """Îlots de grondement grave : au moins 3 trames de 50 ms d'affilée où plus de la moitié de l'énergie est sous
    80 Hz et le niveau dépasse 20 % de la médiane parlée. Renvoie [(début s, fin s)]. a : flottants ou int16, mono."""
    a = np.asarray(a, float).reshape(-1); n = int(pas * sr); f = np.fft.rfftfreq(n, 1 / sr); r, lf = [], []
    for i in range(0, len(a) - n + 1, n):
        s = a[i:i + n]; P = np.abs(np.fft.rfft(s)) ** 2
        r.append(float((s ** 2).mean() ** .5)); lf.append(float(P[f < COUPURE].sum() / max(P.sum(), 1e-20)))
    if not r: return []
    seuil = 0.01 * max(1e-9, np.abs(a).max())
    parle = sorted(x for x in r if x > seuil); med = parle[len(parle) // 2] if parle else 1.0
    mauvais = [l > .5 and x > .2 * med for x, l in zip(r, lf)]
    out, i = [], 0
    while i < len(mauvais):
        if not mauvais[i]: i += 1; continue
        j = i
        while j < len(mauvais) and mauvais[j]: j += 1
        if j - i >= 3: out.append((round(i * pas, 2), round(j * pas, 2)))
        i = j
    return out


def passe_haut(a, sr, fc=PASSE_HAUT):
    """Filtre passe-haut d'ordre 4 (deux Butterworth d'ordre 2 en série), en flottants ; même type que l'entrée."""
    x = np.asarray(a, float).reshape(-1); w0 = 2 * np.pi * fc / sr; al = np.sin(w0) / (2 * 2 ** -.5); c = np.cos(w0)
    b = np.array([(1 + c) / 2, -(1 + c), (1 + c) / 2]); den = np.array([1 + al, -2 * c, 1 - al]); b, den = b / den[0], den / den[0]
    for _ in range(2):
        y = np.zeros_like(x); x1 = x2 = y1 = y2 = 0.0
        for k in range(len(x)):                       # boucle simple : répliques de quelques secondes
            v = b[0] * x[k] + b[1] * x1 + b[2] * x2 - den[1] * y1 - den[2] * y2
            x2, x1, y2, y1 = x1, x[k], y1, v; y[k] = v
        x = y
    if np.issubdtype(np.asarray(a).dtype, np.integer): return np.clip(np.round(x), -32768, 32767).astype(np.int16)
    return x


def efface(a, sr, ilots, fondu=0.02):
    """Rend muets les îlots (fondus de 20 ms) : dernier recours si un grondement a passé les tirages."""
    a = np.array(a, copy=True); g = np.ones(len(a)); m = int(fondu * sr)
    for t0, t1 in ilots:
        i, j = int(t0 * sr), min(len(a), int(t1 * sr)); g[i:j] = 0
        g[max(0, i - m):i] = np.minimum(g[max(0, i - m):i], np.linspace(1, 0, i - max(0, i - m)))
        g[j:j + m] = np.minimum(g[j:j + m], np.linspace(0, 1, len(g[j:j + m])))
    return (a * g).astype(a.dtype)


def bruits_isoles(a, sr, pas=0.02, silence=0.15):
    """Bruits dans les pauses (D165) : îlot sonore entouré de silences (≥ 0,15 s de chaque côté, ou au bord de la réplique)
    sans aucune voix voisée (moins de 40 ms de hauteur détectée) : souffle, clic, murmure, pas un mot.
    Un mot a toujours une voyelle, donc de la hauteur ; une consonne sourde (« s », « t ») colle à un mot, elle n'est pas isolée.
    Renvoie [(début s, fin s)]. Demande parselmouth (environnement principal, motion/voix.py)."""
    import parselmouth
    a = np.asarray(a, float).reshape(-1)
    if np.abs(a).max() > 1.5: a = a / 32768
    n = int(pas * sr); r = np.array([np.sqrt((a[i:i + n] ** 2).mean()) for i in range(0, len(a) - n + 1, n)])
    if not len(r): return []
    parle = r[r > .01 * np.abs(a).max()]; med = np.median(parle) if len(parle) else 1.0
    sonore = r > .06 * med
    p = parselmouth.Sound(a, sr).to_pitch(0.01, 75, 500); ts = p.xs(); f0 = p.selected_array["frequency"]
    out, i = [], 0
    while i < len(sonore):
        if not sonore[i]: i += 1; continue
        j = i
        while j < len(sonore) and sonore[j]: j += 1
        k = i
        while k > 0 and not sonore[k - 1]: k -= 1
        av = (i - k) * pas
        k = j
        while k < len(sonore) and not sonore[k]: k += 1
        ap = (k - j) * pas
        isole = (av >= silence or i == 0) and (ap >= silence or j == len(sonore)) and not (i == 0 and j == len(sonore))
        t0, t1 = i * pas, j * pas; m = (ts >= t0) & (ts < t1)
        if isole and (f0[m] > 0).sum() * 0.01 < 0.04: out.append((round(t0, 2), round(t1, 2)))
        i = j
    return out
