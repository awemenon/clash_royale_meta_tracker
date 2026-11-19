"""T53 : recalcul de saison sur changement de méthode de comptage, `analyze --dry-run`
(M41 v2.14, D108 (6), D110 (1) ; ARCHITECTURE §11.10)."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import jsonschema
import pytest

from test_analyze_daily import DECK_1, DECK_2, mk, tag
from test_analyze_signals import SCHEMA
from tracker import analyze, config
from tracker.models import RunMetrics, RunStatus
from tracker.storage.files import FileStorage

LEGACY = analyze.LEGACY_METHOD


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


def _store(tmp_path, run_starts, days):
    """Stockage fichiers : passages ok aux instants donnés ; chaque jour, un joueur classé à 14 parties
    (poids 10/14) et un à 3 parties, contre des adversaires sans rang."""
    store = FileStorage(tmp_path / "db")
    for t in run_starts:
        m = RunMetrics(started_at=t, trigger="schedule")
        store.finish_run(replace(m, run_id=store.begin_run(m), status=RunStatus.OK))
    battles = []
    for d in days:
        base = analyze.day_start(d) + timedelta(hours=9)
        for i in range(14):
            battles.append(mk(base + timedelta(minutes=i), (tag(1), 40, DECK_1), (tag(500 + i), None, DECK_2), i % 2 == 0))
        for i in range(3):
            battles.append(mk(base + timedelta(hours=1, minutes=i), (tag(2), 700, DECK_2), (tag(600 + i), None, DECK_1)))
    for b in battles:
        b.first_run_id = 1
    store.upsert_battles(battles)
    for d in days:
        store.upsert_quality_daily(d, {"is_valid": True, "reasons": []})
    return store


def _relabel(store, days, method=LEGACY):
    """Lignes des jours `days` marquées d'une autre méthode (comme la migration 4 sur les lignes du
    plafond), valeurs inchangées."""
    days = sorted(days)
    stats, totals = store.get_card_daily(days[0], days[-1] + timedelta(days=1))

    def fix(r):
        return {**r, "day": date.fromisoformat(r["day"]), "method": method,
                "computed_at": datetime.fromisoformat(r["computed_at"])}

    store.upsert_card_daily(days, [fix(r) for r in stats if date.fromisoformat(r["day"]) in days],
                            [fix(r) for r in totals if date.fromisoformat(r["day"]) in days])


DAYS = [date(2026, 11, 3) + timedelta(days=k) for k in range(16)]  # 3 → 18/11


def _season_ready(tmp_path):
    """Saison 2026-11 calculée jour après jour (une analyse par jour), puis toutes les lignes marquées
    `recent_cap_v1` et le snapshot du 15/11 réécrit sans méthode (fichier `/1` antérieur à la bascule)."""
    runs = [analyze.day_start(d) + timedelta(days=1, hours=2, minutes=17) for d in DAYS]
    store = _store(tmp_path, runs, DAYS)
    root = tmp_path / "repo"
    for d in DAYS:
        analyze.run_collect(store, analyze.day_start(d) + timedelta(days=1, hours=3, minutes=50), root, "sha")
    _relabel(store, set(DAYS))
    old = root / config.DATA_SNAPSHOTS_DIR / "2026-11-15.json"
    snap = json.loads(old.read_text())
    del snap["thresholds"]["CARD_STATS_METHOD"]
    snap["last_run_at"] = "2026-11-16T02:17:00Z"
    old.write_text(analyze.dump_json(snap))
    return store, root


NOW = utc(2026, 11, 19, 3, 50)


def _files(root):
    return {p: p.read_bytes() for p in sorted(root.rglob("*.json"))}


def test_season_recomputed_once(tmp_path):
    store, root = _season_ready(tmp_path)
    assert store.card_daily_methods("2026-11") == {LEGACY}
    other_old = root / config.DATA_SNAPSHOTS_DIR / "2026-11-10.json"
    snap10 = json.loads(other_old.read_text())
    del snap10["thresholds"]["CARD_STATS_METHOD"]
    other_old.write_text(analyze.dump_json(snap10))

    summary = analyze.run_collect(store, NOW, root, "sha")
    rec = summary["season_recompute"]
    assert rec["season"] == "2026-11" and rec["methods_found"] == [LEGACY]
    # du premier jour de la saison à D, sans le 2/11 (00:00 < C = 2/11 08:00)
    assert rec["days"][0] == "2026-11-03" and rec["days"][-1] == "2026-11-18" and len(rec["days"]) == 16
    assert summary["days"] == rec["days"]
    assert store.card_daily_methods("2026-11") == {config.CARD_STATS_METHOD}
    assert sorted(summary["regenerated"]) == ["2026-11-10", "2026-11-15"]
    for name in ("2026-11-10", "2026-11-15"):
        snap = json.loads((root / config.DATA_SNAPSHOTS_DIR / f"{name}.json").read_text())
        jsonschema.validate(snap, SCHEMA)
        assert snap["D"] == name and snap["thresholds"]["CARD_STATS_METHOD"] == config.CARD_STATS_METHOD
        assert snap["computed_at"] == "2026-11-19T03:50:00Z"
    assert json.loads((root / config.DATA_SNAPSHOTS_DIR / "2026-11-15.json").read_text())["last_run_at"] == \
        "2026-11-16T02:17:00Z"  # repris de l'ancien fichier
    series = json.loads((root / config.DATA_SITE_DIR / "series-2026-11.json").read_text())
    assert series["schema"] == "card_series/2" and series["card_stats_method"] == config.CARD_STATS_METHOD
    assert all(t["sides_raw"] == 17 and t["decks"] for t in series["totals"] if t["segment"] == 1000)

    # 2e exécution : fenêtre normale D − 2 … D, aucun fichier réécrit, aucun recalcul annoncé
    before = _files(root)
    again = analyze.run_collect(store, NOW + timedelta(minutes=5), root, "sha")
    assert again["season_recompute"] is None and again["days"] == ["2026-11-16", "2026-11-17", "2026-11-18"]
    assert again["written"] == [] and again["regenerated"] == [] and _files(root) == before


def test_injected_line_triggers_recompute(tmp_path):
    """§10.9 : une ligne d'une autre méthode injectée dans la saison en cours déclenche le recalcul de
    tous ses jours ≥ C à l'exécution suivante."""
    store, root = _season_ready(tmp_path)
    analyze.run_collect(store, NOW, root, "sha")
    _relabel(store, {date(2026, 11, 5)}, "some_future_v2")
    summary = analyze.run_collect(store, NOW + timedelta(minutes=5), root, "sha")
    assert summary["season_recompute"]["methods_found"] == ["some_future_v2"]
    assert store.card_daily_methods("2026-11") == {config.CARD_STATS_METHOD}


def test_days_before_cutoff_keep_method_and_do_not_retrigger(tmp_path):
    """D110 (1) : un jour < C d'une autre méthode n'est pas recalculé et ne redéclenche pas le recalcul."""
    days = [date(2026, 12, 7) + timedelta(days=k) for k in range(5)]  # reset 7/12 → 11/12
    store = _store(tmp_path, [utc(2026, 12, 12, 2, 17)], days)
    now = utc(2026, 12, 12, 3, 50)  # C = 7/12 08:00 (grâce écoulée) : le 7/12 (00:00 < C) est figé
    first = analyze.run_collect(store, now)
    assert first["season_recompute"] is None and first["days"] == ["2026-12-09", "2026-12-10", "2026-12-11"]
    store.upsert_card_daily([date(2026, 12, 7)], *analyze.daily_rows(
        analyze.compute_daily(store.battles_between(analyze.day_start(date(2026, 12, 7)),
                                                    analyze.day_start(date(2026, 12, 8)))), "h", now))
    _relabel(store, {date(2026, 12, 7)})
    assert LEGACY in store.card_daily_methods("2026-12")
    again = analyze.run_collect(store, now)
    assert again["season_recompute"] is None and again["days"] == ["2026-12-09", "2026-12-10", "2026-12-11"]
    assert store.card_daily_methods("2026-12", date(2026, 12, 7)) == {LEGACY, config.CARD_STATS_METHOD}


class _CountingStore:
    def __init__(self, inner):
        self.inner, self.reads = inner, []

    def battles_between(self, start, end):
        self.reads.append(end - start)
        return self.inner.battles_between(start, end)

    def upsert_card_daily(self, *a):
        raise AssertionError("aucune écriture en simulation")

    def __getattr__(self, name):
        return getattr(self.inner, name)


def test_dry_run_writes_nothing(tmp_path, capsys):
    store, root = _season_ready(tmp_path)
    tables = store.get_card_daily(date(2026, 11, 1), date(2026, 12, 1))
    files = _files(root)
    counting = _CountingStore(store)
    summary = analyze.run_collect(counting, NOW, root, "sha", dry_run=True)
    assert counting.reads and set(counting.reads) == {timedelta(days=1)}  # lecture jour par jour
    assert store.get_card_daily(date(2026, 11, 1), date(2026, 12, 1)) == tables and _files(root) == files
    assert summary["season_recompute"]["methods_found"] == [LEGACY] and summary["violations"] == []
    assert "2026-11-15" in summary["regenerated"] and summary["written"]
    top = [p for p in summary["preview"] if p["segment"] == 1000]
    assert len(top) == 16 and all(p["method_before"] == LEGACY and p["decks_before"] == p["decks_after"]
                                  and p["sides_raw"] == 17 for p in top)
    analyze.print_summary(summary)
    out = capsys.readouterr().out
    assert "SIMULATION" in out and "recalcul de saison 2026-11" in out and "16 / 16" in out
    assert "violation" in out
    argv = ["--storage", "files", "--data-dir", str(tmp_path / "db"), "--root", str(root),
            "--now", "2026-11-19T03:50:00Z", "--dry-run"]
    assert analyze.main(argv) == 0
    assert store.get_card_daily(date(2026, 11, 1), date(2026, 12, 1)) == tables and _files(root) == files


def test_dry_run_reports_invariant_violation(tmp_path, monkeypatch):
    store, root = _season_ready(tmp_path)
    monkeypatch.setattr(analyze, "row_invariants", lambda *a, **k: ["violation simulée"])
    summary = analyze.run_collect(store, NOW, None, None, dry_run=True)
    assert summary["violations"] == ["violation simulée"]
    with pytest.raises(RuntimeError):
        analyze.run_collect(store, NOW, None, None)
    assert store.card_daily_methods("2026-11") == {LEGACY}  # rien n'est écrit


def test_preview_workflow_uses_dry_run():
    text = (analyze.Path(__file__).resolve().parents[1] / ".github" / "workflows" / "analyze-preview.yml").read_text()
    assert "--dry-run" in text and "tracker.analyze" in text and "schedule" not in text
