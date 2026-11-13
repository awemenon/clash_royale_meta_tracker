"""Configuration unique du tracker (D12).

Toutes les valeurs chiffrées de la spécification (`docs/GDD.md`, spec v1.2) sont ici,
sous le nom de clé exact de la spec. Les valeurs marquées [J0] sont des valeurs
de départ, à confirmer par la sonde puis reprises en spec v2.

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

# M3 — Calendrier
COLLECT_CRON = "17 */6 * * *"
COLLECT_INTERVAL_H = 6
COLLECT_RUNS_PER_DAY_MIN = 4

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
DEDUP_TIME_TOLERANCE_S = 0  # [J0]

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

CRON_DELAY_WARN_MIN = 60
COLLECT_SLOT_TOLERANCE_MIN = 120
COLLECT_MAX_GAP_H = 8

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

# ---------------------------------------------------------------------------
# Clés d'architecture (hors spec, pas des valeurs d'équilibrage)
# ---------------------------------------------------------------------------
API_BASE_URL_DEFAULT = "https://proxy.royaleapi.dev/v1"
RANKING_PATH = "/locations/global/pathoflegend/players"  # [J0] chemin exact à confirmer
BATTLELOG_PATH = "/players/{tag}/battlelog"  # tag encodé %23…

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
