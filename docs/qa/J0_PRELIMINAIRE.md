# J0 — analyse préliminaire (5 passages)

Date : 2026-11-14, 08:40 UTC. Source : `python -m tracker.probe analyze` sur la branche `j0-results`, sans archive brute.
Passages exploités : 13/11 16:37, 21:48 ; 14/11 06:20, 08:15, 08:17 (écarts de 5 h, 8,5 h, 2 h, 2 min).
**Échantillon trop petit et irrégulier pour trancher.** Ces chiffres orientent ; le verdict reste au rapport final (`FAISABILITE.md`, après les 48 h).

| Critère | Préliminaire | Lecture |
|---|---|---|
| J0-1/2/7 API | go | 1 000/1 000 logs, aucun 429, job p95 = 131 s |
| J0-3 contenu | à compléter | 72 % des combats en `pathOfLegend` ; **12 % de type `unknown`** (18 056) à identifier avec l'archive brute |
| J0-4 cadence | signal défavorable à 6 h | écart 5 h : 4,2 % des joueurs avec trou probable ; 8,5 h : 7,4 % (seuil 5 %). Le taux de combats manqués estimé (28–48 %) dépasse largement 3 %, mais son estimation est fragile sur si peu de paires. La grille 1–4 h de l'outil n'est pas interprétable ici (passages non horaires) |
| J0-6 dédup | **problème réel** | 98,3 % des paires ont le même `battleTime` des deux côtés ; 131 paires sur 8 449 (1,6 %) diffèrent de **1 s**. La clé `battle_id` incluant l'heure, ces combats seraient comptés deux fois. Les 11 écarts > 120 s sont des appariements de revanches (artefact de l'analyse) |
| J0-8 minutes | go à 6 h | 320 min/mois. GitHub arrondit chaque job à la minute supérieure (~3 min) : 2 h ≈ 1 080 min/mois, 1 h ≈ 2 160 min/mois (> 2 000, quota privé) |
| J0-9 retard | go | retard p95 215 s, aucun passage manqué depuis cron-job.org |
| J0-10 base | sous condition | ~14 700 combats uniques/jour, ~5,4 Mo/jour, ~65 jours avant 70 % des 500 Mo : rétention à fixer (D31) |
| J0-5/11/12 | non mesurables | demandent 2 jours complets |
