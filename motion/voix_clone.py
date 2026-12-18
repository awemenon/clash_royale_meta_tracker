"""Voix clonée (D157) : lit des répliques avec la voix de l'humain, par Chatterbox multilingue (Resemble AI, licence MIT).

Lancé par motion/voix.py avec le Python de l'environnement séparé (VOIX_CLONE_PY, défaut ~/.cache/voix-clone/bin/python,
installé par motion/fabriquer.sh) : `python motion/voix_clone.py <lignes.json> <dossier wav> <reference.wav>`.
- lignes.json : [{"id": ..., "texte": "<texte déjà passé par oral()>"}] ; écrit <dossier>/<id>_brut.wav (24 kHz).
- Les nombres sont écrits en toutes lettres (num2words, français) : le modèle lit mal les chiffres (« 989 » → « 1059 »).
- La référence (~30 s de la voix de l'humain) vient du dépôt **privé** awemenon/voix-coach : jamais copiée dans ce dépôt public.
- Le modèle (~3 Go) est téléchargé depuis huggingface.co au premier usage (HF_HUB_DISABLE_XET=1 : l'hôte xet est bloqué).
"""
import json, os, re, sys
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
import torchaudio as ta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from son import grondements  # noqa: E402  (D164)
from num2words import num2words


def lettres(s):
    s = re.sub(r"(\d+),(\d+)", lambda m: f"{num2words(int(m.group(1)), lang='fr')} virgule {num2words(int(m.group(2)), lang='fr')}", s)
    s = re.sub(r"\b(\d+)(?:er|re|e)\b", lambda m: num2words(int(m.group(1)), lang="fr", to="ordinal"), s)   # 463e, 1er
    s = re.sub(r"\d+", lambda m: num2words(int(m.group(0)), lang="fr"), s)
    s = re.sub(r"\bun (heures?|minutes?|victoires?|défaites?|parties?)\b", r"une \1", s)   # accord : vingt et une heures
    return s.replace("%", "pour cent")


def trames(w, sr, pas=0.05):
    """Énergie (RMS) par trame de 50 ms, rapportée à la médiane des trames parlées."""
    a = w.squeeze().numpy(); n = int(pas * sr)
    r = [float((a[i:i + n] ** 2).mean() ** 0.5) for i in range(0, len(a) - n + 1, n)]
    parle = sorted(x for x in r if x > 0.01)
    med = parle[len(parle) // 2] if parle else 1.0
    return [x / med for x in r], n


def fin_coupee(w, sr):
    """Défaut du modèle (D162) : il continue parfois après le texte (murmure qui monte) jusqu'à être coupé net.
    Signe : la dernière trame est encore forte (> 25 % de la médiane parlée)."""
    r, _ = trames(w, sr)
    return r[-1] > 0.25


def queue(w, sr):
    """Coupe un îlot de son final court (≤ 0,4 s), faible (< 60 % de la médiane parlée : un vrai mot final comme « Salut ! »
    est plus fort) et isolé par un silence (≥ 0,25 s) : souffle ou bruit après la phrase."""
    r, n = trames(w, sr); fort = [x > 0.3 for x in r]
    if not any(fort): return w
    fin = len(fort) - 1 - fort[::-1].index(True)                # dernière trame forte
    debut = fin
    while debut > 0 and fort[debut - 1]: debut -= 1             # début de l'îlot final
    trou = 0
    while debut - 1 - trou >= 0 and not fort[debut - 1 - trou]: trou += 1
    if fin - debut + 1 <= 8 and trou >= 5 and debut - trou > 0 and max(r[debut:fin + 1]) < 0.6:
        return w[..., :(debut - trou // 2) * n]
    return w


def plat(s):
    """Texte comparable : nombres en lettres, minuscules, sans accents ni ponctuation."""
    import unicodedata
    s = unicodedata.normalize("NFD", lettres(s).lower())
    return " ".join(re.sub(r"[^a-z ]", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).split())


class Ecoute:
    """Vérification par transcription (D169) : Whisper « small » (faster-whisper, téléchargé depuis huggingface.co au premier
    usage) réécoute la réplique ; score = ressemblance (0–1) entre le texte voulu et ce qui est compris."""
    def __init__(self):
        from faster_whisper import WhisperModel
        self.m = WhisperModel("small", device="cpu", compute_type="int8")

    def score(self, w, sr, texte):
        import difflib, torchaudio.functional as AF
        a = AF.resample(w, sr, 16000).squeeze().numpy().astype("float32")
        segs, _ = self.m.transcribe(a, language="fr", beam_size=5)
        dit = " ".join(x.text for x in segs)
        return difflib.SequenceMatcher(None, plat(texte).split(), plat(dit).split()).ratio(), dit


def main(lignes, dossier, ref):
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    LS = json.load(open(lignes))
    ecoute = Ecoute() if any(L.get("verif") for L in LS) else None
    for L in LS:
        t = lettres(L["texte"])
        if os.environ.get("VOIX_REPRISE") and os.path.exists(os.path.join(dossier, L["id"] + "_brut.wav")):   # reprise d'un rendu interrompu
            print(f"{L['id']:>10} (clonée, reprise)", file=sys.stderr, flush=True); continue
        # « energie » (D164) : expressivité de Chatterbox (0,5 par défaut) ; plus haut = plus d'élan (accroche)
        e = float(L.get("energie", 0.5)); opts = {"exaggeration": e, "cfg_weight": 0.5 if e <= 0.5 else 0.35}
        meilleur = None; verif = ecoute is not None and L.get("verif")
        for essai in range(5 if verif else 3):                   # tirages si la fin est coupée (D162), si ça gronde (D164), si c'est mal dit (D169)
            w = m.generate(t, language_id="fr", audio_prompt_path=ref, **opts)
            g = grondements(w.squeeze().numpy(), m.sr); fc = fin_coupee(w, m.sr)
            sc, dit = ecoute.score(w, m.sr, L["texte"]) if verif else (1.0, "")
            cle = (sc < 0.75, len(g) + fc, -sc)                   # d'abord bien compris, puis sans défaut, puis le mieux compris
            if meilleur is None or cle < meilleur[0]: meilleur = (cle, w, sc, dit)
            if not fc and not g and sc >= 0.75: break
            print(f"{L['id']:>10} {'grondement ' + str(g) if g else 'fin coupée' if fc else f'mal compris ({sc:.2f} : {dit.strip()})'} (essai {essai + 1}), nouveau tirage", file=sys.stderr, flush=True)
        else:
            w = meilleur[1]
            print(f"ATTENTION {L['id']} : défaut encore là après {essai + 1} tirages (compris {meilleur[2]:.2f}) — corrigé par voix.py, à écouter", file=sys.stderr, flush=True)
        if verif: print(f"{L['id']:>10} compris {meilleur[2] if meilleur[1] is w else sc:.2f}", file=sys.stderr, flush=True)
        w = queue(w, m.sr)
        ta.save(os.path.join(dossier, L["id"] + "_brut.wav"), w, m.sr, encoding="PCM_S", bits_per_sample=16)
        print(f"{L['id']:>10} (clonée)  {t}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
