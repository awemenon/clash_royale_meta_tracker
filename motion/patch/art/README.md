# Art du « Verdict du Patch » (présenté par la Renarde)

Images générées par IA par l'humain (2026-12-02), prompts dans `PROMPTS_POSES.md`, fond vert détouré par script
(clé sur l'écart vert − max(rouge, bleu), suppression du débordement vert, trait de bureau effacé).

- `source/renarde_*.jpg` : originaux 1024², fond vert. `renarde_reference.jpg` = neutre recadrée, à joindre aux prompts.
- `renarde_*.png` : poses détourées, RGBA 1024², même cadrage que la Fouine (tête : haut y ≈ 96, oreilles x ≈ 351–672 ;
  bord du bureau y ≈ 827). `neutre` recadrée (× 0,88), `haussement` recalée (× 0,97).
- Variantes `*_parle` : bouche de la version ouverte incrustée sur la version fermée (ellipse 402–622 × 312–436, flou 7 px),
  pour que seule la bouche bouge.
- `cartes_coins.json` : coins (haut-g, haut-d, bas-d, bas-g) du rectangle blanc des poses `carte*`, pour incruster la carte
  du jeu sous les doigts (masque = blanc du rectangle).

| Geste | Enchaînement |
|---|---|
| Marteau | juge → marteau_arme → marteau_descente (2 i.) → marteau (4 i. + secousse) → marteau_rebond → juge |
| Pointer à gauche | neutre → pointe_gauche_mi1 → pointe_gauche_mi2 → pointe_gauche (/ _parle) |
| Pointer en haut | neutre → pointe_gauche_mi1 → pointe_haut_mi2 → pointe_haut (/ _parle) |
| Pouce | neutre → pointe_gauche_mi1 → pouce_haut / pouce_bas |
| Carte | neutre → carte_sort → carte (/ _parle) |
| Triomphe | neutre → triomphe_arme → triomphe |
| Haussement | neutre → haussement_mi → haussement |
| Seules | reflechit, sceptique (/ _parle), carnet, grimace, chuchote, poing |

Placement sur le plateau du cabinet (`../curios/art/plateau.jpg`) : échelle 0,66, bureau à y = 1232 comme la Fouine, mais
x = −20 (et non −150) : les poses bras tendus (pointe_gauche, haussement) atteignent x ≈ 42 dans l'image.
