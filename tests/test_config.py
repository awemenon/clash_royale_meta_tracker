"""Les valeurs de départ de la spec v1.2 sont présentes sous leur nom exact (D12)."""

from pathlib import Path

from tracker import config

SPEC_V1_2 = {
    "DAY_BOUNDARY_TZ": "UTC",
    "RANKING_TARGET_SIZE": 1000, "RANKING_PAGE_SIZE": 1000, "RANKING_MIN_SIZE": 900,
    "SEGMENT_BOUNDS": (100, 500, 1000),
    "COLLECT_CRON": "17 */6 * * *", "COLLECT_INTERVAL_H": 6, "COLLECT_RUNS_PER_DAY_MIN": 4,
    "MAX_CONCURRENCY": 8, "MAX_REQUESTS_PER_SECOND": 10, "REQUEST_TIMEOUT_S": 10,
    "RETRY_MAX_ATTEMPTS": 4, "RETRY_BACKOFF_BASE_S": 2, "RETRY_BACKOFF_MAX_S": 30,
    "RETRY_JITTER": 0.2, "RATE_LIMIT_COOLDOWN_S": 10, "ABORT_ERROR_RATE": 0.5, "ABORT_MIN_CALLS": 50,
    "PER_PLAYER_DAILY_CAP": 10, "PER_PLAYER_DAILY_CAP_ENABLED": True,
    "RETAINED_BATTLE_TYPES": ("pathOfLegend",), "DECK_SIZE": 8, "TAG_PREFIX": "#",
    "BATTLE_ID_VERSION": 1, "BATTLE_ID_BYTES": 8,
    "DEDUP_TIME_TOLERANCE_S": 0, "QUASI_DUP_WINDOW_S": 120,
    "DECK_HASH_BYTES": 8, "DECK_HASH_INCLUDES_VARIANTS": False,
    "MAX_CARD_LEVEL": 16, "LEVEL_BITS": 5, "VARIANT_BITS": 2,
    "ARCHIVE_FORMAT": "jsonl.gz", "ARCHIVE_DAILY_WARN_MB": 10,
    "COVERAGE_MIN": 0.90, "COVERAGE_TARGET": 0.98,
    "API_ERROR_RATE_WARN": 0.02, "API_ERROR_RATE_MAX": 0.10, "HTTP_429_RATE_WARN": 0.01,
    "BATTLELOG_CAPACITY": 30, "GAP_PLAYER_RATE_MAX": 0.05, "MISSED_BATTLE_RATE_MAX": 0.03,
    "RUN_TIMEOUT_MIN": 30,
    "CRON_DELAY_WARN_MIN": 60, "COLLECT_SLOT_TOLERANCE_MIN": 120, "COLLECT_MAX_GAP_H": 8,
    "RUN_DURATION_WARN_MIN": 15, "ACTIONS_MINUTES_MONTHLY_BUDGET": 2000, "ACTIONS_MINUTES_WARN_RATIO": 0.75,
    "DB_QUOTA_BYTES": 500_000_000, "DB_SIZE_WARN_RATIO": 0.70, "DB_SIZE_FAIL_RATIO": 0.90,
    "DB_DAYS_TO_WARN_MIN": 30,
    # M23, M25 : « 7 jours glissants × 30/7 » (D26 (5))
    "ROLLING_DAYS": 7, "DAYS_PER_MONTH": 30,
}

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"


def test_spec_values():
    values = config.config_values()
    for key, expected in SPEC_V1_2.items():
        assert values.get(key) == expected, key


def test_config_hash_is_stable():
    assert config.config_hash() == config.config_hash()
    assert len(config.config_hash()) == 16


def test_spec_keys_enter_config_hash(monkeypatch):
    """D20 : une clé de spec (ici DECK_HASH_BYTES) fait partie du hash stocké par passage (P2)."""
    before = config.config_hash()
    monkeypatch.setattr(config, "DECK_HASH_BYTES", 4)
    assert "DECK_HASH_BYTES" in config.config_values()
    assert config.config_hash() != before


def test_rolling_window_enters_config_hash(monkeypatch):
    """D26 (5) : la fenêtre glissante de M23/M25 fait partie du hash stocké par passage (P2)."""
    for key, value in (("ROLLING_DAYS", 14), ("DAYS_PER_MONTH", 31)):
        before = config.config_hash()
        assert key in config.config_values()
        monkeypatch.setattr(config, key, value)
        assert config.config_hash() != before
        monkeypatch.undo()


def test_quality_reads_rolling_window_from_config():
    """D26 (5) : quality.py ne garde pas de copie locale de la fenêtre glissante."""
    from tracker import quality

    assert not hasattr(quality, "ROLLING_DAYS") and not hasattr(quality, "DAYS_PER_MONTH")


def test_no_secret_in_config(monkeypatch):
    monkeypatch.setenv(config.ENV_API_TOKEN, "secret-token-value")
    monkeypatch.setenv(config.ENV_DB_URL, "postgresql://u:pw@host/db")
    dumped = repr(config.config_values())
    assert "secret-token-value" not in dumped and "pw@host" not in dumped


def test_api_base_url_override(monkeypatch):
    monkeypatch.delenv(config.ENV_API_BASE_URL, raising=False)
    assert config.get_api_base_url() == "https://proxy.royaleapi.dev/v1"
    monkeypatch.setenv(config.ENV_API_BASE_URL, "https://api.clashroyale.com/v1")
    assert config.get_api_base_url() == "https://api.clashroyale.com/v1"


def test_workflow_crons_match_config():
    """Le YAML ne peut pas lire la config Python : on vérifie la cohérence ici (M3, D10)."""
    assert f'cron: "{config.COLLECT_CRON}"' in (WORKFLOWS / "collect.yml").read_text()
    assert f'cron: "{config.PROBE_CRON}"' in (WORKFLOWS / "probe.yml").read_text()


def _last_step(workflow: str) -> str:
    text = (WORKFLOWS / workflow).read_text()
    return text[text.rindex("      - name:"):]


def test_collect_last_step_finalizes_job():
    """D20 : l'étape finale `if: always()` remplit `collection_runs.job_finished_at`."""
    last = _last_step("collect.yml")
    assert "if: always()" in last
    assert "python -m tracker.collect" in last and "--finalize-job" in last


def test_probe_job_json_has_job_start_and_end():
    """D20, M23 (J0) : job.json est écrit à la dernière étape, avec le début et la fin du job."""
    last = _last_step("probe.yml")
    assert "job.json" in last and "if: always()" in last
    assert '"job_started_at"' in last and '"job_finished_at"' in last
    assert "$JOB_STARTED_AT" in last and "$(date -u" in last


def _job_timeouts(workflow: str) -> dict[str, int]:
    """`timeout-minutes` de chaque job (lecture texte : pas de dépendance YAML)."""
    import re

    text = (WORKFLOWS / workflow).read_text()
    jobs = text[text.index("\njobs:\n"):]
    timeouts: dict[str, int] = {}
    job = None
    for line in jobs.splitlines():
        if m := re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line):
            job = m.group(1)
        elif m := re.match(r"^    timeout-minutes:\s*(\d+)", line):
            timeouts[job] = int(m.group(1))
    return timeouts


def test_job_timeouts_exceed_run_timeout():
    """D29 (1) : le délai du script (RUN_TIMEOUT_MIN) se déclenche avant celui de GitHub,
    pour que le passage laisse une trace (summary.json en J0, ligne collection_runs au MVP)."""
    for workflow, expected_jobs in (("probe.yml", {"probe"}), ("collect.yml", {"collect"})):
        timeouts = _job_timeouts(workflow)
        assert set(timeouts) == expected_jobs, (workflow, timeouts)
        for job, minutes in timeouts.items():
            assert minutes > config.RUN_TIMEOUT_MIN, (workflow, job, minutes)


def test_collect_workflow_d34_d38():
    """D34 : plus de GH_EVENT_SCHEDULE ; secours d'upload conditionné sur l'issue de l'étape
    d'upload. D38 : un workflow_dispatch avec trigger=schedule (cron-job.org) compte comme
    passage planifié et obéit à COLLECT_ENABLED comme le cron."""
    text = (WORKFLOWS / "collect.yml").read_text()
    assert "GH_EVENT_SCHEDULE" not in text
    upload = text[text.index("- name: Archive → release mensuelle"):]
    assert upload.splitlines()[1].strip() == "id: upload"
    fallback = text[text.index("- name: Secours si l'upload a échoué"):]
    assert "steps.upload.outcome == 'failure'" in fallback.splitlines()[1]
    assert "options: [manual, schedule]" in text and "default: manual" in text
    assert "inputs.trigger == 'schedule'" in text  # TRIGGER
    assert "inputs.trigger != 'schedule'" in text  # garde COLLECT_ENABLED


def test_workflow_action_versions():
    """Versions majeures des actions officielles, identiques dans les trois workflows."""
    for workflow in ("ci.yml", "probe.yml", "collect.yml"):
        text = (WORKFLOWS / workflow).read_text()
        assert "actions/checkout@v7" in text and "actions/setup-python@v7" in text, workflow
        assert "actions/checkout@v4" not in text and "actions/setup-python@v5" not in text, workflow
