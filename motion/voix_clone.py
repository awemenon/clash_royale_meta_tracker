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
from num2words import num2words


def lettres(s):
    s = re.sub(r"(\d+),(\d+)", lambda m: f"{num2words(int(m.group(1)), lang='fr')} virgule {num2words(int(m.group(2)), lang='fr')}", s)
    s = re.sub(r"\b(\d+)(?:er|re|e)\b", lambda m: num2words(int(m.group(1)), lang="fr", to="ordinal"), s)   # 463e, 1er
    s = re.sub(r"\d+", lambda m: num2words(int(m.group(0)), lang="fr"), s)
    s = re.sub(r"\bun (heures?|minutes?|victoires?|défaites?|parties?)\b", r"une \1", s)   # accord : vingt et une heures
    return s.replace("%", "pour cent")


def main(lignes, dossier, ref):
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    for L in json.load(open(lignes)):
        t = lettres(L["texte"])
        w = m.generate(t, language_id="fr", audio_prompt_path=ref)
        ta.save(os.path.join(dossier, L["id"] + "_brut.wav"), w, m.sr, encoding="PCM_S", bits_per_sample=16)
        print(f"{L['id']:>10} (clonée)  {t}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
