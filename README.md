# Clash Royale Meta Tracker

Collecteur déterministe des combats Path of Legends du Top 1000 mondial (API officielle Clash Royale
via le proxy RoyaleAPI), pour repérer tôt les cartes et decks qui montent dans le méta.

- Spécification fonctionnelle : `docs/GDD.md` · Architecture : `docs/ARCHITECTURE.md` · Tâches : `docs/TASKS.md`
- Pilotage du projet : `docs/studio/` (vision, roadmap, décisions, questions)

## Démarrer

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
python -m pytest                  # hors réseau, aucun secret
python -m tracker.probe --check   # idem : tracker.collect, tracker.quality
```

## Exécution en production

| Workflow | Rôle | Secrets / variables |
|---|---|---|
| `.github/workflows/ci.yml` | tests à chaque push | aucun |
| `.github/workflows/probe.yml` | sonde J0 (manuelle, horaire si `PROBE_ENABLED=true`) | `CR_API_TOKEN` |
| `.github/workflows/collect.yml` | collecte MVP toutes les 6 h (si `COLLECT_ENABLED=true`) | `CR_API_TOKEN`, `SUPABASE_DB_URL` |

Ne jamais coller de clé dans le code, le chat ou les issues : les secrets se créent dans
Settings → Secrets and variables → Actions.
