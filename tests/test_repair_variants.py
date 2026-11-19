"""L84 (D99, E1) : réparation de `variants_a/b` depuis l'archive M16, puis `card_daily_*`."""

from __future__ import annotations

import copy
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from conftest import TAG_A, TAG_B
from tracker import analyze, normalize, repair_variants
from tracker.archive import ArchiveWriter
from tracker.models import RunMetrics, RunStatus
from tracker.normalize import normalize_battle
from tracker.repair_variants import (
    ABSENT,
    AMBIGUOUS,
    FIX,
    MISMATCH,
    OK,
    legacy_card_variant,
    legacy_variants,
    plan_one,
)
from tracker.storage.files import FileStorage

RANKS = {TAG_A: 5, TAG_B: 50}
DAY = date(2026, 11, 10)
OLD_DAY = date(2026, 11, 3)  # combat lu dans un log, jour jamais calculé par M41
RUN_AT = datetime(2026, 11, 11, 3, 17, tzinfo=timezone.utc)
NOW = datetime(2026, 11, 11, 4, 0, tzinfo=timezone.utc)
HOG, MUSKETEER, OPP_EVO = 26000021, 26000014, 26000015


@pytest.mark.parametrize(
    "evolution,expected",
    [(None, 0), (0, 0), (1, 1), (2, 1), (3, 1), (-1, None), ("2", None), (True, None)],
)
def test_legacy_rule_is_the_old_code(evolution, expected):
    card = {"id": 1} if evolution is None else {"id": 1, "evolutionLevel": evolution}
    assert legacy_card_variant(card) == expected


def _set(player, card_id, evolution):
    card = next(c for c in player["cards"] if c["id"] == card_id)
    card["evolutionLevel"] = evolution


def _entries(log_a):
    b1, b2 = copy.deepcopy(log_a[0]), copy.deepcopy(log_a[1])
    _set(b1["team"][0], HOG, 2)  # héros
    _set(b2["opponent"][0], OPP_EVO, 2)
    b3 = copy.deepcopy(log_a[0])  # évolution seulement : ancienne et nouvelle règles d'accord
    b3["battleTime"] = "20261110T120000.000Z"
    b4 = copy.deepcopy(b1)
    b4["battleTime"] = "20261103T120000.000Z"
    return [b1, b2, b3, b4]


def _legacy_row(entry, observer=TAG_A, run_id=1):
    row = normalize_battle(entry, observer, RANKS, run_id)
    va, vb = legacy_variants(entry)
    return replace(row, variants_a=va, variants_b=vb)


# --------------------------------------------------------------------------- plan (pur)


def test_plan_one_statuses(log_a):
    b1 = _entries(log_a)[0]
    legacy = _legacy_row(b1)
    new = normalize_battle(b1, TAG_A, RANKS, 1)
    assert legacy.variants_a != new.variants_a and legacy.variants_b == new.variants_b
    assert plan_one(None, [(TAG_A, b1)]) == (ABSENT, None)
    status, fix = plan_one(legacy, [(TAG_A, b1)])
    assert status == FIX
    assert (fix.old_a, fix.old_b, fix.new_a, fix.new_b) == (
        legacy.variants_a, legacy.variants_b, new.variants_a, new.variants_b)
    assert plan_one(new, [(TAG_A, b1), (TAG_B, b1)]) == (OK, None)  # déjà réparé
    assert plan_one(replace(legacy, variants_a=0), [(TAG_A, b1)]) == (MISMATCH, None)  # écrit autrement
    assert plan_one(replace(legacy, crowns_a=9), [(TAG_A, b1)]) == (MISMATCH, None)  # autre contenu
    other = copy.deepcopy(b1)
    _set(other["team"][0], HOG, 1)  # même valeur ancienne (1), nouvelle valeur différente
    assert plan_one(legacy, [(TAG_A, b1), (TAG_B, other)]) == (AMBIGUOUS, None)


def test_plan_one_unknown_value_empties_side(log_a):
    entry = copy.deepcopy(log_a[0])
    _set(entry["team"][0], HOG, 3)
    status, fix = plan_one(_legacy_row(entry), [(TAG_A, entry)])
    assert status == FIX and fix.new_a is None and fix.old_a is not None


# --------------------------------------------------------------------------- bout en bout


def _archive(tmp_path, entries, ids):
    path = tmp_path / "archives" / "run-1-20261111T031700Z.jsonl.gz"
    with ArchiveWriter(path) as writer:
        writer.write("meta", run_id=1, started_at=RUN_AT, trigger="schedule")
        for entry, battle_id in zip(entries, ids, strict=True):
            writer.write("battle", observer=TAG_A, battle_id=battle_id, body=entry)
    return path.parent


def _heavy(run_id):
    """D108 : 12 parties de plus pour TAG_A le jour DAY (hors archive), d'où des poids < 1 (10/14…)."""
    from test_analyze_daily import DECK_1, DECK_2, mk, tag

    out = []
    for i in range(12):
        b = mk(datetime(2026, 11, 10, 15, i, tzinfo=timezone.utc), (TAG_A, RANKS[TAG_A], DECK_1),
               (tag(800 + i), None, DECK_2), i % 3 != 0)
        b.first_run_id = run_id
        out.append(b)
    return out


def _world(tmp_path, log_a, root="db", heavy=False):
    """Base écrite avec l'ancienne règle (comme en production avant L84), analysée, et archive."""
    store = FileStorage(tmp_path / root)
    m = RunMetrics(started_at=RUN_AT, trigger="schedule")
    run_id = store.begin_run(m)
    store.finish_run(replace(m, run_id=run_id, status=RunStatus.OK))
    entries = _entries(log_a)
    rows = [_legacy_row(e, run_id=run_id) for e in entries]
    store.upsert_battles(rows + (_heavy(run_id) if heavy else []))
    for d in (DAY, OLD_DAY):
        store.upsert_quality_daily(d, {"is_valid": True, "reasons": []})
    analyze.run_collect(store, NOW)
    return store, _archive(tmp_path, entries, [r.battle_id for r in rows]), rows


def _truth(tmp_path, log_a, heavy=False):
    """Même base écrite directement avec la règle corrigée."""
    store = FileStorage(tmp_path / "truth")
    m = RunMetrics(started_at=RUN_AT, trigger="schedule")
    run_id = store.begin_run(m)
    store.finish_run(replace(m, run_id=run_id, status=RunStatus.OK))
    store.upsert_battles([normalize_battle(e, TAG_A, RANKS, run_id) for e in _entries(log_a)]
                         + (_heavy(run_id) if heavy else []))
    analyze.run_collect(store, NOW)
    return store


def _cmp(rows):
    return sorted(({k: v for k, v in r.items() if k != "computed_at"} for r in rows), key=lambda r: sorted(r.items()))


def test_dry_run_writes_nothing(tmp_path, log_a, capsys):
    store, archives, _ = _world(tmp_path, log_a)
    before = (store.all_battles(), store.get_card_daily(OLD_DAY, NOW.date()))
    argv = ["--storage", "files", "--data-dir", str(tmp_path / "db"), "--archives", str(archives), "--dry-run"]
    assert repair_variants.main(argv, now=NOW) == 0
    out = capsys.readouterr().out
    assert "SIMULATION" in out and "3 prévues, 0 appliquées" in out
    fresh = FileStorage(tmp_path / "db")
    assert (fresh.all_battles(), fresh.get_card_daily(OLD_DAY, NOW.date())) == before


@pytest.mark.parametrize("heavy", [False, True], ids=["poids_1", "pondere"])
def test_repair_matches_fixed_code_and_is_idempotent(tmp_path, log_a, heavy):
    """T55 : sur une base pondérée aussi, seules les colonnes de variantes changent (comparées en
    `Decimal`), et le résultat égale un calcul direct avec la règle corrigée."""
    store, archives, rows = _world(tmp_path, log_a, heavy=heavy)
    if heavy:
        _, totals = store.get_card_daily(DAY, DAY + timedelta(days=1))
        assert any(r["decks"] < r["sides_raw"] for r in totals)
    stats, _ = store.get_card_daily(DAY, DAY + timedelta(days=1))
    assert sum(r["hero_appearances"] for r in stats) == 0  # le bug

    summary = repair_variants.run(store, [str(archives)], NOW, dry_run=False, since=None, skip_analyze=False)
    assert summary["status"] == {FIX: 3, OK: 1}
    assert summary["fixes_applied"] == 3 and summary["hero_cards_fixed"] == 3
    assert "other_columns" not in summary["analyze"]["stats"]
    assert summary["analyze"]["stats"]["variants_only"] > 0

    truth = _truth(tmp_path, log_a, heavy)
    fixed = FileStorage(tmp_path / "db")
    assert fixed.all_battles() == truth.all_battles()
    got, want = fixed.get_card_daily(OLD_DAY, NOW.date()), truth.get_card_daily(OLD_DAY, NOW.date())
    assert (_cmp(got[0]), _cmp(got[1])) == (_cmp(want[0]), _cmp(want[1]))
    hog = [r for r in got[0] if r["card_id"] == HOG and r["day"] == DAY.isoformat()]
    weight = analyze.round_weight(analyze.weight_of(15 if heavy else 3))
    assert hog and all(r["hero_appearances"] == weight and r["evo_appearances"] == 0 for r in hog)
    assert all(r["method"] == analyze.config.CARD_STATS_METHOD for r in (*got[0], *got[1]))
    # le jour du combat ancien (jamais calculé par M41) n'est pas créé
    assert OLD_DAY.isoformat() not in {r["day"] for r in got[1]}

    again = repair_variants.run(fixed, [str(archives)], NOW, dry_run=False, since=None, skip_analyze=False)
    assert again["status"] == {OK: 4} and again["fixes_applied"] == 0
    assert again["analyze"]["stats"] == {"added": 0, "removed": 0}


def test_since_and_skip_analyze(tmp_path, log_a):
    store, archives, rows = _world(tmp_path, log_a)
    summary = repair_variants.run(store, [str(archives)], NOW, dry_run=False, since=DAY, skip_analyze=True)
    assert summary["status"] == {FIX: 2, OK: 1, "before_since": 1}
    assert "analyze" not in summary
    old = FileStorage(tmp_path / "db").get_battles([rows[3].battle_id])[rows[3].battle_id]
    assert old.variants_a == rows[3].variants_a  # avant --since : intact


def test_write_skips_rows_changed_after_plan(tmp_path, log_a, monkeypatch):
    store, archives, rows = _world(tmp_path, log_a)
    real = repair_variants.build_plan

    def plan_then_concurrent_write(storage, paths, since=None):
        plan = real(storage, paths, since)
        battles = storage._table("battles")
        battles[str(rows[0].battle_id)]["variants_a"] = 0  # écriture concurrente entre plan et écriture
        return plan

    monkeypatch.setattr(repair_variants, "build_plan", plan_then_concurrent_write)
    summary = repair_variants.run(store, [str(archives)], NOW, dry_run=False, since=None, skip_analyze=True)
    assert summary["fixes_planned"] == 3 and summary["fixes_applied"] == 2


def test_cli_errors(tmp_path):
    with pytest.raises(SystemExit):
        repair_variants.main(["--storage", "files", "--data-dir", str(tmp_path)])  # sans --archives
    with pytest.raises(SystemExit):
        repair_variants.main(["--storage", "files", "--archives", str(tmp_path)])  # sans --data-dir
    assert repair_variants.main(["--check"]) == 0
    assert repair_variants.main(["--storage", "files", "--data-dir", str(tmp_path / "db"),
                                 "--archives", str(tmp_path / "absent")], now=NOW) == 1


def test_normalize_default_rule_unchanged_by_legacy_argument(log_a):
    cards = sorted(_entries(log_a)[0]["team"][0]["cards"], key=lambda c: c["id"])
    assert normalize.pack_variants(cards) != normalize.pack_variants(cards, legacy_card_variant)


def test_workflow_is_manual_and_dry_run_by_default():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / ".github/workflows/repair-variants.yml").read_text()
    head = text[text.index("\non:\n"):text.index("\npermissions:")]
    assert "workflow_dispatch:" in head and "schedule" not in head and "push" not in head
    dry = text[text.index("dry_run:"):text.index("releases:")]
    assert "default: true" in dry
    assert "github.ref == 'refs/heads/main'" in text
    assert "python -m tracker.repair_variants --storage postgres --archives archives $FLAG" in text
