window.VERDICT = {
 "DAY": "2026-12-17",
 "PARIS_DAY": "2026-12-01",
 "SAISON": 90,
 "SEASON_AVANT": "2026-11",
 "SEASON": "2026-12",
 "AVANT": {
  "start": "2026-11-02",
  "end": "2026-12-01",
  "days_used": 14
 },
 "APRES": {
  "complete": true,
  "days_invalid": [],
  "days_used": 7,
  "end": "2026-12-17",
  "length": 7,
  "start": "2026-12-11"
 },
 "REF_WR": 0.610737,
 "PROVISOIRE": {
  "publie": "2026-11-20",
  "source": "RoyaleAPI, « WIP Balance Changes for December 2026 (Season 90) », liste provisoire du 20/11/2026 ; chiffres susceptibles de changer."
 },
 "FINALE": {
  "publie": "2026-12-08",
  "source": "Supercell, notes officielles « December Balance Changes » (équilibrage de décembre 2026, publiées le 08/12/2026), statistiques au niveau 11."
 },
 "PARIS": [
  {
   "id": 26000023,
   "mesure": "vs_ref",
   "sens": "<",
   "seuil": 0.01,
   "texte": "son avance fond de moitié : sous +1,0 pt",
   "n": 1,
   "key": "ice-wizard-hero",
   "name": "Sorcier de glace",
   "variante": "héros",
   "type": "nerf",
   "provisoire": "bonhomme de neige 266 → 81 PV, gel 5 → 4,5 s",
   "finale": "bonhomme de neige 266 → 81 PV, gel 5 → 4,5 s, plus de ralentissement à sa mort",
   "statut_final": "confirme",
   "avant": {
    "usage": 0.159508,
    "vs_ref": 0.021142,
    "vs_ref_ci": [
     0.014069,
     0.028178
    ],
    "rank": 9,
    "games": 18642
   },
   "apres": {
    "usage": 0.04051,
    "vs_ref": 0.017311,
    "vs_ref_ci": [
     0.002377,
     0.031997
    ],
    "rank": 66,
    "games": 4070,
    "shown": true
   },
   "tenu": false,
   "resultat": "perdu"
  },
  {
   "id": 26000011,
   "mesure": "usage",
   "sens": "<",
   "seuil": 0.069,
   "texte": "son usage baisse d'au moins 2 points : sous 6,9 %",
   "n": 2,
   "key": "valkyrie-hero",
   "name": "Valkyrie",
   "variante": "héros",
   "type": "nerf",
   "provisoire": "capacité 388 → 324 dégâts/s, réduction des dégâts 15 → 10 %",
   "finale": "capacité 388 → 348 dégâts/s (et non 324), réduction des dégâts 15 → 10 %, charge 5,5 → 5 cases",
   "statut_final": "adouci",
   "avant": {
    "usage": 0.089495,
    "vs_ref": -0.007488,
    "vs_ref_ci": [
     -0.016645,
     0.001629
    ],
    "rank": 30,
    "games": 11338
   },
   "apres": {
    "usage": 0.042937,
    "vs_ref": -0.011718,
    "vs_ref_ci": [
     -0.026441,
     0.002816
    ],
    "rank": 58,
    "games": 4284,
    "shown": true
   },
   "tenu": true,
   "resultat": "gagne"
  },
  {
   "id": 26000024,
   "mesure": "vs_ref",
   "sens": ">",
   "seuil": 0,
   "texte": "son écart repasse au-dessus de la moyenne",
   "n": 3,
   "key": "royal-giant",
   "name": "Géant royal",
   "variante": null,
   "type": "buff",
   "provisoire": "PV 3 164 → 3 289 (+4 %)",
   "finale": "buff retiré de la liste finale : aucun changement",
   "statut_final": "retire",
   "avant": {
    "usage": 0.01601,
    "vs_ref": -0.010988,
    "vs_ref_ci": [
     -0.031842,
     0.009666
    ],
    "rank": 110,
    "games": 2197
   },
   "apres": {
    "usage": 0.0234,
    "vs_ref": -0.006038,
    "vs_ref_ci": [
     -0.025824,
     0.013423
    ],
    "rank": 98,
    "games": 2388,
    "shown": true
   },
   "tenu": false,
   "resultat": "annule"
  }
 ],
 "BILAN": {
  "gagne": 1,
  "perdu": 1,
  "annule": 1
 }
};
