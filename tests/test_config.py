"""Les valeurs de la spec sont présentes sous leur nom exact (D12) ; les valeurs dérivées de la
cadence suivent les formules de §4.7 (avec le jour valide assoupli de D45 (1)). Cadence 2 h et grâce
de purge 3 j : revue J0 (D62)."""

import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from tracker import config, quality

SPEC_V2_0 = {
    "DAY_BOUNDARY_TZ": "UTC",
    "RANKING_TARGET_SIZE": 1000, "RANKING_PAGE_SIZE": 1000, "RANKING_MIN_SIZE": 900,
    "SEGMENT_BOUNDS": (100, 500, 1000),
    # M3, §4.7 (D62 : 2 h) ; COLLECT_RUNS_PER_DAY_MIN et COLLECT_MAX_GAP_H : D45 (1)
    "COLLECT_CRON": "17 */2 * * *", "COLLECT_INTERVAL_H": 2, "COLLECT_RUNS_PER_DAY_MIN": 11,
    "MAX_CONCURRENCY": 8, "MAX_REQUESTS_PER_SECOND": 10, "REQUEST_TIMEOUT_S": 10,
    "RETRY_MAX_ATTEMPTS": 4, "RETRY_BACKOFF_BASE_S": 2, "RETRY_BACKOFF_MAX_S": 30,
    "RETRY_JITTER": 0.2, "RATE_LIMIT_COOLDOWN_S": 10, "ABORT_ERROR_RATE": 0.5, "ABORT_MIN_CALLS": 50,
    "PER_PLAYER_DAILY_CAP": 10, "PER_PLAYER_DAILY_CAP_ENABLED": True,
    "RETAINED_BATTLE_TYPES": ("pathOfLegend",), "DECK_SIZE": 8, "TAG_PREFIX": "#",
    "BATTLE_ID_VERSION": 1, "BATTLE_ID_BYTES": 8,
    "DEDUP_TIME_TOLERANCE_S": 2, "QUASI_DUP_WINDOW_S": 120,
    "DECK_HASH_BYTES": 8, "DECK_HASH_INCLUDES_VARIANTS": False,
    "MAX_CARD_LEVEL": 16, "LEVEL_BITS": 5, "VARIANT_BITS": 2,
    "ARCHIVE_FORMAT": "jsonl.gz", "ARCHIVE_DAILY_WARN_MB": 10,
    "COVERAGE_MIN": 0.90, "COVERAGE_TARGET": 0.98,
    "API_ERROR_RATE_WARN": 0.02, "API_ERROR_RATE_MAX": 0.10, "HTTP_429_RATE_WARN": 0.01,
    "BATTLELOG_CAPACITY": 30, "GAP_PLAYER_RATE_MAX": 0.05, "MISSED_BATTLE_RATE_MAX": 0.03,
    "RUN_TIMEOUT_MIN": 30,
    "CRON_DELAY_WARN_MIN": 20, "COLLECT_SLOT_TOLERANCE_MIN": 40, "COLLECT_MAX_GAP_H": 4 + 40 / 60,
    "RUN_DURATION_WARN_MIN": 15, "ACTIONS_MINUTES_MONTHLY_BUDGET": 2000, "ACTIONS_MINUTES_WARN_RATIO": 0.75,
    "DB_QUOTA_BYTES": 500_000_000, "DB_SIZE_WARN_RATIO": 0.70, "DB_SIZE_FAIL_RATIO": 0.90,
    "DB_DAYS_TO_WARN_MIN": 30,
    # M23, M25 : « 7 jours glissants × 30/7 » (D26 (5))
    "ROLLING_DAYS": 7, "DAYS_PER_MONTH": 30,
    # M27 (D44, D45 (6), D47 : purge alignée sur les saisons ; D62 : grâce 3 j)
    "RETENTION_DAYS": 38, "RETENTION_TARGET_RATIO": 0.60,
    # Saisons CR (D47, D49)
    "SEASON_START_WEEKDAY": 0, "SEASON_RESET_HOUR_UTC": 8, "SEASON_MAX_DAYS": 35,
    "SEASON_PURGE_GRACE_DAYS": 3,
}

# Clés d'architecture introduites avec la v2 (hors spec).
ARCHITECTURE_V2 = {
    "COLLECT_SLOTS_PER_DAY": 12,
    "COLLECT_SLOTS_MISSED_TOLERATED": 1,  # D45 (1)
    "COLLECT_BACKUP_CRON": "17 */6 * * *",  # D45 (3), ligne `cron:` de collect.yml inchangée (D36)
}

JOB_TIMEOUT_MIN = 40  # `timeout-minutes` des jobs (M21, D29)
JOB_BILLED_MIN = 3  # ⌈job⌉ de §4.7 (job p95 = 131 s, arrondi à la minute supérieure)
RELEASE_MAX_ASSETS = 1000  # D9, ARCHITECTURE §8.2

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"


def test_spec_values():
    values = config.config_values()
    for key, expected in {**SPEC_V2_0, **ARCHITECTURE_V2}.items():
        assert values.get(key) == expected, key


# --------------------------------------------------------------------------- §4.7 : formules


def test_cadence_formulas():
    """§4.7 : toutes les valeurs dérivées se calculent depuis I = COLLECT_INTERVAL_H."""
    i = config.COLLECT_INTERVAL_H
    assert 24 % i == 0  # grille régulière, identique chaque jour
    assert config.COLLECT_CRON == f"17 */{i} * * *"
    assert config.COLLECT_SLOTS_PER_DAY == 24 // i
    assert config.COLLECT_SLOT_TOLERANCE_MIN == i * 60 / 3
    assert config.CRON_DELAY_WARN_MIN == config.COLLECT_SLOT_TOLERANCE_MIN / 2


def test_valid_day_rule_d45():
    """D45 (1) à 2 h (D62) : 11 passages `ok` sur 12 et aucun écart > 4 h 40. Avec 0 créneau toléré,
    on retrouve la lecture stricte de §4.7 (24 / I passages, écart max I + tolérance = 2 h 40)."""
    i, tol_h = config.COLLECT_INTERVAL_H, config.COLLECT_SLOT_TOLERANCE_MIN / 60
    n = config.COLLECT_SLOTS_MISSED_TOLERATED
    assert config.COLLECT_RUNS_PER_DAY_MIN == 24 // i - n == 11
    assert config.COLLECT_MAX_GAP_H == (1 + n) * i + tol_h
    assert config.COLLECT_MAX_GAP_H * 60 == pytest.approx(280)  # 4 h 40
    strict_gap = i + tol_h
    assert config.COLLECT_RUNS_PER_DAY_MIN + n == 12
    assert strict_gap * 60 == pytest.approx(160)  # 2 h 40
    # un créneau manqué (écart 2 I, plus le retard toléré) ne crée pas d'écart ; deux, oui
    assert 2 * i + tol_h <= config.COLLECT_MAX_GAP_H < 3 * i


def test_cadence_formulas_hold_for_other_intervals():
    """Les formules restent cohérentes pour une autre cadence (3, 4 ou 6 h) : seule la ligne
    COLLECT_INTERVAL_H change, le module est réévalué à part (le vrai `config` est intact)."""
    line = "COLLECT_INTERVAL_H = 2  # D62"
    assert Path(config.__file__).read_text(encoding="utf-8").count(line) == 1
    for interval, expected in ((3, (8, 7, 60, 30)), (4, (6, 5, 80, 40)), (6, (4, 3, 120, 60))):
        source = Path(config.__file__).read_text(encoding="utf-8").replace(
            line, f"COLLECT_INTERVAL_H = {interval}  # D62"
        )
        namespace: dict[str, object] = {"__name__": "config_variant"}
        exec(compile(source, "config_variant", "exec"), namespace)
        got = tuple(namespace[k] for k in ("COLLECT_SLOTS_PER_DAY", "COLLECT_RUNS_PER_DAY_MIN",
                                           "COLLECT_SLOT_TOLERANCE_MIN", "CRON_DELAY_WARN_MIN"))
        assert got == expected, interval
        assert namespace["COLLECT_CRON"] == f"17 */{interval} * * *"
        assert namespace["COLLECT_MAX_GAP_H"] == pytest.approx(2 * interval + expected[2] / 60)
    assert config.COLLECT_INTERVAL_H == 2


def test_quality_runs_expected_matches_slots():
    """M26 `runs_expected` = nombre de créneaux de COLLECT_CRON dans un jour = 24 / I."""
    from datetime import date

    day = date(2026, 11, 10)
    assert quality.runs_expected() == len(quality.cron_slots(day)) == config.COLLECT_SLOTS_PER_DAY


JOB_SKIPPED_BILLED_MIN = 1  # §4.7 : un job arrêté à l'étape 0 (créneau déjà honoré) ≈ 1 min arrondie


def test_actions_minutes_and_archive_assets_budget():
    """§4.7 à 2 h (D62) : 12 × 30 × 3 = 1 080 min Actions/mois sous 1 500 (75 % de 2 000) ; avec le
    cron de secours (4 créneaux/jour, arrêtés à l'étape 0) : 1 200. Pire cas « un second job sur
    chaque créneau, arrêté à l'étape 0 » : 1 440, encore sous 1 500 ; deux jobs **complets** par
    créneau (2 160) dépasseraient le budget de 2 000 : l'étape 0 est indispensable à 2 h.
    372 assets d'archive par mois, sous la limite de 1 000 par release."""
    runs_per_month = config.COLLECT_SLOTS_PER_DAY * config.DAYS_PER_MONTH
    minutes = runs_per_month * JOB_BILLED_MIN
    warn = config.ACTIONS_MINUTES_WARN_RATIO * config.ACTIONS_MINUTES_MONTHLY_BUDGET
    assert minutes == 1080 and minutes <= warn == 1500
    backup_per_day = 24 // int(config.COLLECT_BACKUP_CRON.split()[1].removeprefix("*/"))
    assert backup_per_day == 4
    assert minutes + backup_per_day * config.DAYS_PER_MONTH * JOB_SKIPPED_BILLED_MIN == 1200 <= warn
    assert minutes + runs_per_month * JOB_SKIPPED_BILLED_MIN == 1440 <= warn  # un 2e job par créneau
    assert 2 * minutes > config.ACTIONS_MINUTES_MONTHLY_BUDGET  # deux jobs complets : hors budget
    assets = config.COLLECT_SLOTS_PER_DAY * 31
    assert assets == 372 < RELEASE_MAX_ASSETS


def test_job_timeout_below_interval():
    """M21 : RUN_TIMEOUT_MIN < timeout du job (40) < COLLECT_INTERVAL_H × 60 (120)."""
    assert config.RUN_TIMEOUT_MIN < JOB_TIMEOUT_MIN < config.COLLECT_INTERVAL_H * 60
    assert _job_timeouts("collect.yml") == {"collect": JOB_TIMEOUT_MIN}


def test_backup_cron_slots_are_collect_slots():
    """D45 (3) : chaque créneau du cron de secours (6 h) est aussi un créneau de COLLECT_CRON (2 h) :
    un passage du secours a un `scheduled_at` sur la grille et honore un vrai créneau."""
    from datetime import date

    day = date(2026, 11, 10)
    backup = quality.cron_slots(day, config.COLLECT_BACKUP_CRON)
    assert backup and set(backup) <= set(quality.cron_slots(day))


def test_dedup_candidate_count():
    """M11 : 2 × DEDUP_TIME_TOLERANCE_S + 1 = 5 identifiants candidats par heure distincte, et la
    tolérance reste très en dessous de l'écart entre deux combats d'une même paire (× 30 au moins)."""
    assert 2 * config.DEDUP_TIME_TOLERANCE_S + 1 == 5
    assert config.DEDUP_TIME_TOLERANCE_S * 30 <= 60 < config.QUASI_DUP_WINDOW_S


def test_retention_keys():
    """M27, §5.2 : marge de 10 points sous DB_SIZE_WARN_RATIO ; la borne dérivée (35 + 3 = 38 j, D62)
    couvre au moins la fenêtre glissante et le délai d'avertissement du quota. M41 : la grâce couvre
    le recalcul `D − CARD_STATS_RECOMPUTE_DAYS … D` (2 + 1 = 3 jours)."""
    assert math.isclose(config.DB_SIZE_WARN_RATIO - config.RETENTION_TARGET_RATIO, 0.10)
    assert config.RETENTION_DAYS == config.SEASON_MAX_DAYS + config.SEASON_PURGE_GRACE_DAYS == 38
    assert config.RETENTION_DAYS >= max(config.ROLLING_DAYS, config.DB_DAYS_TO_WARN_MIN)
    assert config.SEASON_PURGE_GRACE_DAYS >= config.CARD_STATS_RECOMPUTE_DAYS + 1
    # le dernier jour d'une saison (jour du reset) est clos et recalculable avant la coupure
    assert config.CARD_DAY_CLOSE_LAG_H < config.SEASON_RESET_HOUR_UTC


def test_freeze_guard_fits_in_grace():
    """§10.9, M41 (garde de gel de M27) : le passage qui permet `D = d_R + CARD_STATS_RECOMPUTE_DAYS`
    démarre `T0` + (n + 1) × 24 − SEASON_RESET_HOUR_UTC + CARD_DAY_CLOSE_LAG_H heures après le reset,
    avant le changement de coupure calendaire (`T0` + SEASON_PURGE_GRACE_DAYS × 24 h) : 66 < 72. Sinon la
    garde différerait la purge à chaque saison."""
    opens = ((config.CARD_STATS_RECOMPUTE_DAYS + 1) * 24 - config.SEASON_RESET_HOUR_UTC
             + config.CARD_DAY_CLOSE_LAG_H)
    assert opens < config.SEASON_PURGE_GRACE_DAYS * 24
    assert (opens, config.SEASON_PURGE_GRACE_DAYS * 24) == (66, 72)


# --------------------------------------------------------------------------- saisons CR (D47, D49)

UTC = timezone.utc


def utc(y, m, d, h=0, mi=0, s=0, us=0):
    return datetime(y, m, d, h, mi, s, us, tzinfo=UTC)


def reset(y, m, d):
    """Reset de saison : 08:00 UTC (D49)."""
    return utc(y, m, d, 8)


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 6, 1), reset(2026, 6, 1)),  # le 1er est un lundi
        (date(2026, 6, 30), reset(2026, 6, 1)),
        (date(2026, 11, 14), reset(2026, 11, 2)),
        (date(2026, 12, 1), reset(2026, 12, 7)),  # le lundi tombe le 7
        (date(2027, 1, 1), reset(2027, 1, 4)),
    ],
)
def test_season_start_is_first_monday_at_0800(day, expected):
    start = config.season_start(day)
    assert start == expected and start.weekday() == 0 and start.hour == 8


def test_season_of_lengths_and_bounds():
    # 35 jours : 2 nov. → 7 déc. 2026 ; 28 jours : 2 févr. → 2 mars 2026
    assert config.season_of(utc(2026, 11, 14, 12)) == (reset(2026, 11, 2), reset(2026, 12, 7))
    assert config.season_of(utc(2026, 2, 15)) == (reset(2026, 2, 2), reset(2026, 3, 2))
    # avant le premier lundi du mois : saison du mois précédent ; début inclus, fin exclue
    assert config.season_of(utc(2026, 12, 3)) == (reset(2026, 11, 2), reset(2026, 12, 7))
    assert config.season_of(reset(2026, 12, 7))[0] == reset(2026, 12, 7)
    lengths = set()
    t = reset(2026, 1, 5)
    for _ in range(30):
        start, end = config.season_of(t)
        assert start == t
        lengths.add((end - start).days)
        t = end
    assert lengths == {28, 35} and max(lengths) == config.SEASON_MAX_DAYS


def test_first_monday_before_0800_belongs_to_previous_season():
    """D49 : un combat du premier lundi avant 08:00 UTC est de la saison précédente."""
    assert config.season_of(utc(2026, 12, 7, 0, 0))[0] == reset(2026, 11, 2)
    assert config.season_of(utc(2026, 12, 7, 7, 59, 59))[0] == reset(2026, 11, 2)
    assert config.season_of(utc(2026, 12, 7, 8, 0, 0))[0] == reset(2026, 12, 7)
    # 1er du mois = lundi : avant 08:00, encore la saison du mois précédent (4 mai 2026)
    assert config.season_of(utc(2026, 6, 1, 7, 59))[0] == reset(2026, 5, 4)
    assert config.season_of(utc(2026, 6, 1, 8))[0] == reset(2026, 6, 1)


def test_season_of_across_year_end():
    # 7 déc. 2026 → 4 janv. 2027 (28 j) ; du 1er au 4 janv. 07:59, saison de décembre
    assert config.season_of(utc(2027, 1, 2)) == (reset(2026, 12, 7), reset(2027, 1, 4))
    assert config.season_of(utc(2027, 1, 4, 7, 59))[0] == reset(2026, 12, 7)
    assert config.season_of(reset(2027, 1, 4)) == (reset(2027, 1, 4), reset(2027, 2, 1))


def test_season_purge_cutoff():
    """D47, D62 : saison précédente purgée quand la suivante a 3 jours ; au plus 35 + 3 = 38 j en base."""
    # saison du 2 nov. 08:00 : jusqu'au 5 nov. 08:00 exclu, on garde la saison d'octobre (5 oct.)
    assert config.season_purge_cutoff(utc(2026, 11, 5, 7, 59)) == reset(2026, 10, 5)
    assert config.season_purge_cutoff(utc(2026, 11, 5, 8)) == reset(2026, 11, 2)
    assert config.season_purge_cutoff(utc(2026, 11, 14, 0, 17)) == reset(2026, 11, 2)
    # saison du 7 déc. 2026 : purge de novembre le jeudi 10 déc. à 08:00
    assert config.season_purge_cutoff(utc(2026, 12, 10, 7, 59, 59)) == reset(2026, 11, 2)
    assert config.season_purge_cutoff(utc(2026, 12, 10, 8)) == reset(2026, 12, 7)
    # passage d'année : saison du 4 janv. 2027 08:00, grâce jusqu'au 7 janv. 08:00
    assert config.season_purge_cutoff(utc(2027, 1, 7, 7, 59)) == reset(2026, 12, 7)
    assert config.season_purge_cutoff(utc(2027, 1, 7, 8)) == reset(2027, 1, 4)
    # borne : la donnée la plus ancienne en base n'a jamais plus de RETENTION_DAYS jours
    t = utc(2026, 1, 1)
    while t < utc(2028, 1, 1):
        age = t - config.season_purge_cutoff(t)
        assert age <= timedelta(days=config.RETENTION_DAYS)
        t += timedelta(minutes=17)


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
    """Le YAML ne peut pas lire la config Python : on vérifie la cohérence ici (M3).
    collect.yml porte le cron de secours (D45 (3)), pas la grille COLLECT_CRON ; c'est la seule ligne
    `cron:` du dépôt depuis le retrait de la sonde (T21)."""
    collect = (WORKFLOWS / "collect.yml").read_text()
    assert f'cron: "{config.COLLECT_BACKUP_CRON}"' in collect
    assert collect.count("cron:") == 1
    others = [p.name for p in WORKFLOWS.glob("*.yml") if p.name != "collect.yml" and "cron:" in p.read_text()]
    assert others == []


def test_probe_workflow_removed():
    """T21 (D10, D62) : plus de workflow de sonde ni de variable PROBE_ENABLED ; `probe analyze`
    garde la grille horaire de la campagne close (PROBE_CRON) pour rejouer le rapport J0."""
    assert not (WORKFLOWS / "probe.yml").exists()
    for path in WORKFLOWS.glob("*.yml"):
        text = path.read_text()
        assert "PROBE_ENABLED" not in text and "tracker.probe run" not in text, path.name
    assert config.PROBE_CRON == "17 * * * *"


def _last_step(workflow: str) -> str:
    text = (WORKFLOWS / workflow).read_text()
    return text[text.rindex("      - name:"):]


def test_collect_last_step_finalizes_job():
    """D20 : l'étape finale `if: always()` remplit `collection_runs.job_finished_at`."""
    last = _last_step("collect.yml")
    assert "if: always()" in last
    assert "python -m tracker.collect" in last and "--finalize-job" in last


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
    pour que le passage laisse une trace (ligne collection_runs)."""
    for workflow, expected_jobs in (("collect.yml", {"collect"}),):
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
    """Versions majeures des actions officielles, identiques dans les workflows Python."""
    for workflow in ("ci.yml", "collect.yml", "j0-aggregates.yml", "site-data.yml"):
        text = (WORKFLOWS / workflow).read_text()
        assert "actions/checkout@v7" in text and "actions/setup-python@v7" in text, workflow
        assert "actions/checkout@v4" not in text and "actions/setup-python@v5" not in text, workflow


def _steps(workflow: str) -> list[str]:
    """Blocs d'étapes du workflow (lecture texte : pas de dépendance YAML). Un bloc s'arrête à l'en-tête
    du job suivant (`  nom:` à 2 espaces) : la dernière étape d'un job n'emporte pas le job qui suit."""
    import re

    text = (WORKFLOWS / workflow).read_text()
    parts = text.split("\n      - ")[1:]
    return ["- " + re.split(r"\n(?:\s*\n)*(?:  # [^\n]*\n)*  [A-Za-z0-9_-]+:\s*\n", part)[0] for part in parts]


def test_collect_steps_after_collection_skip_on_honoured_slot():
    """T24, D45 (3) : l'étape de collecte porte `id: collect` ; toutes les étapes suivantes, dont
    `Fin du job`, portent la condition `skipped != 'true'` ; une seule ligne `cron:`, égale à
    COLLECT_BACKUP_CRON (aucune ligne `cron:` modifiée, D36)."""
    steps = _steps("collect.yml")
    index = next(i for i, s in enumerate(steps) if s.startswith("- name: Passage de collecte"))
    assert "id: collect" in steps[index]
    after = steps[index + 1:]
    assert after and after[-1].startswith("- name: Fin du job")
    for step in after:
        condition = next(line for line in step.splitlines() if line.strip().startswith("if:"))
        assert "steps.collect.outputs.skipped != 'true'" in condition, step.splitlines()[0]
    text = (WORKFLOWS / "collect.yml").read_text()
    cron_lines = [line for line in text.splitlines() if "cron:" in line]
    assert len(cron_lines) == 1 and f'cron: "{config.COLLECT_BACKUP_CRON}"' in cron_lines[0]


def test_collect_retention_step_order():
    """T26, ARCHITECTURE §5.2 : `Conservation (M27)` après `Qualité (M26)`, `Fin du job` dernière ;
    l'étape appelle `tracker.retention` avec le couple gh_run_id / gh_run_attempt."""
    names = [step.splitlines()[0].removeprefix("- name: ").strip() for step in _steps("collect.yml")
             if step.startswith("- name:")]
    assert names.index("Conservation (M27)") == names.index("Qualité (M26)") + 1
    assert names[-1] == "Fin du job"
    step = next(s for s in _steps("collect.yml") if s.startswith("- name: Conservation (M27)"))
    assert "if: always() && steps.collect.outputs.skipped != 'true'" in step
    assert "python -m tracker.retention --storage postgres" in step
    assert '--gh-run-id "$GH_RUN_ID" --gh-run-attempt "$GH_RUN_ATTEMPT"' in step


# Spec v2.5 §10 (M28–M34, M38, M41) : clés lues par `tracker.analyze` (T29, T30).
SPEC_V2_5_CARDS = {
    "CARD_STATS_BATTLE_TYPES": ("pathOfLegend",), "CARD_SPLIT_VARIANTS": False,
    "CARD_WINRATE_EXCLUDES_MIRRORS": True, "CARD_WINRATE_EXCLUDES_DRAWS": True,
    "CARD_DAY_CLOSE_LAG_H": 2, "CARD_STATS_RECOMPUTE_DAYS": 2,
    "USAGE_MIN_DECKS": 200, "WINRATE_MIN_GAMES": 100, "WINRATE_CONFIDENT_GAMES": 400,
    # M35–M44, M42, §10.8 (T31)
    "CARD_WINDOWS_DAYS": (3, 7, 14), "WINDOW_MAX_INVALID_DAYS": {1: 0, 3: 0, 7: 1, 14: 2},
    "CI_Z": 1.96, "CARD_WR_REFERENCE": "stratified", "REF_STRATUM_MIN_GAMES": 400,
    "SIGNAL_WINDOWS_DAYS": (3, 7), "SIGNAL_MIN_DECKS": 1000, "SIGNAL_MIN_APPEARANCES": 100,
    "SIGNAL_Z_MIN": 3.0, "SIGNAL_MIN_ABS_DELTA": 0.01, "SIGNAL_MIN_REL_DELTA": 0.20,
    "ANOMALY_MIN_DECKS": 500, "ANOMALY_Z_MIN": 4.0, "ANOMALY_MIN_ABS_DELTA": 0.02,
    "ANOMALY_MIN_REL_DELTA": 0.50, "ANOMALY_NEW_CARD_MIN_APPEARANCES": 30,
    "SITE_STALE_AFTER_H": 30, "SITE_SIGNALS_MAX": 10, "SITE_TOP_CARDS": 10,
    "SITE_DEFAULT_SEGMENT": 1000, "SITE_DEFAULT_WINDOW": 7,
}


def test_card_stats_values():
    values = config.config_values()
    for key, expected in SPEC_V2_5_CARDS.items():
        assert values.get(key) == expected, key
    assert config.CARD_STATS_BATTLE_TYPES == config.RETAINED_BATTLE_TYPES
    assert config.CARD_DAY_CLOSE_LAG_H == config.COLLECT_INTERVAL_H
    assert config.J0_CARD_DAY_CLOSE_LAG_H == 1  # M41 : 1 h en mode J0 (sonde horaire)
    assert (config.DATA_SNAPSHOTS_DIR, config.DATA_SITE_DIR) == ("data/snapshots", "data/site")
    # noms d'architecture (valeurs de la spec) : p0 = usage_7(D − 1) (M40), usage 7 j des séries (S3)
    assert config.ANOMALY_BASELINE_DAYS == 7 and config.SERIES_ROLLING_USAGE_DAYS == 7
    assert set(config.WINDOW_MAX_INVALID_DAYS) == {1, *config.CARD_WINDOWS_DAYS}
    assert config.SITE_DEFAULT_SEGMENT in config.SEGMENT_BOUNDS
    assert config.SITE_DEFAULT_WINDOW in config.CARD_WINDOWS_DAYS


# --------------------------------------------------------------------------- site-data.yml (T35)

SITE_DATA = "site-data.yml"
SITE_DATA_TIMEOUT_MIN = 20  # T35
# secret → étape qui a le droit de le lire (T35 : « chaque secret n'est exposé qu'à son étape »)
SITE_DATA_SECRETS = {
    "CR_API_TOKEN": "Référentiel des cartes (tracker.cards)",
    "SUPABASE_DB_URL": "Agrégats de cartes (tracker.analyze)",
    "VERCEL_DEPLOY_HOOK_URL": "Déploiement Vercel (Deploy Hook)",
}
SITE_DATA_DUE_STEP = "Bilan de saison dû (tracker.season_summary due)"  # T67, §12.6
# secret → toutes les étapes qui le lisent (T67 : `due` lit aussi la base) ; le job `season-summary`
# transmet en plus SUPABASE_DB_URL à season-archive.yml (seul secret transmis).
SITE_DATA_STEP_SECRETS = {
    "CR_API_TOKEN": (SITE_DATA_SECRETS["CR_API_TOKEN"],),
    "SUPABASE_DB_URL": (SITE_DATA_SECRETS["SUPABASE_DB_URL"], SITE_DATA_DUE_STEP),
    "VERCEL_DEPLOY_HOOK_URL": (SITE_DATA_SECRETS["VERCEL_DEPLOY_HOOK_URL"],),
}
SITE_DATA_SUMMARY_JOB = "season-summary"
BOT_NAME = "github-actions[bot]"
BOT_EMAIL = "41898282+github-actions[bot]@users.noreply.github.com"


def _code_lines(workflow: str) -> list[str]:
    """Lignes du workflow sans les commentaires (lignes entières ou fin de ligne ` # …`)."""
    import re

    lines = (WORKFLOWS / workflow).read_text().splitlines()
    return [re.sub(r"\s+# .*$", "", line) for line in lines if not line.lstrip().startswith("#")]


def _named_steps(workflow: str) -> dict[str, str]:
    return {step.splitlines()[0].removeprefix("- name: ").strip(): step
            for step in _steps(workflow) if step.startswith("- name:")}


def _run_script(step: str) -> str:
    """Script d'une étape : `run: <commande>` ou bloc `run: |` (désindenté), sans les commentaires
    YAML qui suivent l'étape."""
    import textwrap

    lines = step.splitlines()
    index = next(i for i, line in enumerate(lines) if line.strip().startswith("run:"))
    inline = lines[index].strip().removeprefix("run:").strip()
    if inline != "|":
        return inline + "\n"
    indent = len(lines[index]) - len(lines[index].lstrip())
    block = []
    for line in lines[index + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        block.append(line)
    return textwrap.dedent("\n".join(block)).strip() + "\n"


def test_site_data_dispatch_only_no_schedule():
    """T35, D36 : `workflow_dispatch` seul (déclenché par cron-job.org, D38), aucune planification
    GitHub, nulle part dans le fichier (commentaires compris pour `cron:`)."""
    import re

    text = (WORKFLOWS / SITE_DATA).read_text()
    assert "cron:" not in text
    assert not re.search(r"^\s*-?\s*schedule\b", text, flags=re.MULTILINE)
    code = "\n".join(_code_lines(SITE_DATA))
    assert "schedule" not in code
    on_block = code[code.index("\non:\n"):code.index("\npermissions:")]
    assert [line.strip() for line in on_block.splitlines() if line.strip()] == ["on:", "workflow_dispatch:"]


def test_site_data_guard_timeout_concurrency_permissions():
    """T35 : garde `vars.SITE_DATA_ENABLED` sur le job `publish`, sans contournement (pas de `||`) ;
    `timeout-minutes: 20` ; concurrence `site-data` sans annulation ; `contents: write` seul. T67 : le job
    `season-summary` (sans timeout propre : celui de season-archive.yml s'applique) dépend de `publish`,
    donc de sa garde, et redit la garde `main`."""
    code = "\n".join(_code_lines(SITE_DATA))
    assert _job_timeouts(SITE_DATA) == {"publish": SITE_DATA_TIMEOUT_MIN}
    guards = [line for line in code.splitlines() if line.startswith("    if:")]
    assert len(guards) == 2
    assert "vars.SITE_DATA_ENABLED == 'true'" in guards[0] and "||" not in guards[0]
    assert "github.ref == 'refs/heads/main'" in guards[1] and "||" not in guards[1]
    assert code.index(f"\n  {SITE_DATA_SUMMARY_JOB}:\n") < code.index(guards[1])
    assert "github.ref == 'refs/heads/main'" in guards[0]  # §11.1 : data/ est commité sur main
    assert code.index("\n  publish:\n") < code.index(guards[0]) < code.index("\n    steps:\n")
    assert "\nconcurrency:\n  group: site-data\n  cancel-in-progress: false\n" in code
    assert "\npermissions:\n  contents: write\n\n" in code
    assert code.count("permissions:") == 1
    assert "actions/checkout@v7" in code and "actions/setup-python@v7" in code


def test_site_data_step_order_and_commands():
    """T35 : cards → analyze (postgres, écrit data/ sous la racine) → commit du bot seulement s'il
    y a un changement → Deploy Hook, seulement après un push."""
    steps = _named_steps(SITE_DATA)
    names = list(steps)
    cards, analyze_, commit, deploy = SITE_DATA_SECRETS["CR_API_TOKEN"], SITE_DATA_SECRETS["SUPABASE_DB_URL"], \
        "Commit de data/", SITE_DATA_SECRETS["VERCEL_DEPLOY_HOOK_URL"]
    assert names.index(cards) < names.index(analyze_) < names.index(commit) < names.index(deploy)
    assert names[-1] == SITE_DATA_DUE_STEP and names[-2] == deploy  # T67 : `due` après la publication
    assert _run_script(steps[cards]).strip() == "python -m tracker.cards"
    script = _run_script(steps[analyze_]).strip()
    assert script == 'python -m tracker.analyze --storage postgres --root . --git-sha "$CODE_SHA"'
    assert names.index("Commit du code (hors data/)") < names.index(analyze_)
    assert "id: commit" in steps[commit]
    commit_script = _run_script(steps[commit])
    assert f'git config user.name "{BOT_NAME}"' in commit_script
    assert f'git config user.email "{BOT_EMAIL}"' in commit_script
    assert "git add data\n" in commit_script
    assert commit_script.index("git diff --cached --quiet") < commit_script.index("git commit")
    assert "if: steps.commit.outputs.pushed == 'true'" in steps[deploy]
    assert 'curl -X POST "$VERCEL_DEPLOY_HOOK_URL"' in _run_script(steps[deploy])
    # aucune étape de publication ne tourne sur un échec précédent : un calcul en échec ne commite ni ne
    # déploie ; seule l'étape `due` (T67), après la publication, porte une fonction d'état et
    # `continue-on-error`
    code = "\n".join(_code_lines(SITE_DATA))
    assert "always()" not in code
    for name, step in _steps_without_comments(SITE_DATA).items():
        if name != SITE_DATA_DUE_STEP:
            assert "continue-on-error" not in step and "cancelled()" not in step, name


def test_site_data_each_secret_only_in_its_step():
    """T35 : chaque secret est lu dans le bloc `env:` de ses seules étapes (T67 : `SUPABASE_DB_URL` dans
    `analyze` et `due`) ; aucun secret au niveau du job ou du workflow, ni dans une commande (`run:`), ni
    dans une autre étape ; le job `season-summary` ne transmet que `SUPABASE_DB_URL` (jamais
    `secrets: inherit`)."""
    import re

    code_lines = _code_lines(SITE_DATA)
    code = "\n".join(code_lines)
    expected = sorted([s for s, owners in SITE_DATA_STEP_SECRETS.items() for _ in owners] + ["SUPABASE_DB_URL"])
    assert sorted(re.findall(r"secrets\.([A-Za-z0-9_]+)", code)) == expected
    assert "github.token" not in code and "GITHUB_TOKEN" not in code and "toJSON(secrets" not in code
    assert "secrets: inherit" not in code
    # pas de bloc `env:` au niveau du workflow (0 espace) ni du job (4 espaces)
    assert not [line for line in code_lines if re.match(r"^( {0}| {4})env:", line)]
    steps = _named_steps(SITE_DATA)
    for secret, owners in SITE_DATA_STEP_SECRETS.items():
        for name, step in _steps_without_comments(SITE_DATA).items():
            if name in owners:
                assert f"          {secret}: ${{{{ secrets.{secret} }}}}" in step.splitlines(), (secret, name)
            else:
                assert secret not in step, (secret, name)
        assert all(owner in steps for owner in owners)
    job = code[code.index(f"\n  {SITE_DATA_SUMMARY_JOB}:\n"):]
    assert "\n    secrets:\n      SUPABASE_DB_URL: ${{ secrets.SUPABASE_DB_URL }}\n" in job + "\n"
    assert re.findall(r"secrets\.([A-Za-z0-9_]+)", job) == ["SUPABASE_DB_URL"]


def _steps_without_comments(workflow: str) -> dict[str, str]:
    """Étapes (nommées ou `uses:`) sans les lignes de commentaire, indexées par leur première ligne."""
    out = {}
    for step in _steps(workflow):
        lines = [line for line in step.splitlines() if not line.lstrip().startswith("#")]
        out[lines[0].removeprefix("- name: ").strip()] = "\n".join(lines)
    return out


def test_site_data_no_secret_in_logs():
    """Aucune commande n'affiche un secret : pas de trace shell, pas de curl bavard, pas d'`echo`
    d'une variable secrète ; la réponse du Deploy Hook n'est pas journalisée ; aucune expression
    `${{ … }}` n'est interpolée dans un script."""
    import re

    for name, step in _named_steps(SITE_DATA).items():
        script = _run_script(step)
        assert "${{" not in script, name
        assert "set -x" not in script and "xtrace" not in script and "printenv" not in script, name
        assert not re.search(r"^\s*env\s*$", script, flags=re.MULTILINE), name
        for line in script.splitlines():
            if re.match(r"\s*(echo|printf)\b", line):
                for secret in SITE_DATA_SECRETS:
                    assert f"${secret}" not in line and f"${{{secret}" not in line, (name, line)
    deploy = _run_script(_named_steps(SITE_DATA)[SITE_DATA_SECRETS["VERCEL_DEPLOY_HOOK_URL"]])
    assert "--output /dev/null" in deploy and "--silent" in deploy and "--fail" in deploy
    assert not re.search(r"(^|\s)(-v|--verbose|--trace\S*)(\s|$)", deploy)


def _git(cwd, *args, env):
    import subprocess

    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout


def test_site_data_commit_script_is_idempotent(tmp_path):
    """T35 : le script de l'étape `Commit de data/`, lancé tel quel dans un dépôt jetable, pousse un
    commit du bot quand data/ change, et **aucun** à la 2e exécution ; le commit de données ne
    change pas le `CODE_SHA` passé à `tracker.analyze` (sinon `git_sha` ferait réécrire le snapshot)."""
    import os
    import shutil
    import subprocess

    if not (shutil.which("git") and shutil.which("bash")):
        pytest.skip("git et bash requis")
    steps = _named_steps(SITE_DATA)
    commit_script = _run_script(steps["Commit de data/"])
    sha_script = _run_script(steps["Commit du code (hors data/)"])
    home = tmp_path / "home"
    home.mkdir()
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "GIT_CONFIG_GLOBAL": os.devnull,
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
    author = {"GIT_AUTHOR_NAME": "dev", "GIT_AUTHOR_EMAIL": "dev@example.invalid",
              "GIT_COMMITTER_NAME": "dev", "GIT_COMMITTER_EMAIL": "dev@example.invalid"}
    remote, repo = tmp_path / "remote.git", tmp_path / "repo"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote), env=env)
    _git(tmp_path, "init", "-q", "-b", "main", str(repo), env=env)
    (repo / "tracker.txt").write_text("code\n")
    _git(repo, "add", ".", env=env)
    _git(repo, "commit", "-q", "-m", "code", env={**env, **author})
    _git(repo, "remote", "add", "origin", str(remote), env=env)
    _git(repo, "push", "-q", "origin", "main", env=env)
    code_sha = _git(repo, "rev-parse", "HEAD", env=env).strip()

    def run(script: str) -> dict[str, str]:
        """Lance un script d'étape comme le runner (`bash -e`) ; rend GITHUB_OUTPUT et GITHUB_ENV."""
        files = {"GITHUB_OUTPUT": tmp_path / "output", "GITHUB_ENV": tmp_path / "env"}
        for path in files.values():
            path.write_text("")
        step_env = {**env, **{k: str(v) for k, v in files.items()}, "GITHUB_REF_NAME": "main",
                    "GITHUB_RUN_ID": "42", "GITHUB_SHA": _git(repo, "rev-parse", "HEAD", env=env).strip()}
        subprocess.run(["bash", "-e", "-o", "pipefail", "-c", script], cwd=repo, env=step_env, check=True,
                       capture_output=True, text=True)
        return dict(line.split("=", 1) for path in files.values() for line in path.read_text().splitlines())

    def remote_log() -> list[str]:
        return _git(remote, "log", "--format=%an <%ae>|%s", "main", env=env).splitlines()

    # aucun dossier data/ (aucun jour clos, catalogue absent) : rien à commiter, pas d'erreur
    assert run(commit_script) == {} and len(remote_log()) == 1
    assert run(sha_script) == {"CODE_SHA": code_sha}

    # 1re exécution : data/ change → un commit du bot, poussé
    (repo / "data" / "snapshots").mkdir(parents=True)
    (repo / "data" / "snapshots" / "2026-11-15.json").write_text("{}\n")
    assert run(commit_script) == {"pushed": "true"}
    log = remote_log()
    assert len(log) == 2 and log[0] == f"{BOT_NAME} <{BOT_EMAIL}>|data: publication quotidienne (run 42)"
    assert _git(remote, "show", "--stat", "--format=", "main", env=env).split()[0] == "data/snapshots/2026-11-15.json"

    # 2e exécution immédiate : mêmes fichiers → aucun commit, pas de déploiement (pushed absent)
    assert run(commit_script) == {} and remote_log() == log
    # GITHUB_SHA est maintenant le commit de données, mais le commit du code n'a pas bougé
    assert _git(repo, "rev-parse", "HEAD", env=env).strip() != code_sha
    assert run(sha_script) == {"CODE_SHA": code_sha}

    # un fichier hors data/ n'est jamais embarqué dans le commit de données
    (repo / "out.txt").write_text("x\n")
    assert run(commit_script) == {} and remote_log() == log


def test_site_data_second_run_writes_nothing(tmp_path):
    """T35 : 2e exécution immédiate de `tracker.analyze` (autre `computed_at`, même commit du code) :
    aucun fichier réécrit, donc rien à commiter. Un autre `git_sha` (nouveau code) réécrit le snapshot."""
    from dataclasses import replace

    from tracker import analyze
    from tracker.models import RunMetrics, RunStatus
    from tracker.storage.files import FileStorage

    store = FileStorage(tmp_path / "db")
    m = RunMetrics(started_at=utc(2026, 11, 16, 3, 17), trigger="schedule")
    store.finish_run(replace(m, run_id=store.begin_run(m), status=RunStatus.OK))
    root = tmp_path / "repo"
    first = analyze.run_collect(store, utc(2026, 11, 16, 3, 50), root, "code-sha")
    assert first["reference_day"] == "2026-11-15" and first["written"]
    before = {p: p.read_bytes() for p in root.rglob("*.json")}
    again = analyze.run_collect(store, utc(2026, 11, 16, 3, 55), root, "code-sha")
    assert again["written"] == [] and {p: p.read_bytes() for p in root.rglob("*.json")} == before
    changed = analyze.run_collect(store, utc(2026, 11, 16, 3, 58), root, "autre-sha")
    assert [Path(p).name for p in changed["written"]] == ["2026-11-15.json"]


def _site_data_job(name: str) -> str:
    """Bloc d'un job de site-data.yml sans commentaires (de son en-tête au job suivant ou à la fin)."""
    import re

    code = "\n".join(_code_lines(SITE_DATA)) + "\n"
    start = code.index(f"\n  {name}:\n") + 1
    m = re.search(r"\n  [A-Za-z0-9_-]+:\n", code[start + 1:])
    return code[start:start + 1 + m.start() + 1] if m else code[start:]


def test_site_data_season_summary_job_t67():
    """T67, §12.6 : job `season-summary` après `publish` (`needs`), lancé seulement si l'étape `due` a
    donné une saison, qui appelle season-archive.yml avec `dry_run: false`, `called: true` et la saison
    lue dans la sortie de `publish`. Entrées conformes au `workflow_call` du workflow appelé."""
    job = _site_data_job(SITE_DATA_SUMMARY_JOB)
    assert job.splitlines() == [
        f"  {SITE_DATA_SUMMARY_JOB}:",
        "    needs: publish",
        "    if: ${{ !cancelled() && github.ref == 'refs/heads/main' "
        "&& needs.publish.outputs.season_summary_due != '' }}",
        "    uses: ./.github/workflows/season-archive.yml",
        "    with:",
        "      season_id: ${{ needs.publish.outputs.season_summary_due }}",
        "      dry_run: false",
        "      called: true",
        "    secrets:",
        "      SUPABASE_DB_URL: ${{ secrets.SUPABASE_DB_URL }}",
    ]
    called = _workflow_on_block(SEASON_ARCHIVE)
    called = called[called.index("  workflow_call:\n"):]
    for name in ("season_id", "dry_run", "called"):
        assert f"\n      {name}:\n" in called, name
    assert "\n      SUPABASE_DB_URL:\n        required: true" in called
    publish = _site_data_job("publish")
    assert "\n    outputs:\n      season_summary_due: ${{ steps.due.outputs.season }}\n" in publish
    # le job de bilan n'est dans les `needs` de personne : rien n'attend son résultat
    code = "\n".join(_code_lines(SITE_DATA))
    assert code.count("needs:") == 1 and "needs: publish" in job


def test_site_data_publication_independent_of_season_summary_t67():
    """T67 : un échec du bilan n'empêche jamais la publication du jour. L'étape `due` est la dernière de
    `publish`, après le commit et le Deploy Hook, en `continue-on-error`, et seulement si l'analyse a réussi ;
    le commit et le déploiement ne lisent rien de `due` ; le bilan tourne dans un autre job (needs: publish)."""
    steps = _steps_without_comments(SITE_DATA)
    names = list(steps)
    due = steps[SITE_DATA_DUE_STEP]
    assert names.index(SITE_DATA_DUE_STEP) > names.index("Commit de data/")
    assert names.index(SITE_DATA_DUE_STEP) > names.index(SITE_DATA_SECRETS["VERCEL_DEPLOY_HOOK_URL"])
    lines = due.splitlines()
    assert "        id: due" in lines and "        continue-on-error: true" in lines
    assert "        if: ${{ !cancelled() && steps.analyze.outcome == 'success' }}" in lines
    assert "        id: analyze" in steps[SITE_DATA_SECRETS["SUPABASE_DB_URL"]].splitlines()
    for name in names[:-1]:
        assert "steps.due" not in steps[name], name
    script = _run_script(_named_steps(SITE_DATA)[SITE_DATA_DUE_STEP])
    assert "python -m tracker.season_summary due --storage postgres" in script
    assert "git " not in script and "curl" not in script


_PYTHON_STUB = """#!/usr/bin/env bash
# Faux `python` : imprime $STUB_OUT et sort avec $STUB_CODE ; arguments journalisés.
printf '%s\\n' "$*" >> "$STUB_LOG"
printf '%b' "$STUB_OUT"
exit "${STUB_CODE:-0}"
"""


def _run_site_data_due(tmp_path, out: str, code: int = 0):
    """Script de l'étape `due` tel quel (bash -e -o pipefail comme le runner), avec un faux `python`."""
    import os
    import shutil
    import subprocess

    if not all(shutil.which(t) for t in ("bash", "sed", "tee", "head")):
        pytest.skip("bash, sed, tee et head requis")
    tmp_path.mkdir(parents=True, exist_ok=True)
    stub = tmp_path / "stub"
    stub.mkdir(exist_ok=True)
    (stub / "python").write_text(_PYTHON_STUB)
    (stub / "python").chmod(0o755)
    runner = tmp_path / "runner"
    runner.mkdir(exist_ok=True)
    output, summary, log = tmp_path / "github_output", tmp_path / "summary.md", tmp_path / "python.log"
    for f in (output, summary, log):
        f.write_text("")
    env = {"PATH": os.pathsep.join([str(stub), os.environ["PATH"]]), "RUNNER_TEMP": str(runner),
           "GITHUB_OUTPUT": str(output), "GITHUB_STEP_SUMMARY": str(summary), "STUB_LOG": str(log),
           "STUB_OUT": out, "STUB_CODE": str(code), "SUPABASE_DB_URL": "postgresql://secret@host/db"}
    script = _run_script(_named_steps(SITE_DATA)[SITE_DATA_DUE_STEP])
    result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", script], cwd=tmp_path, env=env,
                            capture_output=True, text=True)
    return result.returncode, output.read_text(), summary.read_text(), log.read_text(), result.stdout + result.stderr


def test_site_data_due_step_script(tmp_path):
    """T67 : la sortie `season` ne reçoit qu'une ligne `season=AAAA-MM` validée ; rien si rien n'est dû ou si
    la sortie est mal formée ; un échec de `due` fait échouer l'étape (code non nul, aucune sortie : pas de
    bilan) ; le secret n'est jamais affiché."""
    code, output, summary, log, out = _run_site_data_due(tmp_path / "a", "season=2026-12\n")
    assert code == 0 and output == "season=2026-12\n" and "2026-12" in summary
    assert log.strip() == "-m tracker.season_summary due --storage postgres"
    code, output, summary, _, out = _run_site_data_due(tmp_path / "b", "")
    assert code == 0 and output == "" and summary == "" and "aucun bilan" in out
    for bad in ("season=2026-12\\nDRY_RUN=true\\n", "season=2026-1\\n", "season=2026-12; rm -rf /\\n",
                "x season=2026-12\\n"):
        code, output, _, _, _ = _run_site_data_due(tmp_path / f"c{abs(hash(bad))}", bad)
        if bad.startswith("season=2026-12\\n"):
            assert code == 0 and output == "season=2026-12\n", bad  # seule la ligne valide passe
        else:
            assert code == 0 and output == "", bad
    code, output, _, _, out = _run_site_data_due(tmp_path / "d", "::error::base injoignable\\n", code=1)
    assert code != 0 and output == "" and "::error::base injoignable" in out
    assert "secret@host" not in out


def test_weighting_keys_v2_14():
    """Spec v2.13–v2.14 (D108, D111) : clés de la pondération, de la méthode et de Wilson ; M46, M42."""
    assert config.CARD_STATS_METHOD == "player_weight_v1"
    assert (config.WEIGHT_DECIMALS, config.WEIGHT_TOL_REL, config.WEIGHT_TOL_PER_TERM) == (6, 1e-9, 1e-6)
    assert config.WILSON_N_MODE == config.WILSON_N_MODE_PUBLISHED == "sum_w"
    assert set(config.WILSON_N_MODES) == {"sum_w", "kish"}
    assert config.SIGNAL_READINESS_HORIZON_DAYS == 35
    assert config.ANALYZE_TIME_UTC == "03:50" and "02:20" <= config.ANALYZE_TIME_UTC < "08:00"


# --------------------------------------------------------------------------- v0.2.1, bilan de saison

SPEC_V2_17_SEASON = {
    "SEASON_PUBLISH_MIN_VALID_DAYS": 7, "SEASON_TREND_WINDOW_DAYS": 7,
    "DECK_PUBLISH_MIN_PLAYERS": 5, "DECK_PUBLISH_MIN_SIDES": 30, "SEASON_DECKS_MAX": 150,
    "SEASON_ARCHETYPE_METHOD": "season_pivot_v1", "ARCH_MAX_DISTANCE": 2, "SEASON_ARCH_PIVOT_MIN_SIDES": 200,
    "ARCH_PIVOT_MIN_PLAYERS": 5, "ARCH_CORE_MIN_SHARE": 0.90, "ARCH_FLEX_MIN_SHARE": 0.20, "ARCH_NAME_CARDS": 3,
    "SEASON_ARCHETYPES_MAX": 60, "WIN_CONDITIONS_FILE": "data/cards/win_conditions.json",
    "PAIR_MIN_N_A": 200, "PAIR_MIN_N_AB": 30, "SEASON_PAIRS_PER_CARD": 5,
    "SEASON_COMPARE_MIN_VALID_DAYS": 14, "SEASON_SUMMARY_GUARD_FROM": "2026-12",
    "SEASON_SUMMARY_SCHEMA": "season_summary/1",
    "SEASON_SUMMARY_MAX_BYTES": 1_500_000,  # D141 (2)
    "SIGNAL_HISTORY_DAYS": 14,
}


def test_season_summary_keys_v2_17():
    """Spec v2.17 §10 bis (M49–M60, D141) ; clés d'architecture du bilan."""
    values = config.config_values()
    for key, expected in SPEC_V2_17_SEASON.items():
        assert values.get(key) == expected, key
    assert config.SEASON_COMPARABILITY_KEYS == (
        "CARD_STATS_METHOD", "WILSON_N_MODE", "CARD_STATS_BATTLE_TYPES", "SEGMENT_BOUNDS", "RANKING_TARGET_SIZE",
        "PER_PLAYER_DAILY_CAP", "PER_PLAYER_DAILY_CAP_ENABLED", "CARD_WINRATE_EXCLUDES_MIRRORS",
        "CARD_WINRATE_EXCLUDES_DRAWS", "CARD_WR_REFERENCE", "CI_Z", "COLLECT_INTERVAL_H",
    )
    # chaque clé de comparabilité existe ; aucun seuil [CAL] d'affichage ni plafond [PROV] n'y entre (M58)
    assert all(key in values for key in config.SEASON_COMPARABILITY_KEYS)
    assert not {"USAGE_MIN_DECKS", "WINRATE_MIN_GAMES", "SEASON_DECKS_MAX", "SEASON_PAIRS_PER_CARD",
                "DECK_PUBLISH_MIN_PLAYERS"} & set(config.SEASON_COMPARABILITY_KEYS)
    assert set(config.CARD_STATS_METHOD_LABELS) == {"recent_cap_v1", config.CARD_STATS_METHOD}
    # M54 : noyau au-dessus des flexibles ; un pivot est publiable en Top 1000 (seuils de M53)
    assert 0 < config.ARCH_FLEX_MIN_SHARE < config.ARCH_CORE_MIN_SHARE <= 1
    assert config.ARCH_MAX_DISTANCE < config.DECK_SIZE
    assert config.SEASON_ARCH_PIVOT_MIN_SIDES >= config.DECK_PUBLISH_MIN_SIDES
    assert config.ARCH_PIVOT_MIN_PLAYERS >= config.DECK_PUBLISH_MIN_PLAYERS
    assert config.PAIR_MIN_N_A >= config.PAIR_MIN_N_AB
    # M52 : la fenêtre de rang est une fenêtre M35 (jours invalides tolérés définis)
    assert config.SEASON_TREND_WINDOW_DAYS in config.WINDOW_MAX_INVALID_DAYS
    # M59 : la garde commence à la saison qui suit novembre 2026 (hors garde, D139)
    assert "2026-11" < config.SEASON_SUMMARY_GUARD_FROM <= "2026-12"
    assert not hasattr(config, "SEASON_DAILY_GAP_MAX")  # retirée en v2.17 (D141 (1)) : contrôle (4a) strict
    assert config.DATA_SEASONS_DIR == "data/seasons"
    assert config.SNAPSHOTS_ARCHIVE_ASSET.format(season_id="2026-11") == "snapshots-2026-11.tar.gz"


def test_season_top_decks_share_n_d145():
    """M57, D145 (1) : nombre de decks de `top10_deck_share`, clé de config (remplace la constante de module)."""
    assert config.config_values()["SEASON_TOP_DECKS_SHARE_N"] == 10
    assert isinstance(config.SEASON_TOP_DECKS_SHARE_N, int) and not isinstance(config.SEASON_TOP_DECKS_SHARE_N, bool)
    # le nom du champ publié (`top10_deck_share`) suppose N = 10 ; N ne dépasse pas le plafond de decks publiés
    assert 0 < config.SEASON_TOP_DECKS_SHARE_N <= config.SEASON_DECKS_MAX
    assert "SEASON_TOP_DECKS_SHARE_N" not in config.SEASON_COMPARABILITY_KEYS


# --------------------------------------------------------------------------- db-size.yml (T70)

DB_SIZE = "db-size.yml"
DB_SIZE_TIMEOUT_MIN = 10  # T70, ARCHITECTURE §12.9
DB_SIZE_MEASURE_STEP = "Mesure (psql, lecture seule)"
DB_SIZE_QUOTA_STEP = "Quota (tracker.config)"
DB_SIZE_TABLES = ("collection_runs", "players", "player_rankings", "battles", "quality_daily",
                  "card_daily_stats", "card_daily_totals", "season_summary")  # migrations 1–5


def test_db_size_dispatch_only_guard_permissions_timeout():
    """T70 (§12.9, D36) : `workflow_dispatch` seul sans entrée, aucune planification (pas même en
    commentaire) ; garde `main` sur le seul job ; `contents: read` seul ; concurrence `db-size` sans
    annulation ; `timeout-minutes: 10` ; aucun commit, aucune écriture git."""
    import re

    text = (WORKFLOWS / DB_SIZE).read_text()
    assert "cron:" not in text
    code = "\n".join(_code_lines(DB_SIZE))
    assert "schedule" not in code and "inputs:" not in code and "workflow_call" not in code
    on_block = code[code.index("\non:\n"):code.index("\npermissions:")]
    assert [line.strip() for line in on_block.splitlines() if line.strip()] == ["on:", "workflow_dispatch:"]
    assert "\npermissions:\n  contents: read\n\n" in code
    assert code.count("permissions:") == 1 and "write" not in code
    assert "\nconcurrency:\n  group: db-size\n  cancel-in-progress: false\n" in code
    assert _job_timeouts(DB_SIZE) == {"db-size": DB_SIZE_TIMEOUT_MIN}
    guards = [line for line in code.splitlines() if re.match(r"^\s+if:", line)]
    assert guards == ["    if: github.ref == 'refs/heads/main'"]
    assert code.index("\n  db-size:\n") < code.index(guards[0]) < code.index("\n    steps:\n")
    assert "git commit" not in code and "git push" not in code
    assert "actions/checkout@v7" in code and "actions/setup-python@v7" in code
    assert "always()" not in code and "continue-on-error" not in code


def test_db_size_secret_only_in_measure_step_never_printed():
    """T70 : SUPABASE_DB_URL est le seul secret, lu une fois dans le bloc `env:` de l'étape de mesure ;
    aucun `env:` de workflow ou de job ; aucune trace shell, aucun `echo` du secret, aucune expression
    `${{ … }}` dans un script ; la sortie de psql (le tableau, sans le secret) va dans le résumé du job
    et, par `tee`, dans le journal (L120c), avec `pipefail` pour garder l'échec de psql."""
    import re

    code_lines = _code_lines(DB_SIZE)
    code = "\n".join(code_lines)
    assert re.findall(r"secrets\.([A-Za-z0-9_]+)", code) == ["SUPABASE_DB_URL"]
    assert "github.token" not in code and "GITHUB_TOKEN" not in code and "toJSON(secrets" not in code
    assert not [line for line in code_lines if re.match(r"^( {0}| {4})env:", line)]
    for name, step in _steps_without_comments(DB_SIZE).items():
        if name == DB_SIZE_MEASURE_STEP:
            assert "          SUPABASE_DB_URL: ${{ secrets.SUPABASE_DB_URL }}" in step.splitlines()
        else:
            assert "SUPABASE_DB_URL" not in step, name
    for name, step in _named_steps(DB_SIZE).items():
        script = _run_script(step)
        assert "${{" not in script, name
        assert "set -x" not in script and "xtrace" not in script and "printenv" not in script, name
        assert not re.search(r"^\s*env\s*$", script, flags=re.MULTILINE), name
        for line in script.splitlines():
            if re.match(r"\s*(echo|printf)\b", line):
                assert "SUPABASE_DB_URL" not in line, (name, line)
    measure = _run_script(_named_steps(DB_SIZE)[DB_SIZE_MEASURE_STEP])
    assert "-v ON_ERROR_STOP=1" in measure
    assert measure.startswith("set -o pipefail\n")
    assert "<<'SQL' | tee -a \"$GITHUB_STEP_SUMMARY\"\n" in measure
    assert '>> "$GITHUB_STEP_SUMMARY"' not in measure
    assert measure.count("SUPABASE_DB_URL") == 1 and measure.count("tee") == 1


def _db_size_sql() -> str:
    script = _run_script(_named_steps(DB_SIZE)[DB_SIZE_MEASURE_STEP])
    return script[script.index("<<'SQL'"):].split("\n", 1)[1].rsplit("\nSQL", 1)[0]


def test_db_size_query_is_read_only_and_complete():
    """T70 : transaction `read only` ouverte en premier, `rollback` en dernier, aucune écriture ;
    mesures de §12.9 (pg_database_size, pg_total_relation_size, table, index, TOAST, reltuples) ;
    quota lu dans config.DB_QUOTA_BYTES (aucun 500 Mo en dur)."""
    import re

    sql = _db_size_sql()
    statements = [s.strip() for s in sql.split(";") if s.strip()]
    assert re.fullmatch(r"begin transaction( isolation level repeatable read)? read only", statements[0])
    assert statements[-1] == "rollback"
    assert "commit" not in sql.lower()
    assert not re.search(r"\b(insert|update|delete|truncate|create|drop|alter|grant|vacuum|analyze)\b", sql,
                         flags=re.IGNORECASE)
    for fn in ("pg_database_size(current_database())", "pg_total_relation_size(c.oid)",
               "pg_relation_size(c.oid)", "pg_indexes_size(c.oid)", "c.reltuples::bigint"):
        assert fn in sql, fn
    assert "n.nspname = 'public' and c.relkind = 'r'" in sql
    assert ":quota" in sql and "500" not in sql
    quota_step = _run_script(_named_steps(DB_SIZE)[DB_SIZE_QUOTA_STEP])
    assert "config.DB_QUOTA_BYTES" in quota_step and '>> "$GITHUB_ENV"' in quota_step
    assert list(_named_steps(DB_SIZE)).index(DB_SIZE_QUOTA_STEP) < \
        list(_named_steps(DB_SIZE)).index(DB_SIZE_MEASURE_STEP)


def _run_db_size(tmp_path, url: str, script: str | None = None, path_prefix: str | None = None):
    """Lance les étapes Quota puis Mesure telles quelles (bash), sur `url` à la place du secret
    (`path_prefix` : répertoire placé en tête du PATH de la mesure, pour un psql factice)."""
    import os
    import subprocess

    steps = _named_steps(DB_SIZE)
    root = WORKFLOWS.parent.parent
    env_file, summary = tmp_path / "github_env", tmp_path / "summary.md"
    env = {**os.environ, "GITHUB_ENV": str(env_file), "GITHUB_STEP_SUMMARY": str(summary)}
    subprocess.run(["bash", "-e", "-c", _run_script(steps[DB_SIZE_QUOTA_STEP])], cwd=root, env=env, check=True)
    env.update(line.split("=", 1) for line in env_file.read_text().splitlines())
    env["SUPABASE_DB_URL"] = url
    if path_prefix:
        env["PATH"] = f"{path_prefix}{os.pathsep}{env['PATH']}"
    result = subprocess.run(["bash", "-e", "-c", script or _run_script(steps[DB_SIZE_MEASURE_STEP])],
                            cwd=root, env=env, capture_output=True, text=True)
    return result, summary


def _db_size_database_url() -> str:
    import os
    import shutil

    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        pytest.skip("TEST_DATABASE_URL absent : requête db-size.yml non exécutée")
    if not shutil.which("psql"):
        pytest.skip("psql absent : requête db-size.yml non exécutée")
    return url


def test_db_size_step_on_migrated_database(tmp_path):
    """T70 : l'étape de mesure, lancée telle quelle sur la base migrée 1–5, écrit dans le résumé un
    tableau Markdown avec une ligne par table publique, une ligne de total et le % du quota ; le même
    tableau est écrit dans le journal (sortie standard, L120c), sans l'URL de connexion."""
    url = _db_size_database_url()
    result, summary = _run_db_size(tmp_path, url)
    assert result.returncode == 0, result.stderr
    text = summary.read_text()
    assert result.stdout == text
    assert url not in result.stdout and url not in result.stderr
    lines = text.splitlines()
    assert lines[0].startswith("## Taille de la base (") and lines[0].endswith(" UTC)")
    assert f"du quota de {config.DB_QUOTA_BYTES // 1_000_000} Mo." in text
    header = "| Table | Total (Mo) | % quota | Table (Mo) | Index (Mo) | TOAST + FSM/VM (Mo) | Lignes (estim.) |"
    rows = lines[lines.index(header) + 2:]
    assert lines[lines.index(header) + 1] == "|---|---:|---:|---:|---:|---:|---:|"
    assert all(row.startswith("| ") and row.endswith(" |") and row.count("|") == 8 for row in rows)
    names = [row.split("|")[1].strip().strip("`") for row in rows]
    assert set(DB_SIZE_TABLES) <= set(names[:-1])
    assert names[-1] == "**Total `public`**"
    totals = [float(row.split("|")[2]) for row in rows[:-1]]
    assert totals == sorted(totals, reverse=True)
    assert abs(sum(totals) - float(rows[-1].split("|")[2])) < 0.001 * len(totals) + 1e-9
    for row in rows:
        cells = [c.strip() for c in row.split("|")[2:8]]
        total, pct, heap, index, toast = (float(c) for c in cells[:5])
        assert abs(total - (heap + index + toast)) <= 0.0015 + 1e-9, row
        assert abs(pct - 100 * total * 1e6 / config.DB_QUOTA_BYTES) <= 0.01, row
        assert cells[5] == "n/d" or int(cells[5]) >= 0, row


_DB_SIZE_FAKE_URL = "postgresql://user:fake-secret-pw@db.example.invalid:5432/postgres"


def _fake_psql(tmp_path, status: int) -> str:
    """psql factice : lit le SQL sur l'entrée standard, écrit un petit tableau, sort avec `status`."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    psql = bin_dir / "psql"
    psql.write_text("#!/usr/bin/env bash\ncat > /dev/null\n"
                    "printf '## Taille de la base (test)\\n\\n| Table | Total (Mo) |\\n|---|---:|\\n'\n"
                    "printf '| `battles` | 1.000 |\\n'\n"
                    f"exit {status}\n")
    psql.chmod(0o755)
    return str(bin_dir)


def test_db_size_table_in_summary_and_log_without_secret(tmp_path):
    """L120c (sans base) : la mesure lancée telle quelle avec un psql factice écrit le même tableau
    dans le résumé du job et dans le journal (sortie standard) ; l'URL secrète n'apparaît nulle part."""
    result, summary = _run_db_size(tmp_path, _DB_SIZE_FAKE_URL, path_prefix=_fake_psql(tmp_path, 0))
    assert result.returncode == 0, result.stderr
    text = summary.read_text()
    assert "| `battles` | 1.000 |" in text and text.startswith("## Taille de la base")
    assert result.stdout == text
    for out in (result.stdout, result.stderr, text):
        assert _DB_SIZE_FAKE_URL not in out and "fake-secret-pw" not in out


def test_db_size_psql_failure_fails_step_despite_tee(tmp_path):
    """L120c : `pipefail` — un échec de psql (ON_ERROR_STOP) fait échouer l'étape malgré `tee`."""
    result, _ = _run_db_size(tmp_path, _DB_SIZE_FAKE_URL, path_prefix=_fake_psql(tmp_path, 3))
    assert result.returncode == 3
    assert "fake-secret-pw" not in result.stdout + result.stderr


def test_db_size_transaction_refuses_writes(tmp_path):
    """T70 : la transaction de la mesure est en lecture seule ; une écriture glissée dedans échoue
    (ON_ERROR_STOP) et ne laisse aucune trace."""
    url = _db_size_database_url()
    script = _run_script(_named_steps(DB_SIZE)[DB_SIZE_MEASURE_STEP])
    injected = script.replace("\nrollback;\n", "\ncreate table public.db_size_probe (x int);\nrollback;\n")
    assert injected != script
    result, _ = _run_db_size(tmp_path, url, injected)
    assert result.returncode != 0
    assert "read-only transaction" in result.stderr
    check, _ = _run_db_size(tmp_path, url, 'psql "$SUPABASE_DB_URL" -X -A -t -c '
                                           '"select to_regclass(\'public.db_size_probe\') is null"')
    assert check.stdout.strip() == "t"


# --------------------------------------------------------------------------- season-archive.yml (T66)

SEASON_ARCHIVE = "season-archive.yml"
SEASON_ARCHIVE_TIMEOUT_MIN = 30  # T66, ARCHITECTURE §12.6, §12.7
SEASON_ARCHIVE_INPUTS_STEP = "Entrées et releases"
SEASON_ARCHIVE_ASSETS_STEP = "Archives de la saison (releases)"
SEASON_ARCHIVE_COMPUTE_STEP = "Bilan (tracker.season_summary compute)"
SEASON_ARCHIVE_COMMIT_STEP = "Commit de data/seasons/"
SEASON_ARCHIVE_WITNESS_STEP = "Témoin (tracker.season_summary witness)"
# SUPABASE_DB_URL n'est lu que par les deux étapes qui touchent la base (§12.6 (2), (4))
SEASON_ARCHIVE_DB_STEPS = (SEASON_ARCHIVE_COMPUTE_STEP, SEASON_ARCHIVE_WITNESS_STEP)


def _workflow_on_block(workflow: str) -> str:
    """Bloc `on:` du workflow, sans commentaires (lecture texte : pas de dépendance YAML en CI)."""
    code = "\n".join(_code_lines(workflow))
    return code[code.index("\non:\n") + 1:code.index("\npermissions:")].strip() + "\n"


def test_season_archive_triggers_and_inputs():
    """T66 (§12.6) : `workflow_dispatch` (entrées `season_id`, `last_run_id`, `dry_run` à `true` par
    défaut) et `workflow_call` (mêmes entrées, plus `called`, jamais exposée à la main, et le secret
    `SUPABASE_DB_URL`) ; aucune planification, pas même en commentaire."""
    import re

    text = (WORKFLOWS / SEASON_ARCHIVE).read_text()
    assert "cron:" not in text
    code = "\n".join(_code_lines(SEASON_ARCHIVE))
    assert not re.search(r"^\s*-?\s*schedule\b", code, flags=re.MULTILINE)
    on = [line for line in _workflow_on_block(SEASON_ARCHIVE).splitlines()
          if not re.match(r"^\s+description:", line)]
    common = ["      season_id:", "        required: true", "        type: string",
              "      last_run_id:", "        required: false", "        type: string", '        default: ""',
              "      dry_run:", "        required: false", "        type: boolean", "        default: true"]
    assert on == ["on:", "  workflow_dispatch:", "    inputs:", *common,
                  "  workflow_call:", "    inputs:", *common,
                  "      called:", "        required: false", "        type: boolean", "        default: false",
                  "    secrets:", "      SUPABASE_DB_URL:", "        required: true"]


def test_season_archive_guard_timeout_concurrency_permissions():
    """T66 : garde `main` sur le seul job, sans contournement ; `timeout-minutes: 30` ; concurrence
    `site-data` à la main, groupe propre au run quand il est appelé (sinon blocage dans site-data.yml),
    sans annulation ; `contents: write` seul ; versions d'actions du dépôt."""
    import re

    code = "\n".join(_code_lines(SEASON_ARCHIVE))
    assert _job_timeouts(SEASON_ARCHIVE) == {"season-archive": SEASON_ARCHIVE_TIMEOUT_MIN}
    guards = [line for line in code.splitlines() if re.match(r"^    if:", line)]
    assert guards == ["    if: github.ref == 'refs/heads/main'"]
    assert code.index("\n  season-archive:\n") < code.index(guards[0]) < code.index("\n    steps:\n")
    assert ("\nconcurrency:\n  group: ${{ inputs.called && format('season-summary-{0}', github.run_id) "
            "|| 'site-data' }}\n  cancel-in-progress: false\n") in code
    assert "\npermissions:\n  contents: write\n\n" in code and code.count("permissions:") == 1
    assert "actions/checkout@v7" in code and "actions/setup-python@v7" in code
    assert "fetch-depth: 0" in code
    assert "always()" not in code and "continue-on-error" not in code


def test_season_archive_secret_only_in_db_steps():
    """T66 : `SUPABASE_DB_URL` lu dans le bloc `env:` des seules étapes compute et witness ; aucun `env:`
    de workflow ou de job ; aucune expression `${{ … }}` dans un script ; aucune trace shell ni `echo`
    du secret ; le jeton GitHub ne sert qu'à l'étape des releases."""
    import re

    code_lines = _code_lines(SEASON_ARCHIVE)
    code = "\n".join(code_lines)
    assert re.findall(r"secrets\.([A-Za-z0-9_]+)", code) == ["SUPABASE_DB_URL"] * 2
    assert "toJSON(secrets" not in code and "secrets: inherit" not in code
    assert not [line for line in code_lines if re.match(r"^( {0}| {4})env:", line)]
    steps = _steps_without_comments(SEASON_ARCHIVE)
    for name, step in steps.items():
        if name in SEASON_ARCHIVE_DB_STEPS:
            assert "          SUPABASE_DB_URL: ${{ secrets.SUPABASE_DB_URL }}" in step.splitlines(), name
        else:
            assert "SUPABASE_DB_URL" not in step, name
        assert ("github.token" in step) == (name == SEASON_ARCHIVE_ASSETS_STEP), name
    for name, step in _named_steps(SEASON_ARCHIVE).items():
        script = _run_script(step)
        assert "${{" not in script, name
        assert "set -x" not in script and "xtrace" not in script and "printenv" not in script, name
        assert not re.search(r"^\s*env\s*$", script, flags=re.MULTILINE), name
        for line in script.splitlines():
            if re.match(r"\s*(echo|printf)\b", line):
                assert "SUPABASE_DB_URL" not in line and "GH_TOKEN" not in line, (name, line)


def test_season_archive_step_order_and_dry_run():
    """T66 (§12.6) : installation avec l'extra `postgres` (jsonschema, D147 (5)) → entrées → releases →
    compute (`--dry-run` si `dry_run`, `git_sha` = commit hors data/) → commit puis témoin, ces deux
    derniers seulement hors `dry_run`."""
    steps = _named_steps(SEASON_ARCHIVE)
    names = list(steps)
    order = ["Installer", SEASON_ARCHIVE_INPUTS_STEP, "Commit du code (hors data/)", SEASON_ARCHIVE_ASSETS_STEP,
             SEASON_ARCHIVE_COMPUTE_STEP, SEASON_ARCHIVE_COMMIT_STEP, SEASON_ARCHIVE_WITNESS_STEP]
    assert names == order
    assert _run_script(steps["Installer"]).strip() == 'pip install ".[postgres]"'
    compute = _run_script(steps[SEASON_ARCHIVE_COMPUTE_STEP])
    assert "python -m tracker.season_summary" in compute and "args=(compute --season \"$SEASON\"" in compute
    for flag in ('--archives "$ARCHIVES_DIR"', '--manifest "$MANIFEST"', "--storage postgres", "--root .",
                 '--git-sha "$CODE_SHA"'):
        assert flag in compute, flag
    assert 'if [ "$DRY_RUN" = "true" ]; then args+=(--dry-run); fi' in compute
    assert 'args+=(--last-run-id "$LAST_RUN_ID")' in compute
    for name in (SEASON_ARCHIVE_COMMIT_STEP, SEASON_ARCHIVE_WITNESS_STEP):
        assert "        if: env.DRY_RUN == 'false'" in steps[name].splitlines(), name
    for name in names[:5]:
        assert "if:" not in "\n".join(line for line in steps[name].splitlines()[:3]), name
    witness = _run_script(steps[SEASON_ARCHIVE_WITNESS_STEP])
    assert ('python -m tracker.season_summary witness --season "$SEASON" --root . --git-commit '
            '"$SUMMARY_COMMIT" --storage postgres') in witness
    assert "$GITHUB_STEP_SUMMARY" in _run_script(steps[SEASON_ARCHIVE_ASSETS_STEP])
    commit = _run_script(steps[SEASON_ARCHIVE_COMMIT_STEP])
    assert 'git add -- "$path"' in commit and "git add data" not in commit
    assert commit.index("git diff --cached --quiet") < commit.index("git commit")


def _season_archive_env(tmp_path, season: str, last_run_id: str = "", dry_run: str = "true"):
    """Lance l'étape « Entrées et releases » comme le runner ; rend (code, GITHUB_ENV lu, stderr)."""
    import os
    import subprocess
    import sys

    tmp_path.mkdir(parents=True, exist_ok=True)
    env_file = tmp_path / "github_env"
    env_file.write_text("")
    runner_temp = tmp_path / "runner"
    runner_temp.mkdir(exist_ok=True)
    env = {"PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}", "GITHUB_ENV": str(env_file),
           "RUNNER_TEMP": str(runner_temp), "IN_SEASON_ID": season, "IN_LAST_RUN_ID": last_run_id,
           "IN_DRY_RUN": dry_run}
    script = _run_script(_named_steps(SEASON_ARCHIVE)[SEASON_ARCHIVE_INPUTS_STEP])
    result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", script], cwd=Path(__file__).resolve().parent.parent,
                            env=env, capture_output=True, text=True)
    values = dict(line.split("=", 1) for line in env_file.read_text().splitlines())
    return result.returncode, values, result.stdout + result.stderr


def test_season_archive_inputs_step(tmp_path):
    """D140 (1) : novembre 2026 se lit dans `archive-2026-11` et `archive-2026-12` ; entrées refusées si
    mal formées (jamais écrites dans GITHUB_ENV telles quelles)."""
    import shutil

    if not shutil.which("bash"):
        pytest.skip("bash requis")
    code, values, _ = _season_archive_env(tmp_path, "2026-11")
    assert code == 0
    assert {k: values[k] for k in ("SEASON", "LAST_RUN_ID", "DRY_RUN", "RELEASE_START", "RELEASE_NEXT")} == {
        "SEASON": "2026-11", "LAST_RUN_ID": "", "DRY_RUN": "true", "RELEASE_START": "archive-2026-11",
        "RELEASE_NEXT": "archive-2026-12"}
    assert values["ARCHIVES_DIR"].endswith("/archives") and values["MANIFEST"].endswith("/assets.json")
    code, values, _ = _season_archive_env(tmp_path, "2026-12", "4242", "false")
    assert code == 0 and (values["RELEASE_START"], values["RELEASE_NEXT"]) == ("archive-2026-12", "archive-2027-01")
    assert (values["LAST_RUN_ID"], values["DRY_RUN"]) == ("4242", "false")
    for bad in (("2026-11\nDRY_RUN=false", "", "true"), ("2026-13", "", "true"), ("2026-11", "12; rm", "true"),
                ("2026-11", "", "maybe")):
        code, values, out = _season_archive_env(tmp_path, *bad)
        assert code != 0 and "SEASON" not in values and "::error::" in out, bad


# Assets des deux releases (nom, octets) : seuls ceux de [date(debut(2026-11)) 00:00 ; borne M50) sont
# téléchargés ; le snapshot et les passages hors fenêtre sont ignorés.
_SEASON_ARCHIVE_RELEASES = {
    "archive-2026-11": [("run-1-20261101T201700Z.jsonl.gz", 11), ("run-2-20261102T001700Z.jsonl.gz", 12),
                        ("run-3-20261130T231700Z.jsonl.gz", 13), ("notes.txt", 5)],
    "archive-2026-12": [("run-4-20261201T001700Z.jsonl.gz", 14), ("run-5-20261210T021730Z.jsonl.gz", 15),
                        ("run-6-20261210T101700Z.jsonl.gz", 16), ("run-7-20261220T001700Z.jsonl.gz", 17)],
}

_GH_STUB = r"""#!/usr/bin/env bash
# Faux `gh` : releases lues dans $STUB_DIR/<tag>.tsv (nom<TAB>octets), appels journalisés.
set -e
printf '%s\n' "$*" >> "$STUB_LOG"
if [ "$1" = api ]; then
  shift
  [ "$1" = --paginate ] && shift
  url=$1
  case "$url" in
    */releases/tags/*) tag=${url##*/}; [ -f "$STUB_DIR/$tag.tsv" ] || { echo "HTTP 404" >&2; exit 1; }; echo "$tag" ;;
    */assets*) id=${url%/assets*}; id=${id##*/}; awk -F'\t' -v t="$TAG" '{ print t "\t" $1 "\t" $2 }' "$STUB_DIR/$id.tsv" ;;
    *) exit 2 ;;
  esac
elif [ "$1" = release ] && [ "$2" = download ]; then
  tag=$3; shift 3
  while [ $# -gt 0 ]; do
    case "$1" in
      -D) dir=$2; shift 2 ;;
      -R) shift 2 ;;
      --pattern) size=$(awk -F'\t' -v n="$2" '$1 == n { print $2 }' "$STUB_DIR/$tag.tsv")
                 head -c "$size" /dev/zero > "$dir/$2"; shift 2 ;;
      *) exit 3 ;;
    esac
  done
else
  exit 4
fi
"""


def _run_season_archive_assets(tmp_path, last_run_id: str = "", releases=None):
    """Étapes « Entrées » puis « Archives » avec un faux `gh` ; rend (code, manifeste, fichiers, journal)."""
    import json
    import os
    import shutil
    import subprocess
    import sys

    if not all(shutil.which(t) for t in ("bash", "jq", "awk")):
        pytest.skip("bash, jq et awk requis")
    code, values, out = _season_archive_env(tmp_path, "2026-11", last_run_id)
    assert code == 0, out
    stub = tmp_path / "stub"
    stub.mkdir()
    (stub / "gh").write_text(_GH_STUB)
    (stub / "gh").chmod(0o755)
    for tag, assets in (releases or _SEASON_ARCHIVE_RELEASES).items():
        (stub / f"{tag}.tsv").write_text("".join(f"{n}\t{b}\n" for n, b in assets))
    log, summary = tmp_path / "gh.log", tmp_path / "summary.md"
    env = {**values, "PATH": os.pathsep.join([str(stub), str(Path(sys.executable).parent), os.environ["PATH"]]),
           "RUNNER_TEMP": str(tmp_path / "runner"), "GITHUB_REPOSITORY": "owner/repo",
           "GITHUB_STEP_SUMMARY": str(summary), "STUB_DIR": str(stub), "STUB_LOG": str(log), "GH_TOKEN": "x"}
    script = _run_script(_named_steps(SEASON_ARCHIVE)[SEASON_ARCHIVE_ASSETS_STEP])
    result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", script], cwd=Path(__file__).resolve().parent.parent,
                            env=env, capture_output=True, text=True)
    manifest = Path(values["MANIFEST"])
    archives = Path(values["ARCHIVES_DIR"])
    files = {p.name: p.stat().st_size for p in archives.iterdir()} if archives.is_dir() else {}
    return (result.returncode, json.loads(manifest.read_text()) if manifest.is_file() else None, files,
            log.read_text() if log.is_file() else "", result.stdout + result.stderr,
            summary.read_text() if summary.is_file() else "")


def test_season_archive_assets_step_default_bound(tmp_path):
    """§12.6 (1) : assets des deux releases filtrés par `tracker.season_replay assets` (borne M50 exclue :
    passage de 02:17 du 10/12 gardé, celui de 10:17 non), un téléchargement par release, manifeste
    `{release, asset, bytes}` dans l'ordre du rejeu, résumé du job."""
    code, manifest, files, log, out, summary = _run_season_archive_assets(tmp_path)
    assert code == 0, out
    assert manifest == [
        {"release": "archive-2026-11", "asset": "run-2-20261102T001700Z.jsonl.gz", "bytes": 12},
        {"release": "archive-2026-11", "asset": "run-3-20261130T231700Z.jsonl.gz", "bytes": 13},
        {"release": "archive-2026-12", "asset": "run-4-20261201T001700Z.jsonl.gz", "bytes": 14},
        {"release": "archive-2026-12", "asset": "run-5-20261210T021730Z.jsonl.gz", "bytes": 15}]
    assert files == {m["asset"]: m["bytes"] for m in manifest}
    downloads = [line for line in log.splitlines() if line.startswith("release download")]
    assert len(downloads) == 2 and downloads[0].startswith("release download archive-2026-11 ")
    assert "--paginate repos/owner/repo/releases/archive-2026-12/assets?per_page=100" in log
    assert "### Archives de la saison 2026-11" in summary and "archive-2026-12 : 2 assets" in summary


def test_season_archive_assets_step_last_run_and_errors(tmp_path):
    """`last_run_id` donné : borne = horodatage de son asset (incluse) ; passage inconnu ou release
    manquante (D140 (1)) : échec, rien téléchargé."""
    code, manifest, files, _, out, _ = _run_season_archive_assets(tmp_path / "a", "4")
    assert code == 0, out
    assert [m["asset"] for m in manifest] == ["run-2-20261102T001700Z.jsonl.gz", "run-3-20261130T231700Z.jsonl.gz",
                                              "run-4-20261201T001700Z.jsonl.gz"]
    code, manifest, files, _, out, _ = _run_season_archive_assets(tmp_path / "b", "99")
    assert code != 0 and "::error::archive du passage 99" in out and files == {} and manifest is None
    only_nov = {"archive-2026-11": _SEASON_ARCHIVE_RELEASES["archive-2026-11"]}
    code, manifest, files, _, out, _ = _run_season_archive_assets(tmp_path / "c", releases=only_nov)
    assert code != 0 and "::error::release archive-2026-12 introuvable" in out and files == {}


def test_season_archive_commit_script_is_idempotent(tmp_path):
    """M59 (6) : le script de commit, lancé tel quel dans un dépôt jetable, pousse **seulement**
    `data/seasons/<s>.json` (un autre fichier de data/ n'est pas embarqué), aucun commit à la 2e
    exécution ; le commit transmis au témoin est celui qui contient le fichier ; fichier absent : échec."""
    import os
    import shutil
    import subprocess

    if not (shutil.which("git") and shutil.which("bash")):
        pytest.skip("git et bash requis")
    script = _run_script(_named_steps(SEASON_ARCHIVE)[SEASON_ARCHIVE_COMMIT_STEP])
    home = tmp_path / "home"
    home.mkdir()
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "GIT_CONFIG_GLOBAL": os.devnull,
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
    author = {"GIT_AUTHOR_NAME": "dev", "GIT_AUTHOR_EMAIL": "dev@example.invalid",
              "GIT_COMMITTER_NAME": "dev", "GIT_COMMITTER_EMAIL": "dev@example.invalid"}
    remote, repo = tmp_path / "remote.git", tmp_path / "repo"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote), env=env)
    _git(tmp_path, "init", "-q", "-b", "main", str(repo), env=env)
    (repo / "tracker.txt").write_text("code\n")
    _git(repo, "add", ".", env=env)
    _git(repo, "commit", "-q", "-m", "code", env={**env, **author})
    _git(repo, "remote", "add", "origin", str(remote), env=env)
    _git(repo, "push", "-q", "origin", "main", env=env)

    def run() -> tuple[int, dict[str, str]]:
        files = {"GITHUB_ENV": tmp_path / "env", "GITHUB_STEP_SUMMARY": tmp_path / "summary"}
        for path in files.values():
            path.write_text("")
        step_env = {**env, **{k: str(v) for k, v in files.items()}, "GITHUB_REF_NAME": "main",
                    "GITHUB_RUN_ID": "42", "SEASON": "2026-11"}
        result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", script], cwd=repo, env=step_env,
                                capture_output=True, text=True)
        return result.returncode, dict(line.split("=", 1) for line in files["GITHUB_ENV"].read_text().splitlines())

    def remote_log() -> list[str]:
        return _git(remote, "log", "--format=%an <%ae>|%s", "main", env=env).splitlines()

    code, values = run()
    assert code != 0 and values == {} and len(remote_log()) == 1  # compute n'a rien écrit
    (repo / "data" / "seasons").mkdir(parents=True)
    (repo / "data" / "seasons" / "2026-11.json").write_text("{}\n")
    (repo / "data" / "snapshots").mkdir()
    (repo / "data" / "snapshots" / "2026-12-06.json").write_text("{}\n")
    code, values = run()
    log = remote_log()
    assert code == 0 and len(log) == 2
    assert log[0] == f"{BOT_NAME} <{BOT_EMAIL}>|data: bilan de saison 2026-11 (run 42)"
    assert _git(remote, "show", "--stat", "--format=", "main", env=env).split()[0] == "data/seasons/2026-11.json"
    head = _git(remote, "rev-parse", "main", env=env).strip()
    assert values == {"SUMMARY_COMMIT": head}
    # 2e exécution : fichier inchangé → aucun commit ; le témoin reçoit le commit qui contient le fichier
    code, values = run()
    assert code == 0 and remote_log() == log and values == {"SUMMARY_COMMIT": head}


def test_postgres_extra_has_jsonschema():
    """D147 (5) : le contrôle M59 (1) exige `jsonschema` en production ; l'extra `postgres` (installée par
    les workflows qui lisent la base, dont season-archive.yml) le fournit, comme l'extra `dev` (CI)."""
    import tomllib

    pyproject = tomllib.loads((WORKFLOWS.parent.parent / "pyproject.toml").read_text())
    extras = pyproject["project"]["optional-dependencies"]
    for extra in ("postgres", "dev"):
        assert any(dep.startswith("jsonschema") for dep in extras[extra]), extra
    assert 'pip install ".[postgres]"' in (WORKFLOWS / SEASON_ARCHIVE).read_text()
