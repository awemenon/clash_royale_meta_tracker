# Tâches — J0 (Faisabilité) puis MVP (Collecte fiable)

> Propriétaire : **game-architect**. Exécutant : **gameplay-developer** (sauf mention humain / director).
> Références : `docs/GDD.md` (spec v2.8 au lot L59b, v2.13 pour T50–T59, **v2.17 pour T60–T70**, décisions D153–D156 au lot L120b ; règles M…, critères §9.2, §9.3, §10.9), `docs/ARCHITECTURE.md`.
> Chaque tâche fait au plus une demi-journée. « Fin » = commande ou test vérifiable.
> Tous les tests sont hors réseau et sans secret, sauf T10, T12, T19b, T20, T35 (exécution) et T36
> (exécutions réelles). Mise en service : liste ordonnée des actions humaines en ARCHITECTURE §11.9.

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
| 7 | **T18** (fait, L37) | config v2 |
| 8 | **T22** (L33) ; **T23** ; **T25** ; **T27** en parallèle | collect.py (dédup) · quality.py (+ calendar_check) · collect.py (rejeu, après T22) · probe_analyze.py |
| 9 | **T24** (après T23), **T26** (après T22) | collect.py + collect.yml · retention.py + storage + collect.yml |
| 10 | **T19** → **T19b** → **T20** ; **T21** (fait) | après le rapport J0 ; T20 attend T22–T26, T26b, T16c |
| 11 (site v1) | **T28**, **T29**, **T32**, **T33** en parallèle ; puis **T30**, **T31**, **T34** ; puis **T35** → **T36** → **T37** | migration · analyze.py · cards.py · site/ ; voir « Site v1 » |
| 12 (D108, pondération) | **T50** → **T51**, **T52** (en série : analyze.py) → **T53** ; **T54**, **T55** après T52 ; **T56** (site), **T57** (motion) en parallèle dès la spec v2.13 ; puis **T58** (bascule) → **T59** (QA) | analyze.py · storage/ · demo_aggregates + fixtures · repair_variants.py · site/ · motion/ ; voir « Pondération M30 » |
| 13 (v0.2.1, bilan de saison) | **T70** et **T60** d'abord ; puis **T61** → **T62** → **T63** (en série : season_summary.py) en parallèle de **T64** → **T65** ; puis **T66** (novembre), **T67** ; **T68**, **T69** ensuite | db-size.yml · season_replay.py + collect.py · season_summary.py · storage/ · season_cutoff.py + retention.py · season-archive.yml · site-data.yml · site/ ; voir « Bilan de saison » |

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
    pour changer de règle), `LEVEL_BITS` par carte dans l'ordre trié ; variantes `VARIANT_BITS` lues sur
    `evolutionLevel` de la carte du deck joué (M14 v2.12, D99) : absent ou `0` → 0 normale, `1` → 1
    évolution, `2` → 2 héros, toute autre valeur (dont `3`, vu seulement en `boatBattle`, D101 (2)) →
    inconnue, `variants_x` vide pour le côté. `None` si l'information manque.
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

- [x] **T12 — Campagne de mesure J0** · §8 J0 · *director + humain* · **close (D62)**
  - Fichiers : aucun (variable de dépôt `PROBE_ENABLED = true`, puis `false`)
  - Dépend de : T10
  - Fin : 48 dossiers `runs/` sur `j0-results` (ou écart documenté) ; `probe analyze` exécuté ; JSON remis
    au qa-tester pour `docs/qa/FAISABILITE.md`.
  - Fait : campagne close sur ≈ 40 h d'horloge (écart documenté dans `docs/qa/FAISABILITE.md`, D68 (2)) ;
    revue J0 : go, cadence 2 h, grâce 3 j (D62). Sonde retirée (T21), `PROBE_ENABLED` supprimée.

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

- [x] **T16c — Jour valide : passages `degraded` par M20 seulement (Q25)** · M26 v2.7 · D65 (2), D68 (3), D70 (5) · *lot L57*
  - Fichiers : `supabase/migrations/20261115000000_quality_daily_runs_degraded_m20.sql` (nouveau),
    `tracker/quality.py` (`degraded_by_m20_only`, `day_reasons`), `tracker/storage/*`,
    `tests/test_quality_m20.py`, `tests/test_storage_contract.py`
  - Fin : colonne `runs_degraded_m20` (0 ≤ … ≤ `runs_degraded`, refusée hors bornes par les deux
    stockages) ; jour valide si `runs_ok + runs_degraded_m20 ≥ COLLECT_RUNS_PER_DAY_MIN` ; un passage avec
    une borne non M20, un code inconnu ou sans liste n'est pas compté. Migration relue par l'architecte
    (L59b) : appliquée sur PostgreSQL 16 local sur une table peuplée, suite complète verte.
  - Reste : application sur Supabase (T19b).

- [x] **T17 — Rejeu et reconstruction depuis l'archive** · M10 (idempotence), M16, §9.2 (reproductibilité)
  - Fichiers : `tracker/collect.py` (`--replay`), `tests/test_replay.py`
  - Dépend de : T15
  - Fin : collecte offline → archive ; rejeu de l'archive sur une base vide → mêmes `battle_id` et mêmes
    colonnes ; rejeu sur la base déjà remplie → 0 insertion.

- [x] **T18 — Reprise de la spec v2** · points [J0] · *fait en L37 (config v2.0, formules §4.7, D45 (1))*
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
  - Fait (L37) : `COLLECT_INTERVAL_H = 3` [PROV] et valeurs dérivées calculées par formule (§4.7) avec le
    jour valide assoupli D45 (1) (`COLLECT_RUNS_PER_DAY_MIN = 7`, `COLLECT_MAX_GAP_H = 7`) ;
    `DEDUP_TIME_TOLERANCE_S = 2` ; purge alignée sur les saisons CR (D47 : `SEASON_*`, `RETENTION_DAYS = 35 + 7 = 42` borne dérivée, fonctions
    pures `season_start` (premier lundi, 08:00 UTC, D49), `season_of`, `season_purge_cutoff` testées) ; `RETENTION_TARGET_RATIO = 0.60` ; clés
    d'architecture `COLLECT_SLOTS_PER_DAY`, `COLLECT_SLOTS_MISSED_TOLERATED`, `COLLECT_BACKUP_CRON` (secours
    6 h, D45 (3)). Tests de formules dans `tests/test_config.py` ; tests de calendrier et de collecte réécrits
    sur la grille de 3 h (puis de 2 h en L54). **Reporté** : les fixtures réelles anonymisées (après T12, avec le rapport J0).
  - **Remplacé (L54, D62)** : cadence 2 h et grâce 3 j, valeurs définitives (plus de [PROV]) :
    `COLLECT_INTERVAL_H = 2`, 12 créneaux, `COLLECT_RUNS_PER_DAY_MIN = 11`, tolérance 40 min,
    `COLLECT_MAX_GAP_H` = 4 h 40, `CRON_DELAY_WARN_MIN = 20`, `SEASON_PURGE_GRACE_DAYS = 3`,
    `RETENTION_DAYS = 38`. Les valeurs ci-dessus (3 h, 7, 7 h, 42) sont celles de L37, plus en vigueur.

### Lot L33 et M27 — avant la mise en service (spec v2.0)

- [x] **T22 — Déduplication tolérante ±2 s** · M9, M10, M11, M12, M16, M19 · §9.3 · *lot L33*
  - Fichiers : `tracker/collect.py` (regroupement, candidats, rattachement ; archive des deux JSON),
    `tests/test_dedup.py` (nouveau), `tests/test_replay.py`, `tests/test_collect.py` si un compteur bouge
  - Dépend de : T18
  - Détail : ARCHITECTURE §3.1. Logique pure séparée (`group_observations`, `candidate_ids`,
    `attach_groups`) ; une seule lecture `get_battles(ids)` par passage avant toute écriture ;
    `notes.dedup = {time_shift_merges, dt_hist, ambiguous}`.
  - Fin : `pytest tests/test_dedup.py` vert, chaque cas joué **deux fois** (ordre des logs direct puis
    inversé, résultat identique) avec `DEDUP_TIME_TOLERANCE_S = 2` sur FileStorage :
    - même passage, A à `t + 1`, B à `t` → 1 ligne, `battle_time = t`, `battle_id = id(t, …)`,
      `seen_by_a = seen_by_b = true`, `battles_new = 1`, `battles_dup_intra_run = 1`, `cross_seen = 1`,
      `time_shift_merges = 1`, `dt_hist = {"1": 1}` ;
    - Δt = 2 s → 1 ligne ; Δt = 3 s → 2 lignes et, decks identiques, `quasi_duplicates = 1`, passage `degraded` ;
    - passage 1 : A seul à `t + 1` → ligne `id(t + 1, …)` ; passage 2 : B à `t` → 0 insertion, `battle_id` et
      `battle_time` (`t + 1`) inchangés, `seen_by_b = true`, `battles_dup_prev_runs = 1`, `time_shift_merges = 1` ;
    - passage 1 à `t`, passage 2 à `t + 2` → 0 insertion, ligne `id(t, …)` inchangée ;
    - revanche même paire et type à `t` et `t + 90` s → 2 lignes ; idem `t + 60` s avec decks différents ;
    - même paire, même heure, `type` différent → 2 lignes ;
    - Δt = 1 s avec decks différents → 1 ligne (version de l'ancre), `merge_conflicts = 1` ;
    - lignes existantes à `t − 2` et `t + 2`, observation à `t` → rattachement à `t − 2`, `ambiguous = 1` ;
    - un stockage espion montre que seule `get_battles(ids)` est appelée (5 candidats par heure distincte)
      et qu'aucune écriture ne la précède ;
    - combat nouveau vu des deux côtés à Δt = 1 s → deux JSON archivés ; rejeu sur base vide → même ligne
      (`battle_id`, `battle_time`, `seen_by_*`) ; rejeu sur base remplie → 0 insertion ;
    - invariant M9 (`battle_id = id(battle_time, battle_type, tag_a, tag_b)`) vérifié sur toutes les lignes.
    Le critère sur les données réelles de J0 (§9.3, dernier point : −131 combats sur l'échantillon
    préliminaire, requête (b) du §9.2 = 0) est vérifié par le qa-tester sur `j0-results`.

- [x] **T23 — Calendrier conforme à M22 (D45 (5))** · M22, M26 · *lot L33*
  - Fichiers : `tracker/quality.py` (`missed_slots`, `calendar_gaps`, `compute_day`), `tracker/collect.py`
    (`calendar_check`), `tests/test_quality_daily.py`, `tests/test_collect.py`
  - Dépend de : T18
  - Détail : (1) **`missed_slots`, D32 (1)** : affectation pure `assign_slots(slots, starts)` : chaque passage
    honore **un seul** créneau, le sien (dernier ≤ `started_at`) s'il est libre, sinon le plus ancien créneau
    antérieur libre dont la fenêtre le contient ; aujourd'hui un passage honore tous les créneaux dont la
    fenêtre le contient. (2) **`calendar_gaps`, D26 (4)** : seuls les passages `ok`/`degraded` de déclencheur
    **`schedule`** ferment un écart ; aujourd'hui un passage manuel réussi en ferme un. Rejeux toujours exclus.
    `calendar_check` (notes.calendar du passage) utilise les mêmes fonctions.
  - Fin : tests : deux passages dans la fenêtre d'un même créneau → le second n'honore pas le créneau
    suivant (encore ouvert) et, s'il est hors de sa fenêtre, ce créneau est manqué ; un passage en retard
    rattrape le plus ancien créneau libre ; un passage `manual` réussi n'empêche pas l'écart ; un passage
    `failed` ou `manual` honore un créneau ; écart ouvert jusqu'à `now` compté ; aucun écart avant le premier
    passage du service ; mêmes résultats pour `calendar_check` et `aggregate_day` sur un même historique.

- [x] **T24 — Arrêt d'un passage dont le créneau est déjà honoré** · M3, M22, D45 (3) · *lot L33*
  - Fichiers : `tracker/collect.py` (étape 0, ARCHITECTURE §3), `.github/workflows/collect.yml` (sortie
    `skipped` de l'étape de collecte, `if:` des étapes suivantes ; **aucune ligne `cron:` modifiée**, D36),
    `tests/test_collect.py`, `tests/test_config.py`
  - Dépend de : T23 (fonction d'affectation)
  - Fin : sur FileStorage + transport simulé : un passage `schedule` à 12:17:30 puis un second `schedule` à
    12:20 → le second ne fait **aucun** appel API (compteur du transport = 0), n'écrit aucune ligne
    `collection_runs`, rend 0, affiche `::notice::slot_already_honoured`, écrit `skipped=true` dans le fichier
    `GITHUB_OUTPUT` simulé ; un `manual` au même moment tourne normalement ; un `schedule` dont le créneau
    n'a été honoré que par un rejeu tourne ; un `schedule` en retard qui rattrape un créneau libre tourne.
    `tests/test_config.py` vérifie que les étapes après la collecte, dont `Fin du job`, portent la condition
    `skipped != 'true'` et que `collect.yml` garde une seule ligne `cron:` égale à `COLLECT_BACKUP_CRON`.

- [x] **T25 — Rejeu : compteurs absents à `null`** · M16, D35, D42, D45 (2) · *lot L33*
  - Fichiers : `tracker/collect.py` (`--replay`), `tracker/storage/files.py` et `postgres.py` si une colonne
    refuse `null`, `tests/test_replay.py`
  - Dépend de : T22 (même fichier)
  - Fin : rejeu d'une archive sans `meta.http` → `requests_total`, `http_attempts`, `http_429`, `http_5xx`,
    `http_timeout`, `retries_total`, `requests_failed` valent `null` (jamais 0) sur la ligne de rejeu, et
    `notes.replay_meta_missing` les liste ; sans `meta.merge_conflicts_intra_run` → `merge_conflicts` `null` ;
    archive complète → valeurs reprises. La migration accepte `null` pour ces colonnes (vérifié par le test
    de contrat Postgres).

- [x] **T26 — Conservation et purge** · M27, M25, M26 · §9.2 (dernier critère) · D31, D44, D45 (4), D47, D49
  - Fichiers : `tracker/retention.py` (nouveau : `main`, coupure = `config.season_purge_cutoff`, déjà fait en L37), `tracker/storage/base.py`,
    `files.py`, `postgres.py` (`purge_before`, `merge_run_notes`), `tracker/collect.py` (observations
    `< C` ignorées), `tracker/quality.py` (jour commencé avant `C` figé), `.github/workflows/collect.yml` (étape
    `Conservation (M27)` après `Qualité (M26)`, avant `Fin du job` ; **aucune ligne `cron:`**),
    `tests/test_retention.py` (nouveau), `tests/test_storage_contract.py`, `tests/test_config.py`
  - Dépend de : T22 (collect.py), T14
  - Détail : ARCHITECTURE §5.2. Une purge par jour UTC, au premier passage après 00:00 UTC qui atteint
    l'étape, tracée dans `notes.retention` du passage.
  - Fin (tests sur stockage simulé, variante Postgres du contrat comprise) :
    à `now = 2026-11-05T00:17Z`, `C = 2026-10-05T08:00Z` (saison de novembre < 3 j, D62 : octobre gardé) ; à
    `now = 2026-11-05T08:17Z`, `C = 2026-11-02T08:00Z` et toute la saison d'octobre part d'un bloc, dans
    une 2e purge du même jour (coupure changée) ; une ligne `battles` à `C − 1 s` est
    supprimée, une ligne à `C` exactement est gardée ; les `player_rankings` des passages `started_at < C`
    sont supprimés, les autres gardés ; `collection_runs`, `quality_daily` et `players` sont intactes ; une
    ligne dont le passage créateur n'a pas d'`archive_ref` n'est pas supprimée, est comptée dans
    `kept_no_archive` et donne `::warning::` ; une 2e exécution le même jour à coupure égale ne purge rien et rend 0 ; une
    observation antérieure à `C` n'est ni insérée ni fusionnée et est comptée dans `notes.retention_skipped`
    (et dans `retained_seen`) ; `tracker.quality --day` sur un jour dont 00:00 UTC est `< C` n'écrit rien,
    jour du reset compris (D51 (1) : le 02/11 est figé pour `C = 2026-11-02T08:00Z`) ;
    `tests/test_config.py` vérifie l'ordre des étapes (`Conservation (M27)` après `Qualité (M26)`,
    `Fin du job` dernière).
  - L54 (D62) : exemple réécrit pour la grâce de 3 j et la grille de 2 h ; ajout du test de gel avant purge
    sur le calendrier réel (`test_last_season_days_frozen_before_purge` : reset du 2026-12-07 08:00,
    purge le 2026-12-10 à 08:17 ; nominal et trois passages manqués).
  - Depuis L57 : la coupure n'est plus `config.season_purge_cutoff` seule mais la coupure effective (T26b).

- [x] **T26b — Garde de gel : coupure effective partagée** · M27, M26, M41 · D65 (1), D70 (1)–(3), D71 (1) · *lot L57*
  - Fichiers : `tracker/season_cutoff.py` (nouveau : `resolve`, `effective_cutoff`, `pending_reset_day`),
    `tracker/retention.py`, `tracker/quality.py`, `tracker/analyze.py`, `tracker/collect.py`,
    `tracker/storage/*` (`card_totals_last_day`), `tests/test_retention.py`, `tests/test_storage_contract.py`
  - Détail : ARCHITECTURE §5.3. La garde s'applique s'il existe des lignes `card_daily_totals` de la
    saison qui finit, et se lève à l'existence d'une ligne de la saison qui commence de jour
    ≥ `d_R + 2` ; pendant un report, purge quotidienne à `C` (0 suppression), trace
    `deferred = "freeze"`, `::warning::` à chaque passage ; `analyze` rattrape le jour du reset.
  - Fin (fait) : cas A (report), B (levée puis purge), C (aucune ligne de la saison qui finit : calendrier),
    garde seulement après le délai de grâce, rattrapage de `d_R`, états de `already_done`, contrat
    `card_totals_last_day` sur les deux stockages ; livré avant le premier reset sous collecte (2026-12-07).

- [x] **T27 — `probe analyze` aligné sur §8 v2** · §8 (J0-4, J0-6, J0-9, J0-10, J0-12), D32 (4)
  - Fichiers : `tracker/probe_analyze.py`, `tests/test_probe_analyze.py`, `tracker/config.py` (seuils J0)
  - Dépend de : T18 ; à faire **avant** l'analyse finale de T12 (rapport J0)
  - Détail : L37 n'a changé que la cadence de référence (go J0-4 à 3 h, rotation J0-12 par tranche de 3 h,
    clé `M24_rotation.per_interval`). Restent de la v1.2 : J0-4 go sous condition à 3 ou 4 h (v2 : 2 h
    seulement, ≤ 1 500 min ; la branche est aujourd'hui inatteignable), J0-6 go sur « Δt = 0 dans 99,9 % »
    (v2 : p99,9 de |Δt| ≤ `DEDUP_TIME_TOLERANCE_S`, combats uniques recalculés avec M11), J0-9 (v2 : go si
    p95 ≤ 30 min et 0 créneau manqué ; sous condition si p95 > 30 min ou taux ≤ 5 %), J0-10 (v2 : `R_max`
    ≥ `RETENTION_DAYS` (42 = 35 + 7 en L37 ; 38 = 35 + 3 depuis D62) au lieu de `days_to_warn` ≥ 90). D32 (4) : les seuils `J0_*` passent dans la config.
    L54 : `J0_GO_CADENCE_H` figé à 3 (règle J0-4), il ne suit plus `COLLECT_INTERVAL_H` (2 h).
  - Fin : un test par verdict v2 de J0-4, J0-6, J0-9 et J0-10 (go, sous condition, no-go) ; `R_max` calculé
    par la formule de §5.2 avec `RETENTION_TARGET_RATIO` ; deux exécutions donnent un JSON identique.

- [x] **T19 — Projet Supabase** · §5 · *humain + architecte*
  - Fichiers : `supabase/migrations/` (ajustements v2 éventuels)
  - Dépend de : T18, L7 (projet créé, secret `SUPABASE_DB_URL` = URL du pooler session)
  - Fin : migration MVP appliquée.
  - Fait (2026-11-13, Q8) : projet créé, secret `SUPABASE_DB_URL`, migration `20261112000000_mvp_schema.sql`
    appliquée dans le SQL Editor (5 tables). Les migrations suivantes : T19b.

- [ ] **T19b — Appliquer les migrations 20261114 et 20261115 sur Supabase** · §5.1, M26, M41, Q20 · *humain* · rattachée à T19, prérequis de T20
  - Fichiers : aucun (`supabase/migrations/20261114000000_card_stats.sql`, puis
    `20261115000000_quality_daily_runs_degraded_m20.sql`)
  - Dépend de : T19, T28, T16c ; fusion sur `main`
  - Action : SQL Editor de Supabase, **dans cet ordre**, une fois chacune (chaque fichier est une
    transaction ; une 2e application échoue sans rien changer, ARCHITECTURE §6).
  - Fin : tables `card_daily_stats` et `card_daily_totals` présentes ; colonne
    `quality_daily.runs_degraded_m20` présente (0 sur les lignes existantes) ; en `set role anon`,
    `select count(*) from card_daily_totals` et `from quality_daily` répondent, `select … from battles`
    et tout `insert` sont refusés (§10.9).

- [ ] **T20 — Mise en service de la collecte** · M3, M21, M26, M27, §9.2 · *dev + director + humain*
  - Fichiers : `.github/workflows/collect.yml` (corrections éventuelles ; commentaires alignés sur 2 h en L54)
  - Dépend de : T14, T15, T16, T16c, T19, T19b, T22–T26, T26b ; fusion sur `main` ; cron GitHub de secours
    inchangé (`17 */6 * * *`, D45 (3), D36)
  - Actions humaines, dans l'ordre (ARCHITECTURE §11.9, étapes 3 à 5) :
    1. onglet Actions, `collect.yml` sur `main`, entrée `manual` : vérifier la ligne `collection_runs`
       `ok`, l'asset dans `archive-AAAA-MM`, la ligne `quality_daily` ; relancer aussitôt un 2e passage
       manuel ;
    2. cron-job.org : job `17 */2 * * *`, fuseau UTC (= `COLLECT_CRON`, D62), `POST
       /repos/awemenon/clash_royale_meta_tracker/actions/workflows/collect.yml/dispatches`, corps
       `{"ref":"main","inputs":{"trigger":"schedule"}}`, jeton à grain fin existant ;
    3. variable Actions `COLLECT_ENABLED = true`.
  - Fin : un `workflow_dispatch` vert (ligne `collection_runs` `ok`, asset dans `archive-AAAA-MM`, ligne
    `quality_daily`) ; le 2e passage manuel immédiat n'insère que les combats réellement nouveaux ; les
    passages `schedule` suivants honorent les créneaux de 2 h. Le jalon MVP court ensuite 7 jours
    (vérification qa-tester, mesure de l'archive Q28).

- [x] **T21 — Retrait de la sonde** · D10, D62 · *lot L54*
  - Fichiers : `.github/workflows/probe.yml` (suppression), `tests/test_config.py`, `tracker/config.py` (`PROBE_CRON`)
  - Dépend de : T12 et rapport J0 validé (D62)
  - Fin : plus aucun cron de sonde ; `pytest` vert ; branche `j0-results` conservée jusqu'à la revue du jalon.
  - Fait (L54) : `probe.yml` supprimé ; tests du workflow de sonde retirés, remplacés par
    `test_probe_workflow_removed` (pas de `probe.yml`, pas de `PROBE_ENABLED`, `collect.yml` porte la seule
    ligne `cron:`). `PROBE_CRON` est **gardé** dans `config.py`, déplacé dans le bloc J0 : ce n'est plus la
    ligne `cron:` d'aucun workflow, mais la grille horaire de la campagne close, lue par
    `tracker/probe_analyze.py` (et donc par `demo_aggregates`, utilisé par `j0-aggregates.yml`) ; la
    supprimer casserait `probe analyze` (renommage possible en `J0_PROBE_CRON` dans un lot de code).
    Branche `j0-results` et release `j0-probe` non touchées. La variable de dépôt `PROBE_ENABLED`
    (plus lue) a été supprimée par l'humain.

## Site v1 — méta des cartes (D53, spec v2.4 §10, ARCHITECTURE §11)

> Option retenue (ARCHITECTURE §11.1, B) : `tracker.analyze` écrit les comptes dans `card_daily_stats`
> (M41) et publie des JSON commités (`data/snapshots/`, `data/site/`). Le site Astro les lit au build,
> sans clé ni accès à Supabase. **[v2.4]** = la tâche suit la spec v2.4 §10, encore ouverte sur Q13–Q22 :
> on code les clés et valeurs de départ telles quelles, et une réponse du director ne change que
> `tracker/config.py` ou un test.

- [x] **T28a — Agrégats bruts de démonstration J0** · M7, M11, M29, M31, M33, M34 · *lot L45*
  - Fichiers : `tracker/demo_aggregates.py`, `tests/test_demo_aggregates.py`, `.github/workflows/j0-aggregates.yml`
  - Fait : lecture des logs bruts (`raw-<clé>.jsonl.gz`), déduplication de tous les passages ensemble,
    comptes par jour, segment et carte (`appearances`, `mirror`, `wins`, `losses`, `draws`) avec
    `decks` par segment, et référentiel des cartes tiré des logs. Workflow manuel (`GITHUB_TOKEN`) qui
    commite le résultat sur `j0-results/aggregates/`. Tests : fixture de 3 passages (dont un `failed`),
    invariants M33, déterminisme, absence de tag, workflow sans planification.
  - Reste (humain ou director) : fusionner `j0-aggregates.yml` sur `main` pour pouvoir le déclencher.

- [x] **T28 — Migration des agrégats et accès anonyme** · §5.1 v2.4, M41, Q20
  - Fichiers : `supabase/migrations/2026111xxxxxxx_card_stats.sql` (nouveau), `tests/test_storage_contract.py`,
    `ci.yml` (application de la 2e migration)
  - Dépend de : —
  - Fin :
    - tables `card_daily_stats`, de clé `(season_id, day, segment, card_id)`, et `card_daily_totals`,
      de clé `(season_id, day, segment)`, avec les colonnes de §11.1 ;
    - RLS active ;
    - `anon` : `SELECT` sur `card_daily_stats`, `card_daily_totals` et `quality_daily` seulement ;
      `revoke` sur `battles`, `players`, `player_rankings` et `collection_runs` ;
    - test Postgres en CI, en `set role anon` : les lectures autorisées passent, les autres et toute
      écriture sont refusées (critère §10.9).

- [x] **T29 — `analyze` : métriques quotidiennes** · M28, M29, M30, M31, M32, M33, M34 · **[v2.4]**
  - Fichiers : `tracker/analyze.py` (nouveau : fonctions pures et CLI `--storage files|postgres`),
    `tracker/config.py` (clés §10 : `CARD_STATS_BATTLE_TYPES`, `CARD_SPLIT_VARIANTS`,
    `CARD_WINRATE_EXCLUDES_*`, `CARD_DAY_CLOSE_LAG_H`, `CARD_STATS_RECOMPUTE_DAYS`), `tracker/storage/*`
    (`battles_between(start, end)`, `upsert_card_daily`), `tests/test_analyze_daily.py`, `tests/test_config.py`
  - Dépend de : T28 (pour la variante Postgres du contrat)
  - Fin : chacun des critères « Agrégats, tests unitaires » de §10.9 pour M28–M34 (côtés, plafond,
    miroir, égalité, invariants sur 1 000 combats aléatoires, variantes, saison) ; jour clos, recalcul de
    `D − 2 … D` et gel avant `C` (M41) ; deux exécutions → lignes identiques. Les comptes, plafond M30
    désactivé, sont égaux à ceux de `demo_aggregates` sur la même fixture (contrôle croisé).

- [x] **T30 — `analyze --source j0`** · M41 (mode J0), Q13 · **[v2.4]**
  - Fichiers : `tracker/analyze.py`, `.github/workflows/j0-aggregates.yml` (étape `analyze --source j0`,
    commit `data/snapshots/` et `data/site/` sur `main`, `permissions: contents: write`, **aucune ligne
    `cron:`**), `tests/test_analyze_j0.py`
  - Dépend de : T29, T31 ; T28a fusionné sur `main`
  - Fin :
    - jours exploitables J0 selon M41, mode J0 (écarts ≤ `J0_MAX_GAP_H` = 7 h, D65 (3) ; passage après
      `d + 1` 00:00 + `J0_CARD_DAY_CLOSE_LAG_H`),
      marqués « non certifiés » ;
    - `source = "j0_probe"` ;
    - sur la fixture de T28a : snapshot conforme au schéma de T31 ;
    - mesures de calibration de §10.9 (decks par segment, part de `sides_capped`, cartes au-dessus de
      `WINRATE_MIN_GAMES`, taux de miroir et d'égalités, part de `variants_x` renseigné) écrites dans le
      snapshot, sous `calibration`.
  - Fait (L47) : `run_j0` (via `demo_aggregates.load_j0`), plafond M30, jours exploitables, snapshot
    `data/snapshots/<D>.json` et `data/site/series-<saison>.json` au schéma **provisoire**
    `card_snapshot/0` (fenêtre 1, comptes v2.5 dont `sides_unranked` et `*_opp_out`), `calibration`
    (sans `ref_wr*` ni `wr_rel`, calculés en T31), étape du workflow et commit de `data/`.
  - Fait (L49) : snapshot et séries au schéma définitif de T31 (fenêtres, Wilson, M43, M44), validés
    par `jsonschema` ; la fixture de T28a n'a aucun jour exploitable (deux passages le 14/11 au matin) :
    le test vérifie le code 1, une fixture étendue couvre le snapshot.

- [x] **T31 — `analyze` : fenêtres, deltas, Wilson, signaux, snapshot** · M35, M36, M37, M38, M39, M40, M41, M42 · **[v2.4]** (Q16, Q17)
  - Fichiers : `tracker/analyze.py`, `tracker/config.py` (clés M35–M42 et `SITE_*`),
    `tests/test_analyze_signals.py`, `docs/snapshot.schema.json` (forme du snapshot et des séries)
  - Dépend de : T29
  - Fin :
    - chaque ligne du tableau §10.7 est un test, avec Wilson à 4 décimales ;
    - critères §10.9 sur les fenêtres (jour invalide), les deltas (pas de franchissement de saison), les
      signaux (`top100_lead`, pas d'ANOMALY avant le 8e jour) et la règle d'affichage M38 (champs
      `display` du snapshot) ;
    - snapshot identique hors `computed_at` entre deux exécutions ;
    - aucun tag dans les JSON (motif de §10.9) ;
    - `series-<season_id>.json` contient les intervalles quotidiens et l'usage 7 j (`null` si la
      fenêtre est incomplète).

- [x] **T32 — Référentiel `/cards`** · M41 (référentiel), Q19
  - Fichiers : `tracker/cards.py` (nouveau), `tracker/api.py` (`get_cards`), `tests/fixtures/cards.json`,
    `tests/test_cards.py`
  - Dépend de : —
  - Fin :
    - `data/cards/catalog.json` trié et réécrit seulement si son contenu change ;
    - si l'API échoue (fixture 5xx), le catalogue est gardé, `::warning::` est émis et le code de sortie
      vaut 0 ;
    - aucune icône copiée (décision du director) ;
    - le jeton ne paraît dans aucune sortie.

- [x] **T33 — Squelette du site (premier affichage)** · S1, S5, M42
  - Fichiers : `site/` (Astro, TypeScript, `package-lock.json`, `engines.node = 22.x`),
    `site/test/fixtures/` (snapshot synthétique au schéma de T31, ou provisoire tiré de la sortie de T28a),
    `.github/workflows/ci.yml` (job `site` ; `paths-ignore: ['data/**']` sur `push`)
  - Dépend de : — (fixture provisoire) ; schéma définitif après T31
  - Fin :
    - `npm ci && npm run build` produit `dist/` ;
    - `/` affiche le bloc de fraîcheur, le bandeau J0 et les 10 cartes les plus jouées en Top 1000
      sur 7 j, avec icône (URL de l'API) et nom anglais ;
    - pied de page S5 mot pour mot ;
    - `vitest` vert ;
    - CI verte ;
    - une preview Vercel s'ouvre après l'import (T36, étape 1).
  - Fait (L48) : Astro 7.4.4 + TypeScript, S1–S5 en version de base (S3 sans courbes), îlot S2 (URL,
    tri, filtre `signal`), colonne « écart à la référence » (`wr_rel`, M44) vide dans la fixture,
    fixtures `snapshot-j0.json` / `snapshot-collect.json` (générateur `generate.mjs`, schéma provisoire
    `src/lib/types.ts` en attendant T31), job CI `site`, contrôle `npm run check:dist`.
  - Reste : premier déploiement Vercel (T36). `types.ts` aligné sur `docs/snapshot.schema.json` (T34).
    Depuis L55 (D63 (2)) : sans `data/`, le build ne se replie sur la fixture qu'avec `SITE_ALLOW_FIXTURE=1`
    (job `site` de la CI) ; sinon il est refusé.

- [x] **T34 — Pages S1–S5 complètes** · S1–S5, M38, M42 · **[v2.4]**
  - Fichiers : `site/src/**`
  - Dépend de : T31 (schéma du snapshot), T33
  - Fin :
    - tous les critères « Site v1 » de §10.9 vérifiables sans base : bandeaux de retard à 31 h et non à
      29 h, jour invalide sans signal, tri croissant et décroissant avec valeurs vides en fin de liste,
      URL rejouable, aucun point tracé sous `WINRATE_MIN_GAMES` ni pour une fenêtre incomplète, seuils
      de S4 égaux à ceux du snapshot, aucun tag dans `dist/`, aucun traceur ;
    - Lighthouse mobile : accessibilité ≥ 95 sur S1, S2 et S3 ;
    - lisible à 360 px.
  - Fait (L48, L55, L56b, L58) : S1–S5 et courbes S3 ; B1–B8 du QA corrigés (D63 (1)) ; build de
    production refusé sans `data/` (D63 (2)) ; icônes `alt=""` à côté du nom (D64 (3)) et
    `referrerpolicy="no-referrer"` (D68 (4)) ; intervalle de collecte lu dans
    `thresholds.COLLECT_INTERVAL_H` du snapshot (D67) ; 83 tests vitest ; aucun écart connu avec la v2.7.

- [ ] **T35 — Workflow quotidien `site-data.yml`** · M41, M42 · **écrit et testé (L52, D61), exécution à faire après T20**
  - Fichiers : `.github/workflows/site-data.yml` (nouveau : `workflow_dispatch` seul, **aucune ligne
    `cron:`**, garde `vars.SITE_DATA_ENABLED`, `permissions: contents: write`, concurrence `site-data`,
    `timeout-minutes: 20`), `tests/test_config.py`
  - Dépend de : T29, T31, T32, T26b, T20 (collecte en service)
  - Étapes : `tracker.cards` (`CR_API_TOKEN`) → `tracker.analyze --storage postgres`
    (`SUPABASE_DB_URL`) → commit de `data/` par `github-actions[bot]` → `curl -X POST
    "$VERCEL_DEPLOY_HOOK_URL"`. Chaque secret n'est exposé qu'à son étape.
  - Fin :
    - une exécution manuelle verte : lignes `card_daily_stats` pour `D − 2 … D`, snapshot commité,
      déploiement de production lancé ;
    - une 2e exécution immédiate ne crée aucun commit (JSON identiques hors `computed_at` ; `git_sha` =
      dernier commit hors `data/`, `fetch-depth: 0`, D61 (1) ; en base, `computed_at` est réécrit à chaque
      exécution, D61 (5)) ;
    - `tests/test_config.py` vérifie l'absence de `schedule` et la garde.
  - Fait (L52, L57) : workflow écrit et testé (garde `SITE_DATA_ENABLED` **et** `main`, D61 (2) ; Deploy
    Hook seulement après un commit poussé, D61 (3) ; chaque secret à sa seule étape ; script de commit
    idempotent testé) ; `COLLECT_INTERVAL_H` publié dans `thresholds` (D67). **Reste : l'exécution réelle,
    après T20 et T36** (premier jour clos et valide, D66 (2)).

- [ ] **T36 — Mise en ligne** · *humain + director* · ARCHITECTURE §11.5
  - Dépend de : fusion sur `main`, T20 (collecte en service), T35
  - Actions humaines, dans l'ordre (ARCHITECTURE §11.5, §11.9, étapes 6 à 11) :
    1. Vercel : importer le dépôt, projet `cr-meta-tracker`, preset Astro, **Root Directory `site`**,
       `npm ci`, `npm run build`, sortie `dist`, Node 22.x, **aucune variable** (donc pas de
       `SITE_ALLOW_FIXTURE`), branche de production `main`, Ignored Build Step
       `git diff --quiet HEAD^ HEAD -- . ../data` ; le build de production est refusé tant que `data/`
       manque (voulu, D63 (2)) ;
    2. Deploy Hook (*Settings → Git → Deploy Hooks*, branche `main`) → secret Actions
       `VERCEL_DEPLOY_HOOK_URL` ;
    3. vérifier que `main` accepte les pushes de `GITHUB_TOKEN` (aucune règle de protection bloquante) ;
    4. au premier jour clos et valide dans `quality_daily` (D66 (2)) : variable Actions
       `SITE_DATA_ENABLED = true` ;
    5. cron-job.org : job quotidien **03:50 UTC**, `POST
       /repos/awemenon/clash_royale_meta_tracker/actions/workflows/site-data.yml/dispatches`, corps
       `{"ref":"main"}` (première exécution possible à la main depuis l'onglet Actions) ;
    6. vérifier que le commit du bot est déployé (par push ou par le hook) ; valider nom et domaine
       (Q18) ; noter l'URL publique dans `README.md`.
  - Fin : site de production public sur les données de la collecte, bloc de fraîcheur à jour.

- [ ] **T37 — Vérification QA du site v1** · §10.9 · *qa-tester* · **partie sans base faite (L51)**
  - Dépend de : T34 (partie sans base) ; T35 exécuté et T36 (partie sur données réelles ; pas de J0, D66 (2))
  - Fin : contrôles QA de §10.9, faits indépendamment du code :
    - 3 cartes × 3 segments × 1 jour recomptés ;
    - 20 nombres du site retrouvés dans le snapshot ;
    - motif de tag absent du HTML et des JSON servis ;
    - accès anonyme conforme ;
    - mesures de calibration J0 transmises au director.
  - Fait (L51, `docs/qa/SITE_V1.md`) : build, tests vitest, Lighthouse accessibilité, absence de tag dans
    `dist/`, sur fixtures ; 0 bloquant, 0 majeur, B1–B8 et E1–E9 tranchés (D63). Reste, après la mise en
    ligne : recomptages sur données de collecte, 20 nombres du site retrouvés dans le snapshot, accès
    anonyme sur Supabase, mesures de calibration.

## Pondération M30 — comptes pondérés (D108, spec v2.13, ARCHITECTURE §5.4, §6.2, §11.7, §11.10)

> Chantier complet sur la branche, **PR relue par l'humain** avant fusion (D108). Migration 4 et schéma
> `/2` faits (L91). Noms de colonnes et de champs : ARCHITECTURE §5.4 et §11.7, alignés sur M33/M41 v2.13.
> Tant que T51 n'est pas fait, le job `postgres` de `ci.yml` (qui applique toutes les migrations) a
> 11 tests rouges qui attendent `sides_capped` (liste en ARCHITECTURE §6.2), et
> `test_previous_migration_untouched` l'est aussi sans base.

- [x] **T49b — Migration 4, schéma `/2`, architecture** · M30, M33, M37, M41 · *game-architect* (L91)
  - Fichiers : `supabase/migrations/20261119000000_card_counts_weighted_d108.sql`,
    `docs/snapshot.schema.json`, `docs/ARCHITECTURE.md`, `tracker/config.py` (`CARD_STATS_METHOD`,
    `WEIGHT_DECIMALS`, `WEIGHT_TOL_REL`, `WEIGHT_TOL_PER_TERM`), `.github/workflows/analyze-preview.yml`
  - Fait : migration idempotente testée sur PostgreSQL 16 local (1–3, lignes du plafond, 4 deux fois,
    contraintes, droits `anon`, retour arrière) ; schéma à quatre formes (`/1` lus, `/2` produits).

- [x] **T50 — Poids exacts et comptes quotidiens pondérés** · M30, M33, M34, M31
  - Fichiers : `tracker/analyze.py` (`apply_cap` → `side_weights`, `compute_daily`, `daily_rows`,
    `check_invariants`), `tests/test_analyze_daily.py`
  - Détail : `n(p, d)` sur les côtés candidats tous segments confondus, `w = Fraction(10, n)` borné à 1
    (`w = 1` si `PER_PLAYER_DAILY_CAP_ENABLED = false`) ; comptage d'entiers par valeur de `n` puis une
    somme de fractions par clé (§11.10, « Durée ») ; Σw² (`games_wr_w2`, `games_opp_out_w2`, `decks_w2`,
    `games_w2`), `sides_raw` (entier, côtés candidats du segment) ; arrondi unique à `WEIGHT_DECIMALS`
    (`ROUND_HALF_UP`) en `Decimal` ; `method = CARD_STATS_METHOD` sur chaque ligne ; invariants en mémoire
    (exacts, borne `WEIGHT_TOL_REL`) et sur valeurs arrondies (`WEIGHT_TOL_PER_TERM × t`), dont
    `decks ≤ sides_raw`, Σw² ≤ Σw, `games_opp_out_w2 ≤ games_w2 ≤ decks_w2`, `decks² / decks_w2 ≤ sides_raw`,
    emboîtement de `sides_raw` et `decks_w2`, Σw = `min(n, 10)` par joueur-jour.
  - Fin : critères §10.9 v2.13 « Pondération (M30) » (12 combats → 12 côtés à 0,833333, poids total 10),
    jour du reset (6 + 14 parties → `w = 0,5`, 3 et 7 decks), cap désactivé (`decks = sides_raw`,
    Σw² = Σw), « Invariants (M33) » sur 1 000 combats aléatoires avec des joueurs de 1 à 60 parties ;
    mêmes combats mélangés → lignes identiques (déterminisme) ; en Top 1000, `decks` pondéré = ancien
    `decks` plafonné sur le même jeu.

- [x] **T51 — Stockages fichiers et Postgres, tests de schéma** · M33, M41 · ARCHITECTURE §5.4, §6.2
  - Fichiers : `tracker/storage/base.py` (colonnes, `card_daily_check`, `card_daily_methods`),
    `tracker/storage/files.py` (`Decimal` à la lecture et à l'écriture), `tracker/storage/postgres.py`,
    `tests/test_storage_contract.py`, `tests/test_retention.py` (lignes de totaux des tests de garde)
  - Dépend de : T50 (forme des lignes)
  - Fin : contrat vert sur les deux stockages, base migrée 1–4 (`ci.yml` inchangé) : comptes relus égaux
    en `Decimal` avec des poids 10/12 et 10/7, ligne violant un invariant refusée par les deux,
    `card_daily_methods` ; `test_previous_migration_untouched` → « une seule migration crée
    `card_daily_stats` » ; `test_card_daily_columns_match_migration` lit aussi les `add column` /
    `drop column` de la migration 4 ; `test_anon_reads_only_aggregates` écrit avec les nouvelles colonnes.
  - Fait (L92) : contraintes de ligne de la migration 4 appliquées par les deux stockages
    (`card_daily_row_errors`), `Decimal` relu des deux côtés, `card_daily_methods(season, since)` ;
    suite verte sans base et sur PostgreSQL 16 migré 1–4.

- [x] **T52 — Fenêtres, Wilson sur `n_eff`, seuils, signaux, snapshot et séries `/2`** · M35–M40, M43, M44, M46
  - Fichiers : `tracker/analyze.py` (`wilson`, `references`, `card_window_metrics`, `window`,
    `trend_signal`, `anomaly_signal`, `build_snapshot`, `build_series`, `SNAPSHOT_SCHEMA = "card_snapshot/2"`,
    `SERIES_SCHEMA = "card_series/2"`, `CARD_STATS_METHOD` dans `SNAPSHOT_THRESHOLD_KEYS`),
    `tests/test_analyze_signals.py`, `tests/test_analyze_daily.py`
  - Dépend de : T50 ; **M46 `signal_readiness`** (L79) : si son code n'est pas encore fait, il entre ici
    (le schéma `/2` l'exige, ARCHITECTURE §11.7)
  - Détail : fenêtres = sommes des valeurs stockées (`Decimal`) ; Wilson (M37) avec `p = Σw succès / Σw`
    et `n_eff = (Σw)² / Σw²` (règle de Q53 dans une seule fonction, `n_eff`) ; seuils M38–M40, M44, M46
    comparés aux valeurs stockées ; `z` des signaux sur `W` (Q52) ; champs `/2` : `sides_raw`,
    `weight_removed_share`, `decks_w2`, `games_w2`, `games_opp_out_w2` (totaux), `games_wr_w2`, `g_out_w2`
    (cartes), `card_stats_method` (séries).
  - Fin : exemples de M37 (sans poids, (a) → [0,4524 ; 0,6439], (b) → [0,3810 ; 0,6190], (c)) ; critères
    §10.9 v2.13 M38, M43 (victoire entre deux côtés comptés = `w_gagnant` / `w_perdant`) ; snapshot et
    séries valides contre `docs/snapshot.schema.json` en `/2`.
  - Fait (L92) : `WILSON_N_MODE = "sum_w"` (v2.14, D111), `"kish"` en mesure seulement, garde-fou de
    publication ; `signal_readiness` (M46) ; M35 lu littéralement (un jour invalide sans ligne de totaux
    rend une fenêtre de longueur fixe incomplète, comme les exemples de M46).

- [x] **T53 — Recalcul de saison sur changement de méthode, `--dry-run`** · M41 v2.13 · ARCHITECTURE §11.10
  - Fichiers : `tracker/analyze.py` (`run_collect`, `publish_collect`, `main`), `tests/test_analyze_daily.py`
    ou nouveau `tests/test_method_change.py`
  - Dépend de : T51, T52
  - Fin : base de test avec des lignes `recent_cap_v1` de la saison → tous les jours de la saison ≥ `C`
    recalculés en une transaction, toutes les lignes en `player_weight_v1`, snapshot conservé d'une autre
    méthode régénéré (même `D`, `last_run_at` repris), séries `/2` ; 2e exécution : fenêtre normale
    `D − 2 … D`, aucun fichier réécrit ; jour < `C` d'une autre méthode : non recalculé et ne redéclenche
    pas le recalcul ; `--dry-run` : aucune écriture (tables et fichiers identiques), résumé par jour
    (`decks` avant → après, `sides_raw`, `weight_removed_share`, violations) ; lecture jour par jour.

- [x] **T54 — Mode J0, données de démonstration et fixtures du site** · M41 (J0), T34
  - Fichiers : `tracker/demo_aggregates.py`, `tests/test_analyze_j0.py`, `tests/test_demo_aggregates.py`,
    `site/test/fixtures/` (`generate.mjs`, `collect/`, `j0/`), `tests/test_site_fixtures.py`
  - Dépend de : T52
  - Fin : `run_j0` produit du `/2` ; fixtures régénérées en `/2` (plus une fixture `/1` gardée pour le test
    de lecture des anciens fichiers) ; `tests/test_site_fixtures.py` vert.
  - Fait (L92) : fixtures `/2` (comptes ×7/8), `collect/snapshots/2026-11-12.json` gardé en `/1` ; site :
    lecture `/1` et `/2` (types et `SNAPSHOT_SCHEMAS`/`SERIES_SCHEMAS`) ; affichage et textes : T56.

- [x] **T55 — `repair_variants` et rejeu** · M14, M41 · D99, D101
  - Fichiers : `tracker/repair_variants.py` (`recompute` : nouvelles colonnes, `method`, comparaison des
    seules colonnes de variantes en `Decimal`), `tests/test_repair_variants.py`, `tests/test_replay.py`
  - Dépend de : T51
  - Fin : réparation en simulation et réelle sur base de test pondérée : seules les colonnes de variantes
    changent ; rejeu d'une archive (`collect --replay`) puis `analyze` → lignes identiques à un calcul
    direct ; aucune ligne écrite sans `method`.

- [x] **T56 — Site : lecture `/1` et `/2`, affichage des comptes pondérés, textes** · §10.8, S3, S4 · *L93*
  - Fichiers : `site/src/lib/data.ts` (`SNAPSHOT_SCHEMAS = ['card_snapshot/1', 'card_snapshot/2']`, idem
    séries), `site/src/lib/types.ts`, composants des comptes et de S4, tests vitest
  - Dépend de : spec v2.13 ; fixtures de T54 pour la CI
  - Fin : comptes pondérés tronqués à l'entier (« < 1 » entre 0 et 1) ; textes exacts de S4 v2.13
    (« Pondération », `weight_removed_share`, sixième limite) ; historique S3 : un snapshot d'une autre
    méthode que celui du jour → « pas de données » ; build sur fixtures `/1` et `/2`.

- [ ] **T57 — Vidéos `motion/` et `motion/portrait/`** · *game-artist, L94*
  - Fichiers : `motion/index.html`, `motion/render.js`, `motion/portrait/…`
  - Dépend de : spec v2.13 ; nouveau rendu sur un snapshot `/2` publié après T58 (§11.10 étape 7, B20 :
    lot dédié après le recalcul réel de la saison)
  - Fin : scène « parties → decks » décrivant la pondération (plus « 10 dernières parties ») ; MP4 rendus
    à nouveau depuis les chiffres pondérés (usage, winrate, `REF_WR`, total de decks du snapshot `/2`).

- [ ] **T58 — Bascule en production** · *humain + director* · ARCHITECTURE §11.10
  - Dépend de : T50–T56 fusionnés après relecture de l'humain ; **avant le 2026-12-07 08:00**
  - Étapes : `SITE_DATA_ENABLED = false` → migration 4 (SQL Editor) + contrôles → fusion → « Analyze
    preview (simulation) » → `SITE_DATA_ENABLED = true` → « Site data » à la main ; fusion → publication
    enchaînées en moins d'une heure (A1). Arrêt seulement sur violation d'invariant ou contrôle Σmin(n, 10)
    en échec ; alors revert de la PR → retour arrière SQL → publication au plafond (A2, D114).
  - Fin : toutes les lignes de 2026-11 en `player_weight_v1` ; `data/` de la saison en `/2` ; 2e
    exécution de `site-data.yml` sans recalcul de saison (commit seulement si un passage de collecte a eu
    lieu entre-temps) ; site déployé ; T57 (vidéos) lancée.

- [ ] **T59 — QA v2.13** · §10.9 · *qa-tester*
  - Dépend de : T58
  - Fin : recomptage pondéré indépendant (3 cartes × 3 segments × 1 jour : `decks`, `A`, `wins`,
    `losses`, `draws`, `Mi`, `games_wr_w2`…) ; mesures de calibration (`weight_removed_share`, `n_eff`
    contre `sides_raw`, pour Q53) transmises au director.

## Bilan de saison — v0.2.1 « Archivage de saison » (D139–D142, spec v2.17 §10 bis, ARCHITECTURE §5.2, §5.5, §6.3, §12)

> Le bilan ne se calcule **que** par rejeu de l'archive brute (D141 (3)) ; il ne lit jamais `battles`, seulement
> `quality_daily`, `card_daily_totals`, `collection_runs` (D142 (1)). Mesures et scripts : étude L101
> (`docs/etudes/BILAN_SAISON_TECHNIQUE.md`, `docs/etudes/scripts/bilan_saison/`).
>
> **Échéance dure** : la garde « season_summary » (T65), le calcul automatique (T67) et la migration 5
> doivent être **en production avant le 2027-01-07 03:50 UTC** (première saison gardée `2026-12`, purge prévue
> à 08:17). Garde sans calcul automatique = purge différée chaque jour (≈ 1,6 pt de quota par jour, ≈ 10 jours
> de marge). Ordre de fusion : T64 + T65 + T67 dans la même PR, ou T67 avant T65 ; **jamais T65 seule**.
>
> **Ordre de lancement recommandé** : T70 et T60 (tout de suite, en parallèle) → T61 → T62 → T63 (série,
> même fichier) ‖ T64 → T65 → T66 (novembre, dès que T63 est fait ; données disponibles depuis le 10/12
> 03:00) → T67 → PR relue, migration 5 par l'humain, fusion **au plus tard ≈ 2026-12-31** (une semaine de
> marge) → T68 → T69.

- [x] **T70 — Mesure de la taille par table : `db-size.yml`** · M25, §5.2 (Q14) · ARCHITECTURE §12.9
  - Fichiers : `.github/workflows/db-size.yml`, `tests/test_config.py` (garde `main`, `contents: read`,
    secret dans une seule étape, aucun `cron:`, timeout 10)
  - Dépend de : —
  - Fin : tests verts ; après fusion sur `main` (accord de l'humain, D141), lancé le **09/12** et le **11/12** :
    tableau par table dans le résumé du job, transmis au director (`S_jour`, effet de la purge du 10/12, Q14).
  - Code fait (L105, `6938098`) : workflow manuel, garde `main`, lecture seule, tests de config verts.
  - Fait (L120b, D155) : fusionné sur `main`, lancé le **10/12** à 03:31 UTC (run 48464906609, avant la
    purge) : base 217,6 Mo = 43,5 % du quota, `battles` 182,0 Mo, `player_rankings` 18,3 Mo ; Q14 fermée
    (non). Mesure après purge le 11/12 : simple relance du workflow, sans code.

- [x] **T60 — Rejeu de saison en flux, horloge du passage** · M50, M10, M11, M16 · ARCHITECTURE §5.2, §12.2
  - Fichiers : `tracker/season_replay.py` (`asset_names_in_range`, `select_archives`, `replay_season`,
    `SeasonBattles` avec `seen_at`, `rank_a_at`, `rank_b_at`, liste des archives avec SHA-256 ;
    `python -m tracker.season_replay assets …`), `tracker/collect.py` (`--replay --passage-clock` ; refus
    avec `--storage postgres` ; avertissement du mode sans l'option), `tests/test_season_replay.py`,
    `tests/test_replay.py`
  - Dépend de : —
  - Détail : une archive à la fois ; ids rattachés et `_shifted_ids` ; fusion M10 en mémoire ; coupure
    `season_purge_cutoff(meta.started_at)` ; combats de jour > `d_R'` jetés ; `meta.started_at` = horodatage
    du nom, sinon erreur ; purge différée à l'époque → `::warning::`.
  - Fin : (a) **équivalence** : sur archives de test (dont fusion ±2 s et rang rempli plus tard),
    `replay_season` = `collect --replay --passage-clock` sur `FileStorage` vide (mêmes lignes, champ par
    champ) ; (b) rejeu « après la purge » simulé (horloge réelle au 2026-12-11) : aucune observation de la
    saison écartée (`retention_skipped` = 0 par passage) ; sans `--passage-clock`, la même situation donne
    l'avertissement ; (c) état « au gel `g` » : un combat vu après `g` ou un rang rempli après `g` est absent
    au gel ; (d) sur données réelles (poste du dev ou QA, `docs/etudes/scripts/bilan_saison/compare.py`) :
    au gel, 90 lignes jour × segment sur 90 égales à `series-2026-11.json`.
  - Fait (L106, `08da285`, D144) : (a)(b)(c) ; (d) partiel sur 3 archives réelles (5 100 lignes identiques),
    90/90 à faire en T66. Contrôles ajoutés : `meta.run_id` = nom de l'archive, `--passage-clock` refusé sur
    un stockage non vide ; avertissement sans l'option limité aux observations que l'époque aurait gardées.

- [x] **T61 — Bilan : jours, cartes, rangs, tendance, méta global** · M49, M51, M52, M57 · ARCHITECTURE §12.3
  - Fichiers : `tracker/season_summary.py` (partie pure), `tests/test_season_summary.py`
  - Dépend de : T60 (forme de `SeasonBattles`)
  - Détail : jour avec données = jour valide, `days_with_battles` informatif (v2.17) ; calcul jour par jour par
    `analyze.compute_daily` / `daily_rows`, sommes sans jours invalides ; `players`, `decks_distinct`
    entiers ; diversité, élixir, références de saison.
  - Fin : exemples §10 bis.5 « Bornes », « Saison partielle » (v2.17), « Rangs », « Pic », « Tendance up /
    none / non calculable », « Diversité », « Élixir » exacts à 6 décimales ; critère « Seuils (P3) » pour les
    cartes ; déterminisme (combats permutés → même sortie).
  - Fait (L107, `d8e80b5`, D145) : exemples §10 bis.5 exacts ; decks arrondis chaque jour, élixir exact ;
    champs de tendance en minuscules. `SEASON_TOP_DECKS_SHARE_N` créée en config (L112) : la constante de
    module `TOP_DECKS_SHARE_N` est remplacée en T63.

- [x] **T62 — Bilan : decks, archétypes, familles, paires** · M53, M54, M55, M56 · ARCHITECTURE §12.3
  - Fichiers : `tracker/season_summary.py`, `data/cards/win_conditions.json` (familles de D121 converties en
    ids par `catalog.json`, Q58), `tests/test_season_summary.py`
  - Dépend de : T61 (même fichier)
  - Fin : exemples §10 bis.5 « Seuil de deck » (deck à 4 joueurs absent, `deck_hash` en chaîne),
    « Archétypes » (X1 = 1 000, X3 = 1 020, hors archétype 150), « Familles », « Paire » (Wilson
    [0,2724 ; 0,3291], 5 compagnons sur 7) ; aucune entité sous seuil ; plafonds 150 / 60 / 5.
  - Fait (L109, `ff75468`, D146) : exemples exacts, recalcul indépendant ; atomes de deck en une passe,
    pivots sur le Top 1000 ; Q58–Q60 fermées.

- [ ] **T63 — Comparabilité, validation, fichier, CLI** · M50, M58, M59, M60 · ARCHITECTURE §12.3–§12.5
  - Fichiers : `tracker/season_summary.py` (`comparability`, `vs_previous`, contrôles (1)–(5), écriture,
    empreinte, CLI `due` / `compute` / `witness`), `docs/season_summary.schema.json`,
    `tests/test_season_summary.py`
  - Dépend de : T62 ; interface `Storage` de T64 (faite)
  - Aussi : remplacer la constante de module `TOP_DECKS_SHARE_N` par `config.SEASON_TOP_DECKS_SHARE_N`
    (D145 (1)) ; schéma avec les noms fixés par D145 (3) et D146 (3) (ARCHITECTURE §12.4).
  - Détail : liste des archives lues (release, asset, `run_id`, `started_at`, octets, SHA-256) dans
    `comparability.inputs.archives` et dans l'empreinte ; archive absente ou de SHA-256 différent d'un bilan
    existant → refus ; fichier de même empreinte non réécrit ; (4a) strict : couple d'un seul côté = échec,
    autre méthode comptée (`daily_rows_other_method`) ; (4b) informatif.
  - Fin : critères « Comparabilité », « Déterminisme », « Validation » de §10 bis.7 v2.17 : fichier de
    1 500 001 octets, `last_run` démarré le 2026-12-10 à 01:59, une ligne (4a) décalée de `sides_raw` + 1,
    un couple présent d'un seul côté, un motif de tag → non validé, rien écrit, `::error::` ; écart final de
    3 % → validé, écart écrit en (4b) ; `content_sha256` exclut `computed_at`, `inputs.source`,
    `content_sha256` ; fichier valide contre le schéma.

- [x] **T64 — Témoin `season_summary` dans les stockages** · M59 · ARCHITECTURE §5, §6.3
  - Fichiers : `tracker/storage/base.py`, `files.py`, `postgres.py` (`get_season_summary`,
    `upsert_season_summary`, `get_card_totals`, `quality_daily_between`), `tests/test_storage_contract.py`
    (dont `TRUNCATE … season_summary`, `ANON_FORBIDDEN` + `season_summary`)
  - Dépend de : migration 5 (faite, L103)
  - Fin : contrat vert sur les deux stockages et sur PostgreSQL 16 migré 1–5 (`ci.yml` inchangé) : aller-retour
    du témoin, `upsert` qui remplace, ligne invalide refusée par les deux (mêmes contraintes que la
    migration) ; `anon` sans lecture de `season_summary`. **Humain** : migration 5 dans le SQL Editor avant la
    fusion (mode d'emploi en tête du fichier).
  - Fait (L108, `4db7c8b`) : contrat vert sans base et sur PostgreSQL 16 migré 1–5.

- [x] **T65 — Garde de purge « season_summary »** · M27, M59 · ARCHITECTURE §5.5
  - Fichiers : `tracker/season_cutoff.py` (`resolve`, `Cutoff.reason`, `effective_cutoff`),
    `tracker/retention.py` (`deferred = reason`, `already_done`, avertissement), `tests/test_retention.py`
  - Dépend de : T64
  - Fin : critère « Garde » de §10 bis.7 (2026-12 sans témoin → `deferred = "season_summary"` à chaque passage,
    témoin → purge au passage suivant ; gel actif → `"freeze"` ; 2026-11 purgée le 2026-12-10 08:17) ; cas
    « Garde » de §10 bis.5 (2027-01-07T08:17Z) ; tests de gel existants inchangés et verts ; aucune lecture de
    `season_summary` hors période de garde.
  - Fait (L117, `026297d`, version finale malgré le message « intermédiaire ») : suite verte, 1 248 tests avec
    Postgres (agent) ; D154 reporté en ARCHITECTURE §5.5. Fusion avec T67 (même PR), après le bilan de novembre.

- [x] **T66 — `season-archive.yml` et bilan de novembre 2026** · M50, M59, M60 · ARCHITECTURE §12.6
  - Fichiers : `.github/workflows/season-archive.yml`, `tests/test_config.py` (garde `main`, concurrence,
    secrets par étape, timeout 30, `dry_run` par défaut à `true`)
  - Dépend de : T63, T64 (fusion sur `main` + migration 5)
  - Fin : `dry_run` puis exécution réelle **après le 2026-12-10 03:00** : `data/seasons/2026-11.json` validé
    sur `main`, témoin écrit (`content_sha256` égal à celui du fichier) ; taille, archives lues, decks /
    archétypes / paires publiés, (4a) 0 écart, (4b) rapporté, durée → director (Q56, Q57 confirmées) ;
    2e exécution : aucun commit.
  - Fait (L114, L119, D156) : bilan 2026-11 commité sur `main` (`941c7f1`, run 48535964464), témoin écrit,
    905 480 octets, 274 archives, 757 s ; 2e exécution (run 48538356524) sans commit, témoin inchangé.
    Saison « partielle » (pas de collecte du 02 au 17/11) ; `d_R'` ignoré pour la couverture (Q65).

- [ ] **T67 — Calcul automatique : job `season-summary` de `site-data.yml`** · M59 · ARCHITECTURE §12.6
  - Fichiers : `.github/workflows/site-data.yml` (étape `due`, sortie, job appelant `season-archive.yml`),
    `tracker/season_summary.py` (`season_summary_due`), `tests/test_config.py` (secrets par étape mis à jour),
    `tests/test_season_summary.py`
  - Dépend de : T66 (workflow appelé), T65 (même PR ou avant)
  - Fin : `season_summary_due` testée (dû le 2027-01-07 03:50 pour 2026-12, pas le 06/01, plus dû avec témoin ;
    2026-11 dû seulement le 2026-12-10 avant 08:00) ; un échec du job n'empêche pas la publication du jour ;
    répétition à blanc sur `main` (`season-archive.yml` en `dry_run` sur 2026-11) ; **en production avant le
    2027-01-07 03:50**.
  - Code fait (L118, `f6b5d47`, D153 : étape `due` dernière de `publish`, `continue-on-error`).
    **Reste** : PR T65 + T67 vers `main` (accord de l'humain) et mise en production **avant le 2027-01-07
    03:50** — case laissée ouverte jusque-là.

- [ ] **T68 — Snapshots d'une saison close vers la release : job `snapshots-archive`** · M60 · ARCHITECTURE §12.8
  - Fichiers : `.github/workflows/site-data.yml`, `tracker/season_summary.py` (`snapshots_due`),
    `tests/test_config.py`, `tests/test_season_summary.py`
  - Dépend de : T67 (étape `due`), T66 (témoin de 2026-11)
  - Fin : critère « Snapshots » de §10 bis.7 : cas de §10 bis.5 (déplacement par l'exécution du 21/12) ; tar
    déterministe (deux SHA-256 égaux) ; asset relu avant `git rm` ; échec de téléversement ou SHA-256 différent
    → rien retiré ; `historyNoData` du site inchangé le jour du déplacement.

- [ ] **T69 — Site : page « Saisons », comparaison sur la fiche carte, H3** · J21, J32–J34, B1–B6 · *ui-designer
  pour la forme, gameplay-developer pour les données*
  - Fichiers : `site/src/lib/data.ts` (`seasonSummaries(dir)`), pages et composants (forme : `docs/design/`),
    fixtures `site/test/fixtures/seasons/`
  - Dépend de : T63 (schéma) ; données réelles après T66
  - Fin : build sans Supabase ; textes B1–B6 et H3 mot pour mot ; aucun écart coloré ; tout nombre affiché se
    retrouve dans `data/seasons/AAAA-MM.json` ; besoins J21, J32–J34 servis (PARCOURS).
