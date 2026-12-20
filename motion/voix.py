"""Voix des présentateurs (synthèse vocale locale et gratuite : Piper, voix françaises de rhasspy/piper-voices).

`python3 motion/voix.py <lignes.json> <sortie voix_<date>.js> <dossier wav>`
- lignes.json : [{"id": ..., "texte": "...", "voix": "biche"}] (produit par `node motion/outils.js lignes <page>`).
- Écrit un wav par réplique dans <dossier wav> et `window.VOIX = {lines: {id: {d, env}}}` dans le .js :
  d = durée en secondes, env = bouche ouverte (« 1 ») ou fermée (« 0 ») à 30 images/s, pour animer la bouche.
- Le texte affiché dans la bulle est réécrit pour l'oral (oral()) : « Top 10 » → « Top disse », « n°9 » → « numéro 9 »,
  « 12e » → « douzième », « +0,4 pt » → « plus 0,4 point »…
- Diction (D135) : la voix parle à un débit presque naturel, puis l'enregistrement entier est accéléré sans changer
  la hauteur (ffmpeg atempo) ; plus de coupe dans les silences internes (effet saccadé), seulement aux deux bouts.
- Intonation (D136) : les montées et descentes de la voix sont amplifiées (Praat, via praat-parselmouth) avant l'accélération.
Le modèle de voix (~75 Mo) est téléchargé au premier usage dans motion/voix/modeles/ (non versionné).
- Voix clonée (D157) : une voix qui a "clone" et dont la référence privée existe est lue par motion/voix_clone.py (Chatterbox)
  au lieu de Piper ; mêmes coupes de silence et même enveloppe de bouche, tempo propre.
"""
import json, os, re, subprocess, sys, urllib.request, wave, warnings
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import son  # noqa: E402  (règle du son, D164)

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
MODELES = os.path.join(HERE, "voix", "modeles")
HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
# Une voix par présentateur : modèle, locuteur, débit (length_scale < 1 = plus rapide).
VOIX = {
    # « Jessica » : diction presque naturelle (debit 0,9, rythme régulier), puis tout le son accéléré de 15 % (D135)
    # Biche du Top 10 (D161) : **voix clonée** d'un extrait fourni par l'humain (dépôt privé awemenon/voix-coach, biche/) si la
    # référence est présente ; sinon « Jessica » comme avant.
    "biche": {"modele": "fr/fr_FR/upmc/medium/fr_FR-upmc-medium", "locuteur": 0, "debit": 0.9, "regularite": 0.5, "tempo": 1.15,
              "relief": 1.0,    # 1 = intonation d'origine ; ×1,6 essayé puis retiré : nombres et rangs mal dits (D137)
              "clone": {"reference": "../voix-coach/biche/reference.wav", "tempo": 1.05}},
    # Tigre du Labo (D149) : « Tom » (choisi à l'écoute parmi Pierre, Tom, Gilles), même diction que la Biche
    "tigre": {"modele": "fr/fr_FR/tom/medium/fr_FR-tom-medium", "locuteur": 0, "debit": 0.9, "regularite": 0.5, "tempo": 1.15,
              "relief": 1.0},
    # Coach de la Compo du jour (D156, D157) : **voix de l'humain clonée** (motion/voix_clone.py) si sa référence privée est
    # présente (dépôt awemenon/voix-coach à côté de ce dépôt) ; sinon « Pierre » (upmc, locuteur 1). Tempo du clone : 1,05.
    # Dr Moustache, la Chatte du Diagnostic (D168) : **voix clonée** d'un extrait fourni par l'humain (dépôt privé
    # awemenon/voix-coach, docteur/) si la référence est présente ; sinon « Jessica » comme la Biche.
    "chatte": {"modele": "fr/fr_FR/upmc/medium/fr_FR-upmc-medium", "locuteur": 0, "debit": 0.9, "regularite": 0.5, "tempo": 1.15,
               "relief": 1.0, "clone": {"reference": "../voix-coach/docteur/reference.wav", "tempo": 1.05}},
    # Taureau et Ours du Flash Bourse (D169) : **voix clonées** d'extraits fournis par l'humain (dépôt privé awemenon/voix-coach,
    # taureau/ et ours/) si les références sont présentes ; sinon Piper « Pierre » (Taureau) et « Tom » (Ours).
    # "verif" : chaque réplique est réécoutée par Whisper, nouveau tirage si elle est mal comprise (voix_clone.py, D169).
    "taureau": {"modele": "fr/fr_FR/upmc/medium/fr_FR-upmc-medium", "locuteur": 1, "debit": 0.9, "regularite": 0.5, "tempo": 1.15,
                "relief": 1.0, "clone": {"reference": "../voix-coach/taureau/reference.wav", "tempo": 1.25, "verif": True}},   # référence lente (10,5 car./s à 1,05)
    "ours": {"modele": "fr/fr_FR/tom/medium/fr_FR-tom-medium", "locuteur": 0, "debit": 0.9, "regularite": 0.5, "tempo": 1.15,
             "relief": 1.0, "clone": {"reference": "../voix-coach/ours/reference.wav", "tempo": 1.05, "verif": True}},
    # Renarde des Paris du Patch (Verdict des Paris) : **voix clonée** d'un extrait fourni par l'humain (dépôt privé
    # awemenon/voix-coach, renarde/) si la référence est présente ; sinon « Jessica » comme la Biche. Vérifiée par Whisper (D169).
    "renarde": {"modele": "fr/fr_FR/upmc/medium/fr_FR-upmc-medium", "locuteur": 0, "debit": 0.9, "regularite": 0.5, "tempo": 1.15,
                "relief": 1.0, "clone": {"reference": "../voix-coach/renarde/reference.wav", "tempo": 1.05, "verif": True}},
    "coach": {"modele": "fr/fr_FR/upmc/medium/fr_FR-upmc-medium", "locuteur": 1, "debit": 0.9, "regularite": 0.5, "tempo": 1.15,
              "relief": 1.0, "clone": {"reference": "../voix-coach/reference.wav", "tempo": 1.05}},
}
FPS = 30

def modele(chemin):
    os.makedirs(MODELES, exist_ok=True)
    base = os.path.join(MODELES, os.path.basename(chemin))
    for ext in (".onnx", ".onnx.json"):
        if not os.path.exists(base + ext):
            print("téléchargement de la voix :", os.path.basename(chemin) + ext, file=sys.stderr)
            urllib.request.urlretrieve(HF + chemin + ext, base + ext + ".part"); os.replace(base + ext + ".part", base + ext)
    return base + ".onnx"

# ---- Texte écrit → texte oral ----
UNITES = "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize".split()
DIZ = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante", 8: "quatre-vingt"}
def cardinal(n):
    if n < 17: return UNITES[n]
    if n < 20: return "dix-" + UNITES[n - 10]
    d, u = divmod(n, 10)
    if d in (7, 9): return (DIZ[d - 1] if d == 7 else "quatre-vingt") + ("-et-" if n == 71 else "-") + cardinal(10 + u)
    if u == 0: return DIZ[d] + ("s" if d == 8 else "")
    return DIZ[d] + ("-et-un" if u == 1 and d != 8 else "-" + UNITES[u])
def centaines(n):
    """100 ≤ n < 1000 en lettres : 184 → « cent quatre-vingt-quatre », 300 → « trois cents » (pour les ordinaux)."""
    h, r = divmod(n, 100)
    return (cardinal(h) + " " if h > 1 else "") + "cent" + (" " + cardinal(r) if r else ("s" if h > 1 else ""))

def ordinal(n):
    if n == 1: return "premier"
    c = cardinal(n) if n < 100 else centaines(n) if n < 1000 else str(n)
    if c.endswith("cinq"): return c + "uième"
    if c.endswith("neuf"): return c[:-1] + "vième"
    if c.endswith("e") or c.endswith("vingts") or c.endswith("cents"): c = c[:-1]     # quatre → quatrième, quatre-vingts → quatre-vingtième (trois garde son s)
    return c + "ième"

def oral(s):
    s = s.replace(" ", " ").replace(" ", " ").replace("−", "-")
    s = re.sub(r"\b[Tt]op 10\b", "Top disse", s)
    s = re.sub(r"\b1 (place|partie|carte|fois)\b", r"une \1", s)       # « 1 place » → « une place »
    s = re.sub(r"\b1re\b", "première", s)
    s = re.sub(r"\bde (une?)\b", r"d'\1", s)                         # « recule de une place » → « recule d'une place »
    s = re.sub(r"n°\s*(\d+)", r"numéro \1", s)
    s = re.sub(r"\((\d+)(?:e|re)\)", lambda m: ", " + ordinal(int(m.group(1))) + ",", s)
    s = re.sub(r"\b(\d+)(?:e|re)s\b", lambda m: ordinal(int(m.group(1))) + "s", s)   # accord : « Squelettes restent 2es » → deuxièmes
    s = re.sub(r"\b(\d+)(?:e|re)\b", lambda m: ordinal(int(m.group(1))), s)
    s = re.sub(r"(\d+(?:,\d+)?) pt\b", lambda m: m.group(1) + (" points" if float(m.group(1).replace(",", ".")) >= 2 else " point"), s)
    s = re.sub(r"(^|\s)\+(\d)", r"\1plus \2", s); s = re.sub(r"(^|\s)-(\d)", r"\1moins \2", s)
    s = re.sub(r"(\d) (\d{3})\b", r"\1\2", s)                    # 31 103 → 31103 (lu « trente et un mille cent trois »)
    s = re.sub(r"\s+([,.!?;:])", r"\1", s); s = re.sub(r",\s*,", ",", s); s = re.sub(r",\s*([.!?])", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()

# ---- Synthèse ----
def silences(a, sr, seuil):
    hop = sr // 100; e = np.sqrt(np.convolve(a.astype(float) ** 2, np.ones(hop) / hop, "same"))[::hop]
    q = e < seuil; out = []; i = 0
    while i < len(q):
        if q[i]:
            j = i
            while j < len(q) and q[j]: j += 1
            out.append((i * hop, j * hop)); i = j
        else: i += 1
    return out, e

def nettoie(a, sr):
    """Coupe le silence au début et à la fin ; raccourcit les trous internes : hésitation (< 0,2 s) → 0,05 s, pause de
    ponctuation (≥ 0,2 s) → 0,22 s au plus."""
    seuil = 0.03 * np.abs(a).max()
    sil, _ = silences(a, sr, seuil); parts = []; k = 0
    for i, j in sil:
        L = (j - i) / sr
        if i == 0: k = j; continue
        if j >= len(a) - sr // 100: break
        if L < 0.08: continue
        garde = 0.05 if L < 0.2 else 0.22
        parts.append(a[k:i + int(garde / 2 * sr)]); k = j - int(garde / 2 * sr)
    fin = len(a)
    if sil and sil[-1][1] >= len(a) - sr // 100: fin = sil[-1][0] + int(.03 * sr)
    parts.append(a[k:fin]); return np.concatenate(parts)

def rogne(a, sr):
    """Coupe seulement le silence au début et à la fin (garde 30 ms)."""
    idx = np.nonzero(np.abs(a) > 0.03 * np.abs(a).max())[0]
    if not len(idx): return a
    m = int(.03 * sr); return a[max(0, idx[0] - m): idx[-1] + m]

def relief(a, sr, k):
    """Élargit les écarts de hauteur autour de la hauteur moyenne (k > 1 : intonation moins plate), timbre et débit inchangés."""
    if k == 1: return a
    import parselmouth
    from parselmouth.praat import call
    s = parselmouth.Sound(a.astype(float) / 32768, sr)
    m = call(s, "To Manipulation", 0.01, 120, 450); pt = call(m, "Extract pitch tier")
    f = s.to_pitch(0.01, 120, 450).selected_array["frequency"]; f = f[f > 0]
    if not len(f): return a
    mu = np.exp(np.log(f).mean())
    for i in range(1, int(call(pt, "Get number of points")) + 1):
        t = call(pt, "Get time from index", i); hz = call(pt, "Get value at index", i)
        call(pt, "Remove point", i); call(pt, "Add point", t, mu * (hz / mu) ** k)
    call([pt, m], "Replace pitch tier")
    return (np.clip(call(m, "Get resynthesis (overlap-add)").values[0], -1, 1) * 32767).astype(np.int16)

def accelere(a, sr, tempo):
    if tempo == 1: return a
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", "-",
                        "-af", f"atempo={tempo}", "-f", "s16le", "-"], input=a.tobytes(), capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.int16)

def enveloppe(a, sr):
    hop = sr // FPS; n = len(a) // hop + 1
    e = np.array([np.sqrt((a[i * hop:(i + 1) * hop].astype(float) ** 2).mean() if len(a[i * hop:(i + 1) * hop]) else 0) for i in range(n)])
    o = e > 0.18 * e.max()
    for i in range(1, len(o) - 1):                                # pas de battement image par image
        if not o[i] and o[i - 1] and o[i + 1]: o[i] = True
    return "".join("1" if x else "0" for x in o)

def clone_ref(cfg):
    """Référence de la voix clonée si elle est utilisable : fichier présent et Python du clonage installé."""
    c = cfg.get("clone")
    if not c: return None
    ref = os.path.normpath(os.path.join(HERE, "..", c["reference"]))
    py = os.environ.get("VOIX_CLONE_PY", os.path.expanduser("~/.cache/voix-clone/bin/python"))
    if not os.path.exists(ref): return None
    if not os.path.exists(py):
        print(f"ATTENTION voix clonée : {py} absent (motion/fabriquer.sh l'installe) — voix Piper à la place", file=sys.stderr); return None
    return ref, py

def clones(lignes, dossier):
    """Répliques des voix clonées, lues en un seul appel (le modèle se charge une fois) : {id: (tableau int16, sr)}."""
    par_ref = {}
    for L in lignes:
        r = clone_ref(VOIX[L.get("voix", "biche")])
        if r: par_ref.setdefault(r, []).append({"id": L["id"], "texte": oral(L["texte"]), **({"energie": L["energie"]} if "energie" in L else {}),
                                                **({"verif": True} if VOIX[L.get("voix", "biche")]["clone"].get("verif") else {})})
    out = {}
    for (ref, py), ls in par_ref.items():
        f = os.path.join(dossier, "_clone.json"); json.dump(ls, open(f, "w"), ensure_ascii=False)
        subprocess.run([py, os.path.join(HERE, "voix_clone.py"), f, dossier, ref], check=True)
        for L in ls:
            with wave.open(os.path.join(dossier, L["id"] + "_brut.wav")) as w:
                out[L["id"]] = (np.frombuffer(w.readframes(w.getnframes()), np.int16), w.getframerate())
    return out

def propre(a, sr, ident):
    """Règle du son (D164, D165), pour toute réplique : grondement grave restant (< 80 Hz) et bruit isolé dans une pause
    (sans voix voisée) rendus muets, puis passe-haut à 70 Hz."""
    g = son.grondements(a, sr)
    if g:
        a = son.efface(a, sr, [(max(0, t0 - .1), t1 + .1) for t0, t1 in g])
        print(f"{ident:>10} SON : grondement effacé {g}", file=sys.stderr)
    b = son.bruits_isoles(a, sr)                                   # bruit dans une pause (D165)
    if b:
        a = son.efface(a, sr, [(max(0, t0 - .02), t1 + .02) for t0, t1 in b])
        print(f"{ident:>10} SON : bruit dans une pause effacé {b}", file=sys.stderr)
    return son.passe_haut(a, sr)

def main():
    lignes = json.load(open(sys.argv[1])); sortie, dossier = sys.argv[2], sys.argv[3]
    os.makedirs(dossier, exist_ok=True)
    from piper import PiperVoice, SynthesisConfig
    charges = {}; res = {}; cl = clones(lignes, dossier)
    for L in lignes:
        cfg = VOIX[L.get("voix", "biche")]
        if L["id"] in cl:                                              # voix clonée (D157)
            a, sr = cl[L["id"]]; texte = oral(L["texte"])
            a = accelere(rogne(propre(a, sr, L["id"]), sr), sr, cfg["clone"].get("tempo", 1))
            with wave.open(os.path.join(dossier, L["id"] + ".wav"), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(a.tobytes())
            res[L["id"]] = {"d": round(len(a) / sr, 3), "env": enveloppe(a, sr), "oral": texte, "clone": True}
            print(f"{L['id']:>10} {len(a) / sr:5.2f} s  (voix clonée)", file=sys.stderr); continue
        if cfg["modele"] not in charges: charges[cfg["modele"]] = PiperVoice.load(modele(cfg["modele"]))
        v = charges[cfg["modele"]]; texte = oral(L["texte"])
        chunks = list(v.synthesize(texte, syn_config=SynthesisConfig(speaker_id=cfg["locuteur"], length_scale=cfg["debit"],
                                                                     noise_w_scale=cfg.get("regularite"))))
        sr = chunks[0].sample_rate
        pause = np.zeros(int(.25 * sr), np.int16)                  # entre deux phrases
        a = np.concatenate([np.concatenate([c.audio_int16_array, pause]) for c in chunks])
        a = accelere(relief(rogne(propre(a, sr, L["id"]), sr), sr, cfg.get("relief", 1)), sr, cfg.get("tempo", 1))
        with wave.open(os.path.join(dossier, L["id"] + ".wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(a.tobytes())
        res[L["id"]] = {"d": round(len(a) / sr, 3), "env": enveloppe(a, sr), "oral": texte}
        print(f"{L['id']:>10} {len(a) / sr:5.2f} s  {texte}", file=sys.stderr)
    open(sortie, "w").write("window.VOIX = " + json.dumps({"lines": res}, ensure_ascii=False, indent=1) + ";\n")

if __name__ == "__main__":
    main()
