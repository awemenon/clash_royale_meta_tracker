"""L84 (D99, E1) : de l'entrée de battlelog au snapshot, les héros (`evolutionLevel = 2`) sont
comptés en héros, pas en évolution (M14 v2.12, M31)."""

from __future__ import annotations

import copy
import json
from dataclasses import replace
from datetime import date, datetime, timezone

from conftest import TAG_A, TAG_B
from tracker import analyze, config
from tracker.models import RunMetrics, RunStatus
from tracker.normalize import normalize_battle, unpack_variants
from tracker.storage.files import FileStorage

RANKS = {TAG_A: 5, TAG_B: 50}
DAY = date(2026, 11, 10)
RUN_AT = datetime(2026, 11, 11, 3, 17, tzinfo=timezone.utc)
NOW = datetime(2026, 11, 11, 4, 0, tzinfo=timezone.utc)
HOG, MUSKETEER, ICE_SPIRIT = 26000021, 26000014, 26000038  # côté A (TAG_A)
OPP_EVO = 26000015  # côté B (TAG_B)


def _set(player, card_id, evolution):
    card = next(c for c in player["cards"] if c["id"] == card_id)
    if evolution is None:
        card.pop("evolutionLevel", None)
    else:
        card["evolutionLevel"] = evolution


def _entries(log_a):
    """B1 : Hog héros, Musketeer évolution / adversaire évolution.
    B2 : Hog normale, Musketeer héros / adversaire héros.
    B3 : une carte du côté A à `evolutionLevel = 3` → côté A inconnu ; adversaire évolution."""
    b1, b2 = copy.deepcopy(log_a[0]), copy.deepcopy(log_a[1])
    _set(b1["team"][0], HOG, 2)
    _set(b1["team"][0], MUSKETEER, 1)
    _set(b1["opponent"][0], OPP_EVO, 1)
    _set(b2["team"][0], HOG, None)
    _set(b2["team"][0], MUSKETEER, 2)
    _set(b2["opponent"][0], OPP_EVO, 2)
    b3 = copy.deepcopy(b1)
    b3["battleTime"] = "20261110T120000.000Z"
    _set(b3["team"][0], ICE_SPIRIT, 3)
    return [b1, b2, b3]


def _store(tmp_path, log_a):
    store = FileStorage(tmp_path / "db")
    m = RunMetrics(started_at=RUN_AT, trigger="schedule")
    run_id = store.begin_run(m)
    store.finish_run(replace(m, run_id=run_id, status=RunStatus.OK))
    rows = [normalize_battle(e, TAG_A, RANKS, run_id) for e in _entries(log_a)]
    store.upsert_battles(rows)
    store.upsert_quality_daily(DAY, {"is_valid": True, "reasons": []})
    return store, rows


def test_rows_store_hero_as_2_and_unknown_as_empty(tmp_path, log_a):
    _, rows = _store(tmp_path, log_a)
    b1, b2, b3 = rows
    assert b1.tag_a == TAG_A
    deck = b1.deck_a
    v1 = dict(zip(deck, unpack_variants(b1.variants_a), strict=True))
    assert (v1[HOG], v1[MUSKETEER]) == (2, 1)
    v2 = dict(zip(deck, unpack_variants(b2.variants_a), strict=True))
    assert (v2[HOG], v2[MUSKETEER]) == (0, 2)
    assert dict(zip(b2.deck_b, unpack_variants(b2.variants_b), strict=True))[OPP_EVO] == 2
    assert b3.variants_a is None and b3.variants_b is not None


def test_daily_stats_and_snapshot_count_heroes(tmp_path, log_a):
    store, _ = _store(tmp_path, log_a)
    summary = analyze.run_collect(store, NOW, root=tmp_path / "out")
    assert summary["reference_day"] == DAY.isoformat()
    stats, _ = store.get_card_daily(DAY, date(2026, 11, 11))
    seg = max(config.SEGMENT_BOUNDS)
    by_card = {r["card_id"]: r for r in stats if r["segment"] == seg and r["day"] == DAY.isoformat()}
    got = {c: (by_card[c]["appearances"], by_card[c]["variant_known"], by_card[c]["evo_appearances"],
               by_card[c]["hero_appearances"]) for c in (HOG, MUSKETEER, OPP_EVO)}
    assert got == {HOG: (3, 2, 0, 1), MUSKETEER: (3, 2, 1, 1), OPP_EVO: (3, 3, 2, 1)}
    assert sum(r["hero_appearances"] for r in stats) > 0

    snap = json.loads((tmp_path / "out" / config.DATA_SNAPSHOTS_DIR / f"{DAY.isoformat()}.json").read_text())
    cards = {c["card_id"]: c for c in snap["segments"][str(seg)]["windows"]["1"]["cards"]}
    assert (cards[HOG]["evo_share"], cards[HOG]["hero_share"]) == (0.0, 0.5)
    assert (cards[MUSKETEER]["evo_share"], cards[MUSKETEER]["hero_share"]) == (0.5, 0.5)
    assert cards[OPP_EVO]["evo_share"] == round(2 / 3, analyze.RATIO_DIGITS)
    assert cards[OPP_EVO]["hero_share"] == round(1 / 3, analyze.RATIO_DIGITS)
