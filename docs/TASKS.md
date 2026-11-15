# Tâches — J0 (Faisabilité) puis MVP (Collecte fiable)

> Propriétaire : **game-architect**. Exécutant : **gameplay-developer** (sauf mention humain / director).
> Références : `docs/GDD.md` spec v2.0 (règles M…, critères §9.2 et §9.3), `docs/ARCHITECTURE.md`.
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
| 7 | **T18** (fait, L37) | config v2 |
| 8 | **T22** (L33) ; **T23** ; **T25** ; **T27** en parallèle | collect.py (dédup) · quality.py (+ calendar_check) · collect.py (rejeu, après T22) · probe_analyze.py |
| 9 | **T24** (après T23), **T26** (après T22) | collect.py + collect.yml · retention.py + storage + collect.yml |
| 10 | **T19** → **T20** → **T21** | après le rapport J0 ; T20 attend T22–T26 |
| 11 (site v1) | **T28**, **T29**, **T32**, **T33** en parallèle ; puis **T30**, **T31**, **T34** ; puis **T35** → **T36** → **T37** | migration · analyze.py · cards.py · site/ ; voir « Site v1 » |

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
    sur la grille de 3 h. **Reporté** : les fixtures réelles anonymisées (après T12, avec le rapport J0).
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

- [ ] **T19 — Projet Supabase** · §5 · *humain + architecte*
  - Fichiers : `supabase/migrations/` (ajustements v2 éventuels)
  - Dépend de : T18, L7 (projet créé, secret `SUPABASE_DB_URL` = URL du pooler session)
  - Fin : migration appliquée ; `select count(*) from battles` répond via la clé anon et un `insert` est refusé.

- [ ] **T20 — Mise en service de la collecte** · M3, M21, M26, M27, §9.2 · *dev + director + humain*
  - Fichiers : `.github/workflows/collect.yml` (corrections éventuelles ; commentaires alignés sur 2 h en L54)
  - Dépend de : T14, T15, T16, T19, T22–T26 ; job cron-job.org de la collecte réglé par l'humain sur
    `17 */2 * * *` (UTC) = `COLLECT_CRON` (D62), corps `{"ref": "main", "inputs": {"trigger": "schedule"}}` ;
    cron GitHub de secours inchangé (`17 */6 * * *`, D45 (3), D36)
  - Fin : un `workflow_dispatch` vert (ligne `collection_runs` `ok`, asset dans `archive-AAAA-MM`, ligne
    `quality_daily`) ; un 2e passage manuel immédiat n'insère que les combats réellement nouveaux ;
    puis `COLLECT_ENABLED = true`. Le jalon MVP court ensuite 7 jours (vérification qa-tester).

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
    Branche `j0-results` et release `j0-probe` non touchées. Reste pour l'humain : supprimer la variable
    de dépôt `PROBE_ENABLED` (plus lue).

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
    - jours exploitables J0 selon M41 (écarts ≤ `COLLECT_MAX_GAP_H`, passage après `d + 1` 01:00),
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
  - Reste : CI verte après push ; preview Vercel (T36) ; aligner `types.ts` sur `docs/snapshot.schema.json` (T31).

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

- [ ] **T35 — Workflow quotidien `site-data.yml`** · M41, M42 · **écrit et testé (L52, D61), exécution à faire après T20**
  - Fichiers : `.github/workflows/site-data.yml` (nouveau : `workflow_dispatch` seul, **aucune ligne
    `cron:`**, garde `vars.SITE_DATA_ENABLED`, `permissions: contents: write`, concurrence `site-data`,
    `timeout-minutes: 20`), `tests/test_config.py`
  - Dépend de : T29, T31, T32, T20 (collecte en service)
  - Étapes : `tracker.cards` (`CR_API_TOKEN`) → `tracker.analyze --storage postgres`
    (`SUPABASE_DB_URL`) → commit de `data/` par `github-actions[bot]` → `curl -X POST
    "$VERCEL_DEPLOY_HOOK_URL"`. Chaque secret n'est exposé qu'à son étape.
  - Fin :
    - une exécution manuelle verte : lignes `card_daily_stats` pour `D − 2 … D`, snapshot commité,
      déploiement de production lancé ;
    - une 2e exécution immédiate ne crée aucun commit (données identiques hors `computed_at` :
      `computed_at` n'est réécrit que si un autre champ change) ;
    - `tests/test_config.py` vérifie l'absence de `schedule` et la garde.

- [ ] **T36 — Mise en ligne** · *humain + director* · ARCHITECTURE §11.5
  - Dépend de : T33 poussé (import et preview), T35 fusionné sur `main` (production)
  - Fin :
    - dépôt importé dans Vercel avec les réglages de §11.5 (Root Directory `site`, preset Astro,
      `npm ci`, `npm run build`, sortie `dist`, aucune variable, branche de production `main`, Ignored
      Build Step) ;
    - secret `VERCEL_DEPLOY_HOOK_URL` et variable `SITE_DATA_ENABLED` posés ;
    - job cron-job.org de 03:50 UTC créé ;
    - vérification qu'un commit du bot est bien déployé (par push ou par le hook) ;
    - nom et domaine validés (Q18) ;
    - URL publique notée dans `README.md`.

- [ ] **T37 — Vérification QA du site v1** · §10.9 · *qa-tester*
  - Dépend de : T30 (données J0) ou T35 (production), T34
  - Fin : contrôles QA de §10.9, faits indépendamment du code :
    - 3 cartes × 3 segments × 1 jour recomptés ;
    - 20 nombres du site retrouvés dans le snapshot ;
    - motif de tag absent du HTML et des JSON servis ;
    - accès anonyme conforme ;
    - mesures de calibration J0 transmises au director.
