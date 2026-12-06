"""Configuration unique du tracker (D12).

Toutes les valeurs chiffrées de la spécification (`docs/GDD.md`) sont ici, sous le nom de clé
exact de la spec. Les valeurs marquées [J0] viennent des mesures de la sonde J0 (campagne close,
rapport `docs/qa/FAISABILITE.md`). La cadence (`COLLECT_INTERVAL_H = 2`) et le délai de grâce de la
purge (`SEASON_PURGE_GRACE_DAYS = 3`) ont été fixés par l'humain en revue J0 (D62) : ils ne sont
plus provisoires. Les valeurs dérivées de la cadence (spec §4.7) sont **calculées** depuis
`COLLECT_INTERVAL_H` : changer la cadence les déplace toutes ensemble.

La section « Clés d'architecture » regroupe ce que la spec ne fixe pas
(chemins d'API, noms de releases, variables d'environnement). Elles ne sont pas
des valeurs d'équilibrage et sont signalées comme telles.

Aucun secret ici : les secrets sont lus dans l'environnement (voir `get_api_token`,
`get_db_url`) et ne sont jamais journalisés.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import date, datetime, timedelta, timezone

# ---------------------------------------------------------------------------
# Conventions
# ---------------------------------------------------------------------------
DAY_BOUNDARY_TZ = "UTC"

# ---------------------------------------------------------------------------
# M1 — Population suivie
# ---------------------------------------------------------------------------
RANKING_TARGET_SIZE = 1000
RANKING_PAGE_SIZE = 1000  # [J0]
RANKING_MIN_SIZE = 900

# M2 — Segments emboîtés (rang max inclus)
SEGMENT_BOUNDS = (100, 500, 1000)

# M3 — Calendrier. Cadence de 2 h décidée en revue J0 (D62) ; tout le reste du bloc en dérive (§4.7).
# COLLECT_CRON est la grille de référence des créneaux (scheduled_at, M22) : 00:17, 02:17, …, 22:17
# UTC, soit 12 créneaux par jour. Ce n'est pas la ligne `cron:` de collect.yml : le cron GitHub de
# secours reste à 6 h (D45 (3), D36), voir COLLECT_BACKUP_CRON.
COLLECT_INTERVAL_H = 2  # D62
COLLECT_CRON = f"17 */{COLLECT_INTERVAL_H} * * *"  # = "17 */2 * * *"

# M4 — Débit et concurrence
MAX_CONCURRENCY = 8
MAX_REQUESTS_PER_SECOND = 10  # [J0]
REQUEST_TIMEOUT_S = 10

# M5 — Retries et erreurs
RETRY_MAX_ATTEMPTS = 4  # 1 essai + 3 retries
RETRY_BACKOFF_BASE_S = 2
RETRY_BACKOFF_MAX_S = 30
RETRY_JITTER = 0.2
RATE_LIMIT_COOLDOWN_S = 10
ABORT_ERROR_RATE = 0.5
ABORT_MIN_CALLS = 50

# M6 — Plafond par joueur (lu par analyze en v0.2, ignoré par collect)
PER_PLAYER_DAILY_CAP = 10
PER_PLAYER_DAILY_CAP_ENABLED = True

# ---------------------------------------------------------------------------
# M7–M8 — Combat retenu, normalisation
# ---------------------------------------------------------------------------
RETAINED_BATTLE_TYPES = ("pathOfLegend",)  # [J0]
DECK_SIZE = 8
TAG_PREFIX = "#"

# M9 — Identifiant de combat
BATTLE_ID_VERSION = 1
BATTLE_ID_BYTES = 8

# M11 — Tolérance de déduplication
DEDUP_TIME_TOLERANCE_S = 2  # D39 ; appliquée par la collecte à partir de L33 (TASKS T22)

# M12 — Quasi-doublons
QUASI_DUP_WINDOW_S = 120

# M13 — Hash de deck
DECK_HASH_BYTES = 8  # D20 : entre dans config_hash()
DECK_HASH_INCLUDES_VARIANTS = False

# M14 — Niveaux et variantes
MAX_CARD_LEVEL = 16  # [J0]
LEVEL_BITS = 5
VARIANT_BITS = 2

# M16 — Archive brute
ARCHIVE_FORMAT = "jsonl.gz"
ARCHIVE_DAILY_WARN_MB = 10

# ---------------------------------------------------------------------------
# M17–M26 — Qualité
# ---------------------------------------------------------------------------
COVERAGE_MIN = 0.90
COVERAGE_TARGET = 0.98

API_ERROR_RATE_WARN = 0.02
API_ERROR_RATE_MAX = 0.10
HTTP_429_RATE_WARN = 0.01

BATTLELOG_CAPACITY = 30  # [J0] D33 : 30 entrées observées (jusqu'à 40) ; plein = n ≥ 30
GAP_PLAYER_RATE_MAX = 0.05
MISSED_BATTLE_RATE_MAX = 0.03

RUN_TIMEOUT_MIN = 30

# M22, M26 — valeurs dérivées de la cadence (§4.7, D11), jour valide assoupli (D45 (1)).
# Nom d'architecture : nombre de créneaux du jour (`runs_expected` de M26, « passages attendus »).
COLLECT_SLOTS_PER_DAY = 24 // COLLECT_INTERVAL_H  # 12
# Nom d'architecture (D45 (1), question 8 de la spec) : créneaux manqués tolérés par jour valide.
COLLECT_SLOTS_MISSED_TOLERATED = 1
COLLECT_RUNS_PER_DAY_MIN = COLLECT_SLOTS_PER_DAY - COLLECT_SLOTS_MISSED_TOLERATED  # 11 (§4.7 strict : 12)
COLLECT_SLOT_TOLERANCE_MIN = COLLECT_INTERVAL_H * 60 // 3  # 40
# Un créneau manqué toléré ouvre un écart de 2 I + retard : (1 + tolérés) × I + tolérance.
# Avec 0 toléré, c'est la formule stricte de §4.7 (I + tolérance = 2 h 40).
COLLECT_MAX_GAP_H = (
    (1 + COLLECT_SLOTS_MISSED_TOLERATED) * COLLECT_INTERVAL_H + COLLECT_SLOT_TOLERANCE_MIN / 60
)  # 4 h 40 = 14/3 h, valeur non entière (§4.7 strict : 2 h 40)
CRON_DELAY_WARN_MIN = COLLECT_SLOT_TOLERANCE_MIN // 2  # 20

RUN_DURATION_WARN_MIN = 15
ACTIONS_MINUTES_MONTHLY_BUDGET = 2000
ACTIONS_MINUTES_WARN_RATIO = 0.75

DB_QUOTA_BYTES = 500_000_000
DB_SIZE_WARN_RATIO = 0.70
DB_SIZE_FAIL_RATIO = 0.90
DB_DAYS_TO_WARN_MIN = 30

# M23, M25 : fenêtre glissante (« 7 jours glissants × 30/7 »). D26 (5) : ici pour entrer
# dans config_hash() ; noms d'architecture, la spec ne fixe que les valeurs.
ROLLING_DAYS = 7
DAYS_PER_MONTH = 30

# M27 — Conservation en base alignée sur les saisons CR (D31, D44, D45 (4), D47, D62).
# Une saison commence le premier lundi du mois à 08:00 UTC (D47, D49) et dure 28 ou 35 jours. Les combats et les
# `player_rankings` d'une saison sont purgés quand la saison suivante a SEASON_PURGE_GRACE_DAYS
# jours (3 depuis D62 : le temps de figer ses derniers jours, M41, et d'archiver la fin de saison,
# v0.2.1). En base : la saison en cours et au
# plus SEASON_PURGE_GRACE_DAYS jours de la précédente. Voir `season_start`, `season_of`,
# `season_purge_cutoff` en bas de module.
SEASON_START_WEEKDAY = 0  # lundi (datetime.weekday)
SEASON_RESET_HOUR_UTC = 8  # D49 : reset à 08:00 UTC le premier lundi du mois
SEASON_MAX_DAYS = 35  # 5 semaines (28 sinon)
SEASON_PURGE_GRACE_DAYS = 3  # D62 (7 en D47)
# Borne dérivée (plus la règle de purge) : âge maximal d'un combat en base = 35 + 3 = 38 jours.
RETENTION_DAYS = SEASON_MAX_DAYS + SEASON_PURGE_GRACE_DAYS
RETENTION_TARGET_RATIO = 0.60  # §5.2 : R_max = ⌊(ratio × quota − S_fixe) / S_jour⌋

# ---------------------------------------------------------------------------
# v0.2 — Agrégats de cartes (spec v2.4 §10, M28–M34, M38, M41), lus par `tracker.analyze`
# ---------------------------------------------------------------------------
CARD_STATS_BATTLE_TYPES = RETAINED_BATTLE_TYPES  # M28
CARD_SPLIT_VARIANTS = False  # M31 : variantes fusionnées avec la carte de base (Q14)
CARD_WINRATE_EXCLUDES_MIRRORS = True  # M34 (Q15)
CARD_WINRATE_EXCLUDES_DRAWS = True  # M34 (Q15)
CARD_DAY_CLOSE_LAG_H = COLLECT_INTERVAL_H  # M41 : 2 h
CARD_STATS_RECOMPUTE_DAYS = 2  # M41 : recalcul de D − 2 … D
# M41, mode J0 : la sonde passait toutes les heures (PROBE_CRON) ; nom d'architecture, valeur de la spec.
J0_CARD_DAY_CLOSE_LAG_H = 1
# M41, mode J0 : un jour est exploitable si un passage existe à d + 1 00:00 + J0_CARD_DAY_CLOSE_LAG_H ou
# plus tard, et si aucun intervalle entre passages consécutifs recouvrant le jour ne dépasse J0_MAX_GAP_H.
# D65 (3) : écart maximal propre au mode J0, figé à l'ancienne valeur de COLLECT_MAX_GAP_H à 3 h (7 h),
# celle sous laquelle les agrégats J0 ont été conçus ; il ne suit plus la cadence de production (4 h 40 à
# 2 h), sinon une relance de j0-aggregates.yml perdrait ses jours exploitables. Nom d'architecture.
J0_MAX_GAP_H = 7.0
# M38 — seuils d'affichage [CAL] (recopiés dans le snapshot ; mesure de calibration J0 de §10.9)
USAGE_MIN_DECKS = 200  # [CAL]
WINRATE_MIN_GAMES = 100  # [CAL]
WINRATE_CONFIDENT_GAMES = 400  # [CAL]

# v2.13 (D108) — pondération M30, comptes pondérés M33, méthode de comptage M41.
# M41 : nom de la règle de M28–M30 et M33, porté par chaque ligne `card_daily_*` (colonne `method`), publié
# dans `thresholds` du snapshot et dans `card_stats_method` des séries. Les lignes et snapshots antérieurs
# (sans cette clé) valent "recent_cap_v1" (plafond des 10 plus récentes).
CARD_STATS_METHOD = "player_weight_v1"
# M33 : décimales stockées et publiées des comptes pondérés et des Σw² (arrondi unique à l'écriture,
# moitié loin de zéro ; colonnes `numeric(14, 6)` de la migration 4).
WEIGHT_DECIMALS = 6
# M33 : tolérance des invariants en mémoire, avant arrondi : |g − d| ≤ WEIGHT_TOL_REL × max(1, |g|, |d|).
WEIGHT_TOL_REL = 1e-9
# M33 : tolérance sur valeurs stockées ou publiées : |g − d| ≤ WEIGHT_TOL_PER_TERM × t, t = nombre de valeurs
# additionnées des deux côtés (écrite en dur, par contrainte, dans la migration 4).
WEIGHT_TOL_PER_TERM = 1e-6

# M35 — fenêtres (rapport des sommes, jamais à cheval sur un reset de saison) et jours invalides tolérés.
CARD_WINDOWS_DAYS = (3, 7, 14)
WINDOW_MAX_INVALID_DAYS = {1: 0, 3: 0, 7: 1, 14: 2}
# M37 — intervalle de Wilson (95 %)
CI_Z = 1.96
# M37 v2.14 (D111, réponse de l'humain à Q53) : taille d'échantillon `n` de Wilson d'une proportion pondérée
# (`p = Σw succès / Σw`). "sum_w" : n = W = Σw (seule valeur publiée) ; "kish" : n = W² / W2 (taille
# effective de Kish), mesure seulement (aucune publication) ; toute autre valeur : analyze s'arrête en erreur.
WILSON_N_MODE = "sum_w"
WILSON_N_MODE_PUBLISHED = "sum_w"
WILSON_N_MODES = ("sum_w", "kish")
# M43, M44 — winrate de référence par strate d'adversaire et repli sur la référence globale
CARD_WR_REFERENCE = "stratified"
REF_STRATUM_MIN_GAMES = 400  # [CAL]
# M39 — RISING / FALLING (usage seul)
SIGNAL_WINDOWS_DAYS = (3, 7)
SIGNAL_MIN_DECKS = 1000  # [CAL]
SIGNAL_MIN_APPEARANCES = 100  # [CAL]
SIGNAL_Z_MIN = 3.0  # [CAL]
SIGNAL_MIN_ABS_DELTA = 0.01  # [CAL] 1 point
SIGNAL_MIN_REL_DELTA = 0.20  # [CAL]
# M40 — ANOMALY (rupture d'un jour de l'usage)
ANOMALY_MIN_DECKS = 500  # [CAL]
ANOMALY_Z_MIN = 4.0  # [CAL]
ANOMALY_MIN_ABS_DELTA = 0.02  # [CAL]
ANOMALY_MIN_REL_DELTA = 0.50  # [CAL]
ANOMALY_NEW_CARD_MIN_APPEARANCES = 30  # [CAL]
# M40 : référence `p0 = usage_7(D − 1)`. Nom d'architecture, la spec fixe la valeur (7 j).
ANOMALY_BASELINE_DAYS = 7
# S3 / ARCHITECTURE §11.1 : usage glissant des séries (`usage_7`). Nom d'architecture, valeur de la spec.
SERIES_ROLLING_USAGE_DAYS = 7
# M46 — calculabilité des signaux : recherche de `first_day` bornée à D + 35 jours (fixée).
SIGNAL_READINESS_HORIZON_DAYS = 35
# M41, M42 (v2.11, D65 (5), D93 (3)) : heure de l'analyse quotidienne (déclencheur de site-data.yml),
# `HH:MM` UTC, publiée dans `thresholds` (fixée ; doit rester dans [02:20 ; 08:00[).
ANALYZE_TIME_UTC = "03:50"
# M42, §10.8 — site
SITE_STALE_AFTER_H = 30
SITE_SIGNALS_MAX = 10
SITE_TOP_CARDS = 10
SITE_DEFAULT_SEGMENT = 1000
SITE_DEFAULT_WINDOW = 7

# ---------------------------------------------------------------------------
# v0.2.1 — Bilan de saison (spec v2.17 §10 bis, M49–M60 ; D139, D140, D141), lu par `tracker.season_summary`
# et la garde de purge (`tracker.season_cutoff`). Noms et valeurs de la spec, sauf mention.
# ---------------------------------------------------------------------------
SEASON_PUBLISH_MIN_VALID_DAYS = 7  # [CAL] M49 : saison publiable
SEASON_TREND_WINDOW_DAYS = 7  # M52 (fixée)
DECK_PUBLISH_MIN_PLAYERS = 5  # [CAL] M53 (vie privée), aussi M54 (publication) et M56 (`players_AB`)
DECK_PUBLISH_MIN_SIDES = 30  # [CAL] M53 (Q43)
SEASON_DECKS_MAX = 150  # M53, D141 (2)
SEASON_ARCHETYPE_METHOD = "season_pivot_v1"  # M54
ARCH_MAX_DISTANCE = 2  # [CAL] M54 : d(X, Y) = 8 − |X ∩ Y|
SEASON_ARCH_PIVOT_MIN_SIDES = 200  # [CAL] M54
ARCH_PIVOT_MIN_PLAYERS = 5  # M54
ARCH_CORE_MIN_SHARE = 0.90  # M54
ARCH_FLEX_MIN_SHARE = 0.20  # M54
ARCH_NAME_CARDS = 3  # M54
SEASON_ARCHETYPES_MAX = 60  # M54, D141 (2)
WIN_CONDITIONS_FILE = "data/cards/win_conditions.json"  # M55 (Q58), relatif à la racine du dépôt
PAIR_MIN_N_A = 200  # [CAL] M56
PAIR_MIN_N_AB = 30  # [CAL] M56
SEASON_PAIRS_PER_CARD = 5  # M56, D141 (2)
SEASON_TOP_DECKS_SHARE_N = 10  # M57 : `top10_deck_share`, part des N decks les plus joués (D145 (1))
# M58 : clés dont l'égalité rend deux bilans comparables (ni seuils [CAL] ni plafonds n'y entrent).
SEASON_COMPARABILITY_KEYS = (
    "CARD_STATS_METHOD", "WILSON_N_MODE", "CARD_STATS_BATTLE_TYPES", "SEGMENT_BOUNDS", "RANKING_TARGET_SIZE",
    "PER_PLAYER_DAILY_CAP", "PER_PLAYER_DAILY_CAP_ENABLED", "CARD_WINRATE_EXCLUDES_MIRRORS",
    "CARD_WINRATE_EXCLUDES_DRAWS", "CARD_WR_REFERENCE", "CI_Z", "COLLECT_INTERVAL_H",
)
SEASON_COMPARE_MIN_VALID_DAYS = 14  # [CAL] M58
# M58 : libellés de méthode (textes H3 et B4).
CARD_STATS_METHOD_LABELS = {
    "recent_cap_v1": "les 10 parties les plus récentes de chaque joueur et de chaque jour",
    "player_weight_v1": "toutes les parties, chaque joueur pesant au plus 10 parties par jour",
}
# M59 : garde de purge « season_summary » pour les saisons `s − 1` de season_id ≥ cette valeur (comparaison
# de chaînes AAAA-MM). Fixée (D139) : la saison 2026-11 est hors garde.
SEASON_SUMMARY_GUARD_FROM = "2026-12"
# M59 (4a) : tolérance WEIGHT_TOL_PER_TERM (M33) ; SEASON_DAILY_GAP_MAX retirée en v2.17 (D141 (1)).
SEASON_SUMMARY_SCHEMA = "season_summary/1"  # M60 (fixée)
SEASON_SUMMARY_MAX_BYTES = 1_500_000  # M60, D141 (2) (mesure L101 : 0,80–0,95 Mo)
# M60 / S3 : jours d'historique des signaux du site (`site/src/lib/data.ts`), borne du déplacement des snapshots.
SIGNAL_HISTORY_DAYS = 14
# Clés d'architecture (hors spec) du bilan de saison.
DATA_SEASONS_DIR = "data/seasons"  # M60 : AAAA-MM.json
SNAPSHOTS_ARCHIVE_ASSET = "snapshots-{season_id}.tar.gz"  # M60, D140 (5) : asset de la release archive-{season_id}

# ---------------------------------------------------------------------------
# J0 — seuils du tableau de §8 et tailles unitaires de §5.2 (D32 (4)), lus par `probe analyze`.
# Noms d'architecture : la spec fixe les valeurs, pas les noms.
# ---------------------------------------------------------------------------
J0_SIMULATED_CADENCES_H = (1, 2, 3, 4, 6)  # D10 : cadences simulées sur les passages horaires de la sonde
# J0-4 go : seuils atteints à 3 h (grille historique de §8, campagne J0 close). Constante historique,
# découplée de COLLECT_INTERVAL_H (D65 (3)). Elle vaut 3 et non 2 : avec 2, go et go sous condition
# (J0_CONDITIONAL_CADENCE_H) se confondraient, `probe analyze` rendrait « go » au lieu du verdict final
# « go sous condition : 2 h » du rapport J0, et la rotation J0-12 serait tranchée par 2 h au lieu de 3 h.
J0_GO_CADENCE_H = 3
J0_CONDITIONAL_CADENCE_H = 2  # J0-4 go sous condition : seuils atteints seulement à 2 h
J0_ACTIONS_MINUTES_GO = round(ACTIONS_MINUTES_WARN_RATIO * ACTIONS_MINUTES_MONTHLY_BUDGET)  # 1 500 (J0-4, J0-8)
J0_API_2XX_RATE_GO = 0.99  # J0-1
J0_API_2XX_RATE_MIN = 0.95  # J0-1 : en dessous, no-go
J0_RANKING_MAX_CALLS = 10  # J0-2 : 1 000 joueurs en ≤ 10 appels
J0_DT_PERCENTILE = 99.9  # J0-6 : p99,9 de |Δt|
J0_DT_P999_GO_MAX_S = DEDUP_TIME_TOLERANCE_S  # J0-6 go : p99,9 ≤ 2 s
J0_DT_P999_MAX_S = 60  # J0-6 go sous condition : p99,9 ≤ 60 s ; au-delà, no-go
J0_DT_PAIR_WINDOW_S = QUASI_DUP_WINDOW_S  # J0-6 : fenêtre d'appariement des deux côtés (120 s)
J0_JOB_P95_GO_MIN = 10  # J0-7 go ; go sous condition jusqu'à RUN_TIMEOUT_MIN (D32)
J0_CRON_P95_GO_MIN = 30  # J0-9 go : p95 ≤ 30 min et 0 créneau manqué
# J0-4 (L41) : un passage d'une série simulée à c h n'est évalué que si le précédent de la série a
# démarré c h plus tôt, à ce retard toléré près (retard de cron acceptable de J0-9) ; sinon il ne sert
# qu'à mettre l'état à jour (passages espacés d'avant le protocole horaire, créneau manqué).
J0_CADENCE_INTERVAL_TOLERANCE_MIN = J0_CRON_P95_GO_MIN
J0_SLOTS_MISSED_RATE_NO_GO = 0.05  # J0-9 : taux de créneaux manqués > 5 % → no-go
J0_ARCHIVE_MB_GO = 5  # J0-11 go ; no-go au-delà de ARCHIVE_DAILY_WARN_MB
J0_COMPLETE_DAYS_MIN = 2  # J0-5 : mesuré sur 2 jours complets
J0_DURATION_PERCENTILES = (50, 95)  # J0-7, J0-9 : p50 / p95
J0_BATTLE_ROW_BYTES = 343  # §5.2 : octets par combat (`battles`, index compris, D14)
J0_RANKING_ROW_BYTES = 80  # §5.2 : `player_rankings`, par ligne (estimation)
J0_OTHER_TABLES_BYTES_PER_DAY = 50_000  # §5.2 : ≈ 0,05 Mo/jour (autres tables)
J0_S_FIXE_BYTES = 20_000_000  # §5.2 : S_fixe ≈ 20 Mo [J0] (schémas Supabase, tables sans purge)
# Grille des passages horaires de la sonde J0 (D10), lue par `probe analyze` et `demo_aggregates` pour
# rejouer la campagne close. Ce n'est plus la ligne `cron:` d'aucun workflow : probe.yml est supprimé (T21).
PROBE_CRON = "17 * * * *"

# ---------------------------------------------------------------------------
# Clés d'architecture (hors spec, pas des valeurs d'équilibrage)
# ---------------------------------------------------------------------------
API_BASE_URL_DEFAULT = "https://proxy.royaleapi.dev/v1"
RANKING_PATH = "/locations/global/pathoflegend/players"  # [J0] chemin exact à confirmer
BATTLELOG_PATH = "/players/{tag}/battlelog"  # tag encodé %23…
CARDS_PATH = "/cards"  # §11.3 : référentiel des cartes (T32)
CARDS_CATALOG_FILE = "data/cards/catalog.json"  # §11.3, relatif à la racine du dépôt

# D45 (3) : cron GitHub de secours de collect.yml, laissé à 6 h (aucune ligne `cron:` modifiée,
# D36). Ses créneaux (00:17, 06:17, 12:17, 18:17) sont 4 des 12 créneaux de COLLECT_CRON à 2 h
# (vérifié par test_config).
COLLECT_BACKUP_CRON = "17 */6 * * *"
J0_RELEASE_TAG = "j0-probe"  # assets : archive brute de chaque passage de sonde
J0_RESULTS_BRANCH = "j0-results"  # fichiers de mesures lisibles sans secret
ARCHIVE_RELEASE_PREFIX = "archive-"  # D9 : archive-AAAA-MM
# ARCHITECTURE §11.1 (D55) : JSON publiés par `tracker.analyze`, lus par le site au build.
DATA_SNAPSHOTS_DIR = "data/snapshots"  # AAAA-MM-JJ.json
DATA_SITE_DIR = "data/site"  # series-<season_id>.json

ENV_API_TOKEN = "CR_API_TOKEN"
ENV_API_BASE_URL = "CR_API_BASE_URL"
ENV_DB_URL = "SUPABASE_DB_URL"


def get_api_base_url() -> str:
    """Base URL de l'API (proxy RoyaleAPI par défaut), surchargeable par l'environnement."""
    return os.environ.get(ENV_API_BASE_URL, "").strip() or API_BASE_URL_DEFAULT


def get_api_token() -> str:
    """Jeton Bearer de l'API. Lève une erreur sans jamais afficher la valeur."""
    token = os.environ.get(ENV_API_TOKEN, "").strip()
    if not token:
        raise RuntimeError(f"variable d'environnement {ENV_API_TOKEN} absente")
    return token


def get_db_url() -> str:
    """Chaîne de connexion Postgres (pooler Supabase). Jamais journalisée."""
    url = os.environ.get(ENV_DB_URL, "").strip()
    if not url:
        raise RuntimeError(f"variable d'environnement {ENV_DB_URL} absente")
    return url


def config_values() -> dict[str, object]:
    """Toutes les constantes en majuscules de ce module (aucun secret n'y figure)."""
    return {
        name: value
        for name, value in sorted(globals().items())
        if name.isupper() and not name.startswith("_")
    }


def config_hash() -> str:
    """Hash stable des valeurs de config, stocké dans `collection_runs.config_hash` (P2)."""
    payload = json.dumps(config_values(), sort_keys=True, separators=(",", ":"), default=list)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Saisons CR (M27, D47) — fonctions pures
# ---------------------------------------------------------------------------


def season_start(d: date) -> datetime:
    """Début de la saison qui commence dans le mois de `d` : premier lundi du mois, à
    SEASON_RESET_HOUR_UTC (08:00) UTC (D49). Un instant de ce lundi avant 08:00 appartient encore à
    la saison précédente : pour la saison qui contient un instant, voir `season_of`."""
    first = date(d.year, d.month, 1)
    monday = first + timedelta(days=(SEASON_START_WEEKDAY - first.weekday()) % 7)
    return datetime(monday.year, monday.month, monday.day, SEASON_RESET_HOUR_UTC, tzinfo=timezone.utc)


def _next_month(d: date) -> date:
    return date(d.year + d.month // 12, d.month % 12 + 1, 1)


def _previous_month(d: date) -> date:
    return date(d.year - (d.month == 1), (d.month - 2) % 12 + 1, 1)


def season_of(t: datetime) -> tuple[datetime, datetime]:
    """Saison CR contenant l'instant `t` (aware) : `[début, début de la suivante)`."""
    t = t.astimezone(timezone.utc)
    start = season_start(t.date())
    if t < start:
        start = season_start(_previous_month(t.date()))
    return start, season_start(_next_month(start.date()))


def season_purge_cutoff(now: datetime) -> datetime:
    """Coupure M27 (D47) : on supprime ce qui est antérieur au résultat. Début de la saison en cours
    si elle a au moins SEASON_PURGE_GRACE_DAYS jours, sinon début de la saison précédente."""
    start, _ = season_of(now)
    if now >= start + timedelta(days=SEASON_PURGE_GRACE_DAYS):
        return start
    return season_of(start - timedelta(microseconds=1))[0]
