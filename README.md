# Clash Royale Meta Tracker

Collecteur déterministe des combats Path of Legends du Top 1000 mondial (API officielle Clash Royale
via le proxy RoyaleAPI), pour repérer tôt les cartes et decks qui montent dans le méta, et site public
statique (Astro, Vercel) sur la méta des cartes.

- Spécification fonctionnelle : `docs/GDD.md` · Architecture : `docs/ARCHITECTURE.md` · Tâches : `docs/TASKS.md`
- Pilotage du projet : `docs/studio/` (vision, roadmap, décisions, questions)

## Démarrer

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
python -m pytest                    # hors réseau, aucun secret
python -m tracker.collect --check   # idem : tracker.quality, tracker.analyze, tracker.probe

cd site && npm ci && npm test
SITE_ALLOW_FIXTURE=1 npm run build  # sans data/, le build n'utilise la fixture synthétique qu'avec cette variable
```

## Exécution en production

| Workflow | Rôle | Déclencheur | Secrets / variables |
|---|---|---|---|
| `.github/workflows/ci.yml` | tests Python, contrat Postgres (base jetable), site (vitest, build sur la fixture) | push (hors commits de `data/`), PR, manuel | aucun |
| `.github/workflows/collect.yml` | collecte MVP **toutes les 2 h** (`17 */2 * * *` UTC), qualité (M26), purge par saison (M27, garde de gel) | cron-job.org (`workflow_dispatch`, corps `{"ref":"main","inputs":{"trigger":"schedule"}}`) ; cron GitHub de secours toutes les 6 h ; planifié actif si `COLLECT_ENABLED=true` | secrets `CR_API_TOKEN`, `SUPABASE_DB_URL` ; variables `COLLECT_ENABLED`, `CR_API_BASE_URL` (facultative) |
| `.github/workflows/site-data.yml` | référentiel des cartes, agrégats et snapshot, commit de `data/`, Deploy Hook Vercel (seulement après un commit poussé) | cron-job.org à 03:50 UTC (`workflow_dispatch` seul, corps `{"ref":"main"}`) ; tourne seulement si `SITE_DATA_ENABLED=true` **et** sur `main` | secrets `CR_API_TOKEN`, `SUPABASE_DB_URL`, `VERCEL_DEPLOY_HOOK_URL` ; variable `SITE_DATA_ENABLED` |
| `.github/workflows/j0-aggregates.yml` | agrégats de démonstration sur les données de la campagne J0 close ; jamais publiés en production | manuel, sur une branche de travail | aucun (`GITHUB_TOKEN`) |

La sonde J0 est retirée (T21) : il n'y a plus de workflow de sonde ni de variable `PROBE_ENABLED`. La
branche `j0-results` et la release `j0-probe` restent, lues par `j0-aggregates.yml`. Le site public est
publié sur les données de la collecte, à partir du premier jour clos et valide.

## Base Supabase : migrations

Appliquer dans le SQL Editor, **dans l'ordre des noms**, une seule fois chacune (chaque fichier est une
transaction ; une seconde application échoue sans rien modifier) :

1. `supabase/migrations/20261112000000_mvp_schema.sql` (appliquée le 2026-11-13) ;
2. `supabase/migrations/20261114000000_card_stats.sql` (agrégats de cartes ; `anon` ne lit plus que les agrégats) ;
3. `supabase/migrations/20261115000000_quality_daily_runs_degraded_m20.sql` (colonne `runs_degraded_m20`).

Mise en service (actions humaines, dans l'ordre) : `docs/ARCHITECTURE.md` §11.9.

Ne jamais coller de clé dans le code, le chat ou les issues : les secrets se créent dans
Settings → Secrets and variables → Actions.
