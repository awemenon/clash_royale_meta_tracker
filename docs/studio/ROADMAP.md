# Roadmap — Clash Royale Meta Tracker

> Propriétaire : **director**. Mise à jour à chaque revue de jalon.
> Adaptation du studio à un outil data (D1) : le « GDD » devient la **spécification fonctionnelle** `docs/GDD.md`. Elle définit les métriques M… : formules, seuils chiffrés et clés de la config Python (D12).

| Jalon | Objectif | Contenu | Critère de sortie | Statut |
|-------|----------|---------|-------------------|--------|
| J0 — Faisabilité | Prouver qu'une session cloud peut lire l'API | clé API + proxy, classement Path of Legends, 1 battlelog, mesure du volume réel | Rapport `docs/qa/FAISABILITE.md` avec des chiffres mesurés : nb de combats par joueur et par jour, taux de doublons, durée d'une collecte | **fait** (revue du 2026-11-15) |
| MVP — Collecte fiable | Constituer l'historique (P1) | workflow GitHub Actions toutes les 2 h (D62), déduplication, tables Supabase, rapport de qualité de collecte | **7 jours consécutifs** collectés, sans trou ni doublon, couverture ≥ 90 % des joueurs visés, vérifiés par le QA | **en cours** |
| v0.2 — Rapport quotidien | Premier « qu'est-ce qui bouge » | usage et winrate par carte, segments Top 100/500/1000, moyennes 3/7/14 j, deltas, signaux RISING/FALLING/ANOMALY, snapshot JSON, rapport par tâche planifiée Claude | 7 rapports consécutifs, tous les chiffres du rapport retrouvés dans le snapshot | à venir |
| v0.2.1 — Archivage de saison | Garder l'essentiel de chaque saison après la purge des combats (D46) | à la fin de chaque saison CR : export compact des données essentielles (à définir : usage et winrate par carte et par deck, segments, tendances), versionné ; la purge ne supprime jamais une saison non archivée | 1 saison archivée et relue, retrouvable sans la base | à venir |
| v0.3 — Decks et synergies | Méta au-delà des cartes | hash de deck canonique, archétypes et variantes, co-occurrence P(B\|A) et son évolution, NEW_DECK_EMERGING, alertes (webhook Discord) | décisions de seuils validées sur ≥ 14 j de données | à venir |
| v0.4 — Lecture | Consulter sans lire du Markdown | site Astro statique sur Vercel (D55) ; **site v1 (méta des cartes, public) avancé en parallèle de v0.2 (D53)** ; v0.4 = decks, pages carte/deck complètes | à définir | site v1 en cadrage |
| v1 — Prédiction | Anticiper J+7 | modèle simple (régression/momentum), score de confiance, backtest | backtest sur ≥ 4 semaines | à venir |

## Jalon en cours
**MVP — Collecte fiable.** J0 a levé le risque n°1 (accès et qualité des données). Reste à prouver la régularité : 7 jours consécutifs valides, vérifiés par le QA.

## Orientation technique retenue (D5, remplace D2 ; à détailler par game-architect)

```text
 GitHub Actions — toutes les 2 h via cron-job.org (déterministe, sans LLM, D40, D62)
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
 GitHub Actions — 1×/jour après la         Vercel — site Astro statique (D55)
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
| REST API (FastAPI) | aucune : le site lit au build des JSON commités, sans clé (D55) |
| Dashboard Next.js + Recharts | site **Astro** statique sur **Vercel** (site v1 dès maintenant, D53, D55) |
| Notifications | v0.3 : webhook Discord envoyé par le workflow d'alertes |

Secrets : `CR_API_TOKEN` et `SUPABASE_DB_URL` (D16) dans les secrets GitHub Actions. Vercel n'a que la clé anon (lecture seule via RLS). La session Claude n'a **aucun** secret.

Points durs à vérifier en J0 :
- **Clé API liée à une IP.** Les runners GitHub n'ont pas d'IP fixe. Piste : le proxy RoyaleAPI (`proxy.royaleapi.dev`) avec une clé créée pour son IP.
- **Le battlelog ne garde que les ~25 à 30 derniers combats.** Mesuré en J0 : il faut collecter toutes les 2 h (D62). Le cron GitHub peut avoir du retard : on mesure l'écart réel.
- **Quota Supabase gratuit : 500 Mo de base.** Une table `battle_cards` normalisée ferait environ 160 000 lignes par jour, soit environ 10 Mo par jour : la base serait pleine en moins de 2 mois. D'où D6 : une ligne par combat, decks en `int[]`. La spec v1 estime ~3,2 Mo par jour (fourchette 1,8 à 6,3), soit ~110 jours avant 70 % du quota (D8). Remesuré à 343 o/combat : ~95 jours (D15). L'archive brute va dans des GitHub Releases (D9). Voir Q6.
- **Pause de Supabase** : un projet gratuit inactif 7 jours est mis en pause. Les écritures toutes les 2 h suffisent à l'éviter.
- **Minutes GitHub Actions** : illimitées si le repo est public, 2 000 min par mois s'il est privé. 4 collectes de ~5 à 10 min par jour, soit ~600 à 1 200 min par mois : à mesurer.
- **Vercel Hobby** : réservé à un usage non commercial.

## Revues de jalon

### J0 — Faisabilité (revue du 2026-11-15)
- **Livré :** sonde horaire de 24 h (28 passages exploités, campagne close à 24 h au lieu de 48 h à la demande de l'humain), analyse `probe analyze`, rapport `docs/qa/FAISABILITE.md`. En avance sur la roadmap : pipeline de collecte MVP, rejeu, purge par saison, agrégats de cartes et site v1 (D53).
- **Ce que les mesures ont montré :** accès API fiable (99,98 % de 2xx), 1 000 joueurs à chaque passage, déduplication sans conflit de deck, passage en moins de 2 min. Une collecte toutes les 6 h (hypothèse de départ) aurait manqué ≈ 19 % des combats ; 3 h en manque 4,5 % ; 2 h, 0,26 %. Volume ≈ 7,9 Mo par jour, plus du double de l'estimation initiale.
- **Écarts à la vision :** aucun. P1 (historique fiable) impose la cadence de 2 h ; P4 (coût nul) tient : ≈ 930 min Actions par mois sur 2 000, offre Supabase gratuite.
- **Décision de l'humain (D62) :** go pour la mise en production, collecte toutes les **2 h**, délai de grâce de purge de **3 jours**. Pic estimé de la base : 322 Mo, 64,3 % du quota (zone « sous condition », sous le seuil d'alerte de 70 %).
- **Reporté :** conservation des classements à 7 jours (levier pour passer sous 60 %, Q14), à décider sur les mesures des premiers jours du MVP et avant le premier pic (purge de la saison de novembre le 2026-12-10) ; type de combat `unknown` (9,8 %) à identifier sur l'archive brute après la fusion ; J0-3 et J0-11 non mesurés ; J0-5 et J0-10 à remesurer sur deux jours complets pendant le MVP.
