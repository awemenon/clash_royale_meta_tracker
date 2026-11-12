# Roadmap — Clash Royale Meta Tracker

> Propriétaire : **director**. Mise à jour à chaque revue de jalon.
> Adaptation du studio à un outil data (D1) : le « GDD » devient la **spécification fonctionnelle** `docs/GDD.md`. Elle définit les métriques M… : formules, seuils chiffrés et clés de `src/config`.

| Jalon | Objectif | Contenu | Critère de sortie | Statut |
|-------|----------|---------|-------------------|--------|
| J0 — Faisabilité | Prouver qu'une session cloud peut lire l'API | clé API + proxy, classement Path of Legends, 1 battlelog, mesure du volume réel | Rapport `docs/qa/FAISABILITE.md` avec des chiffres mesurés : nb de combats par joueur et par jour, taux de doublons, durée d'une collecte | en cours (cadrage) |
| MVP — Collecte fiable | Constituer l'historique (P1) | collecte planifiée 4×/jour, déduplication, stockage par jour, rapport de qualité de collecte | **7 jours consécutifs** collectés, sans trou ni doublon, couverture ≥ 90 % des joueurs visés, vérifiés par le QA | à venir |
| v0.2 — Rapport quotidien | Premier « qu'est-ce qui bouge » | usage et winrate par carte, segments Top 100/500/1000, moyennes 3/7/14 j, deltas, signaux RISING/FALLING/ANOMALY, snapshot JSON, rapport Claude | 7 rapports consécutifs, tous les chiffres du rapport retrouvés dans le snapshot | à venir |
| v0.3 — Decks et synergies | Méta au-delà des cartes | hash de deck canonique, archétypes et variantes, co-occurrence P(B\|A) et son évolution, NEW_DECK_EMERGING, alertes (webhook Discord) | décisions de seuils validées sur ≥ 14 j de données | à venir |
| v0.4 — Lecture | Consulter sans lire du Markdown | page HTML statique générée (artifact ou GitHub Pages) | à définir | à venir |
| v1 — Prédiction | Anticiper J+7 | modèle simple (régression/momentum), score de confiance, backtest | backtest sur ≥ 4 semaines | à venir |

## Jalon en cours
**J0 — Faisabilité.** Le risque n°1 du document source est la disponibilité et la qualité des données. On le lève avant d'écrire la moindre statistique.

## Orientation technique retenue au cadrage (D2, à détailler par game-architect)

```text
 Tâche planifiée Claude cloud (toutes les 6 h, nouvelle session à chaque déclenchement)
        │
        ▼
 Session Claude Code sur le repo
        │  1. python -m tracker.collect      ← déterministe : classement + battlelogs + dédup
        │  2. python -m tracker.quality      ← couverture, doublons, erreurs → data/quality/
        │  3. (1 fois/jour) python -m tracker.analyze → data/snapshots/AAAA-MM-JJ.json
        │  4. (1 fois/jour) Claude lit le snapshot → reports/AAAA-MM-JJ.md
        │  5. git commit + push
        ▼
 Repo GitHub = base de données + historique + rapports
   data/raw/AAAA-MM-JJ/*.jsonl.gz   combats normalisés, 1 ligne par combat
   data/snapshots/*.json            agrégats du jour (seule entrée de Claude)
   reports/*.md                     rapport interprété
```

Ce qui remplace quoi par rapport au document source :

| Source | Version simplifiée |
|---|---|
| Collector Python + Celery/Redis/cron | script Python lancé par la tâche planifiée |
| PostgreSQL (5 tables) | fichiers JSONL.gz partitionnés par jour, requêtés avec **DuckDB** (SQL sans serveur) |
| Analytics Engine + Trend Engine | `tracker/analyze.py` (pandas/DuckDB) et `src/config` pour les seuils |
| AI Analyst (API LLM) | **la session Claude elle-même**, qui lit le snapshot |
| REST API + Next.js + Recharts | rapports Markdown dans le repo, page statique en v0.4 |
| Notifications | v0.3 : webhook Discord, ou notification push de la tâche planifiée |

Points durs connus, à vérifier en J0 :
- **Clé API liée à une IP.** Les sessions cloud n'ont pas d'IP fixe. Piste : le proxy communautaire RoyaleAPI (`proxy.royaleapi.dev`), avec une clé créée pour son IP. La clé est enregistrée comme *network secret* de l'environnement : le proxy de la session l'injecte, donc elle n'apparaît jamais dans le repo.
- **Le battlelog ne garde que les ~25 à 30 derniers combats.** D'où une collecte toutes les 6 h. La fréquence réelle sera fixée sur les mesures de J0.
- **Volume** : environ 1 000 appels par passage. Le débit et les erreurs 429 sont à mesurer.
- **Taille du repo** : environ 200 octets par combat normalisé, soit environ 2 Mo par jour avant compression. Une branche `data` est à prévoir si ça grossit.

## Revues de jalon
_(aucune pour l'instant)_
