# Architecture — Clash Royale Meta Tracker (J0 et MVP)

> Propriétaire : **game-architect**. Découle de `docs/GDD.md` spec v1.2 (spec fonctionnelle, M1–M26)
> et des décisions D5–D13. Périmètre : J0 (Faisabilité) et MVP (Collecte fiable).
> Les jalons v0.2+ ne sont qu'anticipés (§10), pas construits.

## 1. Stack et commandes

| Élément | Choix | Pourquoi |
|---|---|---|
| Langage | Python 3.12 | Imposé. Collecte et qualité sont du code déterministe (P2). |
| HTTP | `httpx` (`AsyncClient`) | Asynchrone natif pour 8 requêtes en vol, timeouts fins, `MockTransport` pour tester hors réseau sans dépendance de plus. |
| Postgres (MVP) | `psycopg` 3 (`psycopg[binary]`), extra `postgres` | Il faut du SQL arbitraire : `ON CONFLICT … DO UPDATE` avec `OR`/`COALESCE` (M10), `RETURNING (xmax = 0)`, `pg_database_size()` (M25), jointure de quasi-doublons (M12), transactions. `supabase-py` passe par PostgREST : ces opérations demanderaient des fonctions RPC côté base, plus une clé service JWT. Un seul secret : `SUPABASE_DB_URL`. |
| Tests | `pytest` | Aucun plugin : les tests async utilisent `asyncio.run`. |
| Orchestration | GitHub Actions, déclenché par cron-job.org (`workflow_dispatch`, D38) ; cron GitHub en secours | Imposé (D5). Pas de FastAPI, Redis, Celery, Docker ni Kubernetes. Le cron GitHub seul est trop lacunaire (D38). |

Dépendances d'exécution : **httpx** seulement pour J0 ; **+ psycopg** pour le MVP.

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"            # httpx + pytest + psycopg
python -m pytest                   # tests hors réseau, aucun secret
python -m tracker.probe --check    # idem collect / quality : vérifie l'installation et la config
python -m tracker.probe run --offline tests/fixtures --out out/local   # (après T9) sonde sur fixtures
python -m tracker.probe analyze --input <checkout j0-results>/runs --out out/j0.json   # (après T11)
python -m tracker.collect --storage files --data-dir out/db            # (après T15) collecte locale
python -m tracker.quality --storage files --data-dir out/db            # (après T16)
```

Pas d'étape de build. « Démarrer » = `--check` (squelette) puis `run`.

## 2. Arborescence

```text
pyproject.toml                 dépendances, extras postgres/dev, config pytest
tracker/
  config.py                    TOUTES les constantes de la spec (noms exacts) + clés d'architecture, config_hash()
  models.py                    dataclasses : RankingEntry, ApiResult, BattleRow, PlayerState, RunMetrics, UpsertResult…
  ids.py                       battle_id (M9), deck_hash (M13)                         [implémenté]
  normalize.py                 normalize_tag, parse_battle_time [implémentés] ; classify_entry, normalize_battle,
                               pack_levels, pack_variants (M7, M8, M14)                 [T1, T2]
  api.py                       TokenBucket, backoff_delay, CircuitBreaker, ApiClient (M4, M5, M18)   [T3, T4]
  fake_api.py                  transport httpx simulé sur un répertoire de fixtures    [T4]
  fetch.py                     passage de lecture commun : classement + battlelogs (M1, M4, M17)     [T5, T6]
  archive.py                   ArchiveWriter jsonl.gz, read_archive, release_tag_for (M16)          [T7]
  quality.py                   métriques pures M17–M25 + `python -m tracker.quality` (M26)          [T8, T16]
  probe.py                     `python -m tracker.probe run|analyze` (J0)                           [T9, T11]
  probe_analyze.py             analyses inter-passages J0 (cadences simulées, Δt…)                  [T11]
  collect.py                   `python -m tracker.collect` (MVP)                                    [T15, T17]
  cli.py                       --check, annotations ::warning:: / ::error::
  storage/
    base.py                    Protocol `Storage` (interface)
    files.py                   FileStorage (J0, tests)                                [T13]
    postgres.py                PostgresStorage (MVP, psycopg)                         [T14]
tests/
  conftest.py, test_ids.py, test_config.py, test_skeleton.py
  fixtures/                    classement paginé, 3 battlelogs, corps d'erreur ; voir fixtures/README.md
supabase/migrations/20261112000000_mvp_schema.sql
.github/workflows/ci.yml, probe.yml, collect.yml
```

## 3. Flux de données

```text
              ┌──────────────── tracker.fetch (commun J0 / MVP) ───────────────┐
 API CR  ──►  │ classement (pages, curseur) ──► battlelogs ×1000 (8 en vol,    │
 via proxy    │                                 seau 10 req/s, retries, 403,   │
              │                                 coupe-circuit)                  │
              └──────────────────────────┬──────────────────────────────────────┘
                                         │ FetchResult (réponses brutes + statuts)
                 ┌───────────────────────┴───────────────────────┐
                 ▼ J0 : tracker.probe run                         ▼ MVP : tracker.collect
   summary.json + observations.jsonl.gz + raw.jsonl.gz    classify → normalize → dédup intra-passage
                 │                                         → Storage.upsert_battles / save_rankings /
                 │                                           save_players → metrics → run_status
                 ▼                                                         │
   branche j0-results (mesures)                       Supabase Postgres  ◄─┘   + archive jsonl.gz
   release j0-probe (archive brute)                                            → release archive-AAAA-MM
                 │                                                         │
                 ▼                                                         ▼
   tracker.probe analyze → JSON → qa-tester           tracker.quality → quality_daily (M26)
   → docs/qa/FAISABILITE.md
```

### Séparation logique pure / effets
- **Pur, testé hors réseau** : `ids`, `normalize`, `quality` (fonctions), `probe_analyze`, la dédup
  intra-passage et le calcul des compteurs dans `collect`. Entrées = dicts JSON des fixtures.
- **Effets** : `api` (réseau, transport injectable), `storage.*` (fichiers ou Postgres), `archive` (disque).
- Le stockage n'a **aucune** logique métier hormis la sémantique d'upsert M10 et les requêtes M12/M25.

### Pipeline d'un passage MVP (`tracker.collect`)
1. `begin_run` : ligne `running` **avant** tout appel ; toute ligne `running` antérieure → `abandoned` (M21).
2. Garde quota M25 : si `db_size_pct ≥ DB_SIZE_FAIL_RATIO` → `failed` sans écrire de combat.
3. `run_fetch` : classement (illisible → `failed`), puis battlelogs. `ForbiddenError` ou `CircuitOpenError` → `failed`.
4. Par log : `classify_entry` (compteurs `rejected_*`, répartition par `type` dans `notes`), puis
   `normalize_battle` avec le rang du passage (M15) et le côté observateur (`seen_by_*`).
5. Dédup intra-passage par `battle_id` : fusion `seen_by_a OR`, `seen_by_b OR`, rangs remplis ; un écart de
   couronnes ou de decks → `merge_conflicts` (M10). Compte `battles_dup_intra_run`, `cross_seen`.
6. `upsert_battles` (→ `battles_new`, `battles_dup_prev_runs`, `merge_conflicts`), `save_rankings`,
   M20 par joueur avec `players.last_battle_time_seen`, puis `save_players`, M24 avec `previous_ranking_tags`.
7. `count_quasi_duplicates(since = min(battle_time) du passage − QUASI_DUP_WINDOW_S)` (M12).
8. Archive jsonl.gz (M16) + `out/archive_ref.txt`. `db_size_bytes()` (M25), `cron_delay_s` (M22).
9. `run_status` (M21) → `finish_run`. `failed` → code de sortie 1 ; `degraded` → `::warning::` par seuil.
10. Le temps écoulé est vérifié entre les étapes : au-delà de `RUN_TIMEOUT_MIN` → `failed`.

`--replay ARCHIVE` remplace l'étape 3 par la lecture d'une archive (idempotence, reconstruction P2, §9.2).

## 4. Client API (M4, M5, M18)

- Base URL : `CR_API_BASE_URL` (variable de dépôt, facultative) sinon `https://proxy.royaleapi.dev/v1`.
- Jeton : `CR_API_TOKEN` lu dans l'environnement, envoyé en `Authorization: Bearer`. Jamais journalisé :
  le logger `httpx` est réduit à WARNING, `ApiClient.__repr__` n'expose pas le jeton, les messages d'erreur
  ne contiennent que le code HTTP et le chemin. GitHub masque en plus la valeur des secrets dans les logs.
- Concurrence : `asyncio.Semaphore(MAX_CONCURRENCY)` + **un** `TokenBucket(MAX_REQUESTS_PER_SECOND)` partagé.
- Retries (`RETRY_MAX_ATTEMPTS` tentatives au total) :
  - 429 → `bucket.pause(Retry-After ou RATE_LIMIT_COOLDOWN_S)` pour **toutes** les tâches, puis retry ;
  - 5xx, timeout (`REQUEST_TIMEOUT_S`), erreur réseau → `backoff_delay(n)` = `min(BASE × 2^(n−1) × (1 ± JITTER), MAX)` : jitter appliqué, puis plafond
    **absolu** `RETRY_BACKOFF_MAX_S` (D22) ;
  - 404 → `CallOutcome.NOT_FOUND`, sans retry ; 403 → `ForbiddenError` (arrêt immédiat).
- Coupe-circuit : `CircuitBreaker` sur les `ABORT_MIN_CALLS` premières requêtes logiques ; taux d'échec
  ≥ `ABORT_ERROR_RATE` → `CircuitOpenError`. Les 404 (`NOT_FOUND`) ne comptent **pas** comme échecs,
  ni pour le coupe-circuit (D24 (2)), ni pour `api_error_rate` (M18, D23 (3)).
- `ApiStats` alimente `requests_total`, `http_attempts`, `http_429`, `http_5xx`, `http_timeout`, `retries_total`.
- Tests : `httpx.MockTransport` + `tracker/fake_api.py` (sert les fixtures ; tag sans fichier → 404) ;
  horloge et `sleep` injectés dans `TokenBucket` pour des tests instantanés.

## 5. Stockage

Interface `tracker.storage.base.Storage` (Protocol) : `begin_run`, `finish_run`, `list_runs`,
`save_rankings`, `previous_ranking_tags`, `get_players`, `save_players`, `upsert_battles`,
`get_battles(ids)`, `count_quasi_duplicates`, `battles_per_day`, `db_size_bytes`, `upsert_quality_daily`,
`get_quality_daily(day)`, `close` (`get_battles` et `get_quality_daily` : D23 (1)).

| Implémentation | Usage | Détail |
|---|---|---|
| `FileStorage(dir)` | Tests, essais locaux, rejeu | Un JSON par table, réécrit à la fin de chaque méthode. `db_size_bytes()` → `None` (pas de quota). Volumes de test seulement. |
| `PostgresStorage()` | MVP | psycopg 3, une connexion, transaction par étape. Upsert M10 en `INSERT … ON CONFLICT (battle_id) DO UPDATE` (`seen_by_* = OR`, `rank_* = COALESCE`), `RETURNING (xmax = 0)` pour compter les insertions. |

Un même module de **tests de contrat** (`tests/test_storage_contract.py`) tourne sur les deux ; la variante
Postgres est sautée sauf si `TEST_DATABASE_URL` est défini. En CI, elle tourne sur le Postgres **préinstallé**
du runner `ubuntu-latest` (`sudo systemctl start postgresql`), sans conteneur (T14).

**J0 n'utilise pas de stockage** : la sonde n'a pas d'état entre passages. Toutes les mesures
inter-passages (M19 `dup_prev_runs`, M20, M22, M24, cadences simulées) sont calculées **après coup** par
`tracker.probe analyze` sur l'ensemble des passages publiés. C'est plus simple et c'est la seule façon de
simuler les cadences 2/3/4/6 h sur les mêmes données (§8 de la spec).

## 6. Schéma SQL du MVP

Fichier : `supabase/migrations/20261112000000_mvp_schema.sql` (appliqué et vérifié sur un PostgreSQL 16 local :
création, contraintes, RLS, droits de `anon`).

| Table | Clé | Index en plus | Remarques |
|---|---|---|---|
| `collection_runs` | `run_id` identity | `started_at` | Toutes les colonnes de §5.1, + `gh_run_id`, `gh_run_attempt`, `job_started_at`, `job_finished_at` (rapprochement exécutions GitHub ↔ lignes exigé au §9.2 ; durée du job M23, D20). `notes jsonb`. |
| `players` | `tag` (`COLLATE "C"`) | — | Technique : `last_battle_time_seen`, `last_fetch_run_id`, `first_seen_run_id`. Aucun profil. |
| `player_rankings` | `(run_id, rank)` | — | `tag` en `COLLATE "C"`. `rating` = `eloRating` [J0]. |
| `battles` | `battle_id` bigint | `battle_time` | `tag_a`, `tag_b` en `COLLATE "C"` ; decks `integer[]` avec `CHECK cardinality = 8` ; `CHECK tag_a < tag_b` ; `CHECK` winner ↔ couronnes ; `battle_type text` (valeur brute de l'API). |
| `quality_daily` | `day` | — | Agrégat M26, **table** écrite par `tracker.quality` (créneaux manqués et `days_to_warn` se calculent en Python). |

- **Ordre des tags (D19, M8)** : toutes les colonnes de tag joueur (`battles.tag_a`, `battles.tag_b`,
  `players.tag`, `player_rankings.tag`) sont déclarées `COLLATE "C"`. Avec `"C"`, Postgres compare les octets
  (`memcmp`, puis la longueur), ce qui est exactement l'ordre de `sorted()` sur des `str` ASCII utilisé par
  `tracker/ids.py` pour orienter `tag_a < tag_b`. Les tags normalisés (M8) étant ASCII, l'équivalence est
  stricte ; elle ne dépend plus de la collation par défaut de la base (une collation linguistique, ICU ou
  `en_US`, peut classer autrement, par ex. `'#a' < '#B'` est vrai en `und-x-icu`, faux en `"C"`).
  `tests/test_tag_order.py` vérifie l'ordre Python = ordre des octets sur ≈ 500 tags et que la migration
  déclare `COLLATE "C"` sur les 4 colonnes. Vérifié sur PostgreSQL 16 local : `('#9CQ2U8LG','#P0LYUQ8R')`
  accepté, l'ordre inverse rejeté par `battles_tag_order`.
- **Pas d'index sur `(tag_a, tag_b)`** : M12 borne la recherche par `battle_time ≥ since` (index existant), puis
  joint sur les tags dans cette fenêtre de quelques jours. Chaque index coûte ≈ 50 o/combat sur le quota.
- **Mesure locale** : 20 000 lignes synthétiques `battles` = **≈ 343 o/combat** (tas 260 o/ligne + 2 index),
  contre ≈ 300 o estimés au §5.2. À reprendre en J0-10 avec le volume réel.
- **RLS** : activée sur les 5 tables. `anon` : `SELECT` seul sur `battles`, `player_rankings`,
  `collection_runs`, `quality_daily` ; aucun droit sur `players`. Aucune politique d'écriture. Les écritures
  passent par `SUPABASE_DB_URL` (rôle propriétaire `postgres`, non soumis à la RLS).
- **Connexion** : URL du **pooler Supavisor en mode session** (port 5432, IPv4). La connexion directe Supabase
  est IPv6 seulement, injoignable depuis les runners GitHub.

## 7. Workflows GitHub Actions

| Fichier | Déclencheurs | Concurrence | Rôle |
|---|---|---|---|
| `ci.yml` | push, pull_request, manuel | — | `pip install -e .[dev]`, `pytest`, `--check` des 3 entrées. Aucun secret. |
| `probe.yml` | `workflow_dispatch` (cron-job.org, horaire, D38) + cron `17 * * * *` (= `PROBE_CRON`, secours) | `j0-probe`, sans annulation | Sonde J0 (D10). Le cron ne s'exécute que si la variable de dépôt `PROBE_ENABLED = true`. Timeout du job 40 min, au-delà de `RUN_TIMEOUT_MIN` = 30 (D29 (1)). |
| `collect.yml` | `workflow_dispatch` (entrée `trigger`, cron-job.org, D38) + cron `17 */6 * * *` (= `COLLECT_CRON`, secours) | `collect`, sans annulation | Collecte MVP puis `tracker.quality`. Passages planifiés actifs seulement si `COLLECT_ENABLED = true`. Timeout du job 40 min. |

- `tests/test_config.py` vérifie que les cron des YAML égalent `config.COLLECT_CRON` / `config.PROBE_CRON`.
- `tests/test_config.py` vérifie aussi que le `timeout-minutes` de chaque job de sonde et de collecte est
  strictement supérieur à `RUN_TIMEOUT_MIN` : le script s'arrête de lui-même et laisse sa trace (D29 (1)).
- Les cron GitHub ne tournent **que sur la branche par défaut** : les workflows doivent être fusionnés sur
  `main` avant J0. Le `workflow_dispatch` d'une autre branche reste possible depuis l'onglet Actions.
- Les variables `PROBE_ENABLED` / `COLLECT_ENABLED` permettent d'arrêter un cron **sans commit**. Un job
  sauté ne consomme aucune minute.
- `cron_delay_s` (M22) : `scheduled_at` est recalculé depuis le cron ; `JOB_STARTED_AT` (première étape du job)
  est transmis pour distinguer le retard du cron du temps d'installation.
- Durée du job (M23, D20) : la **dernière** étape de `collect.yml`, `Fin du job` (`if: always()`), lance
  `python -m tracker.collect --finalize-job --gh-run-id … --gh-run-attempt …`, qui écrit
  `collection_runs.job_finished_at` sur la ligne (`gh_run_id`, `gh_run_attempt`) sans appeler l'API.
  Durée du job = `job_finished_at − job_started_at` ; les minutes facturables de M23 en sont l'arrondi à la
  minute supérieure (les post-étapes des actions, quelques secondes, ne sont pas comptées). Sans ligne
  (job tombé avant `begin_run`) : `::warning::`, code 0. En J0, `job.json` porte `job_started_at` et
  `job_finished_at`, écrit par la dernière étape de `probe.yml`. `tests/test_config.py` vérifie les deux.
- Le workflow `collect` passe `--trigger schedule|manual` (M3), `GH_RUN_ID`, `GH_RUN_ATTEMPT`.

### 7.1 Déclencheur externe cron-job.org (D38)

Le cron GitHub se déclenche de façon trop lacunaire (D38) : le déclencheur principal est **cron-job.org**,
qui appelle `POST /repos/<dépôt>/actions/workflows/<fichier>/dispatches` avec un jeton à grain fin limité
au dépôt (Actions : lecture et écriture ; expire le 2027-02-12, à renouveler). Les crons GitHub restent dans
les YAML en filet de secours ; seul l'humain commite les lignes `cron:` (D36).

- **Sonde J0** (`probe.yml`) : job cron-job.org horaire à la minute 17 (UTC), corps `{"ref": "main"}`.
  Ces passages sont enregistrés `trigger = manual` (`event` dans `job.json`) ; `probe analyze` ne calcule
  `cron_delay_s` que sur les passages `schedule` (voir écarts du lot L32b).
- **Collecte MVP** (`collect.yml`) : job cron-job.org `17 */6 * * *`, **fuseau UTC**, mêmes créneaux que
  `COLLECT_CRON`, corps `{"ref": "main", "inputs": {"trigger": "schedule"}}`. Un tel passage se comporte
  comme un passage du cron : `TRIGGER = schedule`, `scheduled_at` = dernier créneau de `COLLECT_CRON`
  (M22, recalculé par `tracker.collect`), `cron_delay_s` renseigné, créneau honoré et écart fermé pour
  M22/M26, et le job est sauté si `COLLECT_ENABLED` ≠ `true`. Un lancement à la main (onglet Actions,
  entrée par défaut `manual`) reste `trigger = manual`, `scheduled_at` = `null` (D34 (1)), et tourne
  quelle que soit la variable. Si cron-job.org et le cron de secours tirent sur le même créneau, la
  concurrence `collect` les exécute l'un après l'autre ; le second n'insère que les combats nouveaux (M10).
- La sauvegarde en artefact (§8.2) n'est lancée que si l'étape d'upload (`id: upload`) a échoué
  (`steps.upload.outcome == 'failure'`, D34). `GH_EVENT_SCHEDULE` n'est plus transmis à la collecte (D34).

## 8. Destinations des résultats

### 8.1 J0 (sans Supabase) — choix : **branche `j0-results` + release `j0-probe`**

| Quoi | Où | Taille | Lu par |
|---|---|---|---|
| `runs/<AAAAMMJJTHHMMSSZ>/summary.json` (compteurs aux noms de `collection_runs`, horodatages, config_hash) | branche orpheline `j0-results`, un commit par passage | ≈ 5 Ko | qa-tester, `probe analyze` |
| `runs/<…>/job.json` (gh_run_id, événement, début / fin du job) | idem | < 1 Ko | M22, M23 |
| `runs/<…>/observations.jsonl.gz` : une ligne par joueur (statut, n, et par entrée : battleTime, type, adversaire, couronnes, retenue, battle_id, deck_hash) | idem | ≈ 0,3–0,5 Mo | `probe analyze` (M11, M19, M20, M24) |
| `raw-<…>.jsonl.gz` : pages de classement + **logs complets** bruts | assets de la release `j0-probe` | ≈ 8 Mo (§5.3) | rejeu, J0-3 (champs), J0-11 (recompression des seuls combats nouveaux), déterminisme §9.1 |

Pourquoi : la session Claude du qa-tester n'a **aucun secret** (D7). Un `git fetch origin j0-results` suffit à
lire les mesures, même si le repo est privé (Q7), alors que le téléchargement d'assets d'un repo privé exige un
jeton. Les mesures restent petites (≈ 48 × 0,5 Mo ≈ 25 Mo sur une branche jetable, supprimable après J0).
L'archive brute, lourde, va dans la release, qui ne gonfle pas l'historique git. Les artefacts Actions sont
écartés : expiration, quota de stockage en repo privé, lecture impossible sans jeton.

**Colonnes à `null` en J0 (D29 (2)).** La sonde n'a aucun état entre deux passages (§5) : dans `summary.json`,
les colonnes inter-passages valent `null` (jamais 0, qui serait une mesure inventée) et leur liste est recopiée
dans `notes.deferred_to_analyze` : `scheduled_at`, `cron_delay_s`, `players_new`, `players_entered`,
`players_left`, `players_gap_probable`, `battles_new`, `battles_dup_prev_runs`, `quasi_duplicates`,
`missed_battles_est`, ainsi que `db_size_bytes` et `db_size_pct` (pas de base en J0, `DEFERRED_FIELDS` de
`tracker/probe.py`). `probe analyze` (T11) calcule les premières sur l'ensemble des passages. `merge_conflicts` n'est compté
qu'intra-passage (D29 (3)).

**Causes d'échec (`notes.fatal`, statut `failed`, code de sortie 1).** `summary.json` est écrit même en échec,
avec `notes.fatal` et `notes.fatal_detail` (texte filtré, sans jeton). Noms : constantes `FATAL_*` de
`tracker/fetch.py` et `tracker/probe.py`.

| `notes.fatal` | Cas |
|---|---|
| `ranking_unreadable` | classement illisible ou partiel après retries (M1, D27 (1)) |
| `forbidden` | 403 en cours de route : jeton refusé ou IP non autorisée (M18) |
| `circuit_open` | coupe-circuit : au moins `ABORT_ERROR_RATE` des `ABORT_MIN_CALLS` premières requêtes en échec (M5) |
| `run_timeout` | passage non terminé après `RUN_TIMEOUT_MIN` (M21 (4)) |
| `missing_token` | `CR_API_TOKEN` absent ou vide, aucun appel API (D29 (4)) |
| `internal_error` | exception inattendue (client impossible à ouvrir ou fermer, bogue) ; le passage laisse quand même son résumé (D29 (4)) |
Si le qa-tester ne peut pas lire la release, la vérification de déterminisme (§9.1) est faite par
`probe analyze --verify-ids` lancé dans un workflow manuel, qui commite son résultat sur `j0-results` (T11).

### 8.2 MVP — archive brute (D9, confirmée)

- Release `archive-AAAA-MM` (mois UTC de `started_at`), un asset `run-<run_id>-<AAAAMMJJTHHMMSSZ>.jsonl.gz` par
  passage, publié par `gh release upload` avec `GITHUB_TOKEN` (`permissions: contents: write`).
- `collection_runs.archive_ref` = `archive-AAAA-MM/<fichier>` ; `archive_bytes` = taille compressée.
- **Limites GitHub (docs « About releases », vérifiées le 2026-11-13)** : au plus **1 000 assets par release**,
  chaque fichier **< 2 Gio**, **aucune limite de taille totale** ni de bande passante. Besoin : 4 passages/jour
  × 31 = 124 assets/mois de ≈ 1 Mo (≈ 3–5 Mo/jour, §5.3). Marge : × 8 sur le nombre, × 2 000 sur la taille.
  Si J0 fixe une cadence de 1 h, 744 assets/mois : encore sous la limite.
- Échec d'upload → étape en échec → workflow en échec (signalé, M21). Copie de secours en artefact (14 jours)
  uniquement dans ce cas.

## 9. Secrets et configuration

| Nom | Type | Utilisé par | Jalon |
|---|---|---|---|
| `CR_API_TOKEN` | secret Actions | probe, collect | J0 (L4, Q5) |
| `SUPABASE_DB_URL` | secret Actions (URL du pooler session, mot de passe inclus) | collect, quality | MVP (L7, Q8) |
| `CR_API_BASE_URL` | variable Actions (facultative) | probe, collect | J0 |
| `PROBE_ENABLED`, `COLLECT_ENABLED` | variables Actions | cron | J0, MVP |
| `GITHUB_TOKEN` | automatique | releases, branche `j0-results` | J0, MVP |

- `SUPABASE_URL` / `SUPABASE_SERVICE_KEY` **ne sont pas nécessaires** au MVP (psycopg). Ils le deviendront
  peut-être pour le site (v0.4, clé anon seulement côté Vercel).
- Aucun secret dans le code ni les fixtures. Les secrets ne sont exposés qu'à l'étape qui en a besoin (`env:`
  par étape). `tests/test_config.py` vérifie que `config_values()` ne contient aucune valeur d'environnement.
- Config : `tracker/config.py` est l'emplacement unique (D12). Les noms de clé sont ceux de la spec ;
  `tests/test_config.py` fige les valeurs v1.2. Les clés hors spec sont regroupées sous « Clés d'architecture ».
  `config_hash()` (16 hex) est stocké dans chaque passage (P2).

## 10. Ce que lira la future tâche Claude (v0.2, anticipation seulement)

Rien de ce qui précède n'est lu par Claude. En v0.2, un workflow `analyze` quotidien produira
`data/snapshots/AAAA-MM-JJ.json` sur la branche par défaut, à partir de Supabase. La tâche planifiée Claude
lira ce **seul fichier** dans le repo, sans secret (D7). Il contiendra, entre autres, l'état de qualité du jour
issu de `quality_daily` (jour valide ou non, couverture, trous) pour que le rapport puisse avertir quand les
données sont incomplètes. Le MVP ne crée ni `analyze` ni le dossier `data/snapshots/`.
