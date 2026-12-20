#!/usr/bin/env bash
# Fabrique une vidéo du projet à partir des snapshots (méthode : .claude/skills/video/SKILL.md).
#   motion/fabriquer.sh top10 <AAAA-MM-JJ> [--apercu]                     « Le Top 10 du jour » (la Biche), format court (D165)
#   motion/fabriquer.sh top10-long <AAAA-MM-JJ> [--apercu] [--fin-de-saison]  ancien format long du Top 10 (avant D165)
#   motion/fabriquer.sh flash <AAAA-MM-JJ> [--apercu] [--a-suivre ID,ID] [--avant <AAAA-MM-JJ>]   « Flash Bourse du Méta » (semaine finissant ce jour ; --avant : période choisie, D170)
#   motion/fabriquer.sh labo <dimanche AAAA-MM-JJ> [--apercu]               « Le Labo de Démolition » (week-end samedi + dimanche)
#   motion/fabriquer.sh curios <AAAA-MM-JJ> [--apercu] [--evo ID]                    « Les Bizarreries du mois » (mois de jeu jusqu'à ce jour)
#   motion/fabriquer.sh pionniers <AAAA-MM-JJ> [--apercu]                   « Les Pionniers de la saison » (D152, début de saison, la Biche)
#   motion/fabriquer.sh deck <AAAA-MM-JJ> [--apercu] [--enregistrer]      « La Compo du jour » (D154–D156, le Coach ; combats du jour J)
#   motion/fabriquer.sh marathon <AAAA-MM-JJ> --pseudo "<pseudo>" [--apercu]   « La Compo du jour – spécial marathon » (D159, le Coach)
#   motion/fabriquer.sh docteur <AAAA-MM-JJ> [--apercu]                    « Le Diagnostic du Dr Moustache » (mi-saison ; ordonnance dans motion/docteur/ordonnances/<date>.json)
#   motion/fabriquer.sh urgence <patch AAAA-MM-JJ> --apres <AAAA-MM-JJ> [--apercu]  « Dr Moustache – spécial urgences » (D168, équilibrage d'urgence de Supercell)
#   motion/fabriquer.sh verdict <AAAA-MM-JJ> --paris <AAAA-MM-JJ> [--apercu]  « Les Paris du Patch – le verdict » (la Renarde ; 7 jours finissant ce jour, paris du jour --paris)
#   motion/fabriquer.sh dimanche <dimanche AAAA-MM-JJ> [--apercu] [--enregistrer]  « Les Paris du Dimanche » (la Renarde ; 3 paris sur des decks, semaine dim → sam)
# --apercu : données + contrôles + planche d'aperçu seulement (pas de rendu, ~15 s).
# Sortie : motion/top10/top10_du_jour_<date>.mp4, motion/bourse/flash_bourse_<date>.mp4 ou motion/labo/labo_demolition_<date>.mp4 (≈ 3 min de rendu).
set -euo pipefail
cd "$(dirname "$0")/.."
EMISSION=${1:?émission : top10 ou flash}; D=${2:?date AAAA-MM-JJ}; shift 2
APERCU=0; A_SUIVRE=""; EVO=""; FIN=""; ENREG=""; PSEUDO=""; APRES=""; AVANT=""; PARIS=""
while [ $# -gt 0 ]; do case "$1" in --apercu) APERCU=1;; --a-suivre) A_SUIVRE="$2"; shift;; --evo) EVO="$2"; shift;; --fin-de-saison) FIN="--fin-de-saison";; --enregistrer) ENREG="--enregistrer";; --pseudo) PSEUDO="$2"; shift;; --apres) APRES="$2"; shift;; --avant) AVANT="$2"; shift;; --paris) PARIS="$2"; shift;; *) echo "option inconnue : $1"; exit 2;; esac; shift; done
TMP=${FAB_TMP:-$(mktemp -d)}   # FAB_TMP + VOIX_REPRISE=1 : reprendre un rendu interrompu sans refaire les répliques déjà clonées
case "$EMISSION" in
  top10) DIR=motion/top10; PAGE=court.html; DATA=$DIR/jour_$D.js; OUT=$DIR/top10_du_jour_$D.mp4   # format court (D165)
         python3 -I motion/top10/court.py "$D" > "$DATA";;
  top10-long) DIR=motion/top10; PAGE=journal.html; DATA=$DIR/jour_$D.js; OUT=$DIR/top10_du_jour_$D.mp4   # ancien format (fin de saison, D151)
         python3 -I motion/top10/jour.py "$D" $FIN > "$DATA";;
  flash) DIR=motion/bourse; PAGE=flash.html; DATA=$DIR/semaine_$D.js; OUT=$DIR/flash_bourse_$D.mp4
         python3 -I motion/bourse/semaine.py "$D" --js ${A_SUIVRE:+--a-suivre "$A_SUIVRE"} ${AVANT:+--avant "$AVANT"} > "$DATA";;
  labo)  DIR=motion/labo; PAGE=labo.html; DATA=$DIR/weekend_$D.js; OUT=$DIR/labo_demolition_$D.mp4
         python3 -I motion/labo/weekend.py "$D" > "$DATA";;
  curios) DIR=motion/curios; PAGE=curios.html; DATA=$DIR/mois_$D.js; OUT=$DIR/bizarreries_$D.mp4
         python3 -I motion/curios/mois.py "$D" ${EVO:+--evo "$EVO"} > "$DATA";;
  deck)  DIR=motion/deck; PAGE=deck.html; DATA=$DIR/jour_$D.js; OUT=$DIR/compo_du_jour_$D.mp4
         python3 motion/deck/jour.py "$D" $ENREG > "$DATA";;   # sans -I : lit les archives avec gh api (comme pionniers)
  marathon) DIR=motion/deck; PAGE=marathon.html; DATA=$DIR/marathon_$D.js; OUT=$DIR/compo_marathon_$D.mp4
         python3 motion/deck/marathon.py "$D" --pseudo "${PSEUDO:?--pseudo requis}" > "$DATA";;
  docteur) DIR=motion/docteur; PAGE=docteur.html; DATA=$DIR/diagnostic_$D.js; OUT=$DIR/diagnostic_dr_moustache_$D.mp4
         python3 -I motion/docteur/diagnostic.py "$D" > "$DATA";;
  # Spécial urgences (D168) : <date du patch> --apres <dernier jour J> ; changements officiels dans motion/docteur/urgences/<patch>.json
  urgence) DIR=motion/docteur; PAGE=urgence.html; DATA=$DIR/urgence_$D.js; OUT=$DIR/urgences_dr_moustache_$D.mp4
         [ -n "$APRES" ] || { echo "urgence : --apres <AAAA-MM-JJ> obligatoire (dernier jour entier après le patch)"; exit 2; }
         python3 -I motion/docteur/urgence.py "$D" "$APRES" > "$DATA";;
  # Verdict des Paris du Patch : <dernier jour de la semaine vérifiée> --paris <jour des paris> (motion/patch/paris_<jour>.js)
  verdict) DIR=motion/patch; PAGE=verdict.html; DATA=$DIR/verdict_$D.js; OUT=$DIR/verdict_des_paris_$D.mp4
         [ -n "$PARIS" ] || { echo "verdict : --paris <AAAA-MM-JJ> obligatoire (jour où les paris ont été posés)"; exit 2; }
         python3 -I motion/patch/verdict.py "$PARIS" "$D" > "$DATA";;
  # Paris du Dimanche : <dimanche> ; semaine observée = dimanche − 7 → samedi ; --enregistrer inscrit les paris dans motion/patch/dimanche.json
  dimanche) DIR=motion/patch; PAGE=dimanche.html; DATA=$DIR/dimanche_$D.js; OUT=$DIR/paris_du_dimanche_$D.mp4
         python3 motion/patch/dimanche.py "$D" $ENREG > "$DATA";;   # sans -I : lit les archives avec gh api (comme deck)
  pionniers) DIR=motion/pionniers; PAGE=pionniers.html; DATA=$DIR/jour_$D.js; OUT=$DIR/pionniers_$D.mp4
         python3 -I motion/pionniers/jour.py "$D" > "$DATA";;
  *) echo "émission inconnue : $EMISSION (top10 | top10-long | flash | labo | curios | docteur | urgence | verdict | dimanche | pionniers | deck | marathon)"; exit 2;;
esac
echo "données : $DATA"
# Contrôles : illustration présente pour chaque carte, nom français connu (sinon nom anglais de l'API à l'écran)
python3 -I - "$DATA" <<'PY'
import json,sys,os
d=json.loads(open(sys.argv[1]).read().split('=',1)[1].rstrip().rstrip(';'))
cards=d.get('CARDS') or (d['PARIS'] if d.get('PARIS') and 'key' in d['PARIS'][0] else []) or (d.get('up',[])+d.get('down',[])) or [c for f in d.get('FAMILLES',[]) for c in f['top']] or (d['ENIGME']['cards']+[d['SURCOTEE'],d['PRO'],d['EVO']] if 'ENIGME' in d else [])
# Illustration absente : téléchargée depuis la source officielle (URL du catalogue de l'API), sans retouche
import urllib.request
cat={c['id']:c for c in json.load(open('data/cards/catalog.json'))['items']}
kid={v['key']:int(k) for k,v in json.load(open('motion/cartes.json')).items()}
PROV='motion/portrait/img/PROVISOIRES.txt'   # images provisoires : on retente la source officielle à chaque fois
prov={l.split()[0] for l in open(PROV) if l.strip() and not l.startswith('#')} if os.path.exists(PROV) else set()
for c in cards+d.get('OUT_OF_TOP',[]):
    f=f"motion/portrait/img/{c['key']}.png"; cid=c.get('id') or kid.get(c['key'])
    url=(cat.get(cid,{}).get('iconUrls') or {}).get('medium')
    if (os.path.exists(f) and c['key'] not in prov) or not url: continue
    try:
        b=urllib.request.urlopen(url,timeout=30).read()
        if b[:8]==b'\x89PNG\r\n\x1a\n':
            open(f,'wb').write(b); print('illustration officielle téléchargée (à commiter) :',f)
            if c['key'] in prov:
                prov.discard(c['key']); open(PROV,'w').writelines(l for l in open(PROV).readlines() if not l.startswith(c['key']+' '))
        else: print('illustration non publiée par la source officielle :',url)
    except Exception as e: print('illustration non publiée par la source officielle' + (' (provisoire gardée)' if c['key'] in prov else ''),':',c['key'],e)
bad=[c['key'] for c in cards+d.get('OUT_OF_TOP',[]) if not os.path.exists(f"motion/portrait/img/{c['key']}.png")]
en=[c['name'] for c in cards if not c.get('name_fr',True)]
print('cartes :',', '.join(c['name'] for c in cards))
if en: print('ATTENTION nom français inconnu (ajouter dans motion/cartes.json) :',', '.join(en))
if bad: print('ERREUR illustration manquante dans motion/portrait/img/ :',', '.join(bad)); sys.exit(1)
PY
# Voix (D133, D149) : les répliques de la page sont lues par motion/voix.py (Top 10, Labo, Pionniers, Compo, Urgences, Flash)
VOIXJS=$DIR/voix_$D.js; [ "$EMISSION" = marathon ] && VOIXJS=$DIR/voix_marathon_$D.js; [ "$EMISSION" = urgence ] && VOIXJS=$DIR/voix_urgence_$D.js; [ "$EMISSION" = dimanche ] && VOIXJS=$DIR/voix_dimanche_$D.js; 
if [ "$EMISSION" = top10 ] || [ "$EMISSION" = top10-long ] || [ "$EMISSION" = labo ] || [ "$EMISSION" = pionniers ] || [ "$EMISSION" = deck ] || [ "$EMISSION" = marathon ] || [ "$EMISSION" = urgence ] || [ "$EMISSION" = flash ] || [ "$EMISSION" = verdict ] || [ "$EMISSION" = dimanche ]; then
  echo "window.VOIX = null;" > "$VOIXJS"
  node motion/outils.js lignes "$DIR/$PAGE?d=$D" > "$TMP/lignes.json"
  python3 -c "import piper, parselmouth" 2>/dev/null || pip install -q piper-tts praat-parselmouth   # parselmouth : relief (désactivé, D137)
  # Voix clonées du Coach (D157) et de la Biche (D161) : si la référence privée (dépôt awemenon/voix-coach à côté de celui-ci)
  # est là, environnement Python séparé pour Chatterbox (~6 Go, hors du dépôt), installé une fois par machine.
  CLONE_PY=${VOIX_CLONE_PY:-$HOME/.cache/voix-clone/bin/python}
  REF=; case $EMISSION in deck|marathon) REF=../voix-coach/reference.wav;; top10|top10-long) REF=../voix-coach/biche/reference.wav;; urgence) REF=../voix-coach/docteur/reference.wav;; flash) REF=../voix-coach/taureau/reference.wav;; verdict|dimanche) REF=../voix-coach/renarde/reference.wav;; esac
  if [ -n "$REF" ] && [ -f "$REF" ] && [ ! -x "$CLONE_PY" ]; then
    PYV=$(command -v python3.11 || command -v python3.12); echo "installation de la voix clonée ($PYV, ~6 Go, quelques minutes)"
    "$PYV" -m venv "$(dirname "$(dirname "$CLONE_PY")")" && "$CLONE_PY" -m pip install -q chatterbox-tts num2words faster-whisper
  fi
  # vérification par transcription des voix du Flash (D169) : faster-whisper dans le même environnement
  if [ -n "$REF" ] && [ -f "$REF" ] && [ -x "$CLONE_PY" ]; then "$CLONE_PY" -c "import faster_whisper" 2>/dev/null || "$CLONE_PY" -m pip install -q faster-whisper; fi
  python3 motion/voix.py "$TMP/lignes.json" "$VOIXJS" "$TMP/voix"
fi
node motion/outils.js apercu "$DIR/$PAGE?d=$D" "$TMP/apercu.jpg"
if [ "$APERCU" = 1 ]; then cp "$TMP/apercu.jpg" "$DIR/apercu_$D.jpg"; echo "planche : $DIR/apercu_$D.jpg (à relire, ne pas commiter)"; exit 0; fi
node motion/outils.js timeline "$DIR/$PAGE?d=$D" > "$TMP/timeline.json"
python3 "$DIR/audio.py" "$(cat "$TMP/timeline.json")" "$TMP/audio.wav" "$TMP/voix"
node motion/portrait/render.js "../${DIR#motion/}/$PAGE?d=$D" "$PWD/$OUT" "$TMP/audio.wav" | tail -1
ffprobe -v error -show_entries format=duration:stream=width,height -of csv=p=0 "$OUT" | tr '\n' ' '; echo
echo "vidéo : $OUT"
