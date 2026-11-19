"""T29, T50 : `tracker.analyze`, métriques quotidiennes pondérées (spec v2.13 §10.9, M28–M34, M41)."""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction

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


def test_sides_unranked_weighted_opponent_and_draw():
    """Un adversaire ≤ S est dans le segment quel que soit son poids ; nul hors segment : dans
    sides_unranked et draws, pas dans *_opp_out (v2.13 : plus aucun côté écarté)."""
    p, q = tag(1), tag(2)
    battles = [mk(T0 + timedelta(minutes=i), (q, 200, DECK_2), (tag(100 + i), None, DECK_SHARED))
               for i in range(config.PER_PLAYER_DAILY_CAP)]  # q : 11 parties ce jour → w = 10/11
    battles.append(mk(T0 - timedelta(hours=1), (p, 50, DECK_1), (q, 200, DECK_2)))
    battles.append(mk(T0 - timedelta(hours=2), (p, 50, DECK_1), (tag(99), None, DECK_2), None))
    stats, totals = rows_of(battles)
    t500 = totals_by_seg(totals)[500]
    assert t500["sides_raw"] == 13 and t500["decks"] == Decimal("12.000000")  # 2 + 11 × 10/11
    assert t500["losses"] == analyze.round_weight(Fraction(10, 11))  # q perd contre p, avec son poids
    # côté p (Top 500) : face à q (200 ≤ 500) → dans le segment ; face à X (nul) → hors segment
    t100 = totals_by_seg(totals)[100]
    assert (t100["decks"], t100["sides_unranked"], t100["draws"]) == (2, 2, 1)
    assert (t100["wins_opp_out"], t100["losses_opp_out"]) == (1, 0)  # q (200) est hors Top 100
    p_card = card(stats, DECK_1[0], 500)
    assert (p_card["wins"], p_card["draws"], p_card["wins_opp_out"]) == (1, 1, 0)


def test_sides_unranked_with_heavy_player():
    """§10.9 Côtés : avec un joueur à 20 parties, 0,5 deck et sides_unranked = 0,5 par partie."""
    battles = [mk(T0 + timedelta(minutes=i), (tag(1), 300, DECK_1), (tag(500 + i), None, DECK_2))
               for i in range(20)]
    one = analyze.compute_daily(battles[:1]).totals[("2026-11", T0.date(), 1000)]
    assert (one["decks"], one["sides_unranked"]) == (1, 1)
    t = analyze.compute_daily(battles).totals[("2026-11", T0.date(), 1000)]
    assert (t["decks"], t["sides_unranked"], t["sides_raw"]) == (10, 10, 20)
    assert {w for _, w in analyze.side_weights(_sides(battles))} == {Fraction(1, 2)}


# --------------------------------------------------------------------------- M30 (v2.13 : pondération)


def _games(p: str, n: int, rank: int | None = 10, start: datetime = T0, ranks=None, opp_base: int = 20000):
    """`n` parties de `p` contre des adversaires sans rang, une par minute à partir de `start`."""
    out = []
    for i in range(n):
        r = rank if ranks is None else ranks[i]
        out.append(mk(start + timedelta(minutes=i), (p, r, DECK_1), (tag(opp_base + i), None, DECK_2)))
    return out


def _sides(battles):
    return [s for b in battles for s in analyze.sides_of(b)]


@pytest.mark.parametrize("n, weight", [(1, Fraction(1)), (10, Fraction(1)), (12, Fraction(10, 12)),
                                       (20, Fraction(1, 2)), (50, Fraction(1, 5))])
def test_weight_by_player_day(n, weight):
    """§10.9 Pondération (M30) : poids `min(1, 10 / n)`, poids total `min(n, 10)`, tous les côtés comptés."""
    battles = _games(tag(1), n)
    weights = analyze.side_weights(_sides(battles))
    assert len(weights) == n and {w for _, w in weights} == {weight}
    assert sum(w for _, w in weights) == min(n, config.PER_PLAYER_DAILY_CAP)
    counts = analyze.compute_daily(battles)
    t = counts.totals[("2026-11", T0.date(), 100)]
    assert t["decks"] == min(n, 10) and t["sides_raw"] == n and t["decks_w2"] == n * weight * weight
    assert counts.player_days == [(n, Fraction(min(n, 10)))]
    _, totals = analyze.daily_rows(counts, "h", T0)
    row = totals_by_seg(totals)[100]
    assert row["decks"] == Decimal(min(n, 10)) and isinstance(row["sides_raw"], int)
    assert row["method"] == config.CARD_STATS_METHOD == "player_weight_v1"
    assert "sides_capped" not in row and 0 < weight <= 1
    if n == 12:
        assert analyze.round_weight(weight) == Decimal("0.833333")
        assert round(analyze.weight_removed_share(row["decks"], row["sides_raw"]), 6) == 0.166667


def test_weight_rank_filled_later():
    """§10.9 Poids et rang : 12 combats dont 3 sans rang stocké → n = 9, poids 1 ; rangs remplis plus tard
    (M10) → n = 10 puis 12 (0,833333)."""
    p = tag(1)
    t = analyze.compute_daily(_games(p, 12, ranks=[10] * 9 + [None] * 3)).totals[("2026-11", T0.date(), 100)]
    assert (t["decks"], t["sides_raw"], t["decks_w2"]) == (9, 9, 9)
    t = analyze.compute_daily(_games(p, 12, ranks=[10] * 10 + [None] * 2)).totals[("2026-11", T0.date(), 100)]
    assert (t["decks"], t["sides_raw"]) == (10, 10)
    t = analyze.compute_daily(_games(p, 12)).totals[("2026-11", T0.date(), 100)]
    assert (t["decks"], t["sides_raw"], t["decks_w2"]) == (10, 12, 12 * Fraction(10, 12) ** 2)


def test_weight_order_and_time_independent():
    """§10.9 Déterminisme : permuter les combats (3 permutations) ou changer leurs heures dans la journée
    ne change aucune ligne."""
    battles = heavy_battles(600)
    ref = rows_of(battles)
    rng = random.Random(5)
    for _ in range(3):
        shuffled = battles[:]
        rng.shuffle(shuffled)
        assert rows_of(shuffled) == ref
    moved = [replace(b, battle_time=analyze.day_start(b.battle_time.date()) + timedelta(seconds=(i * 7919) % 86400))
             for i, b in enumerate(battles)]
    assert rows_of(moved) == ref


def test_weight_disabled():
    """`PER_PLAYER_DAILY_CAP_ENABLED = false` : poids 1, decks = sides_raw, Σw² = Σw."""
    counts = analyze.compute_daily(_games(tag(1), 12), cap_enabled=False)
    t = counts.totals[("2026-11", T0.date(), 100)]
    assert (t["decks"], t["sides_raw"], t["decks_w2"]) == (12, 12, 12)
    stats, totals = analyze.daily_rows(counts, "h", T0)
    assert analyze.row_invariants(counts, stats, totals, cap_enabled=False) == []
    assert all(r["games_wr_w2"] == analyze.games_wr(r) for r in stats)


def test_weight_is_per_player_and_per_utc_day():
    p, q = tag(1), tag(2)
    battles = [mk(T0 + timedelta(minutes=i), (p, 10, DECK_1), (q, 20, DECK_2)) for i in range(5)]
    t = analyze.compute_daily(battles, cap=3).totals[("2026-11", T0.date(), 100)]
    assert (t["decks"], t["sides_raw"]) == (6, 10)  # poids total 3 par joueur
    late = [replace(b, battle_time=b.battle_time + timedelta(hours=13)) for b in battles[:2]]  # lendemain
    t = analyze.compute_daily(battles[:3] + late, cap=3).totals[("2026-11", T0.date(), 100)]
    assert (t["decks"], t["sides_raw"]) == (6, 6)


def test_two_ranked_players_weights():
    """§10.7, §10.9 Cas limites : P (20 parties, w = 0,5) bat Q (5 parties, w = 1), tous deux dans S :
    decks +1,5, wins +0,5, losses +1 ; strate « dans le segment » +0,5 victoire et +1 défaite."""
    p, q = tag(1), tag(2)
    match = mk(T0, (p, 10, DECK_1), (q, 20, DECK_2), True)
    others = _games(p, 19, start=T0 + timedelta(hours=1))
    others += _games(q, 4, rank=20, start=T0 + timedelta(hours=2), opp_base=40000)
    before = analyze.compute_daily(others).totals[("2026-11", T0.date(), 100)]
    after = analyze.compute_daily([match, *others]).totals[("2026-11", T0.date(), 100)]
    p_weight = Fraction(1, 2)
    assert after["decks"] - before["decks"] == Fraction(3, 2) + 19 * (p_weight - Fraction(10, 19))
    assert (after["decks"], after["sides_raw"]) == (15, 25)
    win_in = after["wins"] - after["wins_opp_out"]
    loss_in = after["losses"] - after["losses_opp_out"]
    assert (win_in, loss_in) == (Fraction(1, 2), 1)
    assert (before["wins"] - before["wins_opp_out"], before["losses"] - before["losses_opp_out"]) == (0, 0)
    ref = analyze.references(after)
    assert ref["ref_wr_in_n"] == Fraction(3, 2) and round(ref["ref_wr_in"], 6) == round(1 / 3, 6)


def test_reset_day_weight_shared():
    """§10.7 Jour du reset : 6 parties avant 08:00, 14 après → n = 20, w = 0,5 ; 3 et 7 decks pondérés."""
    p = tag(1)
    battles = _games(p, 6, start=datetime(2026, 12, 7, 1, 0, tzinfo=timezone.utc))
    battles += _games(p, 14, start=datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc), opp_base=30000)
    counts = analyze.compute_daily(battles)
    assert counts.totals[("2026-11", date(2026, 12, 7), 100)]["decks"] == 3
    assert counts.totals[("2026-12", date(2026, 12, 7), 100)]["decks"] == 7
    assert counts.totals[("2026-11", date(2026, 12, 7), 100)]["sides_raw"] == 6
    assert counts.player_days == [(20, Fraction(10))]


def test_no_candidate_side_no_weight():
    """n = 0 : un joueur sans côté candidat n'a pas de poids (aucune division), aucune ligne due à lui."""
    with pytest.raises(ValueError):
        analyze.weight_of(0)
    counts = analyze.compute_daily([mk(T0, (tag(1), None, DECK_1), (tag(2), None, DECK_2))])
    assert counts.player_days == [] and counts.stats == {}
    assert all(t["decks"] == 0 and t["sides_raw"] == 0 for t in counts.totals.values())


def test_round_weight_half_up():
    """M33 (2) : arrondi unique à 6 décimales, moitié loin de zéro, sur la valeur exacte."""
    assert analyze.round_weight(Fraction(1, 3)) == Decimal("0.333333")
    assert analyze.round_weight(Fraction(5, 10 ** 7)) == Decimal("0.000001")
    assert analyze.round_weight(Fraction(4999999, 10 ** 13)) == Decimal("0.000000")
    assert analyze.round_weight(Fraction(1999999996, 10 ** 7)) == Decimal("200.000000")  # 199,9999996
    assert str(analyze.round_weight(0)) == "0.000000"
    assert analyze.round_weight(Fraction(10, 7)) == Decimal("1.428571")
    assert analyze.round_weight(Fraction(-1, 3)) == Decimal("-0.333333")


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


# --------------------------------------------------------------------------- M33 : invariants


def random_battles(n: int, seed: int = 7, days: int = 3) -> list[BattleRow]:
    rng = random.Random(seed)
    players = [(tag(1000 + i), rng.choice([None, *range(1, 1201)])) for i in range(80)]
    pool = list(range(26000000, 26000040))
    battles, used = [], set()
    while len(battles) < n:
        (pa, ra), (pb, rb) = rng.sample(players, 2)
        t = T0 + timedelta(seconds=rng.randrange(days * 86400))
        if (t, *sorted((pa, pb))) in used:
            continue
        used.add((t, *sorted((pa, pb))))
        variants = tuple(rng.choice([None, rng.randrange(1 << 16)]) for _ in range(2))
        battles.append(mk(t, (pa, ra, tuple(rng.sample(pool, 8))), (pb, rb, tuple(rng.sample(pool, 8))),
                          rng.choice([True, False, None]), variants=variants))
    return battles


def heavy_battles(n: int = 1000, seed: int = 13) -> list[BattleRow]:
    """§10.9 Invariants v2.13 : combats d'un jour, joueurs classés de 1 à 60 parties (poids variés),
    adversaires classés (même groupe), hors classement ou sans rang."""
    rng = random.Random(seed)
    ranked = [(tag(3000 + i), rng.randrange(1, 1001)) for i in range(60)]
    quotas = {p: rng.randint(1, 60) for p, _ in ranked}
    pool = list(range(26000000, 26000040))
    battles: list[BattleRow] = []
    k = 0
    while len(battles) < n:
        for p, r in ranked:
            if quotas[p] <= 0 or len(battles) >= n:
                continue
            quotas[p] -= 1
            k += 1
            t = T0 + timedelta(seconds=(k * 37) % 40000)
            if rng.random() < 0.3:
                q, rq = rng.choice(ranked)
                if q == p:
                    q, rq = tag(90000 + k), None
            else:
                q, rq = tag(90000 + k), rng.choice([None, 1500])
            battles.append(mk(t, (p, r, tuple(rng.sample(pool, 8))), (q, rq, tuple(rng.sample(pool, 8))),
                              rng.choice([True, False, None]),
                              variants=tuple(rng.choice([None, rng.randrange(1 << 16)]) for _ in range(2))))
        if all(v <= 0 for v in quotas.values()):
            quotas = {p: rng.randint(1, 60) for p, _ in ranked}
    return battles


@pytest.mark.parametrize("cap_enabled", [True, False])
@pytest.mark.parametrize("make", [random_battles, heavy_battles], ids=["uniform", "heavy"])
def test_invariants_random(cap_enabled, make):
    """§10.9 Invariants (M33) : en mémoire (exact) et sur les lignes arrondies à 6 décimales."""
    battles = make(1000)
    counts = analyze.compute_daily(battles, cap_enabled=cap_enabled)
    stats, totals = analyze.daily_rows(counts, "h", T0)
    assert analyze.row_invariants(counts, stats, totals, cap_enabled=cap_enabled) == []
    assert all(isinstance(r["sides_raw"], int) for r in totals)
    assert all(v.as_tuple().exponent == -6 for r in (*stats, *totals) for v in r.values() if isinstance(v, Decimal))
    if cap_enabled:
        if make is heavy_battles:
            assert any(r["decks"] < r["sides_raw"] for r in totals)
            assert len({w for _, w in analyze.side_weights(_sides(battles))}) > 10
    else:  # recomptage direct de sides_unranked (M33 v2.5, non emboîté)
        want: dict = {}
        for b in battles:
            for rank, opp in ((b.rank_a, b.rank_b), (b.rank_b, b.rank_a)):
                for s in config.SEGMENT_BOUNDS:
                    if rank is not None and rank <= s and not (opp is not None and opp <= s):
                        want[(b.battle_time.date(), s)] = want.get((b.battle_time.date(), s), 0) + 1
        assert {(r["day"], r["segment"]): r["sides_unranked"] for r in totals if r["sides_unranked"]} == want
        assert all(r["decks"] == r["sides_raw"] == r["decks_w2"] for r in totals)


def test_wilson_sizes_on_random_set():
    """§10.9 Wilson v2.13 : pour chaque intervalle, `W ≤ n_eff (Kish) ≤` nombre brut de côtés."""
    counts = analyze.compute_daily(heavy_battles())
    _, totals = analyze.daily_rows(counts, "h", T0)
    for r in totals:
        if r["decks"]:
            n = analyze.n_eff(r["decks"], r["decks_w2"], "kish")
            assert float(r["decks"]) - 1e-9 <= n <= r["sides_raw"] + 1e-6
            assert analyze.n_eff(r["decks"], r["decks_w2"], "sum_w") == float(r["decks"])


def test_top1000_weighted_decks_equal_capped_decks():
    """M38 v2.13 : en Top 1000, `decks` pondéré = Σ min(n, 10) = ancien `decks` plafonné, et `sides_raw` =
    nombre de côtés candidats (recomptés ici indépendamment)."""
    for battles in (heavy_battles(), random_battles(1000)):
        counts = analyze.compute_daily(battles)
        n: Counter = Counter()
        for b in battles:
            for t, r in ((b.tag_a, b.rank_a), (b.tag_b, b.rank_b)):
                if r is not None and r <= config.RANKING_TARGET_SIZE:
                    n[(t, b.battle_time.date())] += 1
        capped: Counter = Counter()
        raw: Counter = Counter()
        for (_, day), value in n.items():
            capped[day] += min(value, config.PER_PLAYER_DAILY_CAP)
            raw[day] += value
        top = [(day, t) for (_, day, seg), t in counts.totals.items() if seg == max(config.SEGMENT_BOUNDS)]
        assert top and all(t["decks"] == capped[day] and t["sides_raw"] == raw[day] for day, t in top)


def test_check_invariants_detects_violation():
    stats, totals = rows_of([mk(T0, (tag(1), 10, DECK_1), (tag(2), 20, DECK_2))])
    stats[0]["wins"] += Decimal("0.00001")  # 10⁻⁵ > 5 × 10⁻⁶ (t = 5)
    totals[0]["sides_unranked"] = totals[0]["decks"] + 1
    errors = analyze.check_invariants(stats, totals)
    assert any("Mi ≠ A" in e for e in errors) and any("sides_unranked" in e for e in errors)
    stats, totals = rows_of([mk(T0, (tag(1), 10, DECK_1), (tag(2), 20, DECK_2))])
    stats[0]["wins"] += Decimal("0.000004")  # sous la tolérance t = 5
    assert not [e for e in analyze.check_invariants(stats, totals) if "Mi ≠ A" in e]
    totals[0]["decks_w2"] = totals[0]["decks"] + Decimal("0.01")
    totals[1]["sides_raw"] = 1
    errors = analyze.check_invariants(stats, totals)
    assert any("Σw²" in e for e in errors) and any("decks > sides_raw" in e for e in errors)
    assert analyze.check_invariants([], [], player_days=[(12, Fraction(9))]) != []
    assert analyze.check_invariants([], [], player_days=[(12, Fraction(10)), (3, Fraction(3))]) == []


def test_cauchy_schwarz_checked():
    """`decks² / decks_w2 ≤ sides_raw` (taille effective de Kish ≤ nombre brut de côtés)."""
    _, totals = rows_of(_games(tag(1), 20))
    row = totals_by_seg(totals)[100]
    assert not [e for e in analyze.check_invariants([], [row], bounds=(100,)) if "Cauchy" in e]
    bad = {**row, "decks_w2": Decimal("4.000000")}  # 10² / 4 = 25 > 20
    assert [e for e in analyze.check_invariants([], [bad], bounds=(100,)) if "Cauchy" in e]


def test_cross_check_with_demo_aggregates():
    """Pondération désactivée : mêmes A, Mi, wins, losses, draws et decks que `demo_aggregates`."""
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
