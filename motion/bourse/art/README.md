# Art du « Flash Bourse du Méta »

Images générées par IA par l'humain (2026-11-29), fond vert #00FF00 détouré par script.

- `*.png` : présentateurs détourés (RGBA, 1024 × 1024, même cadrage), utilisés par la vidéo.
- `plateau.jpg` : plateau retenu (v2, dessin aux tons chauds), agrandi en 1080 × 1920 depuis `source/plateau_v2.jpg` (768 × 1376).
- `source/` : planches 2×2 sur fond vert (`<perso>_planche_{bouche,cligne,emotions,gestes}.jpg`, 2026-12-01),
  anciennes poses isolées (`ancien/`), plateau v1 écarté (`plateau_v1.png`, bleu, trop proche du Top 10) et plateau v2.

| | Taureau (hausses) | Ours (baisses) |
|---|---|---|
| bouche (synchro labiale) | neutre, parle_eh, parle_ah, parle_oh | neutre, parle_eh, parle_ah, parle_oh |
| émotions | sourire, rire, clin, epate | depite, sceptique, soupir, rire (sourire en coin) |
| gestes | montre, enthousiaste (bras levés), pouce, reflechit | montre, facepalm, bras_croises, gene |
| clignement (calques) | paupiere_mi, paupiere | paupiere_mi, paupiere |

Fabrication (2026-12-01) :
- `decouper.py` découpe une planche, détoure le vert et recale le personnage sur une pose de référence
  (planche « bouche » avec `--cadre` sur l'ancienne pose neutre, puis les autres planches sur la nouvelle,
  avec `--cadre` aussi : le corps reste à la même place d'une planche à l'autre).
- La planche « cligne » du générateur ne sert pas directement (bouche et écartement des yeux différents de la
  pose neutre) : `paupieres.py` dessine des calques de paupières (pelage + trait) posés sur les poses de la
  planche « bouche », taureau `442 582 306 23 25`, ours `450.5 572.5 277 13 16.5`.
- Dans `flash.html` : bouche tirée au hasard (déterministe) toutes les ~90 ms pendant la parole, clignement
  toutes les 3,7 s environ (mi-clos, fermé, mi-clos ; 0,21 s).
