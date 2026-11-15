# Roadmap — Clash Royale Meta Tracker

> Propriétaire : **director**. Mise à jour à chaque revue de jalon.
> Adaptation du studio à un outil data (D1) : le « GDD » devient la **spécification fonctionnelle** `docs/GDD.md`. Elle définit les métriques M… : formules, seuils chiffrés et clés de la config Python (D12).

| Jalon | Objectif | Contenu | Critère de sortie | Statut |
|-------|----------|---------|-------------------|--------|
| J0 — Faisabilité | Prouver qu'une session cloud peut lire l'API | clé API + proxy, classement Path of Legends, 1 battlelog, mesure du volume réel | Rapport `docs/qa/FAISABILITE.md` avec des chiffres mesurés : nb de combats par joueur et par jour, taux de doublons, durée d'une collecte | en cours (sonde 48 h jusqu'au 16/11) |
| MVP — Collecte fiable | Constituer l'historique (P1) | workflow GitHub Actions 4×/jour, déduplication, tables Supabase, rapport de qualité de collecte | **7 jours consécutifs** collectés, sans trou ni doublon, couverture ≥ 90 % des joueurs visés, vérifiés par le QA | à venir |
| v0.2 — Rapport quotidien | Premier « qu'est-ce qui bouge » | usage et winrate par carte, segments Top 100/500/1000, moyennes 3/7/14 j, deltas, signaux RISING/FALLING/ANOMALY, snapshot JSON, rapport par tâche planifiée Claude | 7 rapports consécutifs, tous les chiffres du rapport retrouvés dans le snapshot | à venir |
| v0.2.1 — Archivage de saison | Garder l'essentiel de chaque saison après la purge des combats (D46) | à la fin de chaque saison CR : export compact des données essentielles (à définir : usage et winrate par carte et par deck, segments, tendances), versionné ; la purge ne supprime jamais une saison non archivée | 1 saison archivée et relue, retrouvable sans la base | à venir |
| v0.3 — Decks et synergies | Méta au-delà des cartes | hash de deck canonique, archétypes et variantes, co-occurrence P(B\|A) et son évolution, NEW_DECK_EMERGING, alertes (webhook Discord) | décisions de seuils validées sur ≥ 14 j de données | à venir |
| v0.4 — Lecture | Consulter sans lire du Markdown | site Next.js sur Vercel ; **site v1 (méta des cartes, public) avancé en parallèle de v0.2 (D53)** ; v0.4 = decks, pages carte/deck complètes | à définir | site v1 en cadrage |
| v1 — Prédiction | Anticiper J+7 | modèle simple (régression/momentum), score de confiance, backtest | backtest sur ≥ 4 semaines | à venir |

## Jalon en cours
**J0 — Faisabilité.** Le risque n°1 du document source est la disponibilité et la qualité des données. On le lève avant d'écrire la moindre statistique.

## Orientation technique retenue (D5, remplace D2 ; à détailler par game-architect)

```text
 GitHub Actions — cron toutes les 6 h (déterministe, sans LLM)
   python -m tracker.collect   classement Path of Legends + battlelogs + dédup
   python -m tracker.quality   couverture, doublons, erreurs, taille de la base
        │  upsert
        ▼
 Supabase (Postgres managé)
   players, player_rankings, battles (decks en int[8]), collection_runs
   card_daily_stats, deck_daily_stats, … (agrégats)
   snapshots (JSON du jour), reports (Markdown du jour)
        ▲                                   │ lecture seule (clé anon + RLS)
        │                                   ▼
 GitHub Actions — 1×/jour après la         Vercel — site Next.js (v0.4)
 dernière collecte :                        méta du jour, pages carte/deck, rapports
   python -m tracker.analyze → snapshot
   commit data/snapshots/AAAA-MM-JJ.json
        │
        ▼
 Tâche planifiée Claude cloud — 1×/jour
   lit le snapshot dans le repo (aucun secret nécessaire)
   écrit reports/AAAA-MM-JJ.md et le pousse
        │
        ▼
 GitHub Actions — à l'arrivée d'un rapport : upsert dans Supabase.reports
```

| Source | Version retenue |
|---|---|
| Collector Python + Celery/Redis/cron | script Python dans un workflow GitHub Actions planifié |
| PostgreSQL | **Supabase** (offre gratuite au départ) |
| Analytics Engine + Trend Engine | `tracker/analyze.py` (SQL + pandas), seuils dans la config Python (D12) |
| AI Analyst (API LLM) | tâche planifiée Claude cloud : elle lit le snapshot et écrit le rapport |
| REST API (FastAPI) | aucune : Next.js lit Supabase (PostgREST) en lecture seule |
| Dashboard Next.js + Recharts | **Vercel**, v0.4 |
| Notifications | v0.3 : webhook Discord envoyé par le workflow d'alertes |

Secrets : `CR_API_TOKEN` et `SUPABASE_DB_URL` (D16) dans les secrets GitHub Actions. Vercel n'a que la clé anon (lecture seule via RLS). La session Claude n'a **aucun** secret.

Points durs à vérifier en J0 :
- **Clé API liée à une IP.** Les runners GitHub n'ont pas d'IP fixe. Piste : le proxy RoyaleAPI (`proxy.royaleapi.dev`) avec une clé créée pour son IP.
- **Le battlelog ne garde que les ~25 à 30 derniers combats.** D'où une collecte toutes les 6 h. La fréquence sera fixée sur les mesures de J0. Le cron GitHub peut avoir du retard : on mesure l'écart réel.
- **Quota Supabase gratuit : 500 Mo de base.** Une table `battle_cards` normalisée ferait environ 160 000 lignes par jour, soit environ 10 Mo par jour : la base serait pleine en moins de 2 mois. D'où D6 : une ligne par combat, decks en `int[]`. La spec v1 estime ~3,2 Mo par jour (fourchette 1,8 à 6,3), soit ~110 jours avant 70 % du quota (D8). Remesuré à 343 o/combat : ~95 jours (D15). L'archive brute va dans des GitHub Releases (D9). Voir Q6.
- **Pause de Supabase** : un projet gratuit inactif 7 jours est mis en pause. Les écritures toutes les 6 h suffisent à l'éviter.
- **Minutes GitHub Actions** : illimitées si le repo est public, 2 000 min par mois s'il est privé. 4 collectes de ~5 à 10 min par jour, soit ~600 à 1 200 min par mois : à mesurer.
- **Vercel Hobby** : réservé à un usage non commercial.

## Revues de jalon
_(aucune pour l'instant)_
