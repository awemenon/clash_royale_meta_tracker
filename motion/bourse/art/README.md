# Art du « Flash Bourse du Méta »

Images générées par IA par l'humain (2026-11-29), fond vert #00FF00 détouré par script.

- `*.png` : présentateurs détourés (RGBA, 1024 × 1024, même cadrage), utilisés par la vidéo.
- `plateau.jpg` : plateau retenu (v2, dessin aux tons chauds), agrandi en 1080 × 1920 depuis `source/plateau_v2.jpg` (768 × 1376).
- `source/` : planches 2×2 sur fond vert du design actuel (`<perso>_planche_{bouche,cligne,emotions,gestes}.jpg`,
  2026-12-02) ; `ancien/` : poses isolées d'origine, `ancien/v2/` : premières planches (2026-12-01) ;
  plateau v1 écarté (`plateau_v1.png`, bleu, trop proche du Top 10) et plateau v2.

| | Taureau (hausses) | Ours (baisses) |
|---|---|---|
| bouche (synchro labiale) | neutre, parle_eh, parle_ah, parle_oh | neutre, parle_eh, parle_ah, parle_oh |
| émotions | sourire, rire, clin, epate | depite, sceptique, soupir, rire (sourire en coin) |
| gestes | montre, enthousiaste (bras levés), pouce, reflechit | montre, facepalm, bras_croises, gene |
| clignement (calques) | paupiere_mi, paupiere | paupiere_mi, paupiere |

Fabrication (2026-12-02) :
- `decouper.py` découpe une planche, détoure le vert, efface les traits de grille et la ligne de bureau dessinée
  sous les pattes, et recale le personnage : planche « bouche » avec `--cadre` sur l'ancienne pose neutre, puis
  les autres planches avec `--cadre` sur la nouvelle (le corps reste à la même place d'une planche à l'autre).
  `--caler` (planches bouche, cligne, émotions) recale chaque case sur la tête de la première : la rangée du bas
  de l'ours était décalée de 7 px dans la source et le faisait « vibrer » en parlant.
  Exemple : `python3 decouper.py source/ours_planche_bouche.jpg ours neutre parle_eh parle_ah parle_oh --cadre --caler`.
- `visage.py` anime le visage à partir de la seule pose neutre (le générateur redessine un peu le corps d'une
  case à l'autre : l'Ours scintillait en parlant) : `parle_eh/ah/oh` = pose neutre + ellipse de la bouche des
  cases de la planche « bouche » ; `paupiere_mi` / `paupiere` = calques de la bande des yeux des cases de la
  planche « cligne ». Chaque morceau est recalé et remis à la teinte de la pose neutre.
  Ours : `--yeux 222 292 --bouche 355 480` ; taureau : `--yeux 222 332 --bouche 395 515` (sur la sortie de
  `decouper.py`, qui doit contenir aussi `yeux_ouverts`, `cligne_mi`, `cligne`).
- Dans `flash.html` : bouche tirée au hasard (déterministe) toutes les ~90 ms pendant la parole, clignement
  toutes les 3,7 s environ (mi-clos, fermé, mi-clos ; 0,21 s). Les bulles visent le coin droit de la bouche
  (coordonnées `SOLO.mouth`, `DUO.*.mouth`, à remesurer si les poses changent).
