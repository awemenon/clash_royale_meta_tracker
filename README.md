# Clash Royale Meta Tracker

Collecteur déterministe des combats Path of Legends du Top 1000 mondial (API officielle Clash Royale
via le proxy RoyaleAPI), pour repérer tôt les cartes et decks qui montent dans le méta.

- Spécification fonctionnelle : `docs/GDD.md` · Architecture : `docs/ARCHITECTURE.md` · Tâches : `docs/TASKS.md`
- Pilotage du projet : `docs/studio/` (vision, roadmap, décisions, questions)

## Démarrer

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
python -m pytest                    # hors réseau, aucun secret
python -m tracker.collect --check   # idem : tracker.quality, tracker.analyze, tracker.probe
```

## Exécution en production

| Workflow | Rôle | Déclencheur | Secrets / variables |
|---|---|---|---|
| `.github/workflows/ci.yml` | tests à chaque push (hors commits de `data/`) | push, PR, manuel | aucun |
| `.github/workflows/collect.yml` | collecte MVP **toutes les 2 h** (`17 */2 * * *` UTC), qualité, purge par saison | cron-job.org (`workflow_dispatch`, `trigger=schedule`) ; cron GitHub de secours toutes les 6 h ; si `COLLECT_ENABLED=true` | `CR_API_TOKEN`, `SUPABASE_DB_URL` |
| `.github/workflows/site-data.yml` | agrégats de cartes, commit de `data/`, déploiement Vercel | cron-job.org à 03:50 UTC (`workflow_dispatch` seul) ; si `SITE_DATA_ENABLED=true`, sur `main` | `CR_API_TOKEN`, `SUPABASE_DB_URL`, `VERCEL_DEPLOY_HOOK_URL` |
| `.github/workflows/j0-aggregates.yml` | agrégats de démonstration sur les données de la sonde J0 (campagne close) | manuel | aucun (`GITHUB_TOKEN`) |

La sonde J0 est retirée (T21) : plus de workflow de sonde. La branche `j0-results` et la release
`j0-probe` restent, lues par `j0-aggregates.yml`.

Ne jamais coller de clé dans le code, le chat ou les issues : les secrets se créent dans
Settings → Secrets and variables → Actions.
