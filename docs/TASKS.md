# Tâches — J0 (Faisabilité) puis MVP (Collecte fiable)

> Propriétaire : **game-architect**. Exécutant : **gameplay-developer** (sauf mention humain / director).
> Références : `docs/GDD.md` spec v1.2 (règles M…), `docs/ARCHITECTURE.md`.
> Chaque tâche fait au plus une demi-journée. « Fin » = commande ou test vérifiable.
> Tous les tests sont hors réseau et sans secret, sauf T10, T12 et T20 (exécutions réelles).

**Déjà fait (squelette, lot L3)** : `config.py` (toutes les clés v1), `ids.py` (M9, M13),
`normalize_tag` / `parse_battle_time` (M8), modèles, interface `Storage`, entrées `--check`,
fixtures, workflows, migration SQL. `python -m pytest` → 26 tests verts.

## Parallélisme

Les tâches d'une même vague ne touchent pas les mêmes fichiers et peuvent être confiées à des
agents différents. Une vague commence quand ses dépendances sont faites.

| Vague | Tâches parallélisables | Fichiers propres à chacune |
|---|---|---|
| 1 | **T1**, **T3**, **T7**, **T8**, **T13** | normalize.py · api.py · archive.py · quality.py · storage/files.py |
| 2 | **T2** (après T1), **T4** (après T3), **T14** (après T13), **T16** (après T8, T13) | normalize.py · api.py + fake_api.py · storage/postgres.py + ci.yml · quality.py |
| 3 | **T5** puis **T6** (même fichier fetch.py, en série) | fetch.py |
| 4 | **T9** | probe.py |
| 5 | **T10** (humain + dev), **T11**, **T15** | probe.yml · probe_analyze.py · collect.py |
| 6 | **T12** (campagne 48 h), **T17** (après T15) | — · collect.py |
| 7 | **T18** → **T19** → **T20** → **T21** | après le rapport J0 et la spec v2 |

Chemin critique J0 : T3 → T4 → T5 → T6 → T9 → T10 → T12 (+ T1, T7 en vague 1 ; T11 avant la fin de T12).

---

## J0 — Faisabilité

- [x] **T1 — Filtre et normalisation d'une entrée** · M7, M8, M9, M13, M15 (rang), M10 (`seen_by_*`)
  - Fichiers : `tracker/normalize.py` (`classify_entry`, `normalize_battle`), `tests/test_normalize.py`
  - Dépend de : —
  - Détail : ordre des tests (a) type ∈ `RETAINED_BATTLE_TYPES`, (b) 1v1, (c) tags + `DECK_SIZE` cartes à
    `id` entier, (d) `battleTime` lisible. Orientation `tag_a < tag_b`, couronnes et decks réorientés,
    `winner`, decks triés, `deck_hash_*`, `tower_*` depuis `supportCards[0].id` (vide si absent),
    `levels_*` / `variants_*` laissés à `None` jusqu'à T2.
  - Fin : `pytest tests/test_normalize.py` vert. Sur `battlelog_20RQJ8PY.json` : 3 retenues,
    `rejected_other_mode` = 2 (`riverRacePvP`, `friendly`), `rejected_not_1v1` = 1, `rejected_malformed` = 2 ;
    le combat A–B normalisé depuis le log de A et depuis celui de B donne des `BattleRow` égales hors `seen_by_*`.

- [x] **T2 — Niveaux et variantes compactés** · M14
  - Fichiers : `tracker/normalize.py` (`pack_levels`, `pack_variants`, branchement dans `normalize_battle`), `tests/test_normalize.py`
  - Dépend de : T1 (même fichier)
  - Détail : niveau normalisé `level + (MAX_CARD_LEVEL − maxLevel)` (hypothèse [J0], une fonction isolée
    pour changer de règle), `LEVEL_BITS` par carte dans l'ordre trié ; variantes `VARIANT_BITS` (1 si
    `evolutionLevel` ≥ 1 ; héros = 2 quand le champ sera connu). `None` si l'information manque.
  - Fin : tests aller-retour (pack puis unpack) ; 40 bits utiles max ; `None` sur une carte sans `level`.

- [x] **T3 — Seau à jetons, backoff, coupe-circuit** · M4, M5
  - Fichiers : `tracker/api.py` (`TokenBucket`, `backoff_delay`, `CircuitBreaker`), `tests/test_api_policy.py`
  - Dépend de : —
  - Fin : avec horloge simulée, 100 `acquire()` à 10/s prennent ≥ 9,9 s simulées ; `pause(10)` bloque tous
    les appelants ; `backoff_delay` = 2, 4, 8 puis plafonné à 30, jitter dans ±20 % ; le coupe-circuit
    s'ouvre à 25 échecs sur 50 et jamais avant 50 appels.

- [x] **T4 — Client API et transport simulé** · M5, M18
  - Fichiers : `tracker/api.py` (`ApiClient`), `tracker/fake_api.py`, `tests/test_api_client.py`
  - Dépend de : T3
  - Détail : `fake_api.fixture_transport(dir, script=None)` sert `ranking_page_*.json` (curseur `after`),
    `battlelog_<TAG sans #>.json`, 404 pour un tag inconnu ; `script` injecte des séquences
    (429 avec `Retry-After`, 503, timeout, 403) pour les tests.
  - Fin : `pytest tests/test_api_client.py` : 429 → retry après pause globale ; 503 ×3 puis 200 → succès,
    `retries_total` = 3 ; 503 ×4 → `ERROR` ; 404 → 1 seule tentative ; 403 → `ForbiddenError` ;
    le jeton n'apparaît ni dans `repr`, ni dans les messages d'erreur, ni dans les logs capturés (`caplog`).

- [x] **T5 — Lecture du classement** · M1
  - Fichiers : `tracker/fetch.py` (`fetch_ranking`), `tests/test_fetch.py`
  - Dépend de : T4
  - Fin : sur les fixtures, 5 joueurs en 2 pages, rangs 1–5, `rating` = `eloRating`, pages brutes conservées ;
    arrêt à `RANKING_TARGET_SIZE` ; classement illisible après retries → `readable = False`.

- [x] **T6 — Lecture parallèle des battlelogs** · M4, M17
  - Fichiers : `tracker/fetch.py` (`fetch_battlelogs`, `run_fetch`), `tests/test_fetch.py`
  - Dépend de : T5 (même fichier)
  - Fin : sur les fixtures, 5 tags lus, 3 OK, 2 en 404 ; jamais plus de `MAX_CONCURRENCY` requêtes en vol
    (compteur dans le transport simulé) ; un 403 en cours de route interrompt tout.

- [x] **T7 — Archive jsonl.gz** · M16
  - Fichiers : `tracker/archive.py`, `tests/test_archive.py`
  - Dépend de : —
  - Fin : écrire puis relire 1 000 enregistrements donne les mêmes dicts ; `bytes_written` = taille du
    fichier ; `release_tag_for(2026-11-30T23:59Z)` = `archive-2026-11`.

- [x] **T8 — Métriques de qualité pures** · M17, M18, M20, M21, M22, M25
  - Fichiers : `tracker/quality.py` (fonctions pures), `tests/test_quality.py`
  - Dépend de : —
  - Détail : `missed_battles_for_player` suit exactement la formule M20 (log plein = `n ≥ BATTLELOG_CAPACITY`,
    recouvrement, `part_pol`) ; `last_cron_slot` gère `m h * * *` avec `*` et `*/n` ; `run_status` renvoie
    le statut et la liste des seuils franchis.
  - Fin : `pytest tests/test_quality.py` : log de `battlelog_8QVU2CGL.json` (25 entrées) avec `L` antérieur
    à la plus ancienne → trou probable et estimation non nulle ; avec `L` dans le log → pas de trou ;
    `last_cron_slot("17 */6 * * *", 07:05Z)` = 06:17Z ; `db_size_pct` 0,71 → `degraded`, 0,91 → `failed`.

- [x] **T9 — Sonde : un passage** · M1, M4, M5, M7–M9, M17, M18, M23 (durée)
  - Fichiers : `tracker/probe.py` (`run`), `tests/test_probe.py`
  - Dépend de : T1, T6, T7
  - Détail : écrit `summary.json`, `observations.jsonl.gz`, `raw.jsonl.gz` (formats : ARCHITECTURE §8.1).
    `summary.json` est écrit **même en échec** (statut, cause). Code de sortie 1 si 403 / coupe-circuit /
    classement illisible.
  - Fin : `python -m tracker.probe run --offline tests/fixtures --out out/t` produit les 3 fichiers ;
    le test vérifie `players_targeted` = 5, `players_ok` = 3, `players_404` = 2, les compteurs `rejected_*`,
    et que le combat A–B a le même `battle_id` dans les observations de A et de B.

- [x] **T10 — Premier passage réel** · J0-1, J0-2, J0-3 · *dev + humain*
  - Fichiers : `.github/workflows/probe.yml` (corrections éventuelles)
  - Dépend de : T9, L4 (secret `CR_API_TOKEN` créé par l'humain), workflows fusionnés sur `main`
  - Fin : un `workflow_dispatch` vert ; asset `raw-*.jsonl.gz` présent sur la release `j0-probe` ;
    `runs/<…>/` présent sur `j0-results` ; recherche du préfixe du jeton dans le log du job = 0 occurrence.
    Si le chemin du classement (`RANKING_PATH`) ou la valeur de `type` diffèrent : corriger la clé, noter
    l'écart pour la spec v2.

- [x] **T11 — Analyse des passages J0** · M11 (Δt), M16 (estimation), M19, M20 par cadence, M22, M23, M24, M25 (estimation)
  - Fichiers : `tracker/probe_analyze.py`, `tracker/probe.py` (sous-commande `analyze`, option `--verify-ids`), `tests/test_probe_analyze.py`
  - Dépend de : T8, T9 (formats)
  - Détail : sous-échantillonne les passages horaires pour simuler 1/2/3/4/6 h ; pour chaque cadence,
    taux de joueurs en trou et taux de combats manqués (M20) ; distribution de Δt entre les deux côtés
    d'un même combat (appariement par paire + type + decks, sans passer par `battle_id`) ; conflits ;
    combats uniques par jour et distribution par joueur (p50/p90/p99/max) ; rotation par tranche de 6 h ;
    p50/p95 des durées et de `cron_delay_s`, créneaux manqués ; projection minutes Actions ; Mo/jour
    d'archive M16 estimés ; octets/jour en base estimés (343 o/combat mesurés, ARCHITECTURE §6).
    `--verify-ids` recalcule tous les `battle_id` depuis `raw-*.jsonl.gz` et compare.
  - Fin : sur 3 passages synthétiques fabriqués dans le test (dont un joueur avec trou), les chiffres
    attendus sont retrouvés à l'unité ; deux exécutions donnent un JSON identique octet pour octet.

- [ ] **T12 — Campagne horaire 48 h** · §8 J0 · *director + humain*
  - Fichiers : aucun (variable de dépôt `PROBE_ENABLED = true`, puis `false`)
  - Dépend de : T10
  - Fin : 48 dossiers `runs/` sur `j0-results` (ou écart documenté) ; `probe analyze` exécuté ; JSON remis
    au qa-tester pour `docs/qa/FAISABILITE.md`.

## MVP — Collecte fiable

- [x] **T13 — FileStorage et tests de contrat** · M10, M12, M19 (`dup_prev_runs`), M21 (abandoned), M24
  - Fichiers : `tracker/storage/files.py`, `tests/test_storage_contract.py`
  - Dépend de : — (peut démarrer en vague 1)
  - Fin : tests de contrat verts sur FileStorage : upsert d'un combat déjà présent → 0 insertion,
    `seen_by_*` passés à vrai par OR, rang rempli seulement s'il était vide, couronnes différentes →
    `merge_conflicts` = 1 sans écrasement ; deux combats même paire / type / decks à 90 s → 1 quasi-doublon,
    à 121 s → 0 ; `begin_run` passe l'ancienne ligne `running` en `abandoned`.

- [x] **T14 — PostgresStorage** · M10, M12, M25 (`pg_database_size`)
  - Fichiers : `tracker/storage/postgres.py`, `tests/test_storage_contract.py` (paramétrage Postgres), `.github/workflows/ci.yml` (job Postgres)
  - Dépend de : T13
  - Détail : tests sautés sans `TEST_DATABASE_URL`. En CI : `sudo systemctl start postgresql` sur
    `ubuntu-latest`, création des rôles `anon`/`authenticated`, application de la migration, puis contrat.
  - Fin : `TEST_DATABASE_URL=… pytest tests/test_storage_contract.py` vert sur les deux implémentations ;
    job CI vert ; aucune occurrence du mot de passe dans les messages d'exception (test).

- [x] **T15 — Pipeline de collecte** · M1–M5, M7–M12, M15, M17–M21, M24, M25 (garde)
  - Fichiers : `tracker/collect.py`, `tests/test_collect.py`
  - Dépend de : T2, T6, T7, T8, T13
  - Détail : étapes 1–10 d'ARCHITECTURE §3. `out/archive_ref.txt` écrit pour le workflow. `begin_run` enregistre
    `gh_run_id`, `gh_run_attempt`, `job_started_at` (`JOB_STARTED_AT`). Implémenter `finalize_job` et le mode
    `--finalize-job` (signature et CLI déjà en place, D20) : écrit `job_finished_at` sur la ligne
    (`gh_run_id`, `gh_run_attempt`) ; aucune ligne → `::warning::` et code 0.
  - Fin : sur FileStorage + transport simulé : 1er passage → `battles_new` = nombre de combats retenus
    uniques des fixtures, `battles_dup_intra_run` = 2 (A–B vus des deux côtés), `cross_seen` = 2 ;
    2e passage identique → `battles_new` = 0 ; tailles DB simulées 71 % / 91 % → `degraded` / `failed`
    avant écriture ; 403 simulé → code de sortie 1 et ligne `failed` ; `--finalize-job` après un passage →
    `job_finished_at` renseigné sur cette ligne seulement ; sans ligne correspondante → code 0 et `::warning::`.
  - Ajout D26 (1) : `RunMetrics.job_finished_at` dans `tracker/models.py`, lu et écrit par les deux stockages
    (`tracker/storage/files.py`, `tracker/storage/postgres.py`, test de contrat). En option :
    `count_quasi_duplicates(since, until=None)` (borne haute facultative, même résultat qu'aujourd'hui sans `until`).
  - Ajout D27 (3) : `run_fetch` reçoit un `deadline` dérivé de `RUN_TIMEOUT_MIN` ; à l'échéance, les lectures
    en cours s'arrêtent et `run_fetch` rend les réponses **partielles** déjà reçues (le passage est `failed`,
    `run_timeout`, mais ce qui a été lu est archivé et compté). Fin : test sur horloge simulée, deadline
    atteinte au milieu des battlelogs → réponses partielles rendues, aucune requête lancée après l'échéance.

- [x] **T16 — Agrégat de qualité quotidien** · M22 (créneaux manqués, trous de calendrier), M23, M25 (`days_to_warn`), M26
  - Fichiers : `tracker/quality.py` (`day_is_valid`, `main`), `tests/test_quality_daily.py`
  - Dépend de : T8 (même fichier), T13
  - Fin : jour fabriqué avec 4 passages `ok` → valide ; avec un écart de 9 h → invalide (raison listée) ;
    un créneau sans passage dans les 120 min → `slots_missed` = 1 ; `python -m tracker.quality --storage files`
    écrit une ligne `quality_daily`.

- [x] **T16b — FileStorage refuse les clés inconnues de `quality_daily`** · M26 · D25 (2)
  - Fichiers : `tracker/storage/files.py`, `tests/test_storage_contract.py`
  - Dépend de : T16
  - Fin : `upsert_quality_daily` avec une clé absente de la table `quality_daily` lève une erreur sur
    FileStorage comme sur PostgresStorage (test de contrat, deux variantes) ; aucune ligne écrite.

- [x] **T17 — Rejeu et reconstruction depuis l'archive** · M10 (idempotence), M16, §9.2 (reproductibilité)
  - Fichiers : `tracker/collect.py` (`--replay`), `tests/test_replay.py`
  - Dépend de : T15
  - Fin : collecte offline → archive ; rejeu de l'archive sur une base vide → mêmes `battle_id` et mêmes
    colonnes ; rejeu sur la base déjà remplie → 0 insertion.

- [ ] **T18 — Reprise de la spec v2** · points [J0]
  - Fichiers : `tracker/config.py`, `tests/test_config.py`, `tests/fixtures/` (extraits réels anonymisés)
  - Dépend de : `docs/qa/FAISABILITE.md`, spec v2 du game-designer
  - À reporter dans la spec v2 (arbitrages du directeur, à faire valider par le game-designer) :
    - D26 : (1) `job_finished_at` dans `collection_runs` ; (2) M26 : couverture « à chaque passage » sur les seuls
      passages `ok`/`degraded` ; (3) M22 : écart ouvert jusqu'à `now` compté, pas d'écart avant le premier passage
      du premier jour ; (4) un passage `failed` ou manuel honore un créneau sans fermer un écart, quasi-doublons
      rattachés au jour de la ligne la plus récente ; (5) `ROLLING_DAYS`, `DAYS_PER_MONTH` en config.
    - D27 : (1) classement partiel = illisible = `failed` ; (2) tags en double : battlelog lu une fois,
      `players_targeted` sur les tags distincts, doublons et lignes sans tag dans `notes` ; (3) `deadline` de
      `run_fetch` dérivé de `RUN_TIMEOUT_MIN`, réponses partielles.
    - D29 : (1) `timeout-minutes` des jobs > `RUN_TIMEOUT_MIN` (40 contre 30) ; (2) métriques inter-passages à
      `null` en J0, listées dans `notes.deferred_to_analyze` ; (3) `merge_conflicts` intra-passage accepté ;
      (4) causes `fatal` `missing_token` et `internal_error`.
  - Fin : `tests/test_config.py` fige les valeurs v2 ; tous les tests verts sur les nouvelles fixtures.

- [ ] **T19 — Projet Supabase** · §5 · *humain + architecte*
  - Fichiers : `supabase/migrations/` (ajustements v2 éventuels)
  - Dépend de : T18, L7 (projet créé, secret `SUPABASE_DB_URL` = URL du pooler session)
  - Fin : migration appliquée ; `select count(*) from battles` répond via la clé anon et un `insert` est refusé.

- [ ] **T20 — Mise en service de la collecte** · M3, M21, M26, §9.2 · *dev + director*
  - Fichiers : `.github/workflows/collect.yml` (corrections éventuelles)
  - Dépend de : T14, T15, T16, T19
  - Fin : un `workflow_dispatch` vert (ligne `collection_runs` `ok`, asset dans `archive-AAAA-MM`, ligne
    `quality_daily`) ; un 2e passage manuel immédiat n'insère que les combats réellement nouveaux ;
    puis `COLLECT_ENABLED = true`. Le jalon MVP court ensuite 7 jours (vérification qa-tester).

- [ ] **T21 — Retrait de la sonde** · D10
  - Fichiers : `.github/workflows/probe.yml` (suppression), `tests/test_config.py`, `tracker/config.py` (`PROBE_CRON`)
  - Dépend de : T12 et rapport J0 validé
  - Fin : plus aucun cron de sonde ; `pytest` vert ; branche `j0-results` conservée jusqu'à la revue du jalon.
