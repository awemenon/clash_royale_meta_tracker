"""T29 : `tracker.analyze`, métriques quotidiennes (spec v2.5 §10.9, M28–M34, M41)."""

from __future__ import annotations

import random
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from tracker import analyze, config
from tracker import demo_aggregates as demo
from tracker.ids import battle_id, deck_hash
from tracker.models import BattleRow, RunMetrics, RunStatus
from tracker.storage.files import FileStorage

T0 = datetime(2026, 11, 13, 12, 0, tzinfo=timezone.utc)
TYPE = config.CARD_STATS_BATTLE_TYPES[0]
ALPHABET = "0289PYLQGRJCUV"
DECK_1 = tuple(range(26000000, 26000008))
DECK_2 = tuple(range(26000010, 26000018))  # aucune carte commune avec DECK_1
DECK_SHARED = tuple(range(26000004, 26000012))  # 4 cartes communes avec DECK_1, 2 avec DECK_2


def tag(n: int) -> str:
    out = ""
    for _ in range(8):
        out += ALPHABET[n % len(ALPHABET)]
        n //= len(ALPHABET)
    return "#" + out


def mk(
    t: datetime, p: tuple[str, int | None, tuple[int, ...]], q: tuple[str, int | None, tuple[int, ...]],
    winner_is_p: bool | None = True, *, variants: tuple[int | None, int | None] = (None, None),
    kind: str = TYPE,
) -> BattleRow:
    """Combat entre p et q (tag, rang, deck) ; `winner_is_p = None` → égalité."""
    (ta, ra, da, va), (tb, rb, db, vb) = sorted([(*p, variants[0]), (*q, variants[1])])
    if winner_is_p is None:
        winner = 0
    else:
        winner = 1 if (ta == p[0]) == winner_is_p else 2
    crowns = {0: (1, 1), 1: (2, 0), 2: (0, 2)}[winner]
    return BattleRow(
        battle_id=battle_id(t, kind, ta, tb), battle_time=t, battle_type=kind, tag_a=ta, tag_b=tb,
        crowns_a=crowns[0], crowns_b=crowns[1], winner=winner, deck_a=tuple(sorted(da)),
        deck_b=tuple(sorted(db)), deck_hash_a=deck_hash(da), deck_hash_b=deck_hash(db),
        variants_a=va, variants_b=vb, rank_a=ra, rank_b=rb,
    )


def rows_of(battles, **kw):
    return analyze.daily_rows(analyze.compute_daily(battles, **kw), "h", T0)


def totals_by_seg(totals, day=T0.date()):
    return {r["segment"]: r for r in totals if r["day"] == day}


def card(stats, card_id, segment, day=T0.date()):
    return next((r for r in stats if (r["card_id"], r["segment"], r["day"]) == (card_id, segment, day)), None)


# --------------------------------------------------------------------------- M28, M29


def test_sides_rank_40_vs_700():
    stats, totals = rows_of([mk(T0, (tag(1), 40, DECK_1), (tag(2), 700, DECK_2))])
    t = totals_by_seg(totals)
    assert {s: t[s]["decks"] for s in t} == {100: 1, 500: 1, 1000: 2}
    assert card(stats, DECK_1[0], 100)["appearances"] == 1  # côté 40 partout
    assert card(stats, DECK_2[0], 100) is None and card(stats, DECK_2[0], 500) is None
    assert card(stats, DECK_2[0], 1000)["losses"] == 1  # côté 700 en Top 1000 seulement
    # côté 40 face à un 700 : hors segment en Top 100 et 500, dans le segment en Top 1000
    assert {s: t[s]["sides_unranked"] for s in t} == {100: 1, 500: 1, 1000: 0}
    assert card(stats, DECK_1[0], 100)["wins_opp_out"] == 1
    assert card(stats, DECK_1[0], 1000)["wins_opp_out"] == 0


def test_ranked_vs_unranked_one_deck():
    stats, totals = rows_of([mk(T0, (tag(1), 300, DECK_1), (tag(2), None, DECK_2), False)])
    t = totals_by_seg(totals)[1000]
    assert (t["decks"], t["sides_unranked"], t["losses"], t["losses_opp_out"]) == (1, 1, 1, 1)
    assert totals_by_seg(totals)[100]["decks"] == 0  # ligne de totaux présente à decks = 0
    assert card(stats, DECK_2[0], 1000) is None  # le côté non classé n'est pas un deck compté


def test_rank_beyond_target_is_not_counted():
    _, totals = rows_of([mk(T0, (tag(1), 1001, DECK_1), (tag(2), 5, DECK_2))])
    t = totals_by_seg(totals)
    assert t[1000]["decks"] == 1 and t[100]["sides_unranked"] == 1


def test_sides_unranked_spec_example():
    """§10.7 : 40 contre 400 ; 300 contre un sans rang ; 600 contre 800."""
    battles = [
        mk(T0, (tag(1), 40, DECK_1), (tag(2), 400, DECK_2)),
        mk(T0 + timedelta(minutes=5), (tag(3), 300, DECK_1), (tag(4), None, DECK_2)),
        mk(T0 + timedelta(minutes=10), (tag(5), 600, DECK_1), (tag(6), 800, DECK_2)),
    ]
    t = totals_by_seg(rows_of(battles)[1])
    assert [(t[s]["decks"], t[s]["sides_unranked"]) for s in (100, 500, 1000)] == [(1, 1), (3, 1), (5, 1)]


def test_sides_unranked_capped_opponent_and_draw():
    """Adversaire ≤ S écarté par le plafond : pas hors segment ; nul hors segment : dans
    sides_unranked et draws, pas dans *_opp_out."""
    p, q = tag(1), tag(2)
    battles = [mk(T0 + timedelta(minutes=i), (q, 200, DECK_2), (tag(100 + i), None, DECK_SHARED))
               for i in range(config.PER_PLAYER_DAILY_CAP)]  # q atteint son plafond avec des combats plus récents
    battles.append(mk(T0 - timedelta(hours=1), (p, 50, DECK_1), (q, 200, DECK_2)))
    battles.append(mk(T0 - timedelta(hours=2), (p, 50, DECK_1), (tag(99), None, DECK_2), None))
    stats, totals = rows_of(battles)
    t500 = totals_by_seg(totals)[500]
    assert t500["sides_capped"] == 1  # le côté q du combat contre p
    # côté p (Top 500) : face à q (200 ≤ 500, écarté) → dans le segment ; face à X (nul) → hors segment
    t100 = totals_by_seg(totals)[100]
    assert (t100["decks"], t100["sides_unranked"], t100["draws"]) == (2, 2, 1)
    assert (t100["wins_opp_out"], t100["losses_opp_out"]) == (1, 0)  # q (200) est hors Top 100
    p_card = card(stats, DECK_1[0], 500)
    assert (p_card["wins"], p_card["draws"], p_card["wins_opp_out"]) == (1, 1, 0)


# --------------------------------------------------------------------------- M30


def _twelve(p: str, same_time: bool = False):
    battles = []
    for i in range(12):
        t = T0 if same_time else T0 + timedelta(minutes=i)
        battles.append(mk(t, (p, 10, DECK_1), (tag(200 + i), None, DECK_2)))
    return battles


def test_cap_keeps_ten_most_recent():
    battles = _twelve(tag(1))
    counts = analyze.compute_daily(battles)
    t = counts.totals[("2026-11", T0.date(), 100)]
    assert (t["decks"], t["sides_capped"]) == (10, 2)
    counted, capped = analyze.apply_cap(
        [s for b in battles for s in analyze.sides_of(b)], config.PER_PLAYER_DAILY_CAP, True)
    assert sorted(s.battle_time for s in capped) == [T0, T0 + timedelta(minutes=1)]


def test_cap_tie_broken_by_battle_id():
    battles = _twelve(tag(1), same_time=True)
    sides = [s for b in battles for s in analyze.sides_of(b)]
    counted, capped = analyze.apply_cap(sides, config.PER_PLAYER_DAILY_CAP, True)
    ids = sorted(b.battle_id for b in battles)
    assert sorted(s.battle_id for s in counted) == ids[:10]
    assert sorted(s.battle_id for s in capped) == ids[10:]


def test_cap_disabled():
    t = analyze.compute_daily(_twelve(tag(1)), cap_enabled=False).totals[("2026-11", T0.date(), 100)]
    assert (t["decks"], t["sides_capped"]) == (12, 0)


def test_cap_is_per_player_and_per_utc_day():
    p, q = tag(1), tag(2)
    battles = [mk(T0 + timedelta(minutes=i), (p, 10, DECK_1), (q, 20, DECK_2)) for i in range(5)]
    counts = analyze.compute_daily(battles, cap=3)
    t = counts.totals[("2026-11", T0.date(), 100)]
    assert (t["decks"], t["sides_capped"]) == (6, 4)  # 3 par joueur
    late = [replace(b, battle_time=b.battle_time + timedelta(hours=13)) for b in battles[:2]]  # lendemain
    counts = analyze.compute_daily(battles[:3] + late, cap=3)
    assert counts.totals[("2026-11", T0.date(), 100)]["sides_capped"] == 0


# --------------------------------------------------------------------------- M34


def test_mirror_both_counted():
    stats, _ = rows_of([mk(T0, (tag(1), 10, DECK_1), (tag(2), 20, DECK_SHARED))])
    c = card(stats, DECK_1[4], 100)  # carte des deux decks
    assert (c["appearances"], c["mirror_appearances"], c["wins"], c["losses"]) == (2, 2, 0, 0)
    assert analyze.card_metrics(c, 2)["games_wr"] == 0 and analyze.card_metrics(c, 2)["winrate"] is None


def test_mirror_unranked_opponent():
    stats, _ = rows_of([mk(T0, (tag(1), 10, DECK_1), (tag(2), None, DECK_SHARED))])
    c = card(stats, DECK_1[4], 1000)
    assert (c["appearances"], c["mirror_appearances"]) == (1, 1)


def test_draw():
    stats, totals = rows_of([mk(T0, (tag(1), 10, DECK_1), (tag(2), None, DECK_2), None)])
    c = card(stats, DECK_1[0], 100)
    assert (c["draws"], c["wins"], c["losses"]) == (1, 0, 0)
    assert analyze.games_wr(c) == 0
    assert totals_by_seg(totals)[100]["draws"] == 1


# --------------------------------------------------------------------------- M31


def test_variants_merged():
    evo_first = 1  # 2 bits par carte, ordre trié : première carte (DECK_1[0]) en évolution
    battles = [
        mk(T0, (tag(1), 10, DECK_1), (tag(2), None, DECK_2), variants=(evo_first, None)),
        mk(T0 + timedelta(minutes=1), (tag(1), 10, DECK_1), (tag(3), None, DECK_2), variants=(0, None)),
        mk(T0 + timedelta(minutes=2), (tag(1), 10, DECK_1), (tag(4), None, DECK_2)),  # variants_x vide
        mk(T0 + timedelta(minutes=3), (tag(1), 10, DECK_1), (tag(5), None, DECK_2), variants=(2 << 2, None)),
    ]
    stats, totals = rows_of(battles)
    c = card(stats, DECK_1[0], 100)
    assert (c["appearances"], c["evo_appearances"], c["variant_known"]) == (4, 1, 3)
    assert card(stats, DECK_1[1], 100)["hero_appearances"] == 1
    assert totals_by_seg(totals)[100]["variant_known"] == 3
    assert len([r for r in stats if r["card_id"] == DECK_1[0] and r["segment"] == 100]) == 1
    m = analyze.card_metrics(c, 4)
    assert m["evo_share"] == round(1 / 3, analyze.RATIO_DIGITS)


def test_unsupported_config(monkeypatch):
    monkeypatch.setattr(config, "CARD_SPLIT_VARIANTS", True)
    with pytest.raises(ValueError):
        analyze.compute_daily([])
    monkeypatch.setattr(config, "CARD_SPLIT_VARIANTS", False)
    monkeypatch.setattr(config, "CARD_WINRATE_EXCLUDES_MIRRORS", False)
    with pytest.raises(ValueError):
        analyze.compute_daily([])


def test_draws_in_winrate_when_not_excluded(monkeypatch):
    row = {"wins": 3, "losses": 1, "draws": 2}
    assert analyze.games_wr(row) == 4
    monkeypatch.setattr(config, "CARD_WINRATE_EXCLUDES_DRAWS", False)
    assert analyze.games_wr(row) == 6


def test_other_battle_types_ignored():
    stats, totals = rows_of([mk(T0, (tag(1), 10, DECK_1), (tag(2), 20, DECK_2), kind="riverRacePvP")])
    assert stats == [] and totals == []


# --------------------------------------------------------------------------- M32


def test_season_reset_day():
    before = datetime(2026, 12, 7, 7, 59, 59, tzinfo=timezone.utc)
    after = datetime(2026, 12, 7, 8, 0, 0, tzinfo=timezone.utc)
    stats, totals = rows_of([mk(before, (tag(1), 10, DECK_1), (tag(2), 20, DECK_2)),
                             mk(after, (tag(1), 10, DECK_1), (tag(3), 20, DECK_2))])
    rows = {(r["season_id"], r["segment"]): r for r in totals}
    assert rows[("2026-11", 100)]["decks"] == 2 and rows[("2026-12", 100)]["decks"] == 2
    assert {(r["season_id"], r["partial_day"], r["hours"]) for r in totals} == {
        ("2026-11", True, 8), ("2026-12", True, 16)}
    assert analyze.day_parts(date(2026, 12, 8)) == [("2026-12", False, 24)]
    assert analyze.season_id_of(datetime(2026, 11, 2, 8, tzinfo=timezone.utc)) == "2026-11"
    assert not analyze.check_invariants(stats, totals)


def test_cap_shared_on_reset_day():
    base = datetime(2026, 12, 7, 7, 0, tzinfo=timezone.utc)
    battles = [mk(base + timedelta(minutes=30 * i), (tag(1), 10, DECK_1), (tag(50 + i), None, DECK_2))
               for i in range(4)]  # 07:00, 07:30, 08:00, 08:30
    counts = analyze.compute_daily(battles, cap=3)
    assert counts.totals[("2026-11", date(2026, 12, 7), 100)] ["sides_capped"] == 1  # 07:00 écarté
    assert counts.totals[("2026-11", date(2026, 12, 7), 100)]["decks"] == 1
    assert counts.totals[("2026-12", date(2026, 12, 7), 100)]["decks"] == 2


# --------------------------------------------------------------------------- M33 : invariants


def random_battles(n: int, seed: int = 7) -> list[BattleRow]:
    rng = random.Random(seed)
    players = [(tag(1000 + i), rng.choice([None, *range(1, 1201)])) for i in range(80)]
    pool = list(range(26000000, 26000040))
    battles, used = [], set()
    while len(battles) < n:
        (pa, ra), (pb, rb) = rng.sample(players, 2)
        t = T0 + timedelta(seconds=rng.randrange(3 * 86400))
        if (t, *sorted((pa, pb))) in used:
            continue
        used.add((t, *sorted((pa, pb))))
        variants = tuple(rng.choice([None, rng.randrange(1 << 16)]) for _ in range(2))
        battles.append(mk(t, (pa, ra, tuple(rng.sample(pool, 8))), (pb, rb, tuple(rng.sample(pool, 8))),
                          rng.choice([True, False, None]), variants=variants))
    return battles


@pytest.mark.parametrize("cap_enabled", [True, False])
def test_invariants_random(cap_enabled):
    stats, totals = rows_of(random_battles(1000), cap_enabled=cap_enabled)
    assert analyze.check_invariants(stats, totals) == []
    assert sum(r["sides_capped"] for r in totals) > 0 or not cap_enabled
    if not cap_enabled:  # recomptage direct de sides_unranked (M33 v2.5, non emboîté)
        want: dict = {}
        for b in random_battles(1000):
            for rank, opp in ((b.rank_a, b.rank_b), (b.rank_b, b.rank_a)):
                for s in config.SEGMENT_BOUNDS:
                    if rank is not None and rank <= s and not (opp is not None and opp <= s):
                        want[(b.battle_time.date(), s)] = want.get((b.battle_time.date(), s), 0) + 1
        assert {(r["day"], r["segment"]): r["sides_unranked"] for r in totals if r["sides_unranked"]} == want


def test_check_invariants_detects_violation():
    stats, totals = rows_of([mk(T0, (tag(1), 10, DECK_1), (tag(2), 20, DECK_2))])
    stats[0]["wins"] += 1
    totals[0]["sides_unranked"] = totals[0]["decks"] + 1
    errors = analyze.check_invariants(stats, totals)
    assert any("Mi ≠ A" in e for e in errors) and any("sides_unranked" in e for e in errors)


def test_cross_check_with_demo_aggregates():
    """Plafond désactivé : mêmes A, Mi, wins, losses, draws et decks que `demo_aggregates`."""
    battles = random_battles(1000, seed=11)
    stats, totals = rows_of(battles, cap_enabled=False)
    expected = demo.aggregate(battles)
    seg_name = dict(zip(config.SEGMENT_BOUNDS, demo.segment_names()))
    got_decks = {}
    for r in totals:
        key = (r["day"].isoformat(), seg_name[r["segment"]])
        got_decks[key] = got_decks.get(key, 0) + r["decks"]
    assert got_decks == {(d, s): n for d, info in expected.items() for s, n in info["decks"].items()}
    got = {}
    for r in stats:
        key = (r["day"].isoformat(), str(r["card_id"]), seg_name[r["segment"]])
        acc = got.setdefault(key, dict.fromkeys(demo.COUNT_KEYS, 0))
        for mine, theirs in (("appearances", "appearances"), ("mirror_appearances", "mirror"),
                             ("wins", "wins"), ("losses", "losses"), ("draws", "draws")):
            acc[theirs] += r[mine]
    want = {(d, c, s): v for d, info in expected.items() for c, per in info["cards"].items() for s, v in per.items()}
    assert got == want


# --------------------------------------------------------------------------- M41


def test_reference_day_and_lag():
    lag = config.CARD_DAY_CLOSE_LAG_H
    assert analyze.reference_day([datetime(2026, 11, 16, lag, 0, tzinfo=timezone.utc)]) == date(2026, 11, 15)
    assert analyze.reference_day([datetime(2026, 11, 16, lag - 1, 59, tzinfo=timezone.utc)]) == date(2026, 11, 14)
    assert analyze.reference_day([]) is None


def test_recompute_days_and_cutoff():
    cutoff = datetime(2026, 11, 2, 8, tzinfo=timezone.utc)
    assert analyze.recompute_days(date(2026, 11, 15), cutoff) == [date(2026, 11, 13), date(2026, 11, 14),
                                                                 date(2026, 11, 15)]
    # le 2 (00:00 < 08:00 de la coupure) n'est jamais recalculé
    assert analyze.recompute_days(date(2026, 11, 3), cutoff) == [date(2026, 11, 3)]


def _storage_with_runs(tmp_path, starts):
    store = FileStorage(tmp_path / "db")
    for t in starts:
        m = RunMetrics(started_at=t, trigger="schedule")
        run_id = store.begin_run(m)
        store.finish_run(replace(m, run_id=run_id, status=RunStatus.OK))
    return store


def test_run_collect_recompute_and_freeze(tmp_path):
    days = [date(2026, 11, 10) + timedelta(days=k) for k in range(6)]  # 10 → 15
    store = _storage_with_runs(tmp_path, [datetime(2026, 11, 16, 3, 17, tzinfo=timezone.utc)])
    battles = [mk(day_t, (tag(1), 10, DECK_1), (tag(2), 20, DECK_2))
               for day_t in (analyze.day_start(d) + timedelta(hours=12) for d in days)]
    for b in battles:
        b.first_run_id = 1
    store.upsert_battles(battles)
    now = datetime(2026, 11, 16, 3, 50, tzinfo=timezone.utc)
    summary = analyze.run_collect(store, now)
    assert summary["reference_day"] == "2026-11-15"
    assert summary["days"] == ["2026-11-13", "2026-11-14", "2026-11-15"]
    stats, totals = store.get_card_daily(date(2026, 11, 1), date(2026, 12, 1))
    assert sorted({r["day"] for r in totals}) == ["2026-11-13", "2026-11-14", "2026-11-15"]
    first = (stats, totals)

    # combat tardif du 12 (D − 3 si D = 15) et du 13 : seul le 13 change ; deux exécutions identiques
    late = [mk(analyze.day_start(d) + timedelta(hours=20), (tag(3), 30, DECK_2), (tag(4), None, DECK_1))
            for d in (date(2026, 11, 12), date(2026, 11, 13))]
    for b in late:
        b.first_run_id = 1
    store.upsert_battles(late)
    analyze.run_collect(store, now)
    stats2, totals2 = store.get_card_daily(date(2026, 11, 1), date(2026, 12, 1))
    assert "2026-11-12" not in {r["day"] for r in totals2}
    t13 = {r["segment"]: r["decks"] for r in totals2 if r["day"] == "2026-11-13"}
    assert t13 == {100: 3, 500: 3, 1000: 3}
    assert [r for r in totals2 if r["day"] != "2026-11-13"] == [r for r in first[1] if r["day"] != "2026-11-13"]
    analyze.run_collect(store, now)
    assert store.get_card_daily(date(2026, 11, 1), date(2026, 12, 1)) == (stats2, totals2)


def test_run_collect_without_runs(tmp_path):
    store = FileStorage(tmp_path / "db")
    assert analyze.run_collect(store, T0)["reference_day"] is None


def test_cli_files(tmp_path, capsys):
    store = _storage_with_runs(tmp_path, [datetime(2026, 11, 14, 3, 17, tzinfo=timezone.utc)])
    b = mk(T0, (tag(1), 10, DECK_1), (tag(2), None, DECK_2))
    b.first_run_id = 1
    store.upsert_battles([b])
    argv = ["--storage", "files", "--data-dir", str(tmp_path / "db"), "--now", "2026-11-14T04:00:00Z"]
    assert analyze.main(argv) == 0
    assert "D = 2026-11-13" in capsys.readouterr().out
    assert analyze.main(["--check"]) == 0
    with pytest.raises(SystemExit):
        analyze.main(["--storage", "files"])
