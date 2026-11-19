"""T30 : `tracker.analyze --source j0` (M41 mode J0, Q13, §10.9 mesures J0)."""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import jsonschema
from test_demo_aggregates import A, B, C, DECK_1, DECK_2, X, _entry, _fixture, _write_run
from tracker import analyze, config
from tracker import demo_aggregates as demo

NOW = datetime(2026, 11, 16, 4, 0, tzinfo=timezone.utc)
TAG_RE = re.compile(r"#[0289PYLQGRJCUV]{3,}")
ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "docs" / "snapshot.schema.json").read_text())


def utc(*args) -> datetime:
    return datetime(*args, tzinfo=timezone.utc)


def _campaign(tmp_path, keys=("20261113T221718Z", "20261114T041718Z", "20261114T101718Z",
                               "20261114T161718Z", "20261114T221718Z", "20261115T011718Z")):
    """Passages toutes les 6 h (≤ 7 h) couvrant le 14/11, plus un après le 15/11 01:00."""
    logs = {
        "20261114T041718Z": {A: [_entry("20261114T030000.000Z", A, DECK_1, 2, B, DECK_2, 1)],
                             B: [_entry("20261114T030001.000Z", B, DECK_2, 1, A, DECK_1, 2)]},
        "20261114T101718Z": {C: [_entry("20261114T080000.000Z", C, DECK_1, 1, X, DECK_1, 1)],
                             A: [_entry("20261114T030000.000Z", A, DECK_1, 2, B, DECK_2, 1)]},
        "20261114T221718Z": {B: [_entry("20261114T210000.000Z", B, DECK_2, 3, C, DECK_1, 0)]},
        "20261115T011718Z": {A: [_entry("20261114T235900.000Z", A, DECK_1, 0, X, DECK_2, 1),
                                 _entry("20261115T003000.000Z", A, DECK_1, 1, X, DECK_2, 0)]},
    }
    for key in keys:
        _write_run(tmp_path, key, logs.get(key, {}))
    return tmp_path / "runs"


# --------------------------------------------------------------------------- jours exploitables


def test_exploitable_days_rules():
    starts = [utc(2026, 11, 13, 16, 37), utc(2026, 11, 13, 22, 17)] + [
        utc(2026, 11, 14, 5, 17) + timedelta(hours=h) for h in range(0, 45)]
    days, excluded = analyze.j0_exploitable_days(starts)
    assert days == [date(2026, 11, 14), date(2026, 11, 15)]  # écart de la nuit = 7 h, toléré
    assert set(excluded) == {"2026-11-13", "2026-11-16"}
    starts[1] = utc(2026, 11, 13, 22, 16)  # écart de 7 h 01 → le 14 est exclu
    days, excluded = analyze.j0_exploitable_days(starts)
    assert days == [date(2026, 11, 15)] and "écart" in excluded["2026-11-14"]


def test_j0_max_gap_is_frozen_at_7h(tmp_path):
    """D65 (3) : le mode J0 garde son propre écart maximal (7 h, ancienne valeur de COLLECT_MAX_GAP_H à
    3 h) ; la cadence de production (2 h, écart 4 h 40) ne change pas les jours J0 exploitables."""
    assert config.J0_MAX_GAP_H == 7.0 and config.COLLECT_MAX_GAP_H < config.J0_MAX_GAP_H
    starts = [utc(2026, 11, 13, 16, 37), utc(2026, 11, 13, 22, 17)] + [
        utc(2026, 11, 14, 5, 17) + timedelta(hours=h) for h in range(0, 45)]
    assert analyze.j0_exploitable_days(starts) == analyze.j0_exploitable_days(starts, max_gap_h=7)
    assert analyze.j0_exploitable_days(starts)[0] == [date(2026, 11, 14), date(2026, 11, 15)]
    # avec l'écart de production, la nuit de 7 h exclurait le 14 (ce que D65 (3) évite)
    assert analyze.j0_exploitable_days(starts, max_gap_h=config.COLLECT_MAX_GAP_H)[0] == [date(2026, 11, 15)]
    # campagne de démonstration à 6 h : mêmes jours exploitables qu'avant L54
    snap, _, errors = analyze.build_j0_outputs(demo.load_j0(_campaign(tmp_path)), NOW, None)
    assert errors == [] and snap is not None and snap["D"] == "2026-11-14"


def test_exploitable_day_needs_run_after_lag():
    base = [utc(2026, 11, 13, 23), utc(2026, 11, 14, 6), utc(2026, 11, 14, 12), utc(2026, 11, 14, 18)]
    assert analyze.j0_exploitable_days(base + [utc(2026, 11, 15, 0, 59)])[0] == []
    assert analyze.j0_exploitable_days(base + [utc(2026, 11, 15, 1, 0)])[0] == [date(2026, 11, 14)]


# --------------------------------------------------------------------------- snapshot


def test_j0_snapshot(tmp_path):
    runs = _campaign(tmp_path)
    root = tmp_path / "repo"
    assert analyze.main(["--source", "j0", "--runs", str(runs), "--root", str(root),
                         "--git-sha", "abc123", "--now", "2026-11-16T04:00:00Z"]) == 0
    snap_path = root / config.DATA_SNAPSHOTS_DIR / "2026-11-14.json"
    text = snap_path.read_text()
    snap = json.loads(text)
    assert snap["source"] == "j0_probe" and snap["certified"] is False and snap["D"] == "2026-11-14"
    assert snap["schema"] == analyze.SNAPSHOT_SCHEMA == "card_snapshot/2" and "provisional" not in snap
    assert snap["thresholds"]["CARD_STATS_METHOD"] == "player_weight_v1"
    assert snap["signal_readiness"]["valid_streak"] == 1  # M46 (d) : mode J0, dates nulles
    assert all(g == {"ready": False, "first_day": None, "first_publication": None}
               for g in snap["signal_readiness"]["groups"].values())
    jsonschema.validate(snap, SCHEMA)  # T30 : snapshot conforme au schéma de T31
    assert snap["windows"] == ["1", "3", "7", "14", "season"]
    assert snap["day_valid"] is True and snap["reasons"] == [] and snap["signals"] == []
    assert snap["git_sha"] == "abc123" and snap["config_hash"] == config.config_hash()
    assert snap["last_run_at"] == "2026-11-15T01:17:18Z" and snap["computed_at"] == "2026-11-16T04:00:00Z"
    assert snap["j0"]["days_exploitable"] == ["2026-11-14"]
    assert set(snap["j0"]["days_excluded"]) == {"2026-11-13", "2026-11-15"}
    assert snap["thresholds"]["WINRATE_MIN_GAMES"] == config.WINRATE_MIN_GAMES

    # 14/11 : A(50)–B(300) (dédupliqué), C(800)–X nul, B bat C, X bat A à 23:59 ; le 15 est exclu.
    top1000 = snap["segments"]["1000"]["windows"]["1"]
    assert top1000["totals"]["decks"] == 6  # A, B, C, B, C, A
    assert top1000["totals"]["sides_unranked"] == 2  # C–X, A–X
    assert (top1000["totals"]["wins"], top1000["totals"]["losses"], top1000["totals"]["draws"]) == (2, 3, 1)
    top100 = snap["segments"]["100"]["windows"]["1"]["totals"]
    assert (top100["decks"], top100["sides_unranked"], top100["wins_opp_out"], top100["losses_opp_out"]) == (2, 2, 1, 1)
    first = next(c for c in top1000["cards"] if c["card_id"] == DECK_1[0])
    assert first["appearances"] == 4 and first["usage"] == round(4 / 6, analyze.RATIO_DIGITS)
    assert snap["cards"][str(DECK_1[0])]["name"] == f"Carte {DECK_1[0]}"
    assert first["display"] == {"usage": "insufficient", "winrate": "hidden", "winrate_in": "hidden"}
    assert first["delta"] is None and first["usage_ci"] is not None and "wr_rel" in first
    # une seule journée exploitable : fenêtre 1 complète ; 3, 7, 14 incomplètes (13 et 12/11 exclus)
    w = snap["segments"]["1000"]["windows"]
    assert w["1"]["window"] == {"length": 1, "start": "2026-11-14", "end": "2026-11-14", "complete": True,
                                "days_used": 1, "days_invalid": []}
    assert w["3"]["window"]["complete"] is False and w["3"]["window"]["days_invalid"] == ["2026-11-12", "2026-11-13"]
    assert w["season"]["window"]["start"] == "2026-11-02" and w["season"]["totals"]["decks"] == 6
    ref = w["1"]["reference"]
    assert (ref["ref_wr"], ref["ref_wr_n"]) == (0.4, 5) and ref["stratified"] is False

    cal = snap["calibration"]["days"]["2026-11-14"]
    assert cal["battles"] == 4
    seg = cal["segments"]["1000"]
    assert seg["decks_expected_max"] == config.PER_PLAYER_DAILY_CAP * 1000
    assert seg["weight_removed_share"] == 0 and seg["draw_rate"] == round(1 / 6, analyze.RATIO_DIGITS)
    assert seg["variant_known_share"] == 1.0 and seg["cards_winrate_min_games"] == 0
    assert set(seg) >= {"mirror_rate", "unranked_share", "wins_opp_out", "losses_opp_out"}
    assert set(seg) >= {"ref_wr", "ref_wr_in", "ref_wr_out", "cards_ref_global", "wr_rel_median",
                        "cards_wr_rel_excludes_zero", "winrate_minus_half_median"}
    assert seg["ref_wr"] == 0.4  # strates sous REF_STRATUM_MIN_GAMES : toutes les cartes jouées en repli
    assert seg["cards_ref_global"] == sum(1 for c in w["1"]["cards"] if c["games_wr"]) > 0

    series = json.loads((root / config.DATA_SITE_DIR / "series-2026-11.json").read_text())
    jsonschema.validate(series, SCHEMA)
    assert series["schema"] == analyze.SERIES_SCHEMA and series["until"] == "2026-11-14"
    assert {r["day"] for r in series["totals"]} == {"2026-11-14"}
    assert all(r["usage_7"] is None for r in series["cards"])  # fenêtre de 7 j incomplète
    assert [d["valid"] for d in series["days"]].count(True) == 1 and len(series["days"]) == 13
    assert analyze.check_invariants(
        [{**r, "day": date.fromisoformat(r["day"]), "games_opp_out_w2": r["g_out_w2"]} for r in series["cards"]
         if r["appearances"]],
        [{**r, "day": date.fromisoformat(r["day"])} for r in series["totals"]]) == []

    for path in (root / "data").rglob("*.json"):  # aucun tag de joueur (§10.9)
        assert not TAG_RE.search(path.read_text()), path


def test_j0_deterministic_except_computed_at(tmp_path):
    runs = _campaign(tmp_path)
    data = demo.load_j0(runs)
    one = analyze.build_j0_outputs(data, NOW, "x")
    two = analyze.build_j0_outputs(demo.load_j0(runs), NOW + timedelta(hours=2), "x")

    def strip(obj):
        if isinstance(obj, dict):
            return {k: strip(v) for k, v in obj.items() if k != "computed_at"}
        if isinstance(obj, list):
            return [strip(v) for v in obj]
        return obj

    assert strip(one[0]) == strip(two[0]) and strip(one[1]) == strip(two[1])
    assert analyze.dump_json(one[0]) == analyze.dump_json(analyze.build_j0_outputs(data, NOW, "x")[0])


def test_j0_weights_apply(tmp_path):
    """La pondération M30 s'applique en mode J0 (contrairement à demo_aggregates) : 12 parties → 10 decks."""
    entries = [_entry(f"20261114T{10 + i:02d}0000.000Z", A, DECK_1, 1, X, DECK_2, 0) for i in range(12)]
    _write_run(tmp_path, "20261113T221718Z", {})
    _write_run(tmp_path, "20261114T041718Z", {})
    _write_run(tmp_path, "20261114T101718Z", {})
    _write_run(tmp_path, "20261114T161718Z", {})
    _write_run(tmp_path, "20261114T221718Z", {A: entries})
    _write_run(tmp_path, "20261115T011718Z", {})
    snap, _, errors = analyze.build_j0_outputs(demo.load_j0(tmp_path / "runs"), NOW, None)
    assert errors == []
    totals = snap["segments"]["100"]["windows"]["1"]["totals"]
    assert (totals["decks"], totals["sides_raw"], totals["decks_w2"]) == (10, 12, round(12 * (10 / 12) ** 2, 6))
    assert snap["calibration"]["days"]["2026-11-14"]["segments"]["100"]["weight_removed_share"] == round(2 / 12, 6)


def test_j0_t28a_fixture_has_no_exploitable_day(tmp_path, capsys):
    """Fixture de T28a : deux passages le 14/11 au matin, aucun jour exploitable → code 1, rien d'écrit."""
    runs = _fixture(tmp_path)
    snap, series, errors = analyze.build_j0_outputs(demo.load_j0(runs), NOW, None)
    assert snap is None and series == {} and errors == []
    assert analyze.main(["--source", "j0", "--runs", str(runs), "--root", str(tmp_path / "r")]) == 1
    assert not (tmp_path / "r" / "data").exists()


def test_j0_aggregates_workflow_runs_analyze():
    """D36 : aucune planification ; étape analyze --source j0 ; commit de data/ sur la branche lancée."""
    text = (ROOT / ".github/workflows/j0-aggregates.yml").read_text()
    assert "cron" not in text and "schedule" not in text
    assert "permissions:\n  contents: write" in text
    assert "python -m tracker.analyze --source j0" in text
    assert "data/snapshots" in text and "data/site" in text
