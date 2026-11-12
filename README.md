# Clash Royale Meta Tracker

Détection des évolutions du méta de Clash Royale à partir de l'API officielle.
Architecture cible : [`docs/architecture.md`](docs/architecture.md). Décisions prises : [`docs/decisions.md`](docs/decisions.md).

**État : Phase 1 — Collecte.** Objectif : un historique fiable, fréquent et correctement dédupliqué des combats du Top 1000.

## Ce que fait un passage de collecte

1. rafraîchit le catalogue de cartes (`/cards`) ;
2. récupère le classement (Path of Legend global par défaut) et l'historise (`ranking_snapshots`) ;
3. récupère le battlelog de chaque joueur (concurrence + limite de débit + retries) ;
4. calcule un `battle_id` déterministe, identique quel que soit le battlelog d'origine → déduplication ;
5. stocke le combat brut (`battles.raw`), les participants, les 8 cartes normalisées, la tour, le deck canonique ;
6. enregistre qui a « vu » chaque combat (`battle_observations`) et journalise le passage (`collection_runs`).

Un passage est idempotent : on peut en lancer autant que voulu par jour.

## Démarrage

```bash
cp .env.example .env          # renseigner CR_API_TOKEN
docker compose up -d          # PostgreSQL + collecteur toutes les 4 h
docker compose run --rm collector check   # rapport qualité des données
```

Sans Docker :

```bash
pip install -e ".[dev]"
export DATABASE_URL=postgresql://crmeta:crmeta@localhost/crmeta CR_API_TOKEN=...
crmeta init-db
crmeta collect                # un passage
crmeta collect --every 240    # en boucle
crmeta check
```

⚠️ Les clés de l'API Supercell sont liées à des IP fixes. Sur un hébergement à IP dynamique, utiliser
`CR_API_BASE_URL=https://proxy.royaleapi.dev/v1` et whitelister l'IP du proxy sur la clé.

## Tests

```bash
TEST_DATABASE_URL=postgresql://user:pass@localhost/crmeta_test pytest
```

Les tests de parsing tournent sans base ; les tests d'intégration (déduplication, échantillonnage, passage complet
avec API simulée) nécessitent PostgreSQL et sont exécutés en CI.

## Schéma (Phase 1)

| Table | Rôle |
|---|---|
| `collection_runs` | journal de chaque passage (volumes, échecs, statut) |
| `players`, `ranking_snapshots` | joueurs et historique du classement (segmentation Top 100/500/1000) |
| `battles` | un combat réel, dédupliqué, avec le JSON brut |
| `battle_participants` | camp, couronnes, résultat, deck_hash |
| `battle_cards`, `battle_support_cards` | 8 lignes par deck (+ niveau d'évolution), tour |
| `decks` | deck canonique (cartes triées → hash) |
| `battle_observations` | quel joueur suivi a vu quel combat |
| `v_sampled_battles` | règle « 10 combats les plus récents du jour par joueur » |
