"""Configuration unique du tracker (D12).

Toutes les valeurs chiffrées de la spécification (`docs/GDD.md`, spec v2.0) sont ici,
sous le nom de clé exact de la spec. Les valeurs marquées [J0] sont à confirmer par
la sonde ; les valeurs [PROV] (D44) sont provisoires, à confirmer en revue J0.
Les valeurs dérivées de la cadence (spec §4.7) sont **calculées** depuis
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

# M3 — Calendrier. Cadence [PROV] (D44) ; tout le reste du bloc en dérive (§4.7).
# COLLECT_CRON est la grille de référence des créneaux (scheduled_at, M22). Ce n'est pas la
# ligne `cron:` de collect.yml : le cron GitHub de secours reste à 6 h (D45 (3), D36), voir
# COLLECT_BACKUP_CRON.
COLLECT_INTERVAL_H = 3  # [PROV]
COLLECT_CRON = f"17 */{COLLECT_INTERVAL_H} * * *"  # [PROV] = "17 */3 * * *"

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
COLLECT_SLOTS_PER_DAY = 24 // COLLECT_INTERVAL_H  # 8
# Nom d'architecture (D45 (1), question 8 de la spec) : créneaux manqués tolérés par jour valide.
COLLECT_SLOTS_MISSED_TOLERATED = 1
COLLECT_RUNS_PER_DAY_MIN = COLLECT_SLOTS_PER_DAY - COLLECT_SLOTS_MISSED_TOLERATED  # 7 (§4.7 strict : 8)
COLLECT_SLOT_TOLERANCE_MIN = COLLECT_INTERVAL_H * 60 // 3  # 60
# Un créneau manqué toléré ouvre un écart de 2 I + retard : (1 + tolérés) × I + tolérance.
# Avec 0 toléré, c'est la formule stricte de §4.7 (I + tolérance = 4 h).
COLLECT_MAX_GAP_H = (
    (1 + COLLECT_SLOTS_MISSED_TOLERATED) * COLLECT_INTERVAL_H + COLLECT_SLOT_TOLERANCE_MIN / 60
)  # 7 h (§4.7 strict : 4 h)
CRON_DELAY_WARN_MIN = COLLECT_SLOT_TOLERANCE_MIN // 2  # 30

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

# M27 — Conservation en base (D31, D44, D45 (4), D46)
RETENTION_DAYS = 35  # [PROV] D46 : une saison CR (≈ 1 mois) + marge pour l'archivage de fin de saison
RETENTION_TARGET_RATIO = 0.60  # §5.2 : R_max = ⌊(ratio × quota − S_fixe) / S_jour⌋

# ---------------------------------------------------------------------------
# Clés d'architecture (hors spec, pas des valeurs d'équilibrage)
# ---------------------------------------------------------------------------
API_BASE_URL_DEFAULT = "https://proxy.royaleapi.dev/v1"
RANKING_PATH = "/locations/global/pathoflegend/players"  # [J0] chemin exact à confirmer
BATTLELOG_PATH = "/players/{tag}/battlelog"  # tag encodé %23…

# D45 (3) : cron GitHub de secours de collect.yml, laissé à 6 h (aucune ligne `cron:` modifiée,
# D36). Ses créneaux sont un sous-ensemble de ceux de COLLECT_CRON (vérifié par test_config).
COLLECT_BACKUP_CRON = "17 */6 * * *"
PROBE_CRON = "17 * * * *"  # D10 : sonde horaire 48 h, retirée en fin de J0
J0_RELEASE_TAG = "j0-probe"  # assets : archive brute de chaque passage de sonde
J0_RESULTS_BRANCH = "j0-results"  # fichiers de mesures lisibles sans secret
ARCHIVE_RELEASE_PREFIX = "archive-"  # D9 : archive-AAAA-MM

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
