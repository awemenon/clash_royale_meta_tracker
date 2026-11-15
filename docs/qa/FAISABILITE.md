# Rapport de faisabilité — jalon J0

> Date : 2026-11-15, 08:20 UTC. Rédigé par le director (L6), à la demande de l'humain : la campagne est close à 24 h au lieu de 48 h.
> Source : `python -m tracker.probe analyze <runs> --dispatch-as-schedule-since 2026-11-14T08:17:00Z` sur la branche `j0-results` (29 passages, 28 exploités, du 2026-11-13 15:27 au 2026-11-15 07:17 UTC), spec v2.5 §8.
> Limites : pas d'archive brute dans l'analyse (J0-3 et J0-11 non mesurables ici) ; aucun jour UTC complet sous la sonde horaire, donc le volume journalier est une estimation sur fenêtre (J0-5 « à arbitrer »).

## Verdict

**Go pour le MVP, avec deux conditions** : collecter **toutes les 2 h** (pas 3 h) et **réduire l'empreinte en base** (délai de grâce et classements, voir J0-10).

## Critères

| Critère | Verdict | Mesure |
|---|---|---|
| J0-1 Accès API | go | 28 033 requêtes, 99,98 % en 2xx, 0 × 403, 0 × 429, 0 × 5xx, 3 timeouts |
| J0-2 Classement | go | 1 000 joueurs à chaque passage, 1 page |
| J0-3 Contenu du battlelog | non mesurable (sans archive brute) | 30 entrées par log dans 93 % des lectures (jusqu'à 120 parfois) ; 73,6 % des combats en `pathOfLegend`, **9,8 % en `unknown`** à identifier |
| J0-4 Cadence | **go sous condition : 2 h** | combats manqués estimés (M20, seuil 3 %) : 1 h 0 % ; **2 h 0,26 %** ; **3 h 4,5 %** ; 4 h 9,9 % ; 6 h 19,4 %. Joueurs avec trou : 2 h 0,9 %, 3 h 2,2 % |
| J0-5 Volume réel | à arbitrer | ≈ 20 200 combats uniques le 14/11 ; par joueur et par jour (tous types) : médiane 16, p90 56, p99 105, max 187 |
| J0-6 Déduplication | go | 20 525 paires vues des deux côtés, p99.9 de l'écart = 1 s, 0 conflit de deck ; 273 fusions grâce à la tolérance ±2 s (D39) |
| J0-7 Durée | go | passage p95 = 113 s, job p95 = 131 s |
| J0-8 Minutes Actions | go | ≈ 930 min/mois à 2 h (quota privé : 2 000) |
| J0-9 Déclencheur | go | cron-job.org : 26 créneaux sur 26, retard p50 24 s, p95 48 s |
| J0-10 Taille de la base | **no-go en l'état** | 7,94 Mo/jour (combats 6,93 + classements 0,96 à 2 h) ; pic à 42 j (saison de 35 j + 7 j de grâce) = 353 Mo, **70,7 %** du quota |
| J0-11 Taille de l'archive | non mesurable | — |
| J0-12 Rotation du Top 1000 | go | ≈ 75 entrées et sorties par 3 h (min 40, max 183) |

## Options pour J0-10 (pic, part fixe 20 Mo + jours × volume)

| Option | Pic | Quota |
|---|---|---|
| Règle actuelle (42 j) | 353 Mo | 70,7 % |
| Grâce 3 j (38 j) | 322 Mo | 64,3 % |
| Classements gardés 7 j (42 j) | 320 Mo | 64,0 % |
| **Grâce 3 j + classements 7 j** | **292 Mo** | **58,4 %** |
| Grâce 1 j + classements 7 j | 278 Mo | 55,6 % |

Recommandation : **grâce 3 j + classements 7 j** (sous la cible de 60 %, et 3 jours restent pour l'archivage de saison v0.2.1).

## À faire après la revue

1. Confirmer `COLLECT_INTERVAL_H = 2` (config et job cron-job.org de la collecte en `17 */2 * * *`).
2. Spec v2.6 : grâce de purge et conservation des classements selon la décision.
3. Identifier le type `unknown` sur l'archive brute (workflow, après fusion sur `main`).
4. Mesurer J0-5 et J0-10 sur deux jours complets pendant les 7 premiers jours du MVP (critère de sortie du MVP).
