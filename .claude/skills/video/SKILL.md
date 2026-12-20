---
name: video
description: Fabrique les vidéos TikTok du projet à partir des snapshots — « Le Top 10 du jour » (quotidien, la Biche), « Le Labo de Démolition » (lundi, le Tigre, win conditions du samedi + dimanche) « Flash Bourse du Méta » (mardi, Taureau et Ours, semaine du lundi au dimanche), « La Compo du jour » (quotidien, le Coach panda, deck de la veille) et « Les Bizarreries du mois » (quiz mensuel, la Fouine) — avec contrôles, planche d'aperçu, rendu, commit et journal.
argument-hint: "deck <AAAA-MM-JJ> | top10 <AAAA-MM-JJ> | labo <dimanche> | flash <dimanche> [--a-suivre ID,ID] | curios <AAAA-MM-JJ> | docteur <AAAA-MM-JJ> | urgence <patch> --apres <J>"
---

Consigne : **$ARGUMENTS**

Les deux émissions sont décrites dans `docs/studio/DECISIONS.md` (D119). Tout chiffre vient du code (pilier P2) :
`motion/top10/court.py` (appuyé sur `jour.py`) et `motion/bourse/semaine.py` lisent `data/snapshots/` ; les pages ne font que mettre en scène.

## 1. Vérifier que les données existent
- **Top 10 du jour <J>** : `data/snapshots/<J>.json` et `<J−1>.json`. Jour de changement de saison (premier lundi, invalide) : sur demande de l'humain seulement, `motion/fabriquer.sh top10-long <J> --fin-de-saison` (D151, tranche 0 h – 8 h, ancien format long). Le script refuse une journée non certifiée,
  invalide ou partielle : dans ce cas, ne pas forcer, prévenir l'humain.
- **Labo <dimanche>** : snapshots du samedi et du dimanche, tous deux certifiés ; familles dans
  `motion/labo/familles.json` (choix éditorial D121, modifiable).
- **Calendrier** (D123) : Top 10 chaque jour (données de la veille) ; **lundi** : Labo du week-end qui vient de
  finir ; **mardi** : Flash de la semaine du lundi au dimanche qui vient de finir. Les deux prennent la date du dimanche.
- **Curios <J>** (`--evo ID` pour choisir la carte de la bizarrerie « évolution ») : snapshot du jour J (fenêtre « saison » = mois de jeu jusqu'à J). En fin de mois, prendre le dernier
  jour de la saison (veille du premier lundi). Paires choisies par règles fixes (`motion/curios/mois.py`), réponses à la fin.
- **Compo du jour <J>** (D154–D156) : `motion/fabriquer.sh deck <J> --apercu`, puis rendu avec `--enregistrer` (inscrit le deck
  dans `motion/deck/historique.json`, règle anti-redite sur 7 jours) ; lit l'archive brute comme les Pionniers. Le script refuse
  un jour sans deck qui passe les règles : prévenir l'humain. Commiter `jour_<J>.js`, `voix_<J>.js`, `historique.json` et le `.mp4`.
  Voix du Coach = voix clonée de l'humain (D157) : ajouter le dépôt privé `awemenon/voix-coach` à la session et le cloner à côté
  de ce dépôt (`../voix-coach`) ; sans lui, voix Piper. Ne jamais copier `reference.wav` dans ce dépôt.
- **Compo du jour – spécial marathon <J>** (D159) : `motion/fabriquer.sh marathon <J> --pseudo "<pseudo>"` (sortie `motion/deck/compo_marathon_<J>.mp4`, voix clonée comme la Compo). Ton neutre : jamais de soupçon de triche ou de robot sur un pseudo (D153).
- **Pionniers <J>** (D152, début de saison, tant que le Top 1000 n'est pas valide) : `motion/fabriquer.sh pionniers <J>` ;
  lit l'archive brute de la collecte (releases du dépôt, via `gh api`), refuse si la nouveauté a moins de 30 decks.
- **Diagnostic <J>** (D130, mi-saison) : snapshot du jour J. Écrire d'abord `motion/docteur/ordonnances/<J>.json`
  (3 nerfs, 2 buffs : carte, levier, valeur, motif) en choisissant parmi les candidats que liste le script (il refuse
  une carte hors règle) ; antécédents sourcés dans `motion/docteur/historique.json`. Choix éditorial : le proposer à
  l'humain avant le rendu.
- **Dr Moustache – spécial urgences <patch>** (D168, hors calendrier : équilibrage d'urgence de Supercell en cours de saison) :
  écrire d'abord `motion/docteur/urgences/<patch>.json` (changements **officiels**, recopiés des notes de Supercell avec la
  source ; `court` et `motif` dits par la Chatte), et l'antécédent dans `motion/docteur/historique.json`. Puis
  `motion/fabriquer.sh urgence <patch> --apres <J>` (J ≥ lendemain du patch ; avant = 3 jours avant le patch, après = jours
  entiers après). Voix clonée de la Chatte : `../voix-coach/docteur/reference.wav` (dépôt privé, comme le Coach).
  Commiter `urgence_<patch>.js`, `voix_urgence_<patch>.js` et `urgences_dr_moustache_<patch>.mp4`.
- **Paris du Patch – le verdict <J>** (D171) : `motion/fabriquer.sh verdict <J> --paris <J0>` ; J = dernier jour d'une fenêtre
  7 jours complète dans la saison du patch, J0 = jour des paris (`motion/patch/paris_<J0>.js`). Recopier d'abord la liste
  **finale** officielle de Supercell dans `motion/patch/equilibrages/<mois>.json` (clé `finale` : confirmé, adouci, retiré).
  Voix clonée de la Renarde : `../voix-coach/renarde/reference.wav` (dépôt privé). Commiter `verdict_<J>.js`, `voix_<J>.js`
  et `verdict_des_paris_<J>.mp4`.
- **Paris du Dimanche <dimanche>** (D172, la Renarde, chaque dimanche) : `motion/fabriquer.sh dimanche <dimanche> --apercu`, puis rendu
  avec `--enregistrer` (inscrit les 3 paris dans `motion/patch/dimanche.json`, pour le verdict et l'anti-redite). Semaine observée :
  dimanche − 7 → samedi (archive brute, comme la Compo). Voix clonée de la Renarde (`../voix-coach/renarde/`). Commiter
  `dimanche_<J>.js`, `voix_dimanche_<J>.js`, `dimanche.json` et `paris_du_dimanche_<J>.mp4`. Le verdict des paris de la semaine
  précédente n'est pas encore fabriqué (à faire pour le 27/12).
- **Flash, période choisie** (D170) : `motion/fabriquer.sh flash <J> --avant <J0>` (fenêtre 7 jours finissant J, ≥ 4 jours
  valides, comparée à celle de J0 ; ex. 14/12 contre 06/12, dernière semaine de la saison précédente).
- **Flash <dimanche>** : semaine lundi → dimanche (fenêtre 7 jours du snapshot du dimanche, complète) comparée
  à la semaine précédente (fenêtre 7 jours du dimanche d'avant, au moins 4 jours valides ; « (n j) » affiché sinon). Si un fichier manque, `git pull` (la collecte publie chaque jour sur `main`).

## 2. Aperçu (≈ 3 s), puis relecture
```
motion/fabriquer.sh top10 <J> --apercu
motion/fabriquer.sh flash <J> --apercu [--a-suivre ID_HAUSSE,ID_BAISSE]
motion/fabriquer.sh labo <dimanche> --apercu
motion/fabriquer.sh curios <J> --apercu
motion/fabriquer.sh docteur <J> --apercu
```
Le script écrit `motion/<top10|bourse>/apercu_<J>.jpg` (une image par scène ; ignoré par git). Le relire :
- **illustration manquante** → le script la télécharge lui-même depuis la source officielle (URL de `data/cards/catalog.json`,
  `api-assets.clashroyale.com`, 285 × 420, sans retouche) : commiter le nouveau `motion/portrait/img/<clé>.png`. Si la source
  répond 404 (carte pas encore publiée), le script s'arrête : demander l'image à l'humain, l'adapter (285 × 420, fond
  transparent, sans goutte d'élixir) et l'inscrire dans `motion/portrait/img/PROVISOIRES.txt` (remplacée automatiquement ensuite) ;
- **« nom français inconnu »** → ajouter `"fr"` dans `motion/cartes.json` (noms officiels du jeu : traductions de
  RoyaleAPI `cr-api-data/docs/json/cards_i18n.json`, sinon demander à l'humain), puis relancer ;
- **zone sûre TikTok** : rien d'important sous y ≈ 1480 (description) ni à droite de x ≈ 920 entre y 700 et 1480
  (boutons), ni au-dessus de y ≈ 130 (barre de recherche) ; aucun texte ne doit passer sous la présentatrice ;
- **bulles** : phrases correctes en français (accords : « Squelettes gardent », nom pluriel détecté par le « s » final).
- **Flash, « À suivre »** : choix éditorial (interprétation, pas un calcul). Par défaut n°1 des hausses contre
  n°1 des baisses ; proposer un duel plus parlant (deux sorts, deux bâtiments…) avec `--a-suivre`.

## 3. Rendu (≈ 3 min), puis contrôle
```
motion/fabriquer.sh top10 <J>        # → motion/top10/top10_du_jour_<J>.mp4 (format court D165, ≈ 90 s, voix de la Biche)
#   voix de la Biche = voix clonée (D161) si ../voix-coach/biche/reference.wav est là (dépôt privé à ajouter), sinon Piper
motion/fabriquer.sh flash <J> ...    # → motion/bourse/flash_bourse_<J>.mp4 (accroche + générique court, voix clonées du Taureau et de l'Ours, D169)
#   voix = ../voix-coach/taureau/ et ours/reference.wav (dépôt privé à ajouter), sinon Piper ; commiter aussi voix_<J>.js
motion/fabriquer.sh labo <dimanche>  # → motion/labo/labo_demolition_<dimanche>.mp4 (≈ 65 s)
motion/fabriquer.sh curios <J>       # → motion/curios/bizarreries_<J>.mp4 (≈ 64 s)
motion/fabriquer.sh docteur <J>      # → motion/docteur/diagnostic_dr_moustache_<J>.mp4 (≈ 93 s)
motion/fabriquer.sh urgence <patch> --apres <J>  # → motion/docteur/urgences_dr_moustache_<patch>.mp4 (≥ 62 s, voix clonée)
```
Extraire 3 ou 4 images (`ffmpeg -ss <t> -i <mp4> -frames:v 1 ...`) et les regarder : générique, une carte, classement.
Son (D164, D165) : la règle (`motion/son.py`) s'applique seule à toutes les voix : nouveau tirage si grondement ou fin coupée,
puis grondement et bruit isolé dans une pause rendus muets. « SON : bruit dans une pause effacé » sur quelques centièmes
de seconde (clic) est normal ; « grondement effacé » ou « ATTENTION » : écouter la réplique citée, ou relancer le rendu.

## 4. Livrer
- Commiter le `.js` de données et le `.mp4` (pas l'aperçu), message `motion/<top10|bourse>: vidéo du <J>`. Top 10, Labo et Flash : commiter aussi `voix_<J>.js`.
- Voix (Top 10 : la Biche, D133 ; Labo : le Tigre, voix « Tom », D149) : `motion/voix.py` lit chaque bulle avec Piper (voix « Jessica », diction D135 : débit 0,9 puis son accéléré de 15 %), télécharge le modèle au premier usage depuis huggingface.co (environnement : `huggingface.co` et `*.hf.co` autorisés) ; le texte oral (« Top disse », « numéro », « douzième ») s'affiche dans la sortie du script : le relire.
- Ajouter une ligne dans `docs/studio/JOURNAL.md` (date, émission, faits marquants : nouvelle n°1, entrées, sorties).
- Pousser sur la branche de travail ; sur `main` seulement si l'humain l'a demandé.
- Envoyer la vidéo à l'humain avec un résumé de 3 lignes.

## Fichiers
| Rôle | Top 10 du jour | Flash Bourse | Labo de Démolition |
|---|---|---|---|
| Données | `motion/top10/court.py` → `jour_<J>.js` | `motion/bourse/semaine.py` → `semaine_<J>.js` | `motion/labo/weekend.py` → `weekend_<dim>.js` |
| Mise en scène | `motion/top10/court.html?d=<J>` (format court, D165 ; ancien : `journal.html`) | `motion/bourse/flash.html?d=<J>` | `motion/labo/labo.html?d=<dim>` |
| Bande-son | `motion/top10/audio.py` | `motion/bourse/audio.py` | `motion/labo/audio.py` |
| Art | `motion/top10/art/` (Biche, studio) | `motion/bourse/art/` (Taureau, Ours, salle des marchés) | `motion/labo/art/` (Tigre, chantier) |
| Communs | `motion/fabriquer.sh`, `motion/outils.js` (aperçu, timeline), `motion/portrait/render.js` (rendu), `motion/portrait/img/` (cartes), `motion/cartes.json` (noms FR, types) |

Ouvrir une page dans un navigateur sans `render` la joue en boucle (utile pour régler une animation).
Nouvelle image de présentateur : PNG 1024², fond vert uni, même cadrage ; la détourer comme dans
`motion/*/art/README.md` et l'ajouter à `POSES` dans la page.
