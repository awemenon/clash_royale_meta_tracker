# Architecture — Clash Royale Meta Tracker (J0 et MVP)

> Propriétaire : **game-architect**. Découle de `docs/GDD.md` (spec fonctionnelle, M1–M44 ; v2.7 au
> lot L59b) et des décisions D5–D70. Périmètre : J0 (Faisabilité), MVP (Collecte fiable) et site v1 (§11).
> Les jalons v0.2+ ne sont qu'anticipés (§10), pas construits.
>
> **v2 (lot L37)** : cadence et seuils dérivés par formule (§9), jour valide assoupli
> (D45 (1)), déduplication tolérante ±2 s (§3.1), conservation alignée sur les saisons CR (D47) et purge quotidienne (§5.2),
> arrêt d'un passage dont le créneau est déjà honoré (§3, étape 0), cron GitHub de secours resté à 6 h
> (§7). Ce qui est marqué **[L33]** ou **[M27]** a été codé ensuite (TASKS T22–T27, tous faits).
>
> **Lot L45** : §11, site v1 et agrégats de cartes (spec v2.4 §10). TASKS T28–T37.
>
> **Lot L54 (revue J0, D62)** : cadence **2 h** (`COLLECT_INTERVAL_H = 2`, 12 créneaux par jour) et délai
> de grâce de purge **3 j** (`SEASON_PURGE_GRACE_DAYS = 3`, saison en cours + 3 j de la précédente,
> ≤ 38 j) : valeurs définitives, plus de [PROV]. Sonde J0 retirée (T21) : plus de `probe.yml` ;
> `tracker.probe analyze` et les modules J0 restent pour rejouer la campagne close et pour
> `j0-aggregates.yml`.
>
> **Lot L59b (avant la PR vers `main`)** : coupure effective et garde de gel (§5.3, D65 (1), D70),
> colonne `quality_daily.runs_degraded_m20` et jour valide (§6.1, D65 (2), D68 (3)), publication du site
> (§11.1, D61, D67) et règles de build (§11.2, D63 (2), D64 (3), D68 (4)). Le site public est publié sur
> les données de la **collecte**, pas sur celles de J0 (D66 (2)).
>
> **Lot L91 (D108, spec v2.13)** : le plafond M30 devient une **pondération** des parties
> (`w = min(1, PER_PLAYER_DAILY_CAP / n)`). Comptes de `card_daily_*` en `numeric(14, 6)`, colonnes Σw² et
> `method` (migration 4, §6.2), stockages et calcul exact (§5.4), snapshot `card_snapshot/2` et séries
> `card_series/2` (§11.7), bascule et recalcul de toute la saison 2026-11 (§11.10, workflow d'aperçu
> `analyze-preview.yml`). TASKS T50–T59.
>
> **Lot L103 (v0.2.1 « Archivage de saison », spec v2.17 §10 bis M49–M60, D139–D142)** : bilan de saison
> calculé **uniquement par rejeu de l'archive brute** (§12), en flux et en mémoire (`tracker/season_replay.py`,
> `tracker/season_summary.py`) ; horloge du rejeu = `started_at` du passage (§5.2) ; garde de purge
> « season_summary » (§5.5) et table témoin `season_summary` (migration 5, §6.3) ; workflows
> `season-archive.yml`, `db-size.yml`, jobs `season-summary` et `snapshots-archive` de `site-data.yml` (§7,
> §12.6–§12.8) ; §11.1 corrigé (séries ≈ 7,9 Mo ; le matériau de l'archivage est l'archive brute). Mesures :
> `docs/etudes/BILAN_SAISON_TECHNIQUE.md` (L101). TASKS T60–T70.
>
> **Lot L112 (v0.2.1, maintenance après T60–T62 et T64, D144–D146)** : avertissement du rejeu sans
> `--passage-clock` limité aux observations que la coupure de l'époque aurait gardées, contrôles
> `meta.run_id` et stockage non vide (§5.2, §12.2) ; `SeasonBattles.battles()` et marge de 8 s (§12.2) ;
> arrondi des decks, élixir exact, champs de tendance en minuscules, atomes de deck, pivots sur le Top 1000,
> forme des blocs `decks` / `archetypes` / `win_conditions` / `pairs` (§12.3, §12.4) ; tolérance des
> invariants (§12.5) ; clé `SEASON_TOP_DECKS_SHARE_N = 10` (M57, D145 (1)) ; lectures `get_card_totals` et
> `quality_daily_between` livrées (T64, §5).
>
> **Lot L120b (v0.2.1, maintenance après T65–T67 et T70, D153–D156)** : étape `due` dernière du job
> `publish`, `continue-on-error`, lancée si `analyze` a réussi (§12.6, D153) ; texte de l'avertissement
> de report « season_summary », saison gardée sans `card_daily_totals` hors périmètre, « aucune lecture
> hors période de garde » (§5.5, D154) ; mesure réelle de la base 217,6 Mo = 43,5 % (§5.2, §12.9, D155) ;
> jour du reset `d_R'` ignoré pour la couverture (§12.3, D156).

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
python -m tracker.probe run --offline tests/fixtures --out out/local   # sonde J0 sur fixtures (campagne close)
python -m tracker.probe analyze --input <checkout j0-results>/runs --out out/j0.json   # rejoue le rapport J0
python -m tracker.collect --storage files --data-dir out/db            # (après T15) collecte locale
python -m tracker.quality --storage files --data-dir out/db            # (après T16)
python -m tracker.retention --storage files --data-dir out/db          # purge M27 (coupure effective, §5.3)
python -m tracker.cards --offline tests/fixtures                       # référentiel /cards (§11.3)
python -m tracker.analyze --storage files --data-dir out/db --root out/site   # agrégats + snapshot (§11)
cd site && npm ci && SITE_ALLOW_FIXTURE=1 npm run build                # site sur la fixture (dev, §11.2)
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
  season_cutoff.py             coupure effective `C` et garde de gel (§5.3) : `resolve` (pur), `effective_cutoff`
  retention.py                 purge M27 : `python -m tracker.retention` (coupure effective `C`)        [T26]
  probe.py                     `python -m tracker.probe run|analyze` (J0, campagne close ; plus de workflow, T21) [T9, T11]
  probe_analyze.py             analyses inter-passages J0 (cadences simulées, Δt…)                  [T11]
  demo_aggregates.py           comptes bruts par carte depuis les archives J0 (site v1, §11)        [L45]
  collect.py                   `python -m tracker.collect` (MVP)                                    [T15, T17]
  analyze.py, cards.py         agrégats de cartes, snapshot, séries ; référentiel /cards (§11)      [T29–T32]
  season_replay.py             rejeu de saison en flux, en mémoire, sans stockage (M50, §12.2)      [T60]
  season_summary.py            bilan de saison M49–M60 (pur), validation M59, fichier, témoin, CLI (§12) [T61–T63]
  cli.py                       --check, annotations ::warning:: / ::error::
  storage/
    base.py                    Protocol `Storage` (interface)
    files.py                   FileStorage (J0, tests)                                [T13]
    postgres.py                PostgresStorage (MVP, psycopg)                         [T14]
tests/
  conftest.py, test_ids.py, test_config.py, test_skeleton.py
  fixtures/                    classement paginé, 3 battlelogs, corps d'erreur ; voir fixtures/README.md
supabase/migrations/          20261112000000_mvp_schema.sql, 20261114000000_card_stats.sql,
                               20261115000000_quality_daily_runs_degraded_m20.sql,
                               20261119000000_card_counts_weighted_d108.sql (migration 4),
                               20261206000000_season_summary.sql (migration 5) (ordre des noms, §6)
data/seasons/                  bilans de saison AAAA-MM.json (M60, §12.4), écrits par tracker.season_summary
data/cards/win_conditions.json familles de win conditions (M55, Q58)                           [T62]
docs/season_summary.schema.json schéma JSON `season_summary/1` (§12.4)                          [T63]
site/                          site Astro statique (§11.2, §11.4)
.github/workflows/ci.yml, collect.yml, j0-aggregates.yml (§11.6), site-data.yml (§11.1, §12.6), repair-variants.yml,
                  analyze-preview.yml, season-archive.yml (§12.6), db-size.yml (§12.9) ; probe.yml supprimé (T21)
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
   summary.json + observations.jsonl.gz + raw.jsonl.gz    classify → normalize → dédup ±2 s (§3.1)
                 │                                         → Storage.upsert_battles / save_rankings /
                 │                                           save_players → metrics → run_status
                 ▼                                                         │
   branche j0-results (mesures)                       Supabase Postgres  ◄─┘   + archive jsonl.gz
   release j0-probe (archive brute)                                            → release archive-AAAA-MM
                 │                                                         │
                 ▼                                                         ▼
   tracker.probe analyze → JSON → qa-tester           tracker.quality → quality_daily (M26)
   → docs/qa/FAISABILITE.md                           tracker.retention → purge M27 (1 fois / jour UTC)
```

### Séparation logique pure / effets
- **Pur, testé hors réseau** : `ids`, `normalize`, `quality` (fonctions), `probe_analyze`, la dédup
  (regroupement intra-passage, identifiants candidats, choix de la ligne la plus proche),
  `config.season_of` / `season_purge_cutoff`, `season_cutoff.resolve` (§5.3), l'affectation des passages aux créneaux (M22) et le calcul des compteurs dans
  `collect`. Entrées = dicts JSON des fixtures.
- **Effets** : `api` (réseau, transport injectable), `storage.*` (fichiers ou Postgres), `archive` (disque).
- Le stockage n'a **aucune** logique métier hormis la sémantique d'upsert M10 et les requêtes M12/M25.

### Pipeline d'un passage MVP (`tracker.collect`)
0. **Créneau déjà honoré (D45 (3))** [L33] : pour `--trigger schedule` seulement, avant `begin_run` et
   avant tout appel API, on calcule le créneau du passage (`last_cron_slot(COLLECT_CRON, now)`) et on lit
   les passages non-rejeux depuis `créneau − COLLECT_SLOT_TOLERANCE_MIN`. Si ce créneau est **déjà
   honoré au sens de M22** (même fonction d'affectation que `quality.missed_slots`, statut et déclencheur
   quelconques), le passage s'arrête : aucune ligne `collection_runs`, aucun appel API, code 0,
   `::notice::slot_already_honoured slot=… by_run_id=…`, et `skipped=true` dans `$GITHUB_OUTPUT` pour
   que les étapes suivantes du workflow (archive, qualité, conservation, fin du job) soient sautées.
   Cas visé : cron-job.org et le cron de secours qui tirent sur le même créneau (sérialisés par la
   concurrence `collect`), ou une relance du dispatch. Un lancement `manual` n'est jamais arrêté.
1. `begin_run` : ligne `running` **avant** tout appel ; toute ligne `running` antérieure → `abandoned` (M21).
2. Garde quota M25 : si `db_size_pct ≥ DB_SIZE_FAIL_RATIO` → `failed` sans écrire de combat.
3. `run_fetch` : classement (illisible → `failed`), puis battlelogs. `ForbiddenError` ou `CircuitOpenError` → `failed`.
4. Par log : `classify_entry` (compteurs `rejected_*`, répartition par `type` dans `notes`), puis
   `normalize_battle` avec le rang du passage (M15) et le côté observateur (`seen_by_*`).
   **Conservation (M27)** : une observation retenue dont `battle_time < C` (coupure effective
   `season_cutoff.effective_cutoff(storage, started_at)`, garde de gel comprise, §5.3) est écartée ici (ni insérée ni fusionnée), comptée dans `notes.retention_skipped` ; elle reste dans
   `retained_seen` et dans le manifeste de l'archive.
5. **Dédup tolérante (M11, §3.1)** [L33] : regroupement intra-passage par clé `(type, tag_a, tag_b)` à
   ±`DEDUP_TIME_TOLERANCE_S`, puis rattachement à la base par les identifiants candidats. Fusion
   `seen_by_a OR`, `seen_by_b OR`, rangs remplis ; un écart de couronnes ou de decks → `merge_conflicts`
   (M10). Compte `battles_dup_intra_run`, `cross_seen`, `notes.dedup`.
6. `upsert_battles` (→ `battles_new`, `battles_dup_prev_runs`, `merge_conflicts`), `save_rankings`,
   M20 par joueur avec `players.last_battle_time_seen`, puis `save_players`, M24 avec `previous_ranking_tags`.
7. `count_quasi_duplicates(since = min(battle_time) du passage − QUASI_DUP_WINDOW_S)` (M12).
8. Archive jsonl.gz (M16) + `out/archive_ref.txt`. `db_size_bytes()` (M25), `cron_delay_s` (M22).
9. `run_status` (M21) → `finish_run`. `failed` → code de sortie 1 ; `degraded` → `::warning::` par seuil.
10. Le temps écoulé est vérifié entre les étapes : au-delà de `RUN_TIMEOUT_MIN` → `failed`.

`--replay ARCHIVE` remplace l'étape 3 par la lecture d'une archive (idempotence, reconstruction P2, §9.2).
L'étape 0 ne s'applique pas au rejeu (`trigger = manual`). Une archive antérieure à D35, sans `meta.http`
ou `meta.merge_conflicts_intra_run`, donne des compteurs correspondants à **`null`** (jamais 0, D45 (2),
cohérent avec D29) et la liste des champs absents dans `notes.replay_meta_missing` [L33].

### 3.1 Déduplication tolérante ±2 s (M11, D39) [L33]

Invariant (M9) : pour toute ligne, `battle_id = id(battle_time, battle_type, tag_a, tag_b)`.
`battle_time` est l'**heure retenue** (ancre), jamais réécrite.

1. **Regroupement dans le passage** (pur, indépendant de l'ordre de lecture des logs) : observations
   retenues triées par `(type, tag_a, tag_b, battle_time)` ; pour chaque clé, la plus ancienne non
   groupée ouvre un groupe (ancre), toute observation à `≤ ancre + DEDUP_TIME_TOLERANCE_S` y entre, la
   suivante ouvre un nouveau groupe. Au sein d'un groupe, la première version (ancre) fait foi ; une
   différence de couronnes ou de decks → `merge_conflicts` intra-passage.
2. **Identifiants candidats** : pour chaque heure distincte `t` d'un groupe, les
   `2 × DEDUP_TIME_TOLERANCE_S + 1` = **5** ids `id(t + k, …)`, k = −2…+2. Le passage entier fait **une
   seule** lecture groupée `Storage.get_battles(ids)` (≈ 5 × 25 000 ids, en lots côté Postgres :
   `WHERE battle_id = ANY(%s)` sur la clé primaire). Aucun index supplémentaire, aucune écriture avant la
   fin de cette lecture.
3. **Rattachement** : si au moins une ligne existe, le groupe se rattache à la plus proche (plus petit
   `|Δt|` avec une observation du groupe ; à égalité, la plus petite `battle_time`) ; plusieurs lignes
   distinctes trouvées → `notes.dedup.ambiguous += 1`. Le groupe devient une observation de cette ligne :
   fusion M10 via `upsert_battles` avec **son** `battle_id` (donc `ON CONFLICT … DO UPDATE`, 0 insertion,
   compté `battles_dup_prev_runs`). Sinon, nouvelle ligne `battle_time = ancre`, `battle_id = id(ancre, …)`.
4. **Mesures** : `notes.dedup = {"time_shift_merges": n, "dt_hist": {"1": …, "2": …}, "ambiguous": n}` ;
   une fusion avec `Δt ≠ 0` (intra-passage ou avec la base) incrémente `time_shift_merges`.
5. **Archive** : si un combat nouveau a été vu dans le passage avec un contenu différent (heure décalée,
   couronnes, decks), les JSON bruts des deux côtés sont archivés ; le manifeste joueur porte les
   `battle_id` **rattachés** (après l'étape 3), ce qui rend le rejeu exact.

`upsert_battles` garde sa sémantique M10 ; seule la construction des lignes change (le stockage ne
porte aucune logique de tolérance). `ids.py` n'est pas modifié (`BATTLE_ID_VERSION = 1`).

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
Ajouts M27 [T26] : `purge_before(cutoff) -> PurgeResult` et `merge_run_notes(gh_run_id, gh_run_attempt,
notes)` (§5.2). Ajouts du site v1 [T29] : `battles_between(start, end)`, `upsert_card_daily`,
`get_card_daily(since, until)`. Garde de gel [L57] : `card_totals_last_day(season_id) -> date | None`,
plus grand `day` des lignes `card_daily_totals` de la saison `AAAA-MM`, `None` sans ligne (une requête
`max(day)` sur la clé primaire ; §5.3).
Ajouts du bilan de saison [T64, livrés `4db7c8b`] (tables jamais purgées seulement ; le bilan ne lit **jamais** `battles`,
D141 (3), D142 (1)) : `get_season_summary(season_id) -> dict | None` et `upsert_season_summary(row)`
(table témoin, §6.3 ; lue aussi par la garde, §5.5) ; `get_card_totals(season_id) -> list[dict]` (lignes
`card_daily_totals` de la saison, `computed_at` et `method` compris, sans `card_daily_stats` : contrôle
M59 (4a)) ; `quality_daily_between(since, until) -> dict[date, dict]` (M49). Les passages se lisent par
`list_runs(…, include_replays=False)` (statut de `last_run`, `archive_ref`, `notes.retention`).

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
simuler les cadences 2/3/4/6 h sur les mêmes données (§8 de la spec). La campagne est close (rapport
`docs/qa/FAISABILITE.md`, D62) ; ces analyses restent rejouables, avec la grille horaire `PROBE_CRON` et
la cadence de référence de J0-4 `J0_GO_CADENCE_H = 3` (grille historique de §8, découplée de la cadence
de production ; elle reproduit le verdict final « go sous condition : 2 h »). Le mode J0 de `analyze`
juge ses jours exploitables avec `J0_MAX_GAP_H = 7` h (D65 (3)) et non avec `COLLECT_MAX_GAP_H`. Un passage d'une série simulée à c h
n'est évalué que si le précédent de la série a démarré c h plus tôt (± `J0_CADENCE_INTERVAL_TOLERANCE_MIN`) ;
sinon (passages espacés d'avant le protocole horaire, créneau manqué) il ne fait que mettre l'état à jour (L41).

### 5.2 Conservation et purge (M27, D31, D44, D45 (4), D47, D62) [M27]

- **Saisons (D47, D49)** : une saison CR commence le **premier lundi du mois à 08:00 UTC**
  (`SEASON_RESET_HOUR_UTC = 8`) et dure 28 ou 35 jours ; un combat du premier lundi avant 08:00 UTC
  appartient à la saison précédente. Fonctions pures de `tracker/config.py`
  (déjà codées et testées, L37) : `season_start(d)` (premier lundi du mois de `d`, 08:00 UTC), `season_of(t)`
  (`[début, début suivant)` de la saison contenant `t`), `season_purge_cutoff(now)`.
- **Coupure calendaire** `C_cal = season_purge_cutoff(now)` : début de la saison en cours si elle a au moins
  `SEASON_PURGE_GRACE_DAYS` = 3 jours (D62), sinon début de la saison précédente. La coupure réellement
  appliquée est la **coupure effective** `C` (§5.3) : `C = C_cal`, sauf pendant un report de la garde de gel. Une saison est donc
  purgée d'un bloc quand la suivante a 3 jours (le jeudi qui suit le reset, 08:00 UTC ; délai qui couvre
  le recalcul M41 `D − 2 … D` et laisse une marge à l'archivage de fin de saison, v0.2.1). En base :
  la saison en cours et au plus 3 jours de la précédente, soit au plus `RETENTION_DAYS` = 35 + 3 = **38 j**
  (borne dérivée, utilisée pour le dimensionnement du quota, §5.2 de la spec), hors report de la garde.
- **Où** : nouvelle étape `Conservation (M27)` de `collect.yml`, **après** `Qualité (M26)` et avant
  `Fin du job` (qui reste la dernière), `if: always() && steps.collect.outputs.skipped != 'true'` :
  `python -m tracker.retention --storage postgres --gh-run-id "$GH_RUN_ID" --gh-run-attempt "$GH_RUN_ATTEMPT"`.
  Pas de workflow ni de cron dédiés (aucune ligne `cron:` à ajouter, D36).
- **Quand** : une fois par jour UTC, au **premier passage après 00:00 UTC qui atteint l'étape** (en régime
  normal, celui de 00:17), **et de nouveau au premier passage qui suit un changement de coupure** : la
  coupure ne change qu'une fois par saison, 3 jours après le reset, à 08:00 UTC ; le passage de 08:17
  ce jour-là purge la saison close (âge maximal en base : 38 j plus au plus un intervalle de collecte).
  Exemple réel : reset du lundi 2026-12-07 08:00, purge de la saison de novembre le jeudi 2026-12-10 au
  passage de 08:17 (si la garde de gel est levée, §5.3). Les
  autres jours la purge ne trouve presque rien, mais l'exécution quotidienne rattrape d'elle-même un passage
  manqué et coûte une requête indexée. Le script lit les passages du jour (`list_runs(00:00, now)`) : si
  l'un d'eux porte déjà la trace de l'état courant (`notes.retention.cutoff` égal à `C` et, pendant un
  report, `deferred = "freeze"` et `cutoff_calendar` égal à `C_cal`), il s'arrête (code 0). Sinon il purge à `C` et
  écrit `notes.retention = {"cutoff", "battles_deleted", "rankings_deleted", "kept_no_archive"}` (plus
  `"deferred": "freeze"` et `"cutoff_calendar"` pendant un report) sur la
  ligne du passage courant (`merge_run_notes`, retrouvée par `gh_run_id`/`gh_run_attempt` comme
  `--finalize-job`). Si le passage de 00:17 tombe avant l'étape, le suivant fait la purge. La purge est
  idempotente : une seconde exécution à la même coupure ne supprime rien.
- **Quoi** (une transaction Postgres) :
  - `DELETE FROM battles b USING collection_runs r WHERE b.battle_time < %(c)s AND r.run_id = b.first_run_id
    AND r.archive_ref IS NOT NULL` (index `battle_time`) ;
  - garde P1 : nombre de lignes `battle_time < c` dont le passage créateur n'a pas d'`archive_ref` →
    `kept_no_archive`, `::warning::M27 …` si > 0, suppression laissée à l'humain ;
  - `DELETE FROM player_rankings pr USING collection_runs r WHERE pr.run_id = r.run_id AND r.started_at < %(c)s`
    (même coupure, D45 (4)) ;
  - **jamais purgés** : `collection_runs`, `quality_daily`, `players`. Pas de `VACUUM FULL` : l'autovacuum
    réutilise l'espace.
- **Gel avant purge (M26, M41)** : un jour est figé dès que son 00:00 UTC est antérieur à la coupure, et la
  purge n'efface que des combats antérieurs à cette même coupure : aucun jour encore recalculable ne perd
  de combats. Le dernier jour d'une saison (jour du reset `d_r`) reste dans la fenêtre `D − 2 … D` de
  `analyze` jusqu'à `D = d_r + 2`, jour clos dès `d_r + 3` 00:00 + `CARD_DAY_CLOSE_LAG_H` (02:00), soit
  6 h avant la coupure de 08:00 : l'exécution de `site-data.yml` de 03:50 ce jour-là le recalcule une
  dernière fois sur des combats complets, combats tardifs compris. `quality_daily` du jour du reset est
  calculée pour la dernière fois au dernier passage du lendemain. Vérifié par
  `tests/test_retention.py::test_last_season_days_frozen_before_purge` sur le calendrier réel (nominal et
  trois passages manqués : 7/12 08:17, 10/12 02:17, 10/12 08:17). Cette garantie suppose que
  `site-data.yml` tourne entre `d_r + 3` 02:17 et 08:00 (ou les deux jours d'avant) : si `analyze` ne tourne
  pas, la **garde de gel** (§5.3, D65 (1)) diffère la purge jusqu'à ce qu'une analyse ait eu
  `D ≥ d_r + CARD_STATS_RECOMPUTE_DAYS`, et `analyze` rattrape alors le jour du reset (D70 (1)).
- **Effets ailleurs** : `tracker.quality` ne recalcule plus un jour dont le début (00:00 UTC) est `< C`,
  jour du reset compris puisque ses combats de 00:00 à 08:00 sont purgés (ligne figée, M26, D51 (1)) ;
  `--day` sur un tel jour → message et code 0 sans écriture. `days_to_warn` est vide si la croissance est
  ≤ 0 (M25). FileStorage implémente la même sémantique pour les tests de contrat.
- **Rejeu** (M50 v2.17, D140 (2)) : un rejeu ne purge jamais. Chaque passage rejoué prend pour horloge
  son propre `started_at` (`meta.started_at` de l'archive) : la coupure appliquée aux observations est la
  coupure calendaire M27 de l'époque du passage, `season_purge_cutoff(started_at)`, et non celle du jour
  du rejeu. La garde de gel et la garde de bilan ne sont pas rejouées ; une purge différée à l'époque
  (`notes.retention.deferred` du passage d'origine, lu dans `collection_runs` quand la base est
  disponible) est signalée par un `::warning::`. S'applique au rejeu de saison (`tracker.season_replay`,
  toujours) et à `collect --replay --passage-clock` (reconstruction sur une base **vide**, T60).
  `collect --replay` **sans** `--passage-clock` garde la coupure effective de la base à l'heure réelle
  (§5.3) : c'est le mode de réparation de la base de production (T17, §11.8), qui ne doit pas réinsérer
  des combats purgés ; si ce mode écarte des observations d'une saison autre que celle de l'heure réelle,
  il le signale (`::warning::`, `notes.retention_skipped_real_clock`) en nommant `--passage-clock`.
  L'avertissement ne compte **que** les observations que la coupure de l'époque du passage
  (`season_purge_cutoff(meta.started_at)`) aurait gardées, c.-à-d. `epoch ≤ battle_time < coupure
  actuelle` (`collect.skipped_by_real_clock`, D144 (1)) : une observation que l'époque écartait déjà ne
  fait pas d'avertissement parasite à chaque réparation.
  `--passage-clock` est refusé avec `--storage postgres` (code 1, rien d'écrit) et sur un stockage
  **non vide** (au moins une ligne `collection_runs`, rejeux compris : code 1, rien d'écrit, D144 (3)).

### 5.3 Coupure effective et garde de gel (M27, M41, D65 (1), D70, D71 (1)) [L57]

Module `tracker/season_cutoff.py`. Soit `s` la saison qui contient `now`, `d_R` le jour de son reset
(date UTC de son début) et `n = CARD_STATS_RECOMPUTE_DAYS` (2).

- **Règle** (`resolve`, pure) : `C = C_cal`, sauf si `C_cal = début(s)` (délai de grâce écoulé), que
  `card_daily_totals` contient **au moins une ligne de la saison qui finit** (`s − 1`), et qu'il
  n'existe encore **aucune ligne de la saison qui commence** (`s`) **de jour ≥ `d_R + 2`** : alors
  `C = début(s − 1)` (purge différée, `Cutoff.deferred`). Sans ligne de la saison `s − 1` (aucun agrégat
  à protéger, par exemple avant la première analyse), la purge suit le calendrier.
- **Levée observée dans `card_daily_totals` (D70 (3))** : `analyze` écrit toujours les lignes de son jour
  de référence `D` (et jamais de jour > `D`) ; une ligne de la saison `s` de jour ≥ `d_R + 2` existe donc
  si et seulement si une analyse avec `D ≥ d_R + 2` a tourné. Aucune trace d'exécution d'`analyze` ni
  colonne nouvelle : `effective_cutoff(storage, now)` lit
  `Storage.card_totals_last_day(season_id)` pour `s − 1`, puis pour `s` (deux `max(day)`), et seulement
  pendant la période où `C_cal = début(s)` ; le reste du temps, aucune lecture. Un jour `D` sans aucun
  combat compté n'a pas de ligne : la garde reste en place (sens prudent, P1).
- **Utilisateurs** (tous passent par `effective_cutoff`, aucun n'appelle `season_purge_cutoff` seul) :
  - `tracker.retention` : purge à `C` ; pendant un report, la purge quotidienne tourne quand même à
    `C = début(s − 1)` (idempotente, 0 suppression en régime normal, D70 (2)), trace `deferred = "freeze"`
    et **chaque** passage émet `::warning::M27 purge différée … en attente d'une analyse de jour de
    référence D ≥ d_R + 2`. Pas de délai maximal automatique : l'humain décide (Q26, D65 (4)) ;
  - `tracker.quality` : gel de `quality_daily` (`is_frozen_day(day, C)`) ; pendant un report, le jour du
    reset n'est donc pas encore figé ;
  - `tracker.analyze` : jours recalculés `D − 2 … D` sans les jours dont 00:00 est `< C`, avec le
    **rattrapage du jour du reset** (D70 (1)) : tant que `C < début(s)` (`pending_reset_day`), la fenêtre
    commence au plus tard à `d_R`. Si les analyses de `D = d_R … d_R + 2` ont manqué, la première analyse
    de `D > d_R + 2` refait `d_R` et les jours suivants, puis lève la garde ;
  - `tracker.collect` (étape 4 du §3) : les observations de `battle_time < C` sont écartées
    (`skip_before_cutoff`, `notes.retention_skipped`), pour qu'un combat purgé ne revienne pas.
- **Calendrier nominal** (reset du lundi 2026-12-07, `d_R + 2` = 2026-12-09) : `site-data.yml` du jeudi
  10/12 à 03:50 publie `D` = 09/12 et lève la garde ; la purge de 08:17 supprime la saison de novembre.
  Tests : `tests/test_retention.py` (`test_freeze_guard_*`, `test_pending_reset_day`,
  `test_recompute_days_catch_up_reset_day`, `test_already_done_deferred_states`),
  `tests/test_storage_contract.py::test_card_totals_last_day` (deux stockages).
- **Hors périmètre** : une panne d'`analyze` de plus d'une saison (D70 (6)) ; l'avertissement de purge
  différée la rend visible.

### 5.4 Comptes pondérés dans les stockages (D108, M30, M33, M37, M41 v2.13) [L92]

- **Ce qui change** : chaque côté candidat (M30 : rang stocké ≤ `RANKING_TARGET_SIZE`, combat de
  `CARD_STATS_BATTLE_TYPES`) reçoit le poids `w = min(1, PER_PLAYER_DAILY_CAP / n)`, `n` = côtés candidats
  du joueur ce jour UTC, tous segments confondus (les deux lignes de saison du jour du reset partagent le
  même `w`). Tous les comptes de `card_daily_*` deviennent des sommes de poids ; avec
  `PER_PLAYER_DAILY_CAP_ENABLED = false`, `w = 1`. Plus aucun côté n'est écarté : `apply_cap` devient une
  fonction de poids (même regroupement par `(tag, jour UTC)`, plus de tri).
- **Colonnes** (migration 4, §6.2 ; noms de M33/M41 v2.13) :

  | Table | Comptes pondérés (`numeric(14, 6)`) | Nouvelles colonnes |
  |---|---|---|
  | `card_daily_stats` | `appearances`, `mirror_appearances`, `wins`, `losses`, `draws`, `wins_opp_out`, `losses_opp_out`, `evo_appearances`, `hero_appearances`, `variant_known` | `games_wr_w2` (Σw² des côtés de `games_wr`) ; `games_opp_out_w2` (Σw² des côtés de `wins_opp_out + losses_opp_out`, publié `g_out_w2`) ; `method` (`text`) |
  | `card_daily_totals` | `decks`, `sides_unranked`, `wins`, `losses`, `draws`, `wins_opp_out`, `losses_opp_out`, `variant_known` | `decks_w2` (Σw² des côtés comptés) ; `games_w2` (Σw² des côtés gagnés ou perdus, dénominateur de `ref_wr`) ; `games_opp_out_w2` ; `sides_raw` (`integer`, nombre brut de côtés candidats, à la place de `sides_capped`) ; `method` |

  Strate « dans le segment » par différence (`games_wr_w2 − games_opp_out_w2`, `games_w2 −
  games_opp_out_w2`). `n_eff = (Σw)² / Σw²` (M37 ; borne éventuelle par Σw : Q53, sans effet sur le
  stockage), sur une fenêtre M35 avec les sommes des valeurs **stockées**. `weight_removed_share =
  1 − decks / sides_raw`, vide si `sides_raw = 0` (pas de colonne). Pas de Σw² d'usage par carte : son
  dénominateur est `decks` (`decks_w2`).
- **Calcul exact, arrondi unique** (M33 (1)–(2)) : les poids sont des `fractions.Fraction`
  (`Fraction(PER_PLAYER_DAILY_CAP, n)`), les sommes sont exactes, donc indépendantes de l'ordre des
  combats ; chaque compte et chaque Σw² est arrondi **une fois**, à l'écriture, à `WEIGHT_DECIMALS = 6`
  décimales, moitié loin de zéro (`Decimal.quantize(Decimal("0.000001"), ROUND_HALF_UP)` sur la fraction
  convertie avec un contexte de 28 chiffres au moins). `sides_raw` est un `int`.
- **Mêmes types dans les deux stockages (D25)** : un compte relu est un `Decimal` à 6 décimales.
  Postgres : `numeric` revient en `Decimal` (psycopg). `FileStorage` : écrit le compte comme nombre JSON
  (`str(Decimal)`) et relit avec `json.loads(..., parse_float=Decimal)` et une conversion des entiers des
  colonnes de comptage. Les fenêtres (M35) somment ces `Decimal` (exact), puis les rapports, intervalles
  et `n_eff` passent en `float` et sont arrondis à `RATIO_DIGITS`. Les seuils (M38–M40, M44, M46) se
  comparent sur la valeur stockée (`Decimal`).
- **Invariants M33** (`analyze.check_invariants`) : en mémoire, avant arrondi, égalité exacte (calcul
  rationnel ; `WEIGHT_TOL_REL = 1e-9` reste la borne écrite par la spec) ; sur valeurs stockées ou
  publiées, `|g − d| ≤ WEIGHT_TOL_PER_TERM × t` (`t` = valeurs additionnées des deux côtés, par ex. 5 pour
  `wins + losses + draws + Mi = A`, 121 pour Σ A de 120 cartes = 8 × `decks`). S'y ajoutent `decks ≤
  sides_raw`, les bornes Σw² ≤ Σw, `games_opp_out_w2 ≤ games_w2 ≤ decks_w2`, `decks² / decks_w2 ≤
  sides_raw`, l'emboîtement de `sides_raw` et `decks_w2`, et Σw = `min(n, 10)` par joueur et par jour.
  Les contraintes de la migration 4 reprennent celles qui tiennent sur une ligne.
- **Méthode** : chaque ligne écrite porte `method = CARD_STATS_METHOD` ; les lignes d'avant la migration
  portent `recent_cap_v1`. Règle de recalcul de saison : §11.10.
- **Interface** : inchangée (`upsert_card_daily`, `get_card_daily`, `card_totals_last_day`) ; changent les
  listes `CARD_DAILY_STATS_COLUMNS` / `CARD_DAILY_TOTALS_COLUMNS` de `tracker/storage/base.py` et
  `card_daily_check` (qui refuse toujours une colonne inconnue ou manquante, donc `sides_capped`). Ajout :
  `card_daily_methods(season_id) -> set[str]`, méthodes distinctes des lignes de la saison (une requête
  `select distinct method`), pour la règle de §11.10. Tests de contrat : comptes relus égaux (`Decimal`)
  dans les deux stockages, avec des poids non dyadiques (10/12, 10/7), et refus d'une ligne qui viole un
  invariant par les deux stockages.

### 5.5 Garde de bilan de saison (M27, M59 v2.17, D139, D141 (7)) [T65]

Seconde garde de `tracker/season_cutoff.py`, évaluée **après** la garde de gel (§5.3) et dans la même
période de lecture. Mêmes notations : `s` = saison qui contient `now`, `s − 1` = la précédente.

- **Règle** (`resolve`, pure ; nouveau paramètre `previous_has_summary: bool | None`) : on calcule
  d'abord la garde de gel, inchangée. Si elle ne diffère pas la purge, que `C_cal = début(s)`, que
  `season_id(s − 1) ≥ SEASON_SUMMARY_GUARD_FROM` (comparaison de chaînes `AAAA-MM`) et que
  `previous_has_summary` est faux, alors `C = début(s − 1)`. `Cutoff` gagne un champ
  `reason ∈ {None, "freeze", "season_summary"}` ; `deferred` vaut `reason is not None` (au lieu de
  `C ≠ C_cal` aujourd'hui ; valeur identique pour la garde de gel).
- **Lecture** (`effective_cutoff`) : `storage.get_season_summary(season_id(s − 1))` seulement si les
  trois premières conditions tiennent (période `C_cal = début(s)`, garde de gel levée, saison ≥
  `SEASON_SUMMARY_GUARD_FROM`) : une requête par clé primaire, aucune lecture hors période de garde
  (D154 (3)).
  Le témoin suffit : sa présence signifie fichier poussé sur `main` (M59 (6) avant (7)).
- **`tracker.retention`** : `notes.retention.deferred = cutoff.reason` (`"freeze"` ou
  `"season_summary"`), `cutoff_calendar` comme aujourd'hui ; `already_done` compare aussi la raison
  (un report « freeze » levé puis aussitôt suivi d'un report « season_summary » le même jour est tracé
  deux fois). À **chaque** passage d'un report « season_summary », l'avertissement de M27 complété
  (D154 (1)) : `::warning::M27 purge différée : bilan de saison {s − 1} non validé (aucun témoin
  season_summary) : coupure calendaire {C_cal}, coupure effective {C}`. Aucun délai maximal automatique.
- **Hors périmètre** (D154 (2), décision humaine) : une saison gardée sans aucune ligne
  `card_daily_totals` de `s − 1` n'est jamais « due » (§12.6) et reste donc différée sans fin, comme
  après une panne d'`analyze` de plus d'une saison. Pas de traitement automatique : l'avertissement
  quotidien suffit à alerter.
- **Garde P1 `archive_ref`** (`purge_before`, `kept_no_archive`) : inchangée, indépendante de la coupure.
- **Effets de bord** (identiques à ceux d'un report « freeze ») : `pending_reset_day` reste actif, donc
  `analyze` recalcule `d_R … D` (sans danger), `quality` ne fige pas le jour du reset, `collect` accepte
  encore des combats tardifs de `s − 1`. Le bilan n'en dépend pas : il est figé sur `last_run` (M50).
  Chaque jour de report ajoute ≈ un `S_jour` (≈ 7,9 Mo, ≈ 1,6 pt de quota) ; une saison de 28 jours laisse
  ≈ 10 jours de marge avant `DB_SIZE_WARN_RATIO` (étude L101 §4.3).
- **Calendrier** : `2026-11` est hors garde (purge du 2026-12-10 08:17 maintenue, D139). Première
  saison gardée : `2026-12`, purge prévue le **2027-01-07 08:17** ; la garde, le calcul automatique
  (§12.6) et la migration 5 doivent être en production **avant le 2027-01-07 03:50** (TASKS, ordre
  critique).
- **Tests** (critère « Garde » de §10 bis.7) : `tests/test_retention.py` sur stockage simulé : `2026-12`
  sans témoin → `deferred = "season_summary"`, avertissement à chaque passage ; témoin écrit → purge au
  passage suivant ; garde de gel active et bilan absent → `deferred = "freeze"` ; `2026-11` sans témoin
  → purgée le 2026-12-10 à 08:17. Les tests de gel existants restent inchangés.

## 6. Schéma SQL du MVP

Migrations, appliquées **dans l'ordre des noms** (SQL Editor de Supabase, ou `psql -v ON_ERROR_STOP=1 -f`
comme le job `postgres` de `ci.yml`), une seule fois chacune :

| Fichier | Contenu | État sur Supabase |
|---|---|---|
| `20261112000000_mvp_schema.sql` | 5 tables du MVP, RLS, droits `anon` initiaux | appliquée par l'humain le 2026-11-13 (Q8) |
| `20261114000000_card_stats.sql` | `card_daily_stats`, `card_daily_totals` (§11.1), RLS ; `anon` ne lit plus que les agrégats | **à appliquer** (T19b) |
| `20261115000000_quality_daily_runs_degraded_m20.sql` | colonne `quality_daily.runs_degraded_m20` (§6.1) | **à appliquer** (T19b), après la précédente |
| `20261119000000_card_counts_weighted_d108.sql` (migration 4) | comptes pondérés de `card_daily_*` en `numeric(14, 6)`, colonnes Σw², `sides_raw` à la place de `sides_capped`, `method`, invariants avec tolérance (§6.2, D108) | **à appliquer à la main** par l'humain pendant la bascule (§11.10, T58), **avant** la fusion du code pondéré |
| `20261206000000_season_summary.sql` (migration 5) | table témoin `season_summary`, une ligne par bilan validé ; RLS sans politique, aucun droit `anon` (§6.3) | **à appliquer à la main** par l'humain (SQL Editor), **avant** la fusion de T64/T65 |

Les trois premières s'appliquent sur un PostgreSQL 16 local (création, contraintes, RLS, droits de `anon`) et la
suite complète passe dessus (contrat Postgres compris, L59b). Chaque fichier est une transaction
(`begin … commit`) : une erreur n'applique rien. Les trois premières ne sont **pas** rejouables : une seconde
application échoue sans effet (`create policy`, `add constraint` : « already exists »). La migration 4 est
**idempotente** (chaque étape teste l'état courant) et se termine par un bloc de vérification qui annule tout
en cas d'écart (§6.2).

| Table | Clé | Index en plus | Remarques |
|---|---|---|---|
| `collection_runs` | `run_id` identity | `started_at` | Toutes les colonnes de §5.1, + `gh_run_id`, `gh_run_attempt`, `job_started_at`, `job_finished_at` (rapprochement exécutions GitHub ↔ lignes exigé au §9.2 ; durée du job M23, D20). `notes jsonb`. |
| `players` | `tag` (`COLLATE "C"`) | — | Technique : `last_battle_time_seen`, `last_fetch_run_id`, `first_seen_run_id`. Aucun profil. |
| `player_rankings` | `(run_id, rank)` | — | `tag` en `COLLATE "C"`. `rating` = `eloRating` [J0]. |
| `battles` | `battle_id` bigint | `battle_time` | `tag_a`, `tag_b` en `COLLATE "C"` ; decks `integer[]` avec `CHECK cardinality = 8` ; `CHECK tag_a < tag_b` ; `CHECK` winner ↔ couronnes ; `battle_type text` (valeur brute de l'API). |
| `quality_daily` | `day` | — | Agrégat M26, **table** écrite par `tracker.quality` (créneaux manqués et `days_to_warn` se calculent en Python). `runs_degraded_m20` (migration 20261115, §6.1). |
| `card_daily_stats`, `card_daily_totals` | `(season_id, day, segment[, card_id])` | `day` | Agrégats de cartes (migration 20261114, §11.1), écrits par `tracker.analyze`, jamais purgés. |
| `season_summary` | `season_id` | — | Témoin de bilan de saison validé (migration 5, §6.3), écrit par `tracker.season_summary`, lu par la garde (§5.5), jamais purgé. |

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
- **RLS** : activée sur les 8 tables (`season_summary` : migration 5, sans politique ni droit `anon`). Après la migration 20261114, `anon` n'a que `SELECT` sur
  `card_daily_stats`, `card_daily_totals` et `quality_daily` ; aucun droit sur `battles`,
  `player_rankings`, `collection_runs`, `players` (Q20, `test_anon_reads_only_aggregates`). Aucune politique d'écriture. Les écritures
  passent par `SUPABASE_DB_URL` (rôle propriétaire `postgres`, non soumis à la RLS).
- **Connexion** : URL du **pooler Supavisor en mode session** (port 5432, IPv4). La connexion directe Supabase
  est IPv6 seulement, injoignable depuis les runners GitHub.

### 6.1 Jour valide et `runs_degraded_m20` (M26 v2.7, D65 (2), D68 (3))

- `runs_ok` reste le compte des passages de statut `ok`. `runs_degraded_m20` (`smallint not null
  default 0`, contrainte `0 ≤ runs_degraded_m20 ≤ runs_degraded`) compte les passages `degraded`, hors
  rejeu, dont **chaque** borne `degraded` de `notes.thresholds` est une borne M20
  (`GAP_PLAYER_RATE_MAX`, `MISSED_BATTLE_RATE_MAX`) ; les codes d'avertissement seul sont ignorés ; sans
  liste, avec un code inconnu ou d'échec, le passage n'est pas compté (`quality.degraded_by_m20_only`, P1).
- **Jour valide** : `runs_ok + runs_degraded_m20 ≥ COLLECT_RUNS_PER_DAY_MIN` (11), et les autres critères
  de M26 inchangés (`calendar_gaps = 0`, `coverage_min ≥ COVERAGE_MIN`, taux ≤ `…_MAX`,
  `quasi_duplicates = 0`). Motif écrit : `COLLECT_RUNS_PER_DAY_MIN: runs_ok + runs_degraded_m20 = n < 11`.
  Raison : à 2 h, le passage qui suit un créneau manqué évalue ≈ 4 h et franchit souvent une borne M20 ;
  sans cette règle, la tolérance d'un créneau manqué ne servirait jamais.
- Les lignes antérieures à la migration prennent 0 (règle v2.6). `FileStorage` applique la même
  contrainte (`tests/test_quality_m20.py`).

### 6.2 Migration 4 : comptes pondérés (D108, M30, M33, M41 v2.13) [L91]

Fichier `supabase/migrations/20261119000000_card_counts_weighted_d108.sql`, une transaction, idempotente :

1. retire les six contraintes d'invariants à égalité exacte (`card_daily_stats_m33`, `_opp_out`,
   `_variants`, `card_daily_totals_results`, `_unranked`, `_variants`) ;
2. passe en `numeric(14, 6)` les 18 colonnes de comptage encore `integer` (liste en §5.4 ; `hours`,
   `segment`, `card_id` restent entiers) ; les contraintes de colonne `>= 0` / `> 0` sont gardées ;
3. ajoute `games_wr_w2`, `games_opp_out_w2`, `method` (cartes) et `decks_w2`, `games_w2`,
   `games_opp_out_w2`, `sides_raw`, `method` (totaux), et les **remplit pour les lignes existantes** : la
   méthode du plafond est la pondération `w ∈ {0, 1}`, donc `Σw² = Σw` (`decks_w2 = decks`, `games_w2 =
   games_wr_w2 = wins + losses`, `games_opp_out_w2 = wins_opp_out + losses_opp_out`), `sides_raw = decks +
   sides_capped` (côtés candidats = comptés + écartés, sans perte) et `method = 'recent_cap_v1'` ; puis
   supprime `sides_capped` et pose `not null` (sans valeur par défaut : le code doit écrire `method`) ;
4. recrée les invariants sur valeurs stockées, tolérance `WEIGHT_TOL_PER_TERM × t` écrite en dur (`5e-6`
   pour `wins + losses + draws + Mi = A`, `4e-6` pour `wins + losses + draws = decks`, `2e-6` ou `3e-6`
   pour les inégalités), plus les bornes des poids (`card_daily_*_w2`, `*_w2_nonneg`) et le format de
   `method` (`^[a-z0-9_]+$`, sans liste fermée : une future méthode n'exige pas de migration) ;
5. vérifie (bloc `do`) : 23 colonnes `numeric(14, 6)` non nulles, `sides_raw integer` et deux `method
   text` non nulles, `sides_capped` absente, `anon` lit les deux tables, n'y écrit pas, ne lit pas
   `battles` ; sinon tout est annulé.

- **`numeric(14, 6)`** (D108 (5), M33 (2) : 6 décimales stockées) : la base garde exactement la valeur
  arrondie publiée ; un `numeric` à échelle 6 arrondit lui-même moitié loin de zéro (règle de M33),
  ce qui borne une écriture mal arrondie. Précision 14 : jusqu'à 10⁸ − 10⁻⁶ par ligne (≈ 10⁴ decks par
  jour en Top 1000). Le `double precision` de D25 n'est pas repris : il ne garde pas un décimal exact, et
  la spec demande des sommes de valeurs stockées sans dérive. Volume : ≈ +60 o par ligne, < 2 Mo par
  saison.
- **Tolérance plutôt que retrait** des égalités : les valeurs stockées portent chacune ≤ 5 × 10⁻⁷
  d'arrondi ; une contrainte bornée à `1e-6 × t` détecte encore un côté oublié ou compté deux fois (plus
  petit poids `10 / n` ≫ 10⁻⁵), un retrait ne détecterait rien. Restent hors base, vérifiés par `analyze`
  (§5.4) : sommes sur plusieurs lignes (Σ A, emboîtement) et `decks² / decks_w2 ≤ sides_raw`.
- **Droits** : aucun `grant`/`revoke` ; `anon` garde `select` sur les deux tables (nouvelles colonnes
  comprises), RLS et politiques inchangées.
- **Testé** sur PostgreSQL 16 local (`initdb -E UTF8 --no-locale`, migrations 1–3, lignes du plafond,
  migration 4 deux fois) : lignes converties (`sides_raw = decks + sides_capped`, Σw² = Σw,
  `recent_cap_v1`), arrondis à 10⁻⁶ acceptés (`⅓` stocké `0.333333` × 3 = `decks` 1), `1.0000004` stocké
  `1.000000`, `0.0000005` → `0.000001` ; refusés : résultats manquants, `decks_w2 > decks`, `decks >
  sides_raw`, `A ≠ wins + losses + draws + Mi`, `method` mal formée ; `anon` lit les agrégats, pas
  `battles`.
- **Compatibilité** : le code du plafond ne peut plus écrire dans ces tables après la migration
  (`sides_capped` absente, colonnes nouvelles obligatoires) ; son échec est sans écriture (transaction
  d'`upsert_card_daily`, aucun commit de `data/`). D'où l'ordre de §11.10. La collecte, la qualité et la
  purge n'y écrivent pas ; la garde de gel n'y lit que `max(day)` : elles continuent pendant la bascule.
- **Tests du dépôt** : sur une base migrée 1–4, 11 tests attendent encore l'ancien schéma
  (`sides_capped`) et sont migrés avec le code (T50, T51) ; `test_previous_migration_untouched` (une seule
  migration mentionne `card_daily_stats`) devient « une seule migration **crée** `card_daily_stats` » ;
  `test_card_daily_columns_match_migration` lit aussi les `add column` / `drop column` de la migration 4.

### 6.3 Migration 5 : témoin `season_summary` (M59 v2.17, D141 (7), Q63 fermée) [L103]

Fichier `supabase/migrations/20261206000000_season_summary.sql`, une transaction, **idempotente**
(`create table if not exists`, droits rejoués), bloc de vérification final qui annule tout en cas d'écart.
Le contenu du bilan reste dans le fichier versionné `data/seasons/AAAA-MM.json` (le site ne lit jamais la
base, §11.1) ; la table ne garde que la trace qui sert à la garde de purge (§5.5).

| Colonne | Type | Contrainte | Rôle |
|---|---|---|---|
| `season_id` | `text` | clé primaire, `^[0-9]{4}-(0[1-9]\|1[0-2])$` | saison `AAAA-MM` (M32) |
| `schema` | `text` | `^season_summary/[0-9]+$` | `SEASON_SUMMARY_SCHEMA` du fichier |
| `content_sha256` | `text` | 64 hex minuscules | empreinte M50 du fichier |
| `bytes` | `integer` | `> 0` | taille du fichier commité (le plafond `SEASON_SUMMARY_MAX_BYTES` est contrôlé par le code : une valeur de config ne s'écrit pas en dur dans le schéma) |
| `source` | `text` | `= 'archive_replay'` | seul chemin de calcul (D141 (3)) ; une autre source exigerait une migration, voulue |
| `last_run_id` | `bigint` | `> 0` | `run_id` d'origine de `last_run` ; **pas de clé étrangère** (la ligne reste valable si les passages sont rejoués ailleurs) |
| `last_run_started_at` | `timestamptz` | non nul | contrôle M59 (2) relisible sans jointure |
| `validated_at` | `timestamptz` | non nul | écriture du témoin, après le push |
| `git_commit` | `text` | 40 hex | commit de `main` qui contient le fichier validé |

- **Droits** : RLS activée, **aucune politique** ; `revoke all … from anon, authenticated` (Supabase
  leur accorde par défaut les tables nouvelles de `public`). Écriture par `SUPABASE_DB_URL` (propriétaire).
- **Remplacement** d'un bilan validé (décision `D…`, M59) : `upsert` par clé primaire.
- **Coût** : ≈ 24 Ko (une page de table, deux pages d'index), stable pendant des années (étude L101 §5).
- **Ordre de mise en service** : la migration est appliquée par l'humain dans le SQL Editor **avant** la
  fusion de T64/T65 (le code de la garde lit la table ; sans elle, `tracker.retention` échoue sans rien
  purger, sens prudent, mais en échec). La session Claude n'a aucun accès à Supabase.
- **Testé** sur PostgreSQL 16 local (`initdb -E UTF8 --no-locale`, rôles `anon` et `authenticated`, migrations
  1–5 dans l'ordre des noms comme `ci.yml`, puis la migration 5 une 2e fois : sans effet) ; avec
  `alter default privileges … grant all on tables to anon, authenticated` (comportement de Supabase), `anon`
  et `authenticated` n'ont aucun droit après la migration ; `upsert` accepté ; refusés : `season_id`
  `2026-13`, `source = 'db'`, empreinte non hexadécimale, `bytes = 0`, `schema` d'un autre format,
  `git_commit` court ; `set role anon` → `permission denied`. Suite complète verte sur la base migrée 1–5
  (`TEST_DATABASE_URL`, 1 033 tests).
- **CI** : `ci.yml` applique déjà toutes les migrations dans l'ordre des noms ; `TRUNCATE` du contrat
  Postgres à compléter par `season_summary` (T64).

## 7. Workflows GitHub Actions

| Fichier | Déclencheurs | Concurrence | Rôle |
|---|---|---|---|
| `ci.yml` | push, pull_request, manuel | — | `pip install -e .[dev]`, `pytest`, `--check` des entrées. Aucun secret. |
| ~~`probe.yml`~~ (supprimé, T21) | — | — | Ancienne sonde J0 (D10), retirée après la revue J0 (D62). Aucun workflow ne lance plus `tracker.probe run`. |
| `collect.yml` | `workflow_dispatch` (entrée `trigger`, cron-job.org **toutes les 2 h** = `COLLECT_CRON`, D38, D62) + cron GitHub `17 */6 * * *` (= `COLLECT_BACKUP_CRON`, secours, D45 (3)) | `collect`, sans annulation | Collecte MVP, archive, `tracker.quality`, puis `tracker.retention` (M27, §5.2). Passages planifiés actifs seulement si `COLLECT_ENABLED = true`. Timeout du job 40 min (< `COLLECT_INTERVAL_H × 60` = 120). |
| `site-data.yml` | `workflow_dispatch` seul (cron-job.org, 03:50 UTC, §11.1) | `site-data`, sans annulation | `tracker.cards`, `tracker.analyze --storage postgres`, commit de `data/`, Deploy Hook seulement si un commit a été poussé (T35). **v0.2.1** : jobs `season-summary` (appel de `season-archive.yml` quand un bilan est dû, T67) et `snapshots-archive` (T68), après `publish`, sans effet sur la publication du jour (§12.6, §12.8). Garde `SITE_DATA_ENABLED == 'true'` **et** `main`, lancement manuel compris (D61 (2)). |
| `j0-aggregates.yml` | `workflow_dispatch` seul | `j0-probe`, sans annulation | Agrégats de démonstration sur les archives J0 (§11.6). |
| `repair-variants.yml` | `workflow_dispatch` seul (entrées `dry_run`, `releases`) | `site-data`, sans annulation | Réparation D99 des variantes depuis les archives M16, puis `card_daily_*` (D101). Garde `main`. |
| `analyze-preview.yml` | `workflow_dispatch` seul, sans entrée | `site-data`, sans annulation | **Simulation** de la publication : `tracker.analyze --storage postgres --root . --dry-run`, rien n'est écrit (ni base, ni `data/`), `contents: read`, aucun commit ni déploiement (§11.10, D108). Garde `main` seulement (il tourne pendant que `SITE_DATA_ENABLED` est coupée). Timeout 30 min. |
| `season-archive.yml` [T66] | `workflow_dispatch` (entrées `season_id`, `last_run` facultatif, `dry_run` = `true` par défaut) **et** `workflow_call` (appelé par `site-data.yml`, entrée `called: true`) | `site-data` en lancement manuel ; groupe propre au run quand il est appelé (§12.6) | Bilan de saison par rejeu de l'archive (§12) : téléchargement filtré des assets des deux releases, `tracker.season_summary`, commit de `data/seasons/`, témoin. Garde `main`. Timeout 30 min. |
| `db-size.yml` [T70] | `workflow_dispatch` seul, sans entrée | `db-size`, sans annulation | Taille par table (`pg_total_relation_size`) dans le résumé du job, sans commit, `contents: read` (§12.9). Garde `main`. Timeout 10 min. |

- **Grille ou ligne cron ?** `config.COLLECT_CRON` (`17 */2 * * *`, D62) est la **grille de référence**
  des créneaux : `scheduled_at`, `cron_delay_s`, créneaux manqués et écarts (M22, M26) en dérivent. La
  ligne `cron:` de `collect.yml` n'est qu'un filet de secours et **reste à 6 h** (D45 (3) ; seul l'humain
  modifie une ligne `cron:`, D36). Ses créneaux (00:17, 06:17, 12:17, 18:17) sont 4 des 12 créneaux de la
  grille ; un passage du secours sur un créneau déjà honoré par cron-job.org s'arrête à l'étape 0 (§3).
- Sonde retirée (T21, D62) : `probe.yml` est supprimé, la variable `PROBE_ENABLED` n'est plus lue et
  `collect.yml` porte la seule ligne `cron:` du dépôt. La branche `j0-results` et la release `j0-probe`
  sont conservées (lues par `j0-aggregates.yml`).
- `tests/test_config.py` vérifie que la ligne cron de `collect.yml` égale `config.COLLECT_BACKUP_CRON`,
  que c'est la seule ligne `cron:` des workflows, que `probe.yml` n'existe plus, et que les créneaux du
  secours sont inclus dans ceux de `COLLECT_CRON`.
- `tests/test_config.py` vérifie aussi que le `timeout-minutes` du job de collecte est
  strictement supérieur à `RUN_TIMEOUT_MIN` : le script s'arrête de lui-même et laisse sa trace (D29 (1)).
- Les cron GitHub ne tournent **que sur la branche par défaut** : les workflows doivent être fusionnés sur
  `main` avant J0. Le `workflow_dispatch` d'une autre branche reste possible depuis l'onglet Actions.
- Les variables `COLLECT_ENABLED` et `SITE_DATA_ENABLED` permettent d'arrêter un workflow **sans commit**. Un job
  sauté ne consomme aucune minute.
- `cron_delay_s` (M22) : `scheduled_at` est recalculé depuis le cron ; `JOB_STARTED_AT` (première étape du job)
  est transmis pour distinguer le retard du cron du temps d'installation.
- Durée du job (M23, D20) : la **dernière** étape de `collect.yml`, `Fin du job` (`if: always()`), lance
  `python -m tracker.collect --finalize-job --gh-run-id … --gh-run-attempt …`, qui écrit
  `collection_runs.job_finished_at` sur la ligne (`gh_run_id`, `gh_run_attempt`) sans appeler l'API.
  Durée du job = `job_finished_at − job_started_at` ; les minutes facturables de M23 en sont l'arrondi à la
  minute supérieure (les post-étapes des actions, quelques secondes, ne sont pas comptées). Sans ligne
  (job tombé avant `begin_run`) : `::warning::`, code 0. En J0, `job.json` portait `job_started_at` et
  `job_finished_at` (dernière étape de l'ancien `probe.yml`, lue par `probe analyze`).
  `tests/test_config.py` vérifie l'étape finale de `collect.yml`.
- Le workflow `collect` passe `--trigger schedule|manual` (M3), `GH_RUN_ID`, `GH_RUN_ATTEMPT`.

### 7.1 Déclencheur externe cron-job.org (D38)

Le cron GitHub se déclenche de façon trop lacunaire (D38) : le déclencheur principal est **cron-job.org**,
qui appelle `POST /repos/<dépôt>/actions/workflows/<fichier>/dispatches` avec un jeton à grain fin limité
au dépôt (Actions : lecture et écriture ; expire le 2027-02-12, à renouveler). Les crons GitHub restent dans
les YAML en filet de secours ; seul l'humain commite les lignes `cron:` (D36).

- **Sonde J0** (ancien `probe.yml`, retiré en T21) : son job cron-job.org a été désactivé par
  l'humain. Ses passages étaient enregistrés `trigger = manual` (`event` dans `job.json`) ; `probe analyze`
  ne calcule `cron_delay_s` que sur les passages `schedule` (voir écarts du lot L32b).
- **Collecte MVP** (`collect.yml`) : job cron-job.org `17 */2 * * *` (D62), **fuseau UTC**, mêmes créneaux
  que `COLLECT_CRON` (réglé par l'humain sur cron-job.org en T20), corps `{"ref": "main", "inputs": {"trigger": "schedule"}}`. Un tel passage se comporte
  comme un passage du cron : `TRIGGER = schedule`, `scheduled_at` = dernier créneau de `COLLECT_CRON`
  (M22, recalculé par `tracker.collect`), `cron_delay_s` renseigné, créneau honoré et écart fermé pour
  M22/M26, et le job est sauté si `COLLECT_ENABLED` ≠ `true`. Un lancement à la main (onglet Actions,
  entrée par défaut `manual`) reste `trigger = manual`, `scheduled_at` = `null` (D34 (1)), et tourne
  quelle que soit la variable. Si cron-job.org et le cron de secours tirent sur le même créneau, la
  concurrence `collect` les exécute l'un après l'autre ; le second constate que son créneau est déjà
  honoré et s'arrête sans appel API ni ligne (étape 0, D45 (3)) [L33]. Coût : ≈ 1 min Actions par job
  arrêté (installation), dans la marge de §4.7.
- La sauvegarde en artefact (§8.2) n'est lancée que si l'étape d'upload (`id: upload`) a échoué
  (`steps.upload.outcome == 'failure'`, D34). `GH_EVENT_SCHEDULE` n'est plus transmis à la collecte (D34).

## 8. Destinations des résultats

### 8.1 J0 (sans Supabase) — choix : **branche `j0-results` + release `j0-probe`**

> Campagne close (D62). Le workflow de sonde est supprimé (T21) ; la branche et la release restent,
> lues par `j0-aggregates.yml` et par `probe analyze`.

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
  chaque fichier **< 2 Gio**, **aucune limite de taille totale** ni de bande passante. Besoin à 2 h (D62) :
  12 passages/jour × 31 = **372 assets/mois** de ≈ 0,5–1 Mo (≈ 4,5–7,5 Mo/jour quelle que soit la cadence,
  spec §5.3). Marge : × 2,7 sur le nombre (à 1 h : 744, encore sous la limite). Un passage
  arrêté à l'étape 0 ne produit pas d'asset. `tests/test_config.py` vérifie `COLLECT_SLOTS_PER_DAY × 31 < 1 000`.
- **Conservation** : l'archive n'est **jamais** purgée ; elle seule permet de reconstruire l'historique au-delà
  de la saison en cours et des 3 premiers jours de la suivante (M27, D9, D47, D62). La purge exige `archive_ref` sur le passage créateur (§5.2).
- Échec d'upload → étape en échec → workflow en échec (signalé, M21). Copie de secours en artefact (14 jours)
  uniquement dans ce cas.

## 9. Secrets et configuration

| Nom | Type | Utilisé par | Jalon |
|---|---|---|---|
| `CR_API_TOKEN` | secret Actions | collect, site-data (`tracker.cards`) ; probe jusqu'à T21 | J0 (L4, Q5) |
| `SUPABASE_DB_URL` | secret Actions (URL du pooler session, mot de passe inclus) | collect.yml (collect, quality, retention) ; site-data.yml (étape `analyze` seule, D61 (4)) | MVP (L7, Q8) |
| `VERCEL_DEPLOY_HOOK_URL` | secret Actions (URL du Deploy Hook de `main`) | site-data.yml (étape de déploiement seule) | site v1 (T36) |
| `CR_API_BASE_URL` | variable Actions (facultative) | collect, site-data | J0 |
| `COLLECT_ENABLED`, `SITE_DATA_ENABLED` | variables Actions (`true` pour activer) | collect, site-data | MVP (T20), site v1 (T36) |
| ~~`PROBE_ENABLED`~~ | variable Actions | plus lue (T21), supprimée par l'humain | J0 |
| `GITHUB_TOKEN` | automatique | releases, branche `j0-results` | J0, MVP |

- `SUPABASE_URL` / `SUPABASE_SERVICE_KEY` **ne sont pas nécessaires** (psycopg) ; le site v1 ne lit aucune
  clé (§11.1, option B). Une clé anon côté Vercel ne viendrait qu'en v0.4, si des requêtes dynamiques
  s'avèrent utiles.
- Aucun secret dans le code ni les fixtures. Les secrets ne sont exposés qu'à l'étape qui en a besoin (`env:`
  par étape). `tests/test_config.py` vérifie que `config_values()` ne contient aucune valeur d'environnement.
- Config : `tracker/config.py` est l'emplacement unique (D12). Les noms de clé sont ceux de la spec ;
  `tests/test_config.py` fige les valeurs v2.0. Les clés hors spec sont regroupées sous « Clés d'architecture ».
  `config_hash()` (16 hex) est stocké dans chaque passage (P2).
- **Valeurs dérivées de la cadence (spec §4.7)** : seules `COLLECT_INTERVAL_H` (2, D62) et
  `COLLECT_SLOTS_MISSED_TOLERATED` (1, D45 (1)) sont saisies ; le reste est **calculé** dans `config.py` :

  | Clé | Formule | Valeur à I = 2 h |
  |---|---|---|
  | `COLLECT_CRON` | `"17 */I * * *"` | `17 */2 * * *` |
  | `COLLECT_SLOTS_PER_DAY` (architecture, `runs_expected`) | `24 // I` | 12 |
  | `COLLECT_RUNS_PER_DAY_MIN` | `24 // I − COLLECT_SLOTS_MISSED_TOLERATED` | 11 (D45 (1) ; §4.7 strict : 12) |
  | `COLLECT_SLOT_TOLERANCE_MIN` | `I × 60 // 3` | 40 |
  | `COLLECT_MAX_GAP_H` | `(1 + tolérés) × I + COLLECT_SLOT_TOLERANCE_MIN / 60` | 4 h 40 = 14/3 ≈ 4,667 (D45 (1) ; §4.7 strict, 0 toléré : 2 h 40) |
  | `CRON_DELAY_WARN_MIN` | `COLLECT_SLOT_TOLERANCE_MIN // 2` | 20 |
  | `CARD_DAY_CLOSE_LAG_H` (M41) | `I` | 2 |

  `tests/test_config.py` vérifie ces formules, leur cohérence à 3, 4 et 6 h, le budget de minutes
  (12 × 30 × 3 = 1 080 ≤ 1 500 ; 1 200 avec les 4 passages quotidiens du secours arrêtés à l'étape 0 ;
  1 440 si chaque créneau avait un second job arrêté à l'étape 0 ; deux jobs **complets** par créneau,
  2 160, dépasseraient le budget de 2 000), le nombre d'assets et `RUN_TIMEOUT_MIN < 40 < I × 60`.
  `J0_GO_CADENCE_H` est figé à 3 (grille historique de J0-4) et `J0_MAX_GAP_H` à 7 h (mode J0 de M41,
  D65 (3)) : ni l'un ni l'autre ne suit plus `COLLECT_INTERVAL_H`.
- `DEDUP_TIME_TOLERANCE_S = 2` est en config dès la v2 mais n'est **appliquée** par la collecte qu'à partir
  de L33 (T22). Aucun passage de production n'a lieu avant T20, qui dépend de L33 : aucun `config_hash`
  stocké ne décrit une tolérance non appliquée. Conservation (D47) : `SEASON_START_WEEKDAY = 0` (lundi), `SEASON_RESET_HOUR_UTC = 8` (D49),
  `SEASON_MAX_DAYS = 35`, `SEASON_PURGE_GRACE_DAYS = 3` (D62), `RETENTION_DAYS = 35 + 3 = 38` (borne dérivée),
  `RETENTION_TARGET_RATIO = 0.60`
  (M27, spec §5.2 : `R_max` est calculé par le rapport J0, pas par le code).
- `COLLECT_BACKUP_CRON = "17 */6 * * *"` (architecture) : copie de la ligne `cron:` de `collect.yml`,
  vérifiée par test ; elle ne sert qu'à ce contrôle (le calendrier se juge sur `COLLECT_CRON`).

## 10. Ce que lira la future tâche Claude (v0.2, anticipation seulement)

La tâche planifiée Claude (v0.2) lira le snapshot quotidien `data/snapshots/AAAA-MM-JJ.json`, désormais
produit par `site-data.yml` (§11), dans le repo et sans secret (D7). Il porte déjà l'état de qualité du
jour (`day_valid`, `reasons`, issus de `quality_daily`) pour que le rapport puisse avertir quand les
données sont incomplètes. Rien de la tâche Claude elle-même n'est construit.

**v0.2.1 (spécifiée, spec v2.17 §10 bis)** : le bilan de chaque saison CR, `data/seasons/AAAA-MM.json`,
calculé par rejeu de l'archive brute M16 (§12). La tâche Claude pourra le citer, avec les mêmes règles que
pour le snapshot.

## 11. Site v1 et agrégats de cartes (D53, spec v2.4 §10, lot L45)

> Ce que le site v1 doit faire : un site **public**, en lecture seule, sur la **méta des cartes**. Il
> montre les métriques M28–M44 et les pages S1–S5. Il est hébergé sur Vercel Hobby (usage non
> commercial). Les données publiées viennent de la **collecte** (Supabase gratuit, 500 Mo) : aucun jour
> J0 réel n'est exploitable, le site public ouvre au premier jour clos et valide après T20 (D66 (2)).
> Le mode J0 (`j0-aggregates.yml`, `analyze --source j0`) ne sert qu'à la démonstration et aux tests.
>
> Décisions du director déjà prises :
> - les variantes d'une carte (évolution, héros) comptent avec la carte de base (M31) ;
> - les icônes sont affichées depuis les URL `iconUrls` de l'API, sans copie dans le dépôt ;
> - le rôle anonyme de Supabase ne lit que des agrégats ;
> - le segment affiché par défaut est le Top 1000 ;
> - le site est en français, avec les noms de cartes en anglais.
>
> Aucun seuil n'est écrit dans le site ni dans les fichiers de comptes quotidiens. Les seuils
> **[CAL]** (des valeurs à calibrer) vivent dans `tracker/config.py`, sont recopiés dans le snapshot
> et sont relus par la page S4.

### 11.1 Calcul des agrégats : où et quand

Le calcul se fait toujours en Python, par `python -m tracker.analyze`. Ce programme est le seul qui
calcule un chiffre (spec §10, principe P2). Les deux options ci-dessous diffèrent par la manière dont
le **site** lit les résultats :

- **A** : le site lit la table `card_daily_stats` dans Supabase, par PostgREST, avec la clé anon et la RLS.
- **B** : le site lit des **snapshots JSON commités** dans le dépôt, au moment du build, et ne sert que
  des fichiers statiques.

| Critère | A : le site lit `card_daily_stats` | B : le site lit les snapshots JSON (recommandée) |
|---|---|---|
| Quota Supabase (500 Mo) | Table ≈ 375 lignes/jour, ≈ 15 Mo/an (≈ 3 %, M41). À cela s'ajoute l'egress des visiteurs (5 Go/mois en offre gratuite), qui dépend du trafic public et que l'on ne maîtrise pas. | Même table, écrite par `analyze` (M41 : jamais purgée). Egress : une lecture par jour par le workflow (`CARD_STATS_RECOMPUTE_DAYS + 1` = 3 jours de combats, ≈ 12 Mo/jour, ≈ 0,4 Go/mois), quel que soit le trafic. |
| Sécurité | La clé anon est publiée dans le navigateur. Avant d'ouvrir le site, il faut une migration qui retire à `anon` la lecture de `battles`, `player_rankings` et `collection_runs` : la migration actuelle l'accorde (spec §5.1, Q20, critère §10.9). Les agrégats lisibles sont ensuite exposés à des requêtes arbitraires. | Le site n'a **aucune** clé et ne contacte jamais Supabase. Rien d'écrivable n'est exposé. La migration de retrait des droits `anon` se fait quand même (c'est une exigence de la spec), mais aucune page ne dépend de la RLS. |
| Simplicité | Il faut un client Supabase, une stratégie de cache ou d'ISR, et une gestion d'erreurs quand l'API est en pause. Le site et la base sont alors couplés. | `analyze` écrit des fichiers et le site les lit. Tout se teste hors réseau (`pytest`, build du site sur des fixtures). |
| Fraîcheur | Quotidienne : l'unité est le jour clos (M41), le site n'y gagne rien. | Quotidienne, avec un délai de build et de déploiement de ≈ 1–2 min. |
| Vercel Hobby | Fonctions ou ISR comptées dans les quotas. Le site tombe si le projet Supabase est en pause ou en panne. | Fichiers statiques seulement : seule la bande passante compte (100 Go/mois). Si la collecte ou Supabase s'arrête, le site reste en ligne avec les dernières données, et le bandeau « Données en retard » (M42) s'affiche. |
| Reprise | Recalcul depuis `battles` (saison en cours, M27) ou depuis l'archive M16. | Pareil. En plus, chaque snapshot reste dans l'historique git, et on peut reconstruire le site d'un jour passé à partir du commit de ce jour-là. |

**Recommandation : B.** Les comptes quotidiens restent dans `card_daily_stats`, comme le demande M41,
mais le site ne lit **que** les JSON commités. Cette option ne publie aucune clé et ne dépend pas de la
disponibilité de Supabase. Elle ne consomme pas de quota pour les visites, et les chiffres affichés
sont ceux d'un fichier versionné, ce qui facilite la traçabilité exigée en §10.9. Si v0.4 a besoin de
requêtes dynamiques (decks), on pourra y faire lire `card_daily_stats` par la clé anon : la RLS sera
déjà en place.

**Ce que produit `analyze`** (forme physique, laissée au game-architect par M41) :

| Fichier ou table | Contenu | Taille | Lu par |
|---|---|---|---|
| `card_daily_stats` (Supabase) | Une ligne par `(season_id, day, segment, card_id)` (M33) : `appearances`, `mirror_appearances`, `wins`, `losses`, `draws`, `wins_opp_out`, `losses_opp_out` (v2.5 : victoires et défaites non miroirs face à un adversaire hors segment), `evo_appearances`, `hero_appearances`, `variant_known`, `partial_day`, `hours`, `config_hash`, `computed_at` ; **v2.13 (D108)** : comptes pondérés `numeric(14, 6)`, `games_wr_w2`, `games_opp_out_w2`, `method` (§5.4). Contraintes (tolérance §6.2) : `wins + losses + draws + mirror_appearances = appearances`, `wins_opp_out ≤ wins`, `losses_opp_out ≤ losses`, bornes Σw². | ≈ 15 Mo/an | `analyze` (fenêtres), le QA |
| `card_daily_totals` (Supabase) | Une ligne par `(season_id, day, segment)`, même à `decks = 0` dès qu'un combat retenu existe ce jour-là : `decks`, `sides_raw` (v2.13, à la place de `sides_capped`), `sides_unranked` (v2.5 : côtés comptés de `S` face à un adversaire sans rang stocké ≤ `S`, égalités comprises, non emboîté), `wins`, `losses`, `draws` (tous les decks comptés, sans exclusion de miroir), `wins_opp_out`, `losses_opp_out` (comptes des références M43), `variant_known` (decks avec `variants_x` renseigné, mesure de calibration §10.9), `partial_day`, `hours`, `config_hash`, `computed_at` ; **v2.13** : `decks_w2`, `games_w2`, `games_opp_out_w2`, `method`, comptes pondérés (§5.4). Contraintes : `wins + losses + draws = decks`, `decks ≤ sides_raw`, `sides_unranked ≤ decks`, `wins_opp_out + losses_opp_out ≤ sides_unranked`. La spec parle de « ligne de totaux » : une table séparée évite les colonnes vides. | négligeable | idem |
| `data/snapshots/AAAA-MM-JJ.json` | Contenu minimal de M41 : jour de référence `D`, horodatages, `source`, `day_valid`, fenêtres 1/3/7/14/saison par segment et par carte, signaux, seuils, référentiel des cartes. JSON compact, sans indentation. | ≈ 250 Ko (≈ 50 Ko gzip) | site (S1, S2, S4), tâche Claude (§10) |
| `data/site/series-<season_id>.json` | Copie des lignes de `card_daily_stats` et `card_daily_totals` d'une saison, avec les intervalles de Wilson quotidiens et l'usage sur 7 j glissants déjà calculés (M37, M35). Réécrit chaque jour pour la saison en cours, figé ensuite. | ≈ 7,9 Mo par saison (1,3 Mo en gzip, mesuré sur `series-2026-11.json`, L101) ; reste dans git (D140 (4), D142 (3)) | site (S3 : courbes et choix de la saison, pages de saison passée) |
| `data/cards/catalog.json` | Référentiel `/cards` (§11.3) | ≈ 30 Ko | `analyze` |

**Archivage d'une saison close (v0.2.1, §12)** : sa matière est l'**archive brute M16** (releases
`archive-AAAA-MM`, gardées indéfiniment, D139), et non `series-<season_id>.json` : les séries ne portent ni
decks, ni joueurs, ni l'état final M50 de la saison (étude L101 §3.1). Les séries restent dans git pour les
pages de saison passée de S3 (D140 (4)). Les snapshots quotidiens d'une saison close quittent
`data/snapshots/` pour l'asset `snapshots-{season_id}.tar.gz` de la release `archive-{season_id}` une fois
sortis de l'historique de S3 (M60, §12.8) ; ils restent dans l'historique git.

**Quand.** Le workflow `site-data.yml` (T35) tourne une fois par jour à **03:50 UTC**. Il est déclenché
**en `workflow_dispatch` seulement**, par cron-job.org (D38), sans aucune ligne `cron:` (D36). Avec
`CARD_DAY_CLOSE_LAG_H` = 2 h (D62), le jour J−1 est clos dès le passage de 02:17 : l'exécution de 03:50
publie J−1, avec une marge d'un créneau (si 02:17 manque, `D` = J−2 ce jour-là et J−1 suit le lendemain).

**`git_sha` du snapshot (D61 (1)).** `site-data.yml` passe à `tracker.analyze --git-sha` le **dernier
commit hors `data/`** (`git log -1 --format=%H -- . ':(exclude)data'`, checkout `fetch-depth: 0`), et non
`GITHUB_SHA` : le commit de données du bot ne change pas ce SHA, donc une 2e exécution sans nouveau code
ni nouvelle donnée ne réécrit aucun fichier et ne crée aucun commit. Un nouveau commit de code change
`git_sha` et réécrit le snapshot du jour. Sans commit hors `data/` trouvé, repli sur `GITHUB_SHA`.

**Garde (D61 (2)).** Le job ne tourne que si `vars.SITE_DATA_ENABLED == 'true'` **et**
`github.ref == 'refs/heads/main'`, y compris pour un lancement manuel : sans la variable, ou depuis une
autre branche, il est sauté (aucune écriture, aucune minute). `CR_API_TOKEN` n'est exposé qu'à
`tracker.cards`, `SUPABASE_DB_URL` qu'à `tracker.analyze`, `VERCEL_DEPLOY_HOOK_URL` qu'au déploiement.

À chaque exécution, le workflow :
1. met à jour `/cards` (§11.3) ;
2. recalcule `D − 2 … D` (M41 : sans les jours dont 00:00 est `< C`, coupure effective, avec le
   rattrapage du jour du reset pendant un report de la garde de gel, §5.3) ; **toute la saison** si des
   lignes de la saison portent une autre méthode que `CARD_STATS_METHOD` (M41 v2.13, §11.10) ;
3. écrit les tables, puis le snapshot et la série de la saison ;
4. commite `data/` sur `main` avec `github-actions[bot]` (rien si les fichiers sont identiques hors
   `computed_at` ; push avec jusqu'à trois `pull --rebase`) ;
5. appelle le Deploy Hook (§11.5) **seulement si un commit vient d'être poussé** (D61 (3)) ; secret absent
   → `::error::` et échec, données déjà commitées ; hook en échec → redéploiement depuis Vercel.

**Seuils publiés.** `thresholds` du snapshot recopie les clés de `analyze.SNAPSHOT_THRESHOLD_KEYS`, dont
`COLLECT_INTERVAL_H` (D67 (1), objet libre, sans changement de schéma) : le site en tire l'intervalle de
collecte affiché, sans aucune valeur en dur, et l'omet si la clé manque.

### 11.2 Stack du site

| Élément | Choix | Pourquoi |
|---|---|---|
| Générateur | **Astro** (TypeScript), sortie statique (`output: 'static'`, dossier `dist/`). Preset Vercel « Astro » détecté automatiquement. | Les données changent une fois par jour : aucun serveur n'est utile. Astro produit du HTML sans JS par défaut, ce qui aide sur mobile à 360 px (§10.8). Il génère une page par carte (S3) avec `getStaticPaths`. Le JS se limite aux îlots qui en ont besoin. Un framework React en export statique chargerait React sur chaque page sans usage ici (écart à D5 accepté, stack Astro inscrite à la ROADMAP, D65). |
| Interactivité | **Un îlot** en TypeScript sans framework pour S2, de même que les sélecteurs de S1. Il lit `?segment=&window=&sort=&order=` (§10.8) et trie ou filtre les lignes du snapshot. **Aucun calcul de métrique** dans le navigateur : il ne fait que trier, filtrer et formater des valeurs déjà présentes. | L'URL porte la vue, comme l'exige §10.8. Sans JS, la page affiche la vue par défaut (Top 1000, 7 j, tri par usage), rendue au build. |
| Graphiques (S3) | **SVG écrits à la main**, rendus au build : courbe d'usage avec bande de Wilson, usage 7 j, winrate avec bande, repères aux jours partiels. Un graphique par segment pour la saison en cours. Les autres saisons sont des pages générées : `/cartes/{id}/saison/{season_id}`. | Trois formes simples ne justifient pas une bibliothèque (Recharts ≈ 100 Ko plus React). Aucun JS, et le SVG produit est testable. Les points absents (M38 : `games_wr < WINRATE_MIN_GAMES`, fenêtre incomplète) ne sont pas tracés : les valeurs vides sont déjà dans les données. |
| Données au build | `site/src/lib/data.ts` cherche, dans l'ordre : `SITE_DATA_DIR`, puis `../data` s'il contient un snapshot (le dernier fichier de `snapshots/` et `site/series-*.json`), puis la fixture synthétique `test/fixtures/collect` (bandeau « données synthétiques ») **seulement si `SITE_ALLOW_FIXTURE=1`** (développement, CI). Sans cette variable, l'absence de données **fait échouer le build** (« build refusé ») : un déploiement Vercel ne publie jamais de chiffres synthétiques (D63 (2), D64 (3)). Le build copie aussi le snapshot du jour dans `dist/data/snapshot.json`, pour l'îlot. | Le Root Directory de Vercel vaut `site`. L'option « Include files outside the root directory in the Build Step » est activée par défaut, donc `../data` est lisible. Vercel ne définit pas `SITE_ALLOW_FIXTURE` (§11.5 : aucune variable). |
| Tests | `vitest` pour `src/lib/` (formats §10.8, règles d'affichage M38, tri avec les valeurs vides en fin de liste, refus du build sans données ni `SITE_ALLOW_FIXTURE=1`). `astro check` et `astro build` en CI sur la fixture (`SITE_ALLOW_FIXTURE: "1"` dans le job `site` de `ci.yml`). Une recherche du motif `#[0289PYLQGRJCUV]{3,}` dans `dist/` doit trouver 0 résultat. | Tests hors réseau, sans secret. |

**Pages** : S1 `/`, S2 `/cartes`, S3 `/cartes/{card_id}`, S4 `/methode`, S5 `/mentions`. Toutes ont le
bloc de fraîcheur (M42) et le pied de page de la politique de fans, recopié mot pour mot. Le bandeau
« Données en retard » dépend de l'heure de **consultation** (`now − computed_at > SITE_STALE_AFTER_H`) :
c'est une comparaison de dates, pas une métrique, et un petit script la fait dans le navigateur, avec
le seuil lu dans le snapshot. Sans JS, le bloc de fraîcheur affiche quand même la date de calcul.

**Accessibilité** :
- chaque SVG a `role="img"`, un `aria-label` qui le résume (« usage de 12,0 % à 14,1 % sur la saison »)
  et un tableau équivalent dans un `<details>` ;
- un signal se lit par son texte (« RISING », « monte ») et son symbole, jamais par la seule couleur ;
  conformément à M38, une carte sans signal n'a aucune couleur ;
- contrastes AA, focus visible, en-têtes de tableau triables sous forme de `<button>` avec
  `aria-sort`, `lang="fr"` ;
- le nom de la carte est toujours écrit en texte à côté de son icône ; l'icône est décorative,
  `alt=""`, pour que le lecteur d'écran ne lise pas le nom deux fois (`CardName.astro`, D64 (3)) ;
- les icônes portent `referrerpolicy="no-referrer"` : l'adresse de la page n'est pas transmise au
  serveur d'images de Supercell (S5, D68 (4)).

Objectif : Lighthouse accessibilité ≥ 95 sur mobile.

**Mobile** : la mise en page part de 360 px. Le tableau S2 garde la colonne carte figée et défile
horizontalement. Les sélecteurs sont des `<select>` natifs. Les icônes viennent de l'URL `medium` de
l'API, affichées en 48–64 px avec `width`/`height` fixés et `loading="lazy"`.

### 11.3 Données des cartes (`/cards`)

- `python -m tracker.cards` est la première étape de `site-data.yml`. Il utilise le secret
  `CR_API_TOKEN`, qui existe déjà.
- Il appelle `GET /cards` via `ApiClient`, avec la même politique M4/M5 que la collecte.
- Il écrit `data/cards/catalog.json`, trié par id : `id`, `name` (anglais, tel que l'API le donne),
  `rarity`, `elixirCost`, `maxLevel`, `maxEvolutionLevel`, `iconUrls.medium`,
  `iconUrls.evolutionMedium`, `iconUrls.heroMedium`. Le fichier n'est réécrit que si son contenu
  change : c'est ce qui sert de cache.
- **Icônes** : le site affiche directement les URL de l'API (décision du director), sans rien copier.
  Si une image ne charge pas, le nom reste affiché, puisqu'il est écrit en texte à côté (`alt=""`, §11.2).
  Icônes servies depuis `api-assets.clashroyale.com`, acceptées pour le site v1 (D63 (5)).
- **Échec de l'API** : `tracker.cards` garde le catalogue précédent et émet un `::warning::`, et le site
  se construit quand même. Une carte présente dans les agrégats mais absente du catalogue est d'abord
  complétée par les champs `name`/`iconUrls` d'un battlelog, s'il y en a un dans la fenêtre lue (M41).
  Sinon elle s'affiche « Carte {id} ».
- La session Claude n'a aucun secret (D7) : elle lit `catalog.json` dans le dépôt. En mode J0, le
  référentiel vient des battlelogs bruts, ce qui n'oblige pas à appeler `/cards`.

### 11.4 Arborescence : `site/` dans ce dépôt

```text
tracker/
  demo_aggregates.py   comptes bruts par carte depuis les archives J0 (fait, L45)
  analyze.py           M28–M41 : card_daily_stats, snapshot, séries (sources postgres | j0)       [T29–T31]
  cards.py             référentiel /cards                                                       [T32]
supabase/migrations/20261114000000_card_stats.sql   tables d'agrégats + droits anon (§5.1)      [T28]
data/
  cards/catalog.json
  snapshots/AAAA-MM-JJ.json
  site/series-<season_id>.json
site/                  projet Astro : squelette T33, pages S1–S5 T34 (package.json, astro.config.mjs, tsconfig.json)
  src/pages/index.astro, cartes/index.astro, cartes/[id].astro, cartes/[id]/saison/[season].astro,
            methode.astro, mentions.astro
  src/components/      Freshness, Footer, SignalList, CardTable (îlot), UsageChart, WinrateChart
  src/lib/             data.ts, format.ts, display.ts (M38), sort.ts (+ *.test.ts)
  test/fixtures/       snapshot et série synthétiques (CI)
.github/workflows/
  j0-aggregates.yml    workflow_dispatch : comptes bruts J0 → branche j0-results (fait, L45)
  site-data.yml        workflow_dispatch : cards → analyze → commit data/ → déploiement           [T35]
  ci.yml               + job `site` (npm ci, vitest, astro check, astro build)                   [T33]
```

On garde le **même dépôt** pour quatre raisons :
- l'application Vercel voit déjà ce dépôt privé ;
- les données sont produites ici, et le site comme la tâche Claude les lisent ici ;
- un changement de schéma du snapshot touche `analyze.py` et `site/` dans **une** PR, sous une seule
  CI ;
- un dépôt séparé demanderait un jeton inter-dépôts pour pousser les données.

Les inconvénients sont mineurs et se règlent par configuration :
- Vercel construirait à chaque push, d'où une *Ignored Build Step* (§11.5) ;
- la CI ne doit pas tourner sur les commits de données, d'où un `paths-ignore: ['data/**']` sur `push`
  dans `ci.yml`.

### 11.5 Déploiement sur Vercel (import du dépôt)

L'humain a déjà un compte Vercel relié à GitHub, et l'application voit
`awemenon/clash_royale_meta_tracker`. Il faut **importer ce dépôt** (Dashboard → *Add New… → Project*
→ *Import*) avec les réglages suivants :

| Réglage | Valeur |
|---|---|
| Project Name | au choix (donne l'URL `<nom>.vercel.app`, Q18) |
| Framework Preset | **Astro** |
| Root Directory | **`site`** |
| Include files outside the Root Directory in the Build Step | **activé** (valeur par défaut, nécessaire pour lire `../data`) |
| Install Command | `npm ci` |
| Build Command | `npm run build` (= `astro check && astro build`) |
| Output Directory | `dist` |
| Node.js Version (*Settings → Build and Deployment*) | 22.x (même valeur que `engines.node` de `site/package.json`) |
| Environment Variables | **aucune**. Le site ne lit aucun secret ni aucune clé Supabase. |
| Production Branch (*Settings → Environments → Production*) | `main` |
| Ignored Build Step (*Settings → Git*) | commande `git diff --quiet HEAD^ HEAD -- . ../data` : aucun build si ni `site/` ni `data/` n'ont changé |
| Deployment Protection | valeur par défaut (les previews demandent une connexion Vercel, la production est publique) |

Ce que l'humain devra faire, dans l'ordre (T36), **après** la fusion sur `main` et la mise en service
de la collecte (T19b, T20 ; liste complète au §11.9) :
1. Importer le dépôt avec ces réglages (Project Name `cr-meta-tracker`, Root Directory `site`). Tant que
   `main` n'a pas de `data/`, le build de production est **refusé** par `data.ts` (D63 (2)) et rien
   n'est publié : c'est voulu.
2. Créer un *Deploy Hook* (*Settings → Git → Deploy Hooks*, branche `main`) et enregistrer son URL dans
   le secret Actions `VERCEL_DEPLOY_HOOK_URL`. `site-data.yml` l'appelle après un commit de données poussé.
   **Pourquoi** : sur Hobby, pour un dépôt privé, Vercel peut refuser de déployer automatiquement un
   commit dont l'auteur n'est pas le titulaire du compte, ce qui est le cas de `github-actions[bot]`.
   Le hook déclenche le build sans dépendre de l'auteur du commit. À vérifier en T36 : si le push du
   bot déploie déjà, le hook est redondant mais sans danger. Si le hook lui-même est refusé, on passe
   par un déploiement CLI (`vercel deploy --prod`, secret `VERCEL_TOKEN`).
3. Vérifier que `main` accepte les pushes de `GITHUB_TOKEN` : `permissions: contents: write` dans
   `site-data.yml`, et aucune règle de protection qui les bloque.
4. Ajouter la variable Actions `SITE_DATA_ENABLED = true` **quand `quality_daily` a un premier jour clos
   et valide** (D66 (2)) ; elle permet aussi de couper le workflow sans commit.
5. Sur cron-job.org, créer le job quotidien de **03:50 UTC** : `POST
   /repos/awemenon/clash_royale_meta_tracker/actions/workflows/site-data.yml/dispatches`, corps
   `{"ref": "main"}`, avec le jeton à grain fin existant (Actions en lecture et écriture). On peut
   lancer la première exécution à la main (onglet Actions, branche `main`).
6. Vérifier que le commit du bot est déployé (par push ou par le hook), valider le nom du site et le
   domaine (Q18), noter l'URL publique dans `README.md`.

**Avant la fusion** :
- **Production.** `main` n'a pas de dossier `site/`. Un import fait avant la fusion échoue (« Root
  Directory "site" does not exist ») ; après la fusion et tant que `data/` manque, le build est refusé
  (étape 1). Dans les deux cas rien n'est publié.
- **Preview.** Chaque push sur la branche de travail qui modifie `site/` ou `data/` produit un
  déploiement *Preview*, visible seulement après connexion à Vercel. Sans `data/` ni
  `SITE_ALLOW_FIXTURE`, il est refusé lui aussi : on valide le site en local ou en CI sur la fixture.
- **Mise en public.** Elle a lieu au premier déploiement de production qui trouve `data/` sur `main`,
  c'est-à-dire après le premier commit de `site-data.yml`. Il ne faut **pas** changer la branche de
  production pour la branche de travail.
- Le Deploy Hook vise `main` ; `SITE_DATA_ENABLED` reste à `false` jusqu'au premier jour valide.

### 11.6 Développement sur les données J0 (Q13)

`observations.jsonl.gz` (branche `j0-results`) ne contient que des `deck_hash`, **pas d'ids de
cartes**. Les cartes ne figurent que dans les logs bruts : assets `raw-<clé>.jsonl.gz` de la release
`j0-probe`, ≈ 16 Mo par passage.

- **Voie normale : le workflow `j0-aggregates.yml`.**
  - Il se lance uniquement en `workflow_dispatch` et n'utilise que `GITHUB_TOKEN`, avec
    `contents: write` comme seule permission.
  - Il télécharge les assets (`gh release download`) et lance `python -m tracker.demo_aggregates`.
  - Il commite `aggregates/j0_cards.json` et `aggregates/j0_cards_rows.jsonl` sur `j0-results`. Ces
    fichiers ne contiennent aucun tag joueur, et la session Claude les lit par `git fetch`, sans secret
    (D7).
  - Il garde le groupe de concurrence `j0-probe`, hérité de la sonde (retirée en T21).
  - Jours exploitables (M41, mode J0) : écarts entre passages ≤ `J0_MAX_GAP_H` = 7 h (D65 (3)), valeur
    figée indépendante de la cadence de production, pour qu'une relance retrouve les mêmes jours.
  - **À noter : le workflow doit être sur `main` pour être déclenchable.** Il faut donc le fusionner,
    ou le faire commiter par l'humain.
- **Constat du lot L45.** Dans cette session, `gh api` en REST (passant par le proxy de la session)
  a pu lire et télécharger les assets de la release. C'est ce qui a permis de lancer le script sur les
  vraies données. Je ne présente pas cette voie comme la voie normale : elle dépend de l'environnement
  de la session, et D7 veut que la session n'ait accès à aucun secret. Le workflow reste la référence.
- **Ce que fait `demo_aggregates`.**
  - Il applique M7 et M8, le rang du passage (M15, M29), la déduplication de tous les passages
    ensemble (`battle_id` strict, puis ±2 s par `collect.group_observations`), les variantes
    fusionnées (M31), et les miroirs et égalités de M33/M34 (`wins + losses + draws + mirror =
    appearances`).
  - Il **n'applique pas** le plafond M30, ni les jours exploitables J0 de M41, ni les fenêtres, ni les
    signaux : ces règles relèvent de `analyze --source j0` (T30).
  - Sa sortie est déterministe.
  - Résultat du 14/11 sur 10 passages : 222 066 observations donnent 33 955 combats et 123 cartes, en
    ≈ 1 min 20 s.
- **Lot L47 (T30).** `analyze --source j0` existe : il réutilise `demo_aggregates.load_j0` (lecture et
  déduplication), applique le plafond M30 et les jours exploitables de M41, et écrit un snapshot au
  schéma **provisoire** `card_snapshot/0` (fenêtre 1 seulement, comptes M33 et mesures de
  calibration), en attendant le schéma de T31. Les migrations (`supabase/migrations/`) sont appliquées
  dans l'ordre des noms ; `20261114000000_card_stats.sql` crée les deux tables et ferme les tables
  brutes au rôle `anon`.
- **Production : pas de J0 (D66 (2)).** `analyze --source j0` écrit le snapshot et la série au format
  de production (`source = "j0_probe"`, non certifiés) et le workflow les commite sur la branche lancée.
  Aucun jour J0 réel n'est exploitable (le calcul rend le code 1, rien n'est commité) : le site public
  ne publie que les données de la collecte. Pour une démonstration, lancer `j0-aggregates.yml` sur une
  branche de travail, jamais sur `main`. `demo_aggregates` restera un contrôle indépendant des
  comptes `A`, `Mi`, `wins`, `losses` et `draws` (§10.9, contrôles QA).

### 11.7 Schéma du snapshot `card_snapshot/1|2` et des séries `card_series/1|2` (T31, lot L49 ; L91)

Le schéma définitif est `docs/snapshot.schema.json` (JSON Schema 2020-12, `oneOf` snapshot ou séries,
`additionalProperties: false` partout). Il remplace le schéma provisoire `card_snapshot/0` de L47. Les
tests valident chaque JSON publié contre lui (`jsonschema`, dépendance `dev` seulement).

**Règles communes.**
- JSON compact, clés triées, tous les flottants arrondis à `RATIO_DIGITS` décimales, sans `-0.0`.
- Un ratio ou un intervalle dont le dénominateur vaut 0 vaut `null`. Un intervalle est un couple
  `[lo, hi]` (Wilson, `z = CI_Z`, M37).
- Les écarts et les deltas sont des fractions (0,08 = +8,0 points) : le site les met en forme.
- Aucun tag de joueur.
- Fichier réécrit seulement si son contenu change hors `computed_at`.

**Snapshot `data/snapshots/<D>.json`** (`schema = "card_snapshot/1"`) :
- **En-tête** : `D`, `season_id` (le jour du reset, la saison qui commence), `computed_at`, `source`
  (`collect` ou `j0_probe`), `certified`, `last_run_at`, `day_valid`, `reasons`, `partial_day`,
  `config_hash`, `git_sha`, `j0` (période de la sonde, ou `null`), `thresholds` (clés de §10 en
  vigueur), `windows` = `["1", "3", "7", "14", "season"]`, `calibration` (§10.9, ou `null`).
- **`segments["100"|"500"|"1000"].windows[<w>]`** :
  - `window` : `length`, `start`, `end`, `complete`, `days_used`, `days_invalid` (M35) ;
  - `totals` : comptes sommés de `card_daily_totals`, plus `unranked_share` et `capped_share` ;
  - `reference` (M43) : `ref_wr`, `ref_wr_in` et `ref_wr_out`, chacun avec `_n` et `_ci`, plus
    `stratified` (les deux strates ≥ `REF_STRATUM_MIN_GAMES`) et `display` ;
  - `cards[]` (cartes avec `appearances > 0`, triées par `card_id`) : les comptes, `decks`, `usage`,
    `usage_ci`, `games_wr`, `winrate`, `winrate_ci`, `g_in`, `g_out`, `winrate_in`, `winrate_in_ci`,
    `ref_c`, `ref_stratified`, `wr_rel`, `wr_rel_ci` (M44), `mirror_rate`, `evo_share`, `hero_share`,
    les deltas M36 `delta`, `rel_delta`, `winrate_delta` et `wr_rel_delta` (toujours `null` pour
    `season`), et `display` (M38).
  - Les valeurs de `display` sont `shown`, `low_confidence`, `hidden` ou `insufficient`, pour `usage`,
    `winrate` (règle commune au winrate et à `wr_rel`) et `winrate_in`.
- **`signals[]`** (M39, M40 ; liste vide si `day_valid = false`) :
  - champs : `card_id`, `segment`, `window` (1 pour ANOMALY), `type` (`RISING`, `FALLING`, `ANOMALY`),
    `direction`, `u0`, `u1`, `delta`, `rel_delta`, `z` (`null` pour une carte nouvelle), `a0`, `a1`,
    `n0`, `n1`, `top100_lead` ;
  - contexte M44 (`games_wr`, `wr_rel`, `wr_rel_ci`, `ref_c`, `ref_stratified`, `winrate`,
    `winrate_ci`), à `null` sous `WINRATE_MIN_GAMES` ;
  - tri par (`type`, `segment`, `window`, `card_id`).
- **`cards`** : référentiel `{card_id: {name, icon, rarity, elixirCost}}` des cartes présentes.

**Séries `data/site/series-<season_id>.json`** (`schema = "card_series/1"`) :
- **En-tête** : `season_id`, `until`, `source`, `certified`, `computed_at`, `config_hash`.
- **`days[]`** : `day`, `valid`, `reasons`, `partial_day`.
- **`totals[]`** : une entrée par (jour, segment), avec les comptes, `partial_day`, `hours`, les parts et
  `reference` (M43 du jour).
- **`cards[]`** : une entrée par (jour, segment, carte), avec les métriques du jour (mêmes champs que
  `cards[]` du snapshot, sans deltas), `usage_7` et `usage_7_ci` (fenêtre glissante de
  `SERIES_ROLLING_USAGE_DAYS` jours, `null` si elle est incomplète).

**Version 2 : `card_snapshot/2` et `card_series/2` (L91, D108 et D98).** Un seul changement de version
regroupe la pondération (D108) et `signal_readiness` (Q38, D98) : les deux touchent la même forme, aucun
n'est encore produit, et le site ne migre qu'une fois son lecteur. `docs/snapshot.schema.json` décrit les
quatre formes (`oneOf`) : `/2`, produites par `analyze` dès T52, et `/1`, gardées pour la lecture (D98)
mais plus produites. Différences de `/2` :
- **Comptes pondérés** : tous les comptes deviennent des `number ≥ 0` (6 décimales, `WEIGHT_DECIMALS`) :
  comptes des totaux et des cartes, `decks`, `games_wr`, `g_in`, `g_out`, `ref_wr_n`, `ref_wr_in_n`,
  `ref_wr_out_n`, et `a0`, `a1`, `n0`, `n1`, `games_wr` des signaux. Restent entiers : `card_id`,
  `segment`, `window`, `length`, `days_used`, `hours`, `sides_raw`, `valid_streak`.
- **Totaux** (fenêtres du snapshot et `totals[]` des séries) : `sides_raw` (entier) et
  `weight_removed_share` (`1 − decks / sides_raw`, `null` si `sides_raw = 0`) remplacent `sides_capped`
  et `capped_share` ; ajout de `decks_w2`, `games_w2`, `games_opp_out_w2`.
- **Cartes** (`cards[]` du snapshot et des séries) : ajout de `games_wr_w2` et `g_out_w2` (=
  `games_opp_out_w2` en base). Les Σw² sont publiés (et non `n_eff`) : `n_eff` s'en déduit pour la
  tâche Claude (§10) et ne dépend pas de la réponse à Q53 ; le site n'en calcule rien (les intervalles
  sont déjà publiés).
- **Méthode** : `thresholds.CARD_STATS_METHOD` obligatoire dans le snapshot ; champ de premier niveau
  `card_stats_method` dans les séries. Un snapshot `/1` vaut `recent_cap_v1`.
- **`signal_readiness`** (M46), clé obligatoire de premier niveau : `{reference_segment, valid_streak,
  groups: {"3"|"7"|"anomaly": {ready, first_day, first_publication}}}`, dates `AAAA-MM-JJ` ou `null`.
- **Lecture par le site** : accepte `/1` et `/2` (`SNAPSHOT_SCHEMAS`), lit `/2` en priorité ; un champ
  absent de `/1` (`signal_readiness`, Σw², `sides_raw`) → repli v2.10 ou omission. Après la bascule
  (§11.10), tous les fichiers de `data/` de la saison 2026-11 sont en `/2`.


### 11.8 Exploitation : recalculer un jour resté sans ligne (M41, T17, D70 (1), D71 (2))

Cas : plusieurs exécutions de `site-data.yml` ont manqué, et un jour `X` est sorti de la fenêtre
`D − 2 … D` sans avoir été calculé (aucune ligne `card_daily_stats` / `card_daily_totals`, ou une ligne
calculée sur des combats incomplets). Il n'y a pas de rattrapage automatique au MVP, hors jour du reset
(D70 (1)) ; la procédure est manuelle, lancée par l'humain sur un poste qui a `SUPABASE_DB_URL` (la
session Claude n'a aucun secret, D7) :

1. **Limite d'abord** : si 00:00 UTC de `X` est antérieur à la coupure effective **actuelle** `C`
   (§5.3), le jour est **figé** : ses combats sont purgés (en base, il ne reste que la saison en cours
   et au plus 3 jours de la précédente) et il ne peut plus être recalculé. Il reste visible comme jour
   sans ligne dans le snapshot et les séries ; seule l'archive M16 permettrait un recalcul hors base
   (non outillé au MVP). Ne pas aller plus loin.
2. **Combats manquants** : si des passages de collecte ont aussi manqué ou échoué ces jours-là, rejouer
   leurs archives (T17) : `python -m tracker.collect --storage postgres --replay <archive>` (archive téléchargée de la release `archive-AAAA-MM` ; idempotent,
   les combats de `battle_time < C` sont écartés).
3. **Recalcul** : `python -m tracker.analyze --storage postgres --now <instant>` (option `--now`, ISO
   8601, qui existe dans le code), sans `--root`, avec un instant où `X` était dans la fenêtre. Choisir
   `--now = X + 3 j 03:50Z` : le jour de référence vaut alors `D = X + 2` et la fenêtre est
   `X … X + 2`, tous postérieurs à `X`. **Ne pas** choisir un instant qui mettrait dans la fenêtre un
   jour antérieur à la coupure actuelle : `analyze` évalue la coupure à l'instant `--now`, plus ancienne
   que l'actuelle, et réécrirait un jour dont les combats sont déjà purgés (comptes faux). Les lignes
   prennent `computed_at = --now`.
4. **Publication** : relancer `site-data.yml` (onglet Actions, branche `main`) : l'exécution normale
   relit toute la saison dans les tables et réécrit la série et le snapshot du jour.

`--now` n'est pas un mode d'exploitation testé en tant que tel (il sert aux tests et au rejeu) ;
vérifier après coup le résumé imprimé (`jours recalculés […]`).

### 11.9 Mise en service : actions humaines, dans l'ordre

1. Fusionner la PR sur `main` (workflows, migrations, site).
2. **T19b** : appliquer sur Supabase, dans le SQL Editor, `20261114000000_card_stats.sql` **puis**
   `20261115000000_quality_daily_runs_degraded_m20.sql` (une fois chacune, §6).
3. **T20** : lancer `collect.yml` à la main depuis `main` (entrée `manual`), vérifier la ligne
   `collection_runs` `ok`, l'asset dans `archive-AAAA-MM` et la ligne `quality_daily` ; un 2e passage
   manuel immédiat n'insère que les combats nouveaux.
4. Sur cron-job.org, créer le job de collecte `17 */2 * * *`, fuseau UTC : `POST
   /repos/awemenon/clash_royale_meta_tracker/actions/workflows/collect.yml/dispatches`, corps
   `{"ref": "main", "inputs": {"trigger": "schedule"}}`.
5. Variable Actions `COLLECT_ENABLED = true`.
6. **T36** : importer le dépôt dans Vercel (projet `cr-meta-tracker`, Root Directory `site`, réglages
   §11.5) ; le build de production est refusé tant que `data/` manque.
7. Deploy Hook de `main` → secret Actions `VERCEL_DEPLOY_HOOK_URL`.
8. Vérifier que `main` accepte les pushes de `GITHUB_TOKEN`.
9. Au premier jour clos et valide dans `quality_daily` : variable `SITE_DATA_ENABLED = true`.
10. Sur cron-job.org, créer le job de **03:50 UTC** : `POST …/actions/workflows/site-data.yml/dispatches`,
    corps `{"ref": "main"}` (première exécution possible à la main).
11. Vérifier le déploiement du commit du bot, valider nom et domaine (Q18), noter l'URL dans `README.md`.

### 11.10 Changement de méthode de comptage : bascule D108 et recalcul de la saison 2026-11 (M41 v2.13) [L91]

**Règle permanente (M41 v2.13, codée par T53).** À chaque exécution de `tracker.analyze` (mode collecte),
après le calcul de `D` et de la coupure effective `C` (§5.3) :

1. `s` = saison de `D` ; `methods = Storage.card_daily_methods(s, since = premier jour d ≥ C)` (méthodes
   distinctes des lignes de `s` dont 00:00 UTC est ≥ `C`).
2. Si `methods` contient autre chose que `CARD_STATS_METHOD` : les jours recalculés ne sont plus
   `D − 2 … D` mais **tous les jours de `s`**, du premier jour de la saison à `D`, sans les jours dont
   00:00 est `< C` (`recompute_days` reçoit `first = jour du début de s`). C'est la **seule exception au
   gel de M41**, déclenchée par les données (une ligne d'une autre méthode) : aucune option, aucune
   valeur de config à changer (`CARD_STATS_RECOMPUTE_DAYS` et `config_hash` restent ceux du régime
   normal), et elle s'éteint d'elle-même : après l'écriture, toutes les lignes portent la méthode courante.
   La coupure M27 n'est **jamais** levée : un jour dont les combats peuvent être purgés n'est pas
   recalculable (il garderait sa méthode, et n'entre pas dans le test 1, d'où pas de boucle). Pour la
   saison 2026-11, `C` = 2026-11-02 08:00 jusqu'à la purge du 2026-12-10 : seul le jour du reset
   (02/11) est hors du recalcul, et il n'a aucune ligne (collecte ouverte mi-novembre).
3. Écriture : une seule transaction `upsert_card_daily(jours, …)` pour toute la saison (tout ou rien) ;
   les combats sont lus **jour par jour** (`battles_between(d, d + 1)`, mémoire bornée à un jour).
4. Avec `--root` : snapshot de `D`, séries de `s` (`card_series/2`, `card_stats_method`) et
   **régénération des snapshots conservés** de `s` : tout `data/snapshots/<d>.json` de `season_id = s`,
   `d < D`, dont la méthode (`thresholds.CARD_STATS_METHOD`, absente → `recent_cap_v1`) diffère, est
   reconstruit avec la référence `d` (même `D`, mêmes fenêtres, données actuelles des tables et de
   `quality_daily`), `computed_at` = maintenant, `last_run_at` repris de l'ancien fichier, `git_sha` du
   code. Les snapshots d'autres saisons ne sont pas touchés. Au 19/11 : le seul fichier `2026-11-18.json`.
5. Résumé imprimé : `recalcul de saison s : méthode(s) trouvée(s) …`, jours, snapshots régénérés.

**Option `--dry-run`** (T53) : tout le calcul, aucune écriture (ni tables, ni fichiers) ; imprime en plus,
par jour et par segment, `decks` avant → après, `sides_raw`, `weight_removed_share`, le nombre de
violations d'invariants et la durée. Lancée par le workflow `analyze-preview.yml` (§7).

**Durée estimée** : ≈ 25 000 combats par jour ; au moment de la bascule (vers le 20–25/11), 7 à 12 jours,
soit ≈ 200 000 à 300 000 combats lus une fois (≈ 100 Mo d'egress, 2 % du quota mensuel). Le calcul exact
compte, par clé et par compteur, des **entiers par valeur de `n`** (le poids d'un joueur-jour ne dépend
que de `n`), puis convertit en une somme de fractions par clé : coût proche du calcul actuel, quelques
secondes par jour. Total attendu < 5 min, dans le `timeout-minutes: 20` de `site-data.yml` ; l'aperçu
affiche la durée réelle avant la vraie exécution. Même si la bascule glissait au 06/12 (35 jours), le
total resterait ≈ 10 min.

**Échéances.** La bascule doit être faite **avant le reset du 2026-12-07 08:00** : la règle ne regarde que
la saison de `D` ; une saison 2026-11 encore en `recent_cap_v1` après le reset ne serait plus recalculée
(cohérente avec elle-même, mais pas avec la décision D108 (6)). Limite absolue : la purge du 2026-12-10
08:17 (§5.2), après laquelle la saison n'est plus en base.

**Ordre de bascule (actions humaines, sauf mention ; une seule matinée ; D114).**

0. Préalables : PR du chantier (L91–L94, L98) relue par l'humain, CI verte, prête à fusionner. Attendre que
   la publication de **03:50 UTC** du jour ait réussi (le site montre J − 1). Réserver **une heure d'affilée**
   pour les étapes 3 à 5 (voir « Fenêtre texte / chiffres » ci-dessous).
1. Variable Actions `SITE_DATA_ENABLED = false`. Le déclenchement de cron-job.org est alors sauté. La
   collecte (toutes les 2 h) continue : elle n'écrit pas dans `card_daily_*`, et la garde de gel ne lit
   que `max(day)` (compatible avec les deux schémas). Ne pas lancer « Repair variants (D99) ». Le site
   reste en ligne avec les données de la veille (bandeau de retard seulement au-delà de
   `SITE_STALE_AFTER_H` = 30 h).
2. **Migration 4** dans le SQL Editor (mode d'emploi en tête du fichier), puis les deux requêtes de
   contrôle : 26 colonnes, `incoherent = 0`, toutes les lignes en `recent_cap_v1`. *Pourquoi avant la
   fusion* : le nouveau code ne rencontre jamais l'ancien schéma, et le retour arrière (ci-dessous) reste
   possible tant que rien n'a été écrit. Si l'ordre est inversé par erreur, le seul effet est une
   exécution en échec **sans écriture** (transaction), jamais des données fausses.
3. Fusionner la PR sur `main`. **Enchaîner aussitôt** les étapes 4 et 5.
4. *(director ou humain)* Actions → « Analyze preview (simulation) » → `main` (quelques minutes). Le
   résumé contient deux sortes de lignes :
   - **Bloquantes** (seules raisons de s'arrêter) : (a) le nombre de **violations d'invariants** doit être
     **0** ; (b) le **contrôle Σmin(n, 10)** doit passer : en **Top 1000**, pour chaque jour recalculé, le
     `decks` pondéré est égal à Σ min(n, 10) recalculé sur **les mêmes combats** (à `1e-6 × t` près ; M33,
     §10.9, B17 corrigé par L98a). Un workflow en échec (erreur, timeout) compte comme un contrôle non passé.
   - **Pour information** (ne pas s'arrêter) : recalcul de la saison 2026-11 annoncé (méthode trouvée
     `recent_cap_v1`), liste des jours, snapshots à régénérer (`2026-11-18` et suivants), durée, et la
     comparaison avec les **anciennes lignes stockées** (`decks` avant → après, `sides_raw` contre
     `decks + sides_capped`). Ces écarts-là sont **attendus** : chaque jour stocké a été calculé lors de sa
     dernière analyse, puis des combats et des rangs (M30 (6)) sont arrivés ; exemple QA : 18/11, 10 553
     publiés → ≈ 10 910. Ils ne disent rien de la méthode.
   Bloquant en échec → **ne pas faire l'étape 5** : appliquer « Arrêt après la fusion » ci-dessous.
5. Variable `SITE_DATA_ENABLED = true`, puis lancer **à la main** « Site data » (`site-data.yml`, `main`).
   Il recalcule toute la saison, écrit les tables (`player_weight_v1`), régénère les snapshots et les
   séries en `/2`, commite `data/` et appelle le Deploy Hook : le site affiche alors le texte et les chiffres
   pondérés.
6. Contrôles : `select method, count(*) from card_daily_totals where season_id = '2026-11' group by 1`
   → une seule ligne `player_weight_v1` (idem `card_daily_stats`) ; une 2e exécution manuelle de
   `site-data.yml` → **aucun recalcul de saison annoncé** (seul critère). Elle ne fait pas de commit
   (« données inchangées : aucun commit »), **sauf** si un passage de collecte a eu lieu entre les deux
   exécutions : le snapshot de `D` change alors par `last_run_at` (et par d'éventuels combats tardifs de
   `D`), et le commit de `data/` est légitime. Contrôle visuel du site (textes S4 de L93). La publication
   de 03:50 reprend normalement le lendemain.
7. **Après la bascule (lot dédié, B20, T57)** : rafraîchir les chiffres des vidéos `motion/` et
   `motion/portrait/` (usage, winrate, `REF_WR`, total de decks) depuis le snapshot `/2` publié à
   l'étape 5, puis rendre de nouveau les MP4. Ne pas diffuser les vidéos actuelles d'ici là.

**Fenêtre texte / chiffres (A1).** La fusion modifie `site/` : Vercel reconstruit la production (l'Ignored
Build Step laisse passer) avec le texte « Pondération » alors que `data/` est encore en `/1` (chiffres du
plafond). Solution retenue, la plus simple : **accepter cette fenêtre et la tenir courte**, en enchaînant
les étapes 3 à 5 d'une traite, cible **moins d'une heure** (aperçu et publication durent quelques minutes
chacun ; ne pas commencer l'étape 3 sans cette heure devant soi). Pendant la fenêtre, seul le texte de méthode
est en avance ; les chiffres affichés restent justes pour l'ancienne méthode. On ne touche pas aux réglages
Vercel (couper le déploiement automatique puis le rétablir ajoute deux manipulations et le risque d'oublier
la seconde). Si la fenêtre doit durer plus longtemps, c'est le cas « Arrêt après la fusion ».

**Arrêt après la fusion (A2)** : un contrôle bloquant de l'étape 4 échoue, ou l'étape 5 ne peut pas être
faite dans l'heure. Rien de pondéré n'a été écrit (l'aperçu n'écrit rien). Ne **pas** remettre
`SITE_DATA_ENABLED = true` sur ce code. Dans l'ordre, sans attendre :
   1. Revenir sur la fusion : bouton « Revert » de la PR sur GitHub, puis fusionner la PR de revert sur
      `main`. Vercel reconstruit le site avec l'ancien texte ; `main` a de nouveau le code du plafond.
   2. Lancer le **retour arrière SQL** ci-dessous (il passe, aucune ligne n'étant pondérée). L'ancien code
      ne sait pas écrire dans le schéma de la migration 4 : sans ce retour, sa publication échouerait.
   3. `SITE_DATA_ENABLED = true`, puis « Site data » à la main : publication au plafond, comme avant.
   Le site n'est ainsi jamais figé plus de quelques heures (bien en deçà des 30 h du bandeau de retard). On
   corrige ensuite dans une nouvelle PR (revert du revert + correctif), relue, et la bascule reprend à
   l'étape 0, **avant le 2026-12-07 08:00** (Échéances).

En cas d'échec de l'étape 5 : aucune ligne ni aucun fichier n'est écrit (transaction unique, pas de
commit) ; corriger, relancer : la règle se redéclenche tant que des lignes `recent_cap_v1` existent. Si la
correction ne tient pas dans l'heure, remettre `SITE_DATA_ENABLED = false` et appliquer « Arrêt après la
fusion ».

**Retour arrière** (seulement si le code pondéré n'a encore rien écrit : PR refusée après l'étape 2, ou
« Arrêt après la fusion », après le revert) : SQL ci-dessous dans le SQL Editor ; il refuse de tourner si une ligne pondérée existe.
Testé en local (migrations 1–3, migration 4, retour, puis contrat de stockage actuel vert).

```sql
begin;
do $$ begin
    if exists (select 1 from public.card_daily_totals where method <> 'recent_cap_v1')
       or exists (select 1 from public.card_daily_stats where method <> 'recent_cap_v1') then
        raise exception 'retour arrière refusé : des lignes pondérées existent (recalculer avec le code du plafond)';
    end if;
end $$;
alter table public.card_daily_stats drop constraint card_daily_stats_m33, drop constraint card_daily_stats_opp_out,
    drop constraint card_daily_stats_variants, drop constraint card_daily_stats_w2,
    drop constraint card_daily_stats_w2_nonneg, drop constraint card_daily_stats_method,
    drop column games_wr_w2, drop column games_opp_out_w2, drop column method;
alter table public.card_daily_totals add column sides_capped integer;
update public.card_daily_totals set sides_capped = sides_raw - decks::integer;
alter table public.card_daily_totals drop constraint card_daily_totals_results, drop constraint card_daily_totals_unranked,
    drop constraint card_daily_totals_variants, drop constraint card_daily_totals_w2,
    drop constraint card_daily_totals_w2_nonneg, drop constraint card_daily_totals_method,
    drop column decks_w2, drop column games_w2, drop column games_opp_out_w2, drop column sides_raw, drop column method,
    alter column sides_capped set not null, add constraint card_daily_totals_sides_capped_check check (sides_capped >= 0);
alter table public.card_daily_stats
    alter column appearances type integer, alter column mirror_appearances type integer, alter column wins type integer,
    alter column losses type integer, alter column draws type integer, alter column wins_opp_out type integer,
    alter column losses_opp_out type integer, alter column evo_appearances type integer,
    alter column hero_appearances type integer, alter column variant_known type integer,
    add constraint card_daily_stats_m33 check (wins + losses + draws + mirror_appearances = appearances),
    add constraint card_daily_stats_opp_out check (wins_opp_out <= wins and losses_opp_out <= losses),
    add constraint card_daily_stats_variants check (
        evo_appearances + hero_appearances <= variant_known and variant_known <= appearances);
alter table public.card_daily_totals
    alter column decks type integer, alter column sides_unranked type integer, alter column wins type integer,
    alter column losses type integer, alter column draws type integer, alter column wins_opp_out type integer,
    alter column losses_opp_out type integer, alter column variant_known type integer,
    add constraint card_daily_totals_results check (wins + losses + draws = decks),
    add constraint card_daily_totals_unranked check (
        sides_unranked <= decks and wins_opp_out + losses_opp_out <= sides_unranked),
    add constraint card_daily_totals_variants check (variant_known <= decks);
commit;
```

## 12. Bilan de saison (v0.2.1, spec v2.17 §10 bis, M49–M60, D139–D142) [L103]

> Mesures et justification : `docs/etudes/BILAN_SAISON_TECHNIQUE.md` (L101) ; scripts de mesure :
> `docs/etudes/scripts/bilan_saison/` (`light_replay.py`, `asof_replay.py`, `proto_summary.py`, `compare.py`,
> `deck_measure.py`). Arbitrages : D140 (deux releases, horloge du passage, snapshots après 14 j), D141
> (rejeu seul chemin, (4a)/(4b), 1,5 Mo, jour avec données = jour valide, SHA-256 des archives, témoin),
> D142 (lectures de la base, (4a) strict).

### 12.1 Vue d'ensemble

```text
 releases archive-{mois de debut(s)}, archive-{mois de debut(s+1)}  (M16, gardées indéfiniment)
        │  gh api : liste des assets → filtre par horodatage du nom → téléchargement (SHA-256 calculé)
        ▼
 tracker.season_replay   rejeu en flux, une archive à la fois, fusion M10 en mémoire, horloge = started_at
        │  SeasonBattles : BattleRow de la saison (jours ≤ d_R') + heures d'arrivée (combat, rang a, rang b)
        ▼
 tracker.season_summary  calcul pur M49–M58  ◄── quality_daily, card_daily_totals, collection_runs (lecture,
        │                                         jamais battles) ; catalog.json, win_conditions.json ; config
        │  validation M59 (1)–(5) ; (4a) rejeu « au gel » contre card_daily_totals.computed_at
        ▼
 data/seasons/AAAA-MM.json ─► commit + push sur main (M59 (6)) ─► témoin season_summary (M59 (7), §6.3)
                                                                        │
                                              tracker.season_cutoff (garde « season_summary », §5.5)
```

Un seul code de calcul, lancé par deux déclencheurs : `season-archive.yml` à la main (novembre 2026,
corrections `D…`) et le job `season-summary` de `site-data.yml` en automatique (§12.6), qui **appelle**
`season-archive.yml`. Aucune source `db` (v2.17, D141 (3)).

### 12.2 `tracker/season_replay.py` — rejeu en flux (M50, D141 (5)) [T60]

Pur hors lecture de fichiers : ni réseau, ni stockage. Réutilise `collect.load_archive`, `replay_fetch`,
`_run_ranks`, `_pick_source`, `_observed`, `_shifted_ids` et `normalize_battle` (aucune copie de la
règle de normalisation ou de fusion).

1. `select_archives(paths, season_start, last_run_started_at) -> list[Path]` : fichiers
   `run-<run_id>-<AAAAMMJJTHHMMSSZ>.jsonl.gz` dont l'horodatage du nom est dans
   `[date(debut(s)) 00:00 UTC ; last_run_started_at]`, triés par (`started_at`, `run_id`). Chaque archive
   ouverte est contrôlée : `meta.started_at` égal à l'horodatage du nom (à la seconde) et `meta.run_id`
   égal au `run_id` du nom (D144 (3)), sinon erreur (`SeasonReplayError`, aucun bilan).
   Fonction d'aide `asset_names_in_range(names, …)` partagée avec le workflow (filtre **avant**
   téléchargement : ≈ 70 assets de `archive-{mois de debut(s+1)}` sur ≈ 372).
2. `replay_season(paths, season) -> SeasonBattles` : pour chaque archive, **une à la fois** (on n'appelle
   pas `find_archives`, qui charge tout) : `load_archive` → `replay_fetch` → `_run_ranks` ; pour chaque
   `battle_id` des manifestes (ids **rattachés**, M11), la ligne vient du JSON archivé (`_pick_source`),
   sinon d'une observation d'un combat déjà accumulé (`_observed`) ; les ids stricts différents de l'id
   rattaché (fusion à ±2 s, 0,35 % des observations en novembre) sont rattachés par `_shifted_ids`, comme
   dans `process_archive`. Fusion M10 en mémoire : première version gardée, `seen_by_*` en OU, `rank_*`
   complétés par le premier rang connu (`COALESCE`).
3. **Horloge** (§5.2) : une observation de `battle_time < season_purge_cutoff(meta.started_at)` est
   écartée (comme `skip_before_cutoff`), comptée par passage. Les gardes ne sont pas rejouées.
4. **Heures d'arrivée** : chaque combat garde `seen_at` (`started_at` du passage qui l'a apporté en
   premier) et `rank_a_at`, `rank_b_at` (passage qui a rempli le rang, `None` si jamais). L'état « au gel
   `g` » s'en déduit sans relecture : combat présent si `seen_at < g`, rang gardé si `rank_*_at < g`
   (le `COALESCE` garde le premier rang connu : avant `g`, c'est soit le même, soit aucun). Trois
   horodatages par combat suffisent au contrôle (4a) (§12.5).
5. **Mémoire bornée** : les combats de jour UTC `> d_R'` sont jetés à la lecture, avec une marge de
   **8 s** après la fin de `d_R'` (`4 × DEDUP_TIME_TOLERANCE_S`) : elle ne sert qu'au rattachement ±2 s
   (M11) d'un combat de `d_R'`, jamais aux comptes (D144 (2)) ; mesuré ≈ 0,9–1,2 Go pour une saison de
   36 jours, ≈ 2 Go pour 35 jours pleins. `SeasonBattles.battles()` rend les combats des jours
   `date(debut(s))` … `d_R'` **entiers**, donc aussi 00:00–08:00 du premier jour (avant le reset) et
   08:00–24:00 de `d_R'` : ils ne servent qu'au poids M30 des jours partiels (D144 (2)) ;
   `in_season()` = `B(s)` de M49 (`[debut(s), debut(s + 1))`) ; `as_of(g)` = état au gel.
6. `SeasonBattles` porte aussi, par archive lue, `release`, `asset`, `run_id`, `started_at`, `bytes`,
   `sha256` (liste écrite dans le bilan, M50 v2.17), et les compteurs d'observations écartées.
7. **Avertissements** : purge différée à l'époque (`notes.retention.deferred` du passage d'origine, lue
   dans `collection_runs` quand elle est fournie) → `::warning::` ; archive illisible → erreur (aucun
   bilan).

**Équivalence exigée (M50 v2.17)** : sur des archives de test (fixtures de `tests/test_replay.py`, dont un
passage à fusion tolérante ±2 s et un rang rempli par un passage ultérieur), `replay_season` donne
exactement les mêmes lignes (`battle_id`, `battle_time`, decks, `seen_by_*`, `rank_*`) que
`collect --replay --passage-clock` des mêmes archives sur un `FileStorage` **vide**, relu par
`battles_between`. C'est la contre-épreuve de l'étude (comparaison 3, 90/90) rendue permanente.

**`collect --replay --passage-clock`** (T60) : la coupure de chaque passage rejoué devient
`season_purge_cutoff(run.started_at)` ; `--storage postgres` refusé (§5.2). Les lignes `collection_runs`
du rejeu gardent l'heure réelle (`started_at` du rejeu, `notes.replay_of`) : seules les coupures changent.

### 12.3 `tracker/season_summary.py` — calcul, validation, écriture [T61–T63]

**Partie pure** (testée hors réseau, sur `SeasonBattles` synthétiques) :

- M49 : jours de la saison, `days_total`, `days_valid` (une date sans ligne `quality_daily` n'est pas
  valide), `days_with_battles` (informatif), `first_data_day` / `last_data_day` / `coverage` / plages sans
  données **sur les jours valides** (v2.17, D141 (4)), `publishable`. **Jour du reset `d_R'`** (dernier
  jour, structurellement incomplet puisque la saison suivante commence à 08:00, D156, Q65) : **ignoré pour
  `coverage`** (une saison n'est « partielle » que si un jour autre que `d_R'` est invalide) ; s'il est
  invalide, il reste exclu des sommes comme tout jour invalide.
- M51–M57 : jour par jour, `analyze.compute_daily` / `daily_rows` (règles M28–M44 en vigueur, poids exacts
  en `Fraction`, arrondi unique à 6 décimales, M33), puis sommes de saison sans les jours invalides
  (fenêtre `season`, M35) ; rangs et tendance (M52) sur les fenêtres de `SEASON_TREND_WINDOW_DAYS`,
  tendance par la règle de M39 ; decks (M53) et paires (M56) avec joueurs distincts **entiers** (ensembles
  de tags en mémoire, jamais écrits) ; archétypes `season_pivot_v1` (M54) ; familles (M55,
  `WIN_CONDITIONS_FILE`) ; méta global (M57). Sommes regroupées par valeur de `n` comme `compute_daily`.
- Arrondis (D145 (2), D146 (1)) : les `appearances` d'un **deck exact** sont arrondies (6 décimales)
  **chaque jour**, puis sommées sur la saison ; les sommes d'archétypes, `other_decks`, `none` et `n_AB` des
  paires se font sur ces valeurs arrondies (pas d'arrondi par archétype ni par paire). L'élixir moyen
  (M57) est une `Fraction` exacte sur toute la saison, arrondie une fois. `n_A`, `n_B` des paires =
  `appearances` de M51 (D146 (2)). `top10_deck_share` (M57) prend ses N decks dans
  `SEASON_TOP_DECKS_SHARE_N = 10` (config, D145 (1) ; T63 remplace la constante de module).
- Decks, archétypes, familles (D146) : une **seule passe** jour par jour remplit, en plus des comptes de
  `compute_daily`, des comptes par **atome** `(deck_hash, deck adverse)`, le deck adverse n'étant gardé que
  s'il est à au plus `2 × ARCH_MAX_DISTANCE` = 4 cartes d'écart (sinon `None`) : c'est ce qui permet de
  reconnaître après coup un miroir d'archétype (M54 (3)) sans relire les combats. Les **pivots**
  `season_pivot_v1` sont choisis sur le segment Top 1000 (`max(SEGMENT_BOUNDS)`) et appliqués aux trois
  segments (D146 (4)). Familles de win conditions : `data/cards/win_conditions.json` (26 cartes, tirées de
  `motion/labo/familles.json`, ids par `catalog.json`, Q58 fermée), seuils de M53 (5 joueurs / 30
  apparitions, Q60 fermée).
- Tendance (M52, D145 (3)) : champs en **minuscules** comme `trend_signal` (`u0, u1, delta, rel_delta, z,
  a0, n0, a1, n1`, plages) ; `rank_*_day` vaut `null` quand le rang correspondant est absent.
- M58 : bloc `comparability` (clés de `SEASON_COMPARABILITY_KEYS` lues dans `config`), règle
  « comparable » contre le bilan `data/seasons/{s − 1}.json` s'il existe, `vs_previous`.
- M59 (1), (3), (4a), (4b), (5) : §12.5.
- Écriture : JSON compact, `sort_keys`, UTF-8 (`ensure_ascii=False`), `content_sha256` calculé sur le JSON
  canonique privé de `computed_at`, `comparability.inputs.source` et `content_sha256` (la liste des
  archives **entre** dans l'empreinte), puis inséré. Si le fichier existant a la même empreinte, il n'est
  **pas réécrit** (pas de commit nouveau pour un simple `computed_at`).

**Effets** (CLI) :

```bash
python -m tracker.season_summary due --storage postgres          # imprime season=AAAA-MM ou rien (§12.6)
python -m tracker.season_summary compute --season 2026-11 --archives DIR --manifest assets.json \
    --storage postgres --root . [--last-run-id N] [--dry-run]     # bilan + contrôles (1)–(5), écrit le fichier
python -m tracker.season_summary witness --season 2026-11 --root . --git-commit SHA --storage postgres  # (7)
```

- `compute` lit `list_runs` (statut, `archive_ref`, `notes.retention`), `quality_daily_between`,
  `get_card_totals(s)` ; détermine `last_run` (M50 : dernier passage **non rejoué**, `ok` ou `degraded`,
  démarré avant `d_R' + 3 j` + `ANALYZE_TIME_UTC`, ou celui de `--last-run-id`) et vérifie que chaque
  passage de la fenêtre qui a un `archive_ref` a son archive téléchargée (sinon `::error::`). `--manifest` :
  liste `{release, asset, bytes}` produite par le workflow ; le SHA-256 est calculé par Python sur le
  fichier lu. Si `data/seasons/{s}.json` existe, une archive absente ou de SHA-256 différent → `::error::`,
  rien écrit (M50 v2.17). `--dry-run` : tout le calcul et les contrôles, aucun fichier, résumé seul.
  Code de sortie 0 seulement si (1)–(5) passent.
- `witness` relit le fichier **tel que commité** (empreinte, taille, `schema`, `last_run`) et fait
  l'`upsert_season_summary` (`source = 'archive_replay'`, `validated_at = now`).
- Résumé du job (`$GITHUB_STEP_SUMMARY`) : taille, durée, nombre d'archives, combats, decks / archétypes /
  paires publiés, lignes (4a) comparées, (4b) `max_daily_decks_gap` (critères Q56, Q57 du QA).

### 12.4 Fichier `data/seasons/AAAA-MM.json` (M60, schéma `season_summary/1`)

Forme physique (noms de champs de la spec ; clés triées à l'écriture, listes dans l'ordre de la spec) :

```text
{ "schema": "season_summary/1", "season_id": "2026-11", "computed_at": "…Z", "content_sha256": "…",
  "season":        { debut, fin, days_total, days_valid, days_with_battles, first_data_day, last_data_day,
                     coverage, invalid_days_with_battles: [..], no_data_ranges: [[du, au], ..], publishable },
  "comparability": { schema, card_stats_method, config_hash, git_sha, computed_at,
                     inputs: { source, last_run_id, last_run_started_at, first_run_started_at, runs_read,
                               archives: [ { release, asset, run_id, started_at, bytes, sha256 } ] },
                     keys: { <SEASON_COMPARABILITY_KEYS> }, season_archetype_method, archetype_params: {..},
                     catalog_sha256, win_conditions_sha256 },
  "validation":    { checks: { schema, last_run, invariants, daily_at_freeze, privacy },
                     daily_rows_compared, daily_rows_other_method,
                     max_daily_decks_gap: { value, day, segment }, daily_rows_gap_over_1pct },
  "card_ref":      [ { id, name, icon, elixirCost } ],                    // trié par id
  "global":        { "100": {..}, "500": {..}, "1000": {..}, "battles_season": n },
  "cards":         { "<seg>": [ { card_id, days_present, appearances, decks?, usage, usage_ci, games_wr, … ,
                                  rank_start, rank_start_day, rank_end, rank_end_day, rank_peak, rank_peak_day,
                                  trend_status, trend? { u0, u1, delta, rel_delta, z, a0, n0, a1, n1, … } } ] },
  "decks":         { "<seg>": { items: [ { deck_hash: "…", card_ids: [8], … } ], other_decks: { count, appearances } } },
  "archetypes":    { "<seg>": { items: [ { archetype_id: "…", …, mirror_rate, … } ],
                                other: { count, appearances }, none: { decks_distinct, appearances } } },
  "win_conditions":{ "<seg>": { families: {..}, partition: {..} } },
  "pairs":         { "<seg>": [ { a, b, n_a, n_ab, p_b_given_a, p_ci, lift, … } ] },
  "vs_previous":   null | { previous_season_id, comparable, reasons, warnings, cards: {..}, global: {..}, … } }
```

- `deck_hash` et `archetype_id` en chaînes décimales (M53) ; intervalles en `[bas, haut]` ; champs sous
  seuil à `null` avec leur `n` (P3) ; nombres à 6 décimales.
- Noms fixés par le code (D145 (3), D146 (3)), que le schéma (T63) et la spec v2.19 suivent : champs de
  tendance en minuscules ; `archetypes.<seg>.other = {count, appearances}`, `archetypes.<seg>.none =
  {decks_distinct, appearances}` ; champs `ref_stratified`, `low_confidence`, `mirror_rate`. La forme exacte
  des éléments est celle de `tracker/season_summary.py` (`decks_block`, `archetypes_block`,
  `win_conditions_block`, `pairs_block`).
- Schéma JSON `docs/season_summary.schema.json` (T63, sur le modèle de `docs/snapshot.schema.json`) : sert
  au contrôle (1) et aux tests du site. Taille mesurée sur un prototype de novembre : 0,80 Mo (178 Ko gzip) ;
  plafond `SEASON_SUMMARY_MAX_BYTES = 1 500 000` (D141 (2)) ; la liste des archives ajoute ≈ 20 Ko.
  Un dépassement n'est jamais tronqué : bilan non validé.

### 12.5 Validation M59 (v2.17, D141 (1), D142 (2))

Dans l'ordre ; le premier échec arrête (`::error::`, raison dans le résumé, rien d'écrit ni de commité) :

1. schéma `season_summary/1` (validation par `docs/season_summary.schema.json`) et taille ≤
   `SEASON_SUMMARY_MAX_BYTES` (octets du JSON compact écrit) ;
2. `last_run` : démarré à `d_R' + 3 j` 00:00 + `CARD_DAY_CLOSE_LAG_H` (02:00) ou plus tard, statut `ok`
   ou `degraded`, non rejoué ; pour un bilan automatique, avant la purge de `s − 1` (garantie par la
   garde pour les saisons ≥ `SEASON_SUMMARY_GUARD_FROM`) ;
3. invariants de saison à la tolérance M33 (3) (`WEIGHT_TOL_PER_TERM × t`, `t` = nombre de termes
   (deck exact, jour) arrondis entrant dans la somme, D146), liste de M59 (3) ;
4. **(4a) bloquant, au gel** : pour chaque ligne `card_daily_totals` de la saison `s` et de la méthode
   `CARD_STATS_METHOD`, `g = computed_at` de la ligne ; on recalcule `sides_raw` et `decks` du couple
   (jour, segment) sur l'état « au gel `g` » de `SeasonBattles` (§12.2, 4.) par `compute_daily` /
   `daily_rows` (une seule passe par valeur distincte de `g` : en régime normal, une par jour) ; exigé :
   `sides_raw` **égal**, `|Δdecks| ≤ WEIGHT_TOL_PER_TERM × t`. Un couple qui a des côtés comptés au gel
   sans ligne en base, ou l'inverse, est un **échec** (D142 (2)). Les lignes d'une autre méthode sont
   seulement comptées (`daily_rows_other_method`). **(4b) informatif** : même comparaison sur l'état final
   (après `last_run`) : `max_daily_decks_gap` (valeur, jour, segment) et `daily_rows_gap_over_1pct`, jamais
   bloquant (novembre : +3,7 % le 28/11 en Top 1000) ;
5. vie privée : aucune entité de M53, M54, M56 sous seuil ; recherche du motif `#[0289PYLQGRJCUV]{3,}` dans
   le texte du fichier ; aucun champ de rang de joueur.

Puis (6) commit et push par le workflow, (7) `witness`. Si le push réussit mais que le témoin échoue,
l'exécution suivante retrouve un fichier de même empreinte (non réécrit, pas de commit) et écrit le témoin
avec le commit qui contient le fichier (`git log -1 --format=%H -- data/seasons/{s}.json`).

### 12.6 Workflows : `season-archive.yml` et job `season-summary` de `site-data.yml` [T66, T67]

**`season-archive.yml`** (`workflow_dispatch` + `workflow_call`), garde `github.ref == 'refs/heads/main'`,
`timeout-minutes: 30`, `permissions: contents: write`, `ubuntu-latest`, `fetch-depth: 0`.
Concurrence : `group: ${{ inputs.called && format('season-summary-{0}', github.run_id) || 'site-data' }}`
(lancé à la main, il attend `site-data` ; appelé, il est déjà dans l'exécution de `site-data` qui tient
le groupe : un même nom de groupe bloquerait l'appel). Entrées : `season_id` (obligatoire), `last_run_id`
(facultatif), `dry_run` (`true` par défaut à la main, `false` quand appelé), `called` (`false`).

1. Liste des assets des releases `archive-{mois de debut(s)}` et `archive-{mois de debut(s+1)}` par
   `gh api --paginate repos/{owner}/{repo}/releases/tags/{tag}` (`GITHUB_TOKEN`, lecture) ; filtre par
   l'horodatage du nom (`python -m tracker.season_replay assets …`, même fonction que le code) ;
   téléchargement `gh release download --pattern` dans `$RUNNER_TEMP/archives` ; `assets.json`.
2. `python -m tracker.season_summary compute … --storage postgres` (`SUPABASE_DB_URL` exposé à cette
   seule étape ; lecture de `quality_daily`, `card_daily_totals`, `collection_runs`, ≈ quelques Mo).
3. Si `dry_run` : fin (résumé seul). Sinon commit de `data/seasons/{s}.json` par `github-actions[bot]`
   (rien si inchangé), push avec jusqu'à trois `pull --rebase` (même script que `site-data.yml`).
4. `python -m tracker.season_summary witness …` (`SUPABASE_DB_URL`, seule autre étape qui le voit).
5. Deploy Hook si un commit a été poussé et que le site lit `data/seasons/` (après T69).

**Job `season-summary` de `site-data.yml`** (T67) : l'étape `python -m tracker.season_summary due
--storage postgres` est la **dernière** du job `publish`, **après** le commit et le Deploy Hook (D153 (1)),
avec `continue-on-error: true` : une base injoignable n'est qu'une annotation, sans sortie donc sans
bilan, et ne bloque jamais la publication (M59) ; l'exécution du lendemain réessaie. Condition :
`!cancelled() && steps.analyze.outcome == 'success'` : le bilan part si `analyze` a réussi, **même si**
le commit ou le déploiement ont échoué (D153 (2)). Elle écrit `season=…` dans `$GITHUB_OUTPUT`
(sortie du job `season_summary_due`). Règle pure `season_summary_due(now, prev_has_totals, current_last_day,
prev_has_summary)` : `s − 1` est dû si **aucun témoin**, des lignes `card_daily_totals` de `s − 1`
existent, la garde de gel est levée (ligne de `s` de jour ≥ `d_R + 2`, même lecture que §5.3) **et**
(`season_id(s − 1) ≥ SEASON_SUMMARY_GUARD_FROM` ou `now < debut(s) + SEASON_PURGE_GRACE_DAYS`, c.-à-d.
avant la purge d'une saison hors garde). Un échec suivant réessaie le lendemain tant que c'est dû. Job
`season-summary` : `needs: publish`, `if: needs.publish.outputs.season_summary_due != ''`,
`uses: ./.github/workflows/season-archive.yml` avec `season_id`, `dry_run: false`, `called: true`, et le
seul secret `SUPABASE_DB_URL` (plus `VERCEL_DEPLOY_HOOK_URL` après T69). Un échec de ce job ne touche pas
la publication du jour (déjà commitée par `publish`).

**Calendrier** : novembre 2026 : `season-archive.yml` à la main dès le **2026-12-10 03:00** (le passage de
02:17 est archivé), `last_run` = ce passage, après ou avant la purge de 08:17 (l'archive est immuable) ;
d'abord `dry_run = true` ; **fait** (D156) : run 48535964464, commit `941c7f1`, témoin écrit, 274 archives,
757 s ; 2e exécution (run 48538356524) sans commit, témoin inchangé. Décembre 2026 : calcul automatique par l'exécution de `site-data.yml` du
**2027-01-07 03:50** (garde de gel levée par `D` = 06/01), purge à 08:17 si le témoin est écrit.

### 12.7 Durées et limites

Mesuré (L101, 4 vCPU) : 216 archives, 244,6 Mo, 3–4 min, 0,92 Go ; prévu : novembre complet ≈ 4–7 min,
≈ 1,2 Go ; saison pleine de 35 j ≈ 8–12 min, ≈ 2 Go (runner `ubuntu-latest` : 16 Go). `timeout-minutes: 30`
(marge × 2,5 au pire). Minutes gratuites (dépôt public) ; aucune lecture de `battles`, donc pas d'egress
Supabase notable.

### 12.8 Job `snapshots-archive` de `site-data.yml` (M60, D140 (3)(5)) [T68]

`needs: publish` (indépendant de `season-summary`), `contents: write`. L'étape `due` du job `publish`
calcule aussi `snapshots_season` : la plus ancienne saison `s'` qui a encore des fichiers dans
`data/snapshots/`, un **témoin** `season_summary`, et dont **tous** les snapshots sont plus anciens que
l'historique de S3 : `D ≥ date du dernier snapshot de s' + SIGNAL_HISTORY_DAYS`. Étapes :

1. `tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -cf - <fichiers> | gzip -n` →
   `snapshots-{s'}.tar.gz` (`SNAPSHOTS_ARCHIVE_ASSET`) : deux exécutions donnent le même SHA-256.
2. Si l'asset existe déjà dans `archive-{s'}` : même SHA-256 (téléchargé et recalculé) → étape 4 ;
   SHA-256 différent → `::error::`, rien retiré. Sinon `gh release upload` **sans `--clobber`**.
3. Relecture : taille par `gh api …/releases/assets/{id}`, téléchargement, SHA-256 comparé ; écart →
   `::error::`, rien retiré.
4. `git rm` des fichiers de `s'`, commit, push (trois `pull --rebase` au plus). Ils restent dans
   l'historique git ; le site et les vidéos ne lisent que `[D − 13, D]` (étude L101 §7).

Exemple de la spec : dernier snapshot de `2026-11` daté du 06/12, bilan validé le 11/12 → déplacés par
l'exécution dont `D` ≥ 20/12, celle du 21/12 à 03:50. Test du site : `historyNoData` identique avant et
après le retrait (critère « Snapshots » de §10 bis.7).

### 12.9 `db-size.yml` — taille par table (T70)

`workflow_dispatch` seul, garde `main`, `permissions: contents: read`, `timeout-minutes: 10`,
`SUPABASE_DB_URL` exposé à une seule étape, `psql` du runner (`-v ON_ERROR_STOP=1`, sortie en tableau
Markdown dans `$GITHUB_STEP_SUMMARY`), aucun commit. Requêtes (lecture seule) :

```sql
select c.relname,
       pg_total_relation_size(c.oid) as total_bytes,
       pg_relation_size(c.oid)       as heap_bytes,
       pg_indexes_size(c.oid)        as index_bytes,
       pg_total_relation_size(c.oid) - pg_relation_size(c.oid) - pg_indexes_size(c.oid) as toast_bytes,
       c.reltuples::bigint           as approx_rows
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public' and c.relkind = 'r'
order by total_bytes desc;
select pg_database_size(current_database()) as db_bytes;
```

Il ne peut tourner qu'une fois fusionné sur `main` (accord de l'humain, D141). À lancer le 09/12 et le 11/12
(avant et après la purge de novembre) : confirme `S_jour` (343 o par combat, `player_rankings`) et Q14.

**Mesure réelle avant la purge** (D155, run 48464906609, 2026-12-10 03:31 UTC, pic de la saison 2026-11
+ 3 j) : base **217,6 Mo = 43,5 %** du quota (estimation D62 : 322 Mo, 64,3 %) ; `battles` 182,0 Mo,
`player_rankings` 18,3 Mo, `card_daily_stats` 3,9 Mo, autres tables < 1 Mo chacune, `season_summary`
16 Ko. **Q14 fermée : non**, les classements restent gardés toute la saison (levier de 18 Mo seulement,
26 points de marge sous `DB_SIZE_WARN_RATIO` = 70 %). Marge suffisante pour `deck_daily_stats` (≈ +2 pts,
v0.3). Mesure après purge : 2026-12-11.
