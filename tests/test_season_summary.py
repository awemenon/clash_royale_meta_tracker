"""T61, T62 : `tracker.season_summary`, bilan de saison — jours, cartes, rangs, tendance, méta global ;
decks, archétypes, familles de win conditions, paires (spec v2.18 §10 bis : M49, M51–M57 ; exemples
§10 bis.5, critères §10 bis.7)."""

from __future__ import annotations

import json
import random
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from tracker import analyze, config
from tracker import season_summary as ss
from tracker.ids import battle_id, deck_hash
from tracker.models import BattleRow

TYPE = config.CARD_STATS_BATTLE_TYPES[0]
ALPHABET = "0289PYLQGRJCUV"
UTC = timezone.utc

SHARED = tuple(range(26000001, 26000008))  # 7 cartes communes
X, Y = 26000020, 26000021
DECK_A = tuple(sorted((*SHARED, X)))
DECK_B = tuple(sorted((*SHARED, Y)))
D1 = tuple(range(26000100, 26000108))
D2 = tuple(range(26000200, 26000208))
D3 = tuple(range(26000300, 26000308))
D4 = tuple(range(26000400, 26000408))


def tag(n: int) -> str:
    out = ""
    for _ in range(9):
        out += ALPHABET[n % len(ALPHABET)]
        n //= len(ALPHABET)
    return "#" + out


def mk(t: datetime, p: tuple[str, int | None, tuple[int, ...]], q: tuple[str, int | None, tuple[int, ...]],
       p_wins: bool = True) -> BattleRow:
    (ta, ra, da), (tb, rb, db) = sorted([p, q], key=lambda s: s[0])
    winner = 1 if (ta == p[0]) == p_wins else 2
    crowns = {1: (1, 0), 2: (0, 1)}[winner]
    return BattleRow(
        battle_id=battle_id(t, TYPE, ta, tb), battle_time=t, battle_type=TYPE, tag_a=ta, tag_b=tb,
        crowns_a=crowns[0], crowns_b=crowns[1], winner=winner, deck_a=tuple(sorted(da)), deck_b=tuple(sorted(db)),
        deck_hash_a=deck_hash(da), deck_hash_b=deck_hash(db), rank_a=ra, rank_b=rb,
    )


_SERIAL = [0]


def day_battles(d: date, decks: list[tuple[int, ...]], *, hour: int = 12,
                rank=lambda i: 1 + (7 * i) % 1000) -> list[BattleRow]:
    """Combats du jour `d` : côtés consécutifs appariés, un joueur distinct par côté (poids 1)."""
    out = []
    base = datetime(d.year, d.month, d.day, hour, tzinfo=UTC)
    for k in range(0, len(decks) - 1, 2):
        _SERIAL[0] += 2
        n = _SERIAL[0]
        out.append(mk(base + timedelta(seconds=k), (tag(n), rank(k), decks[k]),
                      (tag(n + 1), rank(k + 1), decks[k + 1]), p_wins=(k // 2) % 2 == 0))
    return out


def quality(days, valid=True):
    return [{"day": d.isoformat(), "is_valid": valid} for d in days]


def hour_for(season_id: str, d: date) -> int:
    """12:00, sauf le dernier jour (partiel, 00:00–07:59) : 03:00."""
    return 3 if d == ss.season_days(season_id)[-1] else 12


@dataclass
class FakeReplay:
    """Forme de `season_replay.SeasonBattles` lue par le bilan (`season_id`, `battles()`)."""

    season_id: str
    rows: list[BattleRow]

    def battles(self):
        return sorted(self.rows, key=lambda r: (r.battle_time, r.battle_id))


def summarize(season_id, rows, qrows, catalog=None):
    return ss.summarize(FakeReplay(season_id, list(rows)), qrows, catalog=catalog or {})


def card_of(summary, segment, card):
    return next((c for c in summary["cards"][str(segment)] if c["card_id"] == card), None)


# --------------------------------------------------------------------------- M49 : bornes


def test_bornes_2026_11_et_2026_12():
    days = ss.season_days("2026-11")
    assert len(days) == 36 and days[0] == date(2026, 11, 2) and days[-1] == date(2026, 12, 7)
    assert len(ss.season_days("2026-12")) == 29
    assert ss.season_days("2026-12")[-1] == date(2027, 1, 4)
    last = datetime(2026, 12, 7, 7, 59, 59, tzinfo=UTC)
    rows = [mk(last, (tag(1), 10, D1), (tag(2), 20, D2)),
            mk(last + timedelta(seconds=1), (tag(3), 10, D1), (tag(4), 20, D2))]
    s = summarize("2026-11", rows, quality(days))
    assert s["season"]["debut"] == "2026-11-02T08:00:00Z" and s["season"]["fin"] == "2026-12-07T08:00:00Z"
    assert s["season"]["days_total"] == 36 and s["season"]["coverage"] == "complete"
    # 07:59:59 → 2026-11 ; 08:00:00 → 2026-12 (jamais dans les sommes de 2026-11)
    assert s["global"]["battles_season"] == 1
    assert s["global"]["1000"]["battles"] == 1 and s["global"]["1000"]["decks"] == 2
    s12 = summarize("2026-12", rows, quality(ss.season_days("2026-12")))
    assert s12["season"]["days_total"] == 29
    assert s12["season"]["debut"] == "2026-12-07T08:00:00Z" and s12["season"]["fin"] == "2027-01-04T08:00:00Z"
    assert s12["global"]["battles_season"] == 1


def _partial_fixture():
    days = ss.season_days("2026-11")
    rows = [b for d in days if d >= date(2026, 11, 3) for b in day_battles(d, [D1, D2], hour=hour_for("2026-11", d))]
    q = ([{"day": "2026-11-17", "is_valid": False, "reasons": ["runs < 10"]}]
         + quality([d for d in days if d >= date(2026, 11, 18)]))
    return days, rows, q


def test_saison_partielle():
    _, rows, q = _partial_fixture()
    s = summarize("2026-11", rows, q)
    season = s["season"]
    assert season["first_data_day"] == "2026-11-18" and season["last_data_day"] == "2026-12-07"
    assert season["days_valid"] == 20 and season["days_with_battles"] == 35
    assert season["coverage"] == "partial" and season["publishable"] is True
    assert season["no_data_ranges"] == [["2026-11-02", "2026-11-17"]]
    assert season["invalid_days_with_battles"][0] == "2026-11-03"
    assert season["invalid_days_with_battles"][-1] == "2026-11-17"
    # aucun combat du 03/11 au 17/11 dans les sommes de saison : 20 jours × 1 combat × 2 côtés
    assert s["global"]["battles_season"] == 20
    g = s["global"]["1000"]
    assert g["battles"] == 20 and g["decks"] == 40 and g["sides_raw"] == 40 and g["players"] == 40
    assert g["days_used"] == 20
    assert card_of(s, 1000, D1[0])["days_present"] == 20 and card_of(s, 1000, D1[0])["appearances"] == 20


def test_saison_partielle_19_11_invalide():
    _, rows, q = _partial_fixture()
    q = [r for r in q if r["day"] != "2026-11-19"] + [{"day": "2026-11-19", "is_valid": False}]
    season = summarize("2026-11", rows, q)["season"]
    assert season["first_data_day"] == "2026-11-18" and season["days_valid"] == 19
    assert season["no_data_ranges"] == [["2026-11-02", "2026-11-17"], ["2026-11-19", "2026-11-19"]]
    assert "2026-11-19" in season["invalid_days_with_battles"]


def _full_fixture(season_id: str = "2026-11"):
    days = ss.season_days(season_id)
    rows = [b for d in days for b in day_battles(d, [D1, D2], hour=hour_for(season_id, d))]
    return days, rows


def test_q65_d_r_prime_invalide_seul_couverture_complete():
    """Q65 / D156 : saison complète sauf `d_R'` (jour du reset) → couverture complète ; `d_R'` reste
    exclu des sommes et listé dans `invalid_days_with_battles` / `no_data_ranges`."""
    days, rows = _full_fixture()
    d_r = days[-1]
    s = summarize("2026-11", rows, quality(days[:-1]) + quality([d_r], valid=False))
    season = s["season"]
    assert season["coverage"] == "complete"
    assert season["days_total"] == 36 and season["days_valid"] == 35 and season["days_with_battles"] == 36
    assert season["first_data_day"] == "2026-11-02" and season["last_data_day"] == "2026-12-06"
    assert season["invalid_days_with_battles"] == [d_r.isoformat()]
    assert season["no_data_ranges"] == [[d_r.isoformat(), d_r.isoformat()]]
    assert s["global"]["battles_season"] == 35 and s["global"]["1000"]["days_used"] == 35
    # `d_R'` sans aucune ligne `quality_daily` : même résultat
    s2 = summarize("2026-11", rows, quality(days[:-1]))
    assert s2["season"]["coverage"] == "complete" and s2["season"]["no_data_ranges"] == [[d_r.isoformat()] * 2]
    # Toute la saison valide : complète, aucune plage vide
    s3 = summarize("2026-11", rows, quality(days))["season"]
    assert s3["coverage"] == "complete" and s3["no_data_ranges"] == [] and s3["invalid_days_with_battles"] == []


@pytest.mark.parametrize("other", [1, 17, 34])
def test_q65_autre_jour_invalide_couverture_partielle(other):
    """Q65 / D156, D157 : un jour invalide autre que les jours de reset (lendemain du premier reset,
    milieu, veille de `d_R'`) rend la saison partielle, que les jours de reset soient valides ou non."""
    days, rows = _full_fixture()
    bad = days[other]
    for resets_valid in (True, False):
        q = [{"day": d.isoformat(),
              "is_valid": d != bad and (resets_valid or d not in (days[0], days[-1]))} for d in days]
        season = summarize("2026-11", rows, q)["season"]
        assert season["coverage"] == "partial", (other, resets_valid)
        assert bad.isoformat() in season["invalid_days_with_battles"]
        assert (days[-1].isoformat() in season["invalid_days_with_battles"]) is (not resets_valid)


def test_d157_premier_jour_et_d_r_prime_seuls_invalides_couverture_complete():
    """D157 : saison dont seuls le premier jour (`date(debut(s))`, reset qui l'ouvre) et `d_R'` sont
    invalides → couverture complète ; ces deux jours restent exclus des sommes et listés."""
    days, rows = _full_fixture()
    first, d_r = days[0], days[-1]
    s = summarize("2026-11", rows, quality(days[1:-1]) + quality([first, d_r], valid=False))
    season = s["season"]
    assert season["coverage"] == "complete"
    assert season["days_valid"] == 34 and season["days_with_battles"] == 36
    assert season["first_data_day"] == "2026-11-03" and season["last_data_day"] == "2026-12-06"
    assert season["invalid_days_with_battles"] == [first.isoformat(), d_r.isoformat()]
    assert season["no_data_ranges"] == [[first.isoformat()] * 2, [d_r.isoformat()] * 2]
    assert s["global"]["battles_season"] == 34 and s["global"]["1000"]["days_used"] == 34
    # premier jour seul invalide : complète aussi
    only_first = summarize("2026-11", rows, quality(days[1:]))["season"]
    assert only_first["coverage"] == "complete" and only_first["no_data_ranges"] == [[first.isoformat()] * 2]


def test_q65_decembre_d_r_prime_2027_01_04():
    """Q65 / D157 sans date en dur : pour 2026-12, les jours tolérés sont 2026-12-07 et 2027-01-04."""
    days, rows = _full_fixture("2026-12")
    assert days[-1] == date(2027, 1, 4)
    ok = summarize("2026-12", rows, quality(days[:-1]))["season"]
    assert ok["coverage"] == "complete" and ok["days_valid"] == 28
    assert days[0] == date(2026, 12, 7)
    both = summarize("2026-12", rows, quality(days[1:-1]))["season"]
    assert both["coverage"] == "complete" and both["days_valid"] == 27
    ko = summarize("2026-12", rows, quality(days[:1] + days[2:]))["season"]
    assert ko["coverage"] == "partial" and ko["no_data_ranges"] == [[days[1].isoformat()] * 2]


def test_aucune_date_en_dur_decalage_d_un_jour():
    _, rows, q = _partial_fixture()
    shifted = [{**r, "day": (date.fromisoformat(r["day"]) + timedelta(days=1)).isoformat()} for r in q]
    season = summarize("2026-11", rows, shifted)["season"]
    assert season["first_data_day"] == "2026-11-19" and season["days_valid"] == 19
    assert season["no_data_ranges"] == [["2026-11-02", "2026-11-18"]]


def test_aucun_jour_valide_et_non_publiable():
    days = ss.season_days("2026-11")
    rows = [b for d in days[1:4] for b in day_battles(d, [D1, D2])]
    s = summarize("2026-11", rows, [])
    assert s["season"]["first_data_day"] is None and s["season"]["last_data_day"] is None
    assert s["season"]["days_valid"] == 0 and s["season"]["days_with_battles"] == 3
    assert s["season"]["publishable"] is False and s["cards"] == {} and s["global"] == {}
    six = summarize("2026-11", rows, quality(days[:6]))
    assert six["season"]["publishable"] is False  # 6 < SEASON_PUBLISH_MIN_VALID_DAYS
    seven = summarize("2026-11", rows, quality(days[:7]))
    assert seven["season"]["publishable"] is True


# --------------------------------------------------------------------------- M52 : rangs, pic


def test_rangs_ex_aequo():
    assert ss.competition_ranks({1: 0.30, 2: 0.25, 3: 0.25, 4: 0.10}) == {1: 1, 2: 2, 3: 2, 4: 4}


def test_pic():
    first = date(2026, 11, 23)
    ranks = [5, 3, 2, 2, 4, 4, 5, 5, 5, 6, 6, 6, 6, 6, 6]
    series = [(first + timedelta(days=k), r) for k, r in enumerate(ranks)]
    assert series[-1][0] == date(2026, 12, 7)
    out = ss.rank_summary(series)
    assert out == {"rank_start": 5, "rank_start_day": "2026-11-23", "rank_end": 6, "rank_end_day": "2026-12-07",
                   "rank_peak": 2, "rank_peak_day": "2026-11-25"}


def test_pic_carte_absente_et_aucune_fenetre():
    d0 = date(2026, 11, 23)
    out = ss.rank_summary([(d0, None), (d0 + timedelta(days=1), 3), (d0 + timedelta(days=2), None)])
    assert out["rank_start"] is None and out["rank_start_day"] is None
    assert out["rank_end"] is None and out["rank_peak"] == 3 and out["rank_peak_day"] == "2026-11-24"
    assert set(ss.rank_summary([]).values()) == {None}


# --------------------------------------------------------------------------- M52 : tendance


def _r6(x):
    return round(x, 6)


def test_tendance_up():
    out = analyze._rounded(ss.trend_entry(7000, 70000, 8750, 70000, ["2026-11-17", "2026-11-23"],
                                          ["2026-12-01", "2026-12-07"]))
    assert out["trend_status"] == "up"
    t = out["trend"]
    assert t["u0"] == 0.1 and t["u1"] == 0.125
    assert t["delta"] == 0.025 and t["rel_delta"] == 0.25
    assert round(t["z"], 1) == 14.8
    p = (7000 + 8750) / 140000
    assert p == 0.1125
    assert t["z"] == _r6(0.025 / (p * (1 - p) * (2 / 70000)) ** 0.5)
    assert (t["a0"], t["n0"], t["a1"], t["n1"]) == (7000, 70000, 8750, 70000)
    assert t["start_window"] == ["2026-11-17", "2026-11-23"] and t["end_window"] == ["2026-12-01", "2026-12-07"]


def test_tendance_none_aucun_chiffre():
    out = ss.trend_entry(7000, 70000, 7700, 70000, ["a", "b"], ["c", "d"])
    assert out == {"trend_status": "none"}


def _trend_fixture():
    """Saison 2026-12 (29 jours), 80 combats par jour en Top 1000 : X dans 10 % des decks la première
    semaine, 20 % au milieu, 30 % la dernière semaine ; Y le reste ; 7 cartes communes à 100 %."""
    days = ss.season_days("2026-12")
    rows = []
    for k, d in enumerate(days):
        share = 16 if k < 7 else (48 if k >= len(days) - 7 else 32)
        decks = [DECK_A] * share + [DECK_B] * (160 - share)
        random.Random(k).shuffle(decks)
        rows += day_battles(d, decks, hour=hour_for("2026-12", d))
    return days, rows


@pytest.fixture(scope="module")
def trend_summary():
    days, rows = _trend_fixture()
    return days, rows, summarize("2026-12", rows, quality(days))


def test_tendance_integration_up_down_none_et_rangs(trend_summary):
    days, _, s = trend_summary
    x, y, shared = card_of(s, 1000, X), card_of(s, 1000, Y), card_of(s, 1000, SHARED[0])
    assert x["trend_status"] == "up" and y["trend_status"] == "down" and shared["trend_status"] == "none"
    assert "trend" not in shared
    t = x["trend"]
    assert (t["a0"], t["n0"], t["a1"], t["n1"]) == (112, 1120, 336, 1120)
    assert t["u0"] == 0.1 and t["u1"] == 0.3 and t["delta"] == 0.2 and t["rel_delta"] == 2.0
    assert t["start_window"] == [days[0].isoformat(), days[6].isoformat()]
    assert t["end_window"] == [days[-7].isoformat(), days[-1].isoformat()]
    # rangs : 7 cartes communes ex aequo au rang 1, puis Y (8), X (9)
    assert shared["rank_start"] == 1 and shared["rank_end"] == 1 and shared["rank_peak"] == 1
    assert (y["rank_start"], x["rank_start"]) == (8, 9)
    assert x["rank_start_day"] == days[6].isoformat() and x["rank_end_day"] == days[-1].isoformat()
    assert x["rank_peak"] == 9 and x["rank_peak_day"] == days[6].isoformat()
    # cartes : sommes de saison exactes
    total_x = 16 * 7 + 48 * 7 + 32 * (len(days) - 14)
    assert x["appearances"] == total_x and x["days_present"] == len(days)
    assert x["decks"] == 160 * len(days) and x["usage"] == _r6(total_x / (160 * len(days)))
    assert x["games_wr"] == x["wins"] + x["losses"] and x["winrate"] is not None


def test_tendance_non_calculable():
    """Fenêtres complètes seulement du 01/12 au 07/12 : début = fin."""
    days = ss.season_days("2026-11")
    last7 = [d for d in days if d >= date(2026, 12, 1)]
    rows = [b for d in last7 for b in day_battles(d, [DECK_A, DECK_B] * 40, hour=hour_for("2026-11", d))]
    s = summarize("2026-11", rows, quality(last7))
    for seg in ("100", "500", "1000"):
        for c in s["cards"][seg]:
            assert c["trend_status"] == "not_computable" and "trend" not in c
    x = card_of(s, 1000, X)
    assert x["rank_start_day"] == x["rank_end_day"] == "2026-12-07"


def test_fenetres_disjointes():
    win = lambda end: analyze.Window("s", 1000, end, 7, [end - timedelta(days=k) for k in range(6, -1, -1)],
                                     [], [], True, {}, {})
    d = date(2026, 11, 23)
    assert not ss.windows_disjoint(win(d), win(d + timedelta(days=6)))
    assert ss.windows_disjoint(win(d), win(d + timedelta(days=7)))


# --------------------------------------------------------------------------- M57 : diversité, élixir


def test_diversite_exemple():
    assert _r6(ss.inverse_simpson([50, 30, 10, 10], 100)) == 2.777778
    assert ss.inverse_simpson([Decimal(50)] * 16, config.DECK_SIZE * 100) == 16
    assert ss.inverse_simpson([], 0) is None


def test_diversite_integration():
    day = ss.season_days("2026-11")[10]
    decks = [D1] * 50 + [D2] * 30 + [D3] * 10 + [D4] * 10
    rows = day_battles(day, decks, rank=lambda i: 1 + i)  # 100 côtés en Top 100, un joueur chacun
    s = summarize("2026-11", rows, quality(ss.season_days("2026-11")))
    g = s["global"]["100"]
    assert g["decks"] == 100 and g["decks_distinct"] == 4 and g["players"] == 100 and g["battles"] == 50
    assert g["deck_diversity"] == 2.777778 and g["top10_deck_share"] == 1
    assert g["card_diversity"] == _r6(ss.inverse_simpson([50] * 8 + [30] * 8 + [10] * 16, 800))


CATALOG = {**{c: {"name": f"c{c}", "icon": None, "elixirCost": cost} for c, cost in zip(D2, (3, 3, 3, 3, 4, 4, 4, 4))},
           **{c: {"name": f"c{c}", "icon": None, "elixirCost": cost} for c, cost in zip(D1, (2, 2, 3, 3, 3, 4, 5))},
           D1[7]: {"name": "Mirror", "icon": None, "elixirCost": None}}


def test_elixir_exemple():
    cost1, partial1 = ss.deck_elixir(D1, CATALOG)
    cost2, partial2 = ss.deck_elixir(D2, CATALOG)
    assert (cost1, partial1) == (Fraction(22, 7), True) and (cost2, partial2) == (Fraction(28, 8), False)
    avg, partial = ss.elixir_summary([(1, cost1, partial1), (Fraction(1, 2), cost2, partial2)])
    assert _r6(avg) == 3.261905 and _r6(partial) == 0.666667
    assert ss.deck_elixir((D1[7],), CATALOG) == (None, True)


def test_elixir_integration_poids_m30():
    """Un côté de poids 1 (deck à Miroir) et 20 côtés d'un même joueur (poids 1/2 chacun, M30)."""
    day = ss.season_days("2026-11")[10]
    t0 = datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
    rows = [mk(t0, (tag(1), 5, D1), (tag(2), None, D3))]
    rows += [mk(t0 + timedelta(minutes=5 + k), (tag(3), 6, D2), (tag(100 + k), None, D4)) for k in range(20)]
    s = summarize("2026-11", rows, quality(ss.season_days("2026-11")), CATALOG)
    g = s["global"]["100"]
    w = Fraction(config.PER_PLAYER_DAILY_CAP, 20)
    assert g["decks"] == 1 + 20 * w and g["sides_raw"] == 21 and g["players"] == 2
    want = (Fraction(22, 7) + 20 * w * Fraction(28, 8)) / (1 + 20 * w)
    assert g["elixir_avg"] == _r6(float(want)) and g["elixir_partial_share"] == _r6(float(1 / (1 + 20 * w)))
    assert {c["id"]: c["elixirCost"] for c in s["card_ref"]}[D1[7]] is None


# --------------------------------------------------------------------------- M51 : seuils (P3)


def test_seuils_p3_winrate_et_usage():
    day = ss.season_days("2026-11")[10]
    rows = day_battles(day, [D1, D2] * 110, rank=lambda i: 1 + i % 100)
    rows += day_battles(day, [D3, D4] * 20, hour=14, rank=lambda i: 1 + i % 100)
    s = summarize("2026-11", rows, quality(ss.season_days("2026-11")))
    shown, hidden = card_of(s, 100, D1[0]), card_of(s, 100, D3[0])
    assert shown["games_wr"] == 110 and shown["winrate"] is not None and shown["ref_c"] is not None
    assert shown["wr_rel"] is not None and shown["usage"] == _r6(110 / 260) and shown["usage_ci"] is not None
    assert hidden["games_wr"] == 20 and hidden["low_confidence"] is True
    for k in ("winrate", "winrate_ci", "ref_c", "ref_stratified", "wr_rel", "wr_rel_ci", "winrate_in", "winrate_in_ci"):
        assert hidden[k] is None, k
    assert hidden["usage"] == _r6(20 / 260)  # decks = 260 ≥ USAGE_MIN_DECKS
    small = summarize("2026-11", day_battles(day, [D1, D2] * 50, rank=lambda i: 1 + i % 100),
                      quality(ss.season_days("2026-11")))
    c = card_of(small, 100, D1[0])
    assert c["decks"] == 100 and c["usage"] is None and c["usage_ci"] is None and c["appearances"] == 50


def test_seuils_p3_aucune_tendance_chiffree_hors_up_down(trend_summary):
    _, _, s = trend_summary
    for seg in s["cards"].values():
        for c in seg:
            assert ("trend" in c) == (c["trend_status"] in ("up", "down"))
            if c["games_wr"] < config.WINRATE_MIN_GAMES:
                assert c["winrate"] is None and c["ref_c"] is None and c["wr_rel"] is None


# --------------------------------------------------------------------------- sommes, jours invalides


def test_sommes_exactes_jours_invalides_exclus(trend_summary):
    days, rows, _ = trend_summary
    invalid = {days[3], days[15]}
    q = [{"day": d.isoformat(), "is_valid": d not in invalid} for d in days]
    s = summarize("2026-12", rows, q)
    stats, totals = analyze.daily_rows(analyze.compute_daily(rows), "h", datetime(2026, 12, 1, tzinfo=UTC))
    for seg in config.SEGMENT_BOUNDS:
        want = sum((r["decks"] for r in totals
                    if r["season_id"] == "2026-12" and r["segment"] == seg and r["day"] not in invalid), Decimal(0))
        assert Decimal(str(s["global"][str(seg)]["decks"])) == want
        a = sum((r["appearances"] for r in stats if r["season_id"] == "2026-12" and r["segment"] == seg
                 and r["card_id"] == X and r["day"] not in invalid), Decimal(0))
        assert Decimal(str(card_of(s, seg, X)["appearances"])) == a
    assert s["global"]["battles_season"] == 80 * (len(days) - 2)
    assert s["global"]["1000"]["battles"] == 80 * (len(days) - 2)
    assert card_of(s, 1000, X)["days_present"] == len(days) - 2
    # Σ des A = DECK_SIZE × decks par segment (M59 (3))
    for seg in s["cards"]:
        total_a = sum(Decimal(str(c["appearances"])) for c in s["cards"][seg])
        assert total_a == config.DECK_SIZE * Decimal(str(s["global"][seg]["decks"]))


def test_reset_jour_partage_poids_sur_le_jour_entier():
    """Jour du reset : un joueur à 12 côtés (6 avant 08:00, saison s ; 6 après, saison s + 1) pèse
    10/12 par côté (M30 sur le jour UTC) ; seuls les 6 côtés d'avant 08:00 comptent pour s."""
    d = ss.season_days("2026-11")[-1]
    t0 = datetime(d.year, d.month, d.day, 5, tzinfo=UTC)
    rows = [mk(t0 + timedelta(hours=k // 6 * 4, minutes=k), (tag(1), 3, D1), (tag(50 + k), None, D2))
            for k in range(12)]
    s = summarize("2026-11", rows, quality(ss.season_days("2026-11")))
    g = s["global"]["100"]
    assert g["sides_raw"] == 6 and g["battles"] == 6
    assert g["decks"] == _r6(float(6 * Fraction(config.PER_PLAYER_DAILY_CAP, 12)))
    assert s["global"]["battles_season"] == 6


# --------------------------------------------------------------------------- déterminisme (M50)


def test_determinisme_combats_permutes(trend_summary):
    days, rows, s = trend_summary
    shuffled = list(rows)
    random.Random(7).shuffle(shuffled)
    comp = ss.compute_season("2026-12", shuffled, list(reversed(quality(days))), catalog={})
    assert analyze.dump_json(ss.summary_blocks(comp)) == analyze.dump_json(s)
    assert analyze.dump_json(summarize("2026-12", rows, quality(days))) == analyze.dump_json(s)


def test_structure_blocs(trend_summary):
    _, _, s = trend_summary
    assert s["schema"] == config.SEASON_SUMMARY_SCHEMA and s["season_id"] == "2026-12"
    for key in ("decks", "archetypes", "win_conditions", "pairs"):
        assert set(s[key]) == {"100", "500", "1000"}, key
    assert set(s["global"]) == {"100", "500", "1000", "battles_season"}
    family_cards = {c for f in ss.load_win_conditions() for c in f.card_ids}
    assert [c["id"] for c in s["card_ref"]] == sorted({X, Y, *SHARED} | family_cards)
    assert "#" not in analyze.dump_json(s)  # aucun tag écrit


def test_entree_quality_daily_between_indexee_par_date():
    """Forme rendue par `Storage.quality_daily_between` (T64) : `{date: ligne}`, même résultat."""
    _, rows, q = _partial_fixture()
    by_day = {date.fromisoformat(r["day"]): {**r, "day": r["day"]} for r in q}
    assert ss.day_status(by_day) == ss.day_status(q)
    assert ss.day_status(by_day)[date(2026, 11, 17)] == ["runs < 10"]
    assert analyze.dump_json(summarize("2026-11", rows, by_day)) == analyze.dump_json(summarize("2026-11", rows, q))


def test_entree_season_battles_du_rejeu():
    """`summarize` lit `SeasonBattles.battles()` (T60) ; un combat hors des jours de la saison, gardé
    dans `rows` pour la fusion M11, n'entre pas."""
    from tracker.season_replay import SeasonBattles, first_day, last_day, season_window

    _, rows, q = _partial_fixture()
    start, end = season_window("2026-11")
    after = datetime(2026, 12, 8, 0, 0, 3, tzinfo=UTC)
    extra = mk(after, (tag(900001), 1, D1), (tag(900002), 2, D2))
    sb = SeasonBattles("2026-11", start, end, first_day("2026-11"), last_day("2026-11"),
                       rows={r.battle_id: r for r in [*rows, extra]})
    assert analyze.dump_json(ss.summarize(sb, q, catalog={})) == analyze.dump_json(summarize("2026-11", rows, q))


# =========================================================================== T62 : M53–M56

ROOT = Path(__file__).resolve().parent.parent
TAG_PATTERN = re.compile(r"#[0289PYLQGRJCUV]{3,}")
HOG, GOLEM, MINER, GRAVEYARD = 26000021, 26000009, 26000032, 28000010


def side_battle(t: datetime, who: tuple[str, int | None, tuple[int, ...]], *, h: int | None = None,
                opp_deck: tuple[int, ...] = D4, opp_tag: str | None = None, opp_rank: int | None = None,
                wins: bool = True) -> BattleRow:
    """Un combat dont seul `who` compte (adversaire sans rang par défaut) ; `h` force le `deck_hash`."""
    row = mk(t, who, (opp_tag or tag(10**6 + _next()), opp_rank, opp_deck), p_wins=wins)
    if h is not None:
        if row.tag_a == who[0]:
            row = BattleRow(**{**row.__dict__, "deck_hash_a": h})
        else:
            row = BattleRow(**{**row.__dict__, "deck_hash_b": h})
    return row


def _next() -> int:
    _SERIAL[0] += 1
    return _SERIAL[0]


def at(d: date, k: int, hour: int = 12) -> datetime:
    return datetime(d.year, d.month, d.day, hour, tzinfo=UTC) + timedelta(seconds=k)


def assert_privacy(s: dict) -> None:
    """M59 (5) : aucune entité de M53, M54 sous ses seuils, aucun motif de tag."""
    text = analyze.dump_json(s)
    assert not TAG_PATTERN.search(text)
    for seg in s["decks"].values():
        assert len(seg["items"]) <= config.SEASON_DECKS_MAX
        for d in seg["items"]:
            assert d["players"] >= config.DECK_PUBLISH_MIN_PLAYERS
            assert d["appearances"] >= config.DECK_PUBLISH_MIN_SIDES
            assert isinstance(d["deck_hash"], str)
    for seg in s["archetypes"].values():
        assert len(seg["items"]) <= config.SEASON_ARCHETYPES_MAX
        for a in seg["items"]:
            assert a["players"] >= config.DECK_PUBLISH_MIN_PLAYERS
            assert a["appearances"] >= config.DECK_PUBLISH_MIN_SIDES
            assert isinstance(a["archetype_id"], str)
    for seg in s["pairs"].values():
        per_card = Counter(p["a"] for p in seg)
        assert all(v <= config.SEASON_PAIRS_PER_CARD for v in per_card.values())
        for p in seg:
            assert p["n_a"] >= config.PAIR_MIN_N_A and p["n_ab"] >= config.PAIR_MIN_N_AB


# --------------------------------------------------------------------------- M55 : référentiel (Q58)


def test_referentiel_win_conditions():
    raw = json.loads((ROOT / config.WIN_CONDITIONS_FILE).read_text(encoding="utf-8"))
    fams = ss.load_win_conditions()
    assert [f.id for f in fams] == ["bulldozers", "beliers", "artificiers"]
    assert [f.label for f in fams] == ["Bulldozers", "Béliers", "Artificiers"]
    catalog = {c["id"]: c for c in json.loads((ROOT / "data/cards/catalog.json").read_text())["items"]}
    editorial = json.loads((ROOT / "motion/labo/familles.json").read_text(encoding="utf-8"))["familles"]
    for fam, ed, r in zip(fams, editorial, raw["families"]):
        # D121 : noms éditoriaux convertis en ids par catalog.json
        assert sorted(catalog[c]["name"] for c in fam.card_ids) == sorted(ed["cartes"])
        assert [catalog[c]["name"] for c in fam.card_ids] == r["card_names"]
    by_name = {catalog[c]["name"]: f.id for f in fams for c in f.card_ids}
    assert by_name["Balloon"] == "beliers" and by_name["Three Musketeers"] == "bulldozers"
    assert by_name["Mortar"] == by_name["X-Bow"] == "artificiers"
    ids = [c for f in fams for c in f.card_ids]
    assert len(ids) == len(set(ids))  # une carte dans au plus une famille


def test_referentiel_refuse_carte_dans_deux_familles():
    with pytest.raises(ValueError):
        ss.parse_win_conditions({"families": [{"id": "x", "label": "X", "card_ids": [1, 2]},
                                              {"id": "y", "label": "Y", "card_ids": [2]}]})
    with pytest.raises(ValueError):
        ss.parse_win_conditions({"families": [{"id": "x", "label": "X", "card_ids": [1]},
                                              {"id": "x", "label": "X", "card_ids": [3]}]})


# --------------------------------------------------------------------------- M53 : seuil de deck


def test_seuil_de_deck_exemple():
    a, b, c = 11, 22, 33
    ids, other_count, other_app = ss.select_published(
        [(a, Decimal(320), 4), (b, Decimal(30), 5), (c, Decimal("29.999999"), 5)], config.SEASON_DECKS_MAX)
    assert ids == [b] and other_count == 2 and other_app == Decimal("349.999999")


def test_plafonds_decks_et_archetypes():
    entries = [(h, Decimal(1000 - h), 5) for h in range(200)] + [(500, Decimal(5000), 4)]
    ids, other_count, other_app = ss.select_published(entries, config.SEASON_DECKS_MAX)
    assert config.SEASON_DECKS_MAX == 150 and ids == list(range(150))
    assert other_count == 51 and other_app == sum(Decimal(1000 - h) for h in range(150, 200)) + 5000
    ids, other_count, _ = ss.select_published(entries, config.SEASON_ARCHETYPES_MAX)
    assert config.SEASON_ARCHETYPES_MAX == 60 and len(ids) == 60 and other_count == 141
    # égalité d'appearances : deck_hash croissant (signé)
    ids, _, _ = ss.select_published([(5, Decimal(40), 5), (-7, Decimal(40), 5)], 1)
    assert ids == [-7]


DA = tuple(range(26000500, 26000508))
DB = tuple(range(26000510, 26000518))
H_B = -4611686018427387904


def _deck_threshold_rows():
    """Deck A : 4 joueurs × 10 côtés × 8 jours = 320 ; deck B (hash −2⁶²) : 5 joueurs × 6 côtés = 30."""
    days = ss.season_days("2026-11")[10:18]
    rows = []
    for k, d in enumerate(days):
        for p in range(4):
            rows += [side_battle(at(d, 100 * p + j), (tag(500 + p), 1 + p, DA)) for j in range(10)]
    for p in range(5):
        rows += [side_battle(at(days[0], 1000 + 10 * p + j, 14), (tag(600 + p), 10 + p, DB), h=H_B)
                 for j in range(6)]
    return rows


def test_seuil_de_deck_integration():
    s = summarize("2026-11", _deck_threshold_rows(), quality(ss.season_days("2026-11")))
    for seg in ("100", "500", "1000"):
        block = s["decks"][seg]
        assert [d["deck_hash"] for d in block["items"]] == ["-4611686018427387904"]
        item = block["items"][0]
        assert item["players"] == 5 and item["appearances"] == 30 and item["card_ids"] == list(DB)
        assert item["archetype_id"] is None and item["games_wr"] == 30 and item["winrate"] is None
        assert block["other_decks"] == {"count": 1, "appearances": 320}
        # decks publiés + other_decks = decks (M59 (3))
        assert item["appearances"] + block["other_decks"]["appearances"] == s["global"][seg]["decks"]
    text = analyze.dump_json(s)
    assert str(deck_hash(DA)) not in text  # deck à 4 joueurs : absent du fichier
    assert '"deck_hash":"-4611686018427387904"' in text
    assert_privacy(s)


# --------------------------------------------------------------------------- M54 : archétypes

L = {ch: 26000600 + i for i, ch in enumerate("abcdefghijklmnopqrs")}


def _deck(letters: str) -> tuple[int, ...]:
    return tuple(sorted(L[ch] for ch in letters))


ARCH = {"X1": (_deck("abcdefgh"), 900), "X2": (_deck("abcdefij"), 500), "X3": (_deck("abcdeijk"), 400),
        "X4": (_deck("abcdefik"), 120), "X5": (_deck("abcdefgk"), 100), "X6": (_deck("lmnopqrs"), 150)}


def test_archetypes_exemple_pur():
    h = {k: deck_hash(v[0]) for k, v in ARCH.items()}
    pivots = ss.season_pivots((h[k], cards, Decimal(a), 5) for k, (cards, a) in ARCH.items())
    assert pivots == [h["X1"], h["X3"]]  # X2 écarté (d = 2 de X1), X3 pivot (d = 3)
    assert ss.deck_distance(ARCH["X1"][0], ARCH["X2"][0]) == 2
    assert ss.deck_distance(ARCH["X1"][0], ARCH["X3"][0]) == 3
    attach = ss.attach_decks({h[k]: v[0] for k, v in ARCH.items()}, [(p, ARCH[k][0]) for k, p in
                                                                    (("X1", h["X1"]), ("X3", h["X3"]))])
    assert attach == {h["X1"]: h["X1"], h["X2"]: h["X3"], h["X3"]: h["X3"], h["X4"]: h["X3"],
                      h["X5"]: h["X1"], h["X6"]: None}
    # un candidat sous SEASON_ARCH_PIVOT_MIN_SIDES ou ARCH_PIVOT_MIN_PLAYERS n'est pas pivot
    assert ss.season_pivots([(1, ARCH["X6"][0], Decimal(199), 50), (2, ARCH["X1"][0], Decimal(5000), 4)]) == []


def _archetype_rows():
    """Top 1000, un joueur distinct par côté (poids 1), adversaires sans rang ; Hog Rider = carte `h`."""
    d = ss.season_days("2026-11")[12]
    rows, k = [], 0
    for cards, n in ARCH.values():
        cards = _hog(cards)
        for _ in range(n):
            k += 1
            rows.append(side_battle(at(d, k), (tag(20000 + k), 101 + k % 899, cards), wins=k % 2 == 0))
    return rows


def _hog(cards):
    return tuple(sorted(HOG if c == L["h"] else c for c in cards))


@pytest.fixture(scope="module")
def archetype_summary():
    rows = _archetype_rows()
    return rows, summarize("2026-11", rows, quality(ss.season_days("2026-11")))


def test_archetypes_exemple_integration(archetype_summary):
    _, s = archetype_summary
    h = {k: deck_hash(_hog(v[0])) for k, v in ARCH.items()}
    block = s["archetypes"]["1000"]
    assert [a["archetype_id"] for a in block["items"]] == [str(h["X3"]), str(h["X1"])]
    x3, x1 = block["items"]
    assert x1["appearances"] == 1000 and x3["appearances"] == 1020
    assert block["none"] == {"decks_distinct": 1, "appearances": 150}
    assert block["other"] == {"count": 0, "appearances": 0}
    assert x1["appearances"] + x3["appearances"] + block["none"]["appearances"] == 2170 == s["global"]["1000"]["decks"]
    assert x1["decks_distinct"] == 2 and x3["decks_distinct"] == 3
    assert x1["players"] == 1000 and x3["players"] == 1020
    assert x1["pivot_card_ids"] == list(_hog(ARCH["X1"][0]))
    # noyau / flexibles (Top 1000) : X1 = X1 (900) + X5 (100) ; X3 = X3 (400) + X2 (500) + X4 (120)
    assert {c["card_id"]: c["share"] for c in x1["core"]} == {**{L[ch]: 1 for ch in "abcdefg"}, HOG: 0.9}
    assert x1["flex"] == []
    assert {c["card_id"]: c["share"] for c in x3["core"]} == {L[ch]: 1 for ch in "abcdei"}
    assert x3["flex"] == [{"card_id": L["j"], "share": round(900 / 1020, 6)},
                          {"card_id": L["f"], "share": round(620 / 1020, 6)},
                          {"card_id": L["k"], "share": round(520 / 1020, 6)}]
    # nom : win condition du pivot d'abord (Hog Rider), puis part décroissante, puis id
    assert x1["name_card_ids"] == [HOG, L["a"], L["b"]]
    assert x3["name_card_ids"] == [L["a"], L["b"], L["c"]]
    # chaque deck publié porte son archétype (chaîne)
    by_hash = {d["deck_hash"]: d["archetype_id"] for d in s["decks"]["1000"]["items"]}
    assert by_hash[str(h["X2"])] == str(h["X3"]) and by_hash[str(h["X5"])] == str(h["X1"])
    assert by_hash[str(h["X6"])] is None
    # Top 100 : mêmes pivots (Top 1000), seuil de M53 dans le segment
    for seg in ("100", "500"):
        b = s["archetypes"][seg]
        total = sum(a["appearances"] for a in b["items"]) + b["other"]["appearances"] + b["none"]["appearances"]
        assert abs(total - s["global"][seg]["decks"]) < 1e-6
    assert_privacy(s)


def test_archetype_miroir(monkeypatch):
    """Miroir d'archétype = adversaire du même archétype (X5 contre X1), pas seulement le même deck."""
    monkeypatch.setattr(config, "SEASON_ARCH_PIVOT_MIN_SIDES", 1)
    monkeypatch.setattr(config, "ARCH_PIVOT_MIN_PLAYERS", 1)
    d = ss.season_days("2026-11")[12]
    x1, x5, x6 = ARCH["X1"][0], ARCH["X5"][0], ARCH["X6"][0]
    rows = [mk(at(d, 1), (tag(1), 5, x1), (tag(2), 6, x5)),
            mk(at(d, 2), (tag(3), 7, x1), (tag(4), 8, x1)),
            mk(at(d, 3), (tag(5), 9, x1), (tag(6), 10, x6), p_wins=True)]
    comp = ss.compute_season("2026-11", rows, quality(ss.season_days("2026-11")), catalog={}, win_conditions=())
    model = ss.archetype_model(comp)
    h1, h5, h6 = deck_hash(x1), deck_hash(x5), deck_hash(x6)
    assert model.pivots == [h1, h6] and model.attach[h5] == h1
    seg = comp.segments[1000]
    arch = dict(zip(ss._ENTITY_KEYS, ss.archetype_vectors(seg, model.attach)[h1]))
    deck = dict(zip(ss._ENTITY_KEYS, ss._deck_vectors(seg)[h1]))
    m = 10 ** config.WEIGHT_DECIMALS
    assert arch["appearances"] == 5 * m and arch["mirror_appearances"] == 4 * m
    assert arch["wins"] + arch["losses"] == 1 * m and arch["wins"] == m
    assert deck["appearances"] == 4 * m and deck["mirror_appearances"] == 2 * m
    assert deck["wins"] + deck["losses"] == 2 * m


# --------------------------------------------------------------------------- M55 : familles


FILL = tuple(range(26000700, 26000720))


def _with(*cards: int) -> tuple[int, ...]:
    return tuple(sorted((*cards, *FILL[:config.DECK_SIZE - len(cards)])))


def test_familles_exemple():
    """Top 100 : D1 (Hog Rider) w = 1 ; D2 (Golem + Miner) w = 0,5 (joueur à 20 côtés, 19 hors Top 100) ;
    D3 (aucune) w = 1 ; D4 (Graveyard) w = 1 ; `decks` = 3,5."""
    d = ss.season_days("2026-11")[12]
    d1, d2, d3, d4 = _with(HOG), _with(GOLEM, MINER), _with(), _with(GRAVEYARD)
    rows = [side_battle(at(d, 1), (tag(1), 10, d1)), side_battle(at(d, 2), (tag(2), 20, d2)),
            side_battle(at(d, 3), (tag(3), 30, d3)), side_battle(at(d, 4), (tag(4), 40, d4))]
    rows += [side_battle(at(d, 10 + k), (tag(2), 600, d2)) for k in range(19)]
    s = summarize("2026-11", rows, quality(ss.season_days("2026-11")))
    wc = s["win_conditions"]["100"]
    assert s["global"]["100"]["decks"] == 3.5
    fam = wc["families"]
    assert fam["beliers"]["share"] == 0.285714 and fam["beliers"]["appearances"] == 1
    assert fam["bulldozers"]["share"] == 0.142857 and fam["bulldozers"]["appearances"] == 0.5
    assert fam["artificiers"]["share"] == 0.428571 and fam["artificiers"]["appearances"] == 1.5
    assert fam["beliers"]["label"] == "Béliers" and HOG in fam["beliers"]["card_ids"]
    part = {k: v["appearances"] for k, v in wc["partition"].items()}
    assert part == {"only_bulldozers": 0, "only_beliers": 1, "only_artificiers": 1, "multi": 0.5, "none": 1}
    assert sum(part.values()) == 3.5
    assert wc["partition"]["multi"]["share"] == round(0.5 / 3.5, 6)
    # P3 : winrate d'une famille sous WINRATE_MIN_GAMES non écrit, `games_wr` écrit
    assert fam["beliers"]["games_wr"] == 1 and fam["beliers"]["winrate"] is None


def test_famille_miroir():
    d = ss.season_days("2026-11")[12]
    rows = [mk(at(d, 1), (tag(1), 5, _with(HOG)), (tag(2), 6, _with(26000006))),  # Hog / Balloon : Béliers
            mk(at(d, 2), (tag(3), 7, _with(HOG)), (tag(4), None, _with(GOLEM)))]
    comp = ss.compute_season("2026-11", rows, quality(ss.season_days("2026-11")), catalog={})
    vec = dict(zip(ss._ENTITY_KEYS, comp.segments[1000].family_stats["beliers"]))
    m = 10 ** config.WEIGHT_DECIMALS
    assert vec["appearances"] == 3 * m and vec["mirror_appearances"] == 2 * m
    assert vec["wins"] == m and vec["wins_opp_out"] == m


# --------------------------------------------------------------------------- M56 : paires


def test_paire_exemple():
    e = analyze._rounded(ss.pair_entry(1, 2, 1000, 300, 2000, 10000))
    assert e["p_b_given_a"] == 0.3 and e["lift"] == 1.5
    assert [round(x, 4) for x in e["p_ci"]] == [0.2724, 0.3291]
    assert (e["a"], e["b"], e["n_a"], e["n_ab"]) == (1, 2, 1000, 300)
    # 7 compagnons éligibles : seuls les 5 premiers (P décroissant, lift décroissant, id) sont écrits
    comps = [(10 + k, 300 - 10 * k, 2000) for k in range(7)]
    kept = ss.select_pairs(1, 1000, comps, 10000)
    assert [p["b"] for p in kept] == [10, 11, 12, 13, 14]
    tie = ss.select_pairs(1, 1000, [(30, 300, 2000), (20, 300, 1000), (10, 300, 2000)], 10000)
    assert [p["b"] for p in tie] == [20, 10, 30]


A_, B_, C_ = 26000800, 26000801, 26000810
P_DECK = tuple(range(26000800, 26000808))  # A, B, p1..p6
Q_DECK = (A_, C_, *range(26000811, 26000817))  # A, C, q1..q6


def test_paires_integration():
    """Top 100 : deck P = {A, B, p1..p6} joué par 260 joueurs ; deck Q = {A, C, q1..q6} par 4 joueurs
    × 10 côtés (n_AC = 40 ≥ 30 mais 4 joueurs → paire absente)."""
    d = ss.season_days("2026-11")[12]
    rows = [side_battle(at(d, k), (tag(30000 + k), 1 + k % 100, P_DECK)) for k in range(260)]
    rows += [side_battle(at(d, 1000 + 10 * p + j, 14), (tag(31000 + p), 1 + p, Q_DECK))
             for p in range(4) for j in range(10)]
    s = summarize("2026-11", rows, quality(ss.season_days("2026-11")))
    pairs = s["pairs"]["100"]
    by_a: dict[int, list] = {}
    for p in pairs:
        by_a.setdefault(p["a"], []).append(p)
    assert sorted(by_a) == list(P_DECK)  # C (n = 40) et q* sans liste ; A : n = 300
    assert [p["b"] for p in by_a[A_]] == [26000801, 26000802, 26000803, 26000804, 26000805]
    first = by_a[A_][0]
    assert first["n_a"] == 300 and first["n_ab"] == 260 and first["p_b_given_a"] == round(260 / 300, 6)
    assert first["lift"] == round(260 * 300 / (300 * 260), 6)
    # B : P(·|B) = 1 partout ; lift plus fort pour p1..p6 (n = 260) que pour A (n = 300) → A exclu
    assert [p["b"] for p in by_a[B_]] == [26000802, 26000803, 26000804, 26000805, 26000806]
    assert all(p["b"] != C_ for p in pairs) and all(p["a"] != C_ for p in pairs)
    assert_privacy(s)


# --------------------------------------------------------------------------- invariants et recalcul indépendant


def _random_season(seed: int = 3):
    """Saison 2026-12, 8 jours valides sur 10 : 70 joueurs (1 à 60 parties par jour), decks tirés autour
    de deux noyaux (archétypes) et de familles réelles ; rangs variés (dont adversaires hors segment)."""
    rng = random.Random(seed)
    days = ss.season_days("2026-12")[:10]
    core1 = (HOG, *range(26000900, 26000905))
    core2 = (GOLEM, MINER, *range(26000910, 26000914))
    extra = list(range(26000920, 26000932))
    pool = []
    for core in (core1, core2):
        for k in range(8):
            pool.append(tuple(sorted({*core, *rng.sample(extra, config.DECK_SIZE - len(core))})))
    pool.append(tuple(range(26000940, 26000948)))
    players = [(tag(70000 + i), rng.choice(pool)) for i in range(70)]
    rows = []
    for d in days:
        for i, (t, deck) in enumerate(players):
            for j in range(rng.randint(1, 60) // 2):
                ot, odeck = rng.choice(players)
                if ot == t:
                    continue
                own = deck if rng.random() < 0.8 else rng.choice(pool)
                r1 = rng.choice([None, *range(1, 1200, 7)])
                r2 = rng.choice([None, *range(1, 1200, 7)])
                when = datetime(d.year, d.month, d.day, 8 if d == days[0] else 0, tzinfo=UTC) + timedelta(
                    seconds=rng.randint(0, 15 * 3600))
                rows.append(mk(when, (t, r1, own), (ot, r2, odeck), p_wins=rng.random() < 0.5))
    rows = list({r.battle_id: r for r in rows}.values())
    invalid = {days[4], days[7]}
    q = [{"day": d.isoformat(), "is_valid": d not in invalid} for d in days]
    return rows, q, invalid


@pytest.fixture(scope="module")
def random_summary():
    rows, q, invalid = _random_season()
    fams = ss.load_win_conditions()
    comp = ss.compute_season("2026-12", rows, q, catalog={}, win_conditions=fams)
    return rows, q, invalid, comp, ss.summary_blocks(comp)


def _brute_sides(rows, invalid, bound):
    """Recalcul indépendant (règles M28–M30 écrites à nouveau) : (tag, deck, opp_deck, w, outcome, opp_out)."""
    start, end = analyze.season_bounds("2026-12")
    n = Counter()
    for r in rows:
        for t, rank in ((r.tag_a, r.rank_a), (r.tag_b, r.rank_b)):
            if rank is not None and 0 < rank <= config.RANKING_TARGET_SIZE:
                n[(t, r.battle_time.date())] += 1
    for r in rows:
        d = r.battle_time.date()
        if not (start <= r.battle_time < end) or d in invalid:
            continue
        for (t, rank, deck), (orank, odeck), out in (
                ((r.tag_a, r.rank_a, r.deck_a), (r.rank_b, r.deck_b), {0: 0, 1: 1, 2: -1}[r.winner]),
                ((r.tag_b, r.rank_b, r.deck_b), (r.rank_a, r.deck_a), {0: 0, 1: -1, 2: 1}[r.winner])):
            if rank is None or not 0 < rank <= bound:
                continue
            w = min(Fraction(1), Fraction(config.PER_PLAYER_DAILY_CAP, n[(t, d)]))
            yield t, tuple(deck), tuple(odeck), w, out, orank is None or not 0 < orank <= bound


def test_recalcul_independant_decks_familles_paires(random_summary):
    rows, _, invalid, comp, s = random_summary
    fams = ss.load_win_conditions()
    tol = 1e-6 * 2000
    for bound in config.SEGMENT_BOUNDS:
        seg = str(bound)
        sides = list(_brute_sides(rows, invalid, bound))
        decks = sum(w for *_, w, _, _ in sides)
        assert abs(float(decks) - s["global"][seg]["decks"]) < tol
        app, players = Counter(), {}
        for t, deck, _, w, _, _ in sides:
            app[deck] += w
            players.setdefault(deck, set()).add(t)
        # M53 : decks publiés exacts (players entiers, appearances), ordre, autres
        published = {tuple(d["card_ids"]): d for d in s["decks"][seg]["items"]}
        for deck, d in published.items():
            assert d["players"] == len(players[deck]) and abs(d["appearances"] - float(app[deck])) < 1e-4
            mir = [(w, out) for _, dk, od, w, out, _ in sides if dk == deck and od == deck]
            games = sum(w for _, dk, od, w, out, _ in sides if dk == deck and od != deck and out != 0)
            assert abs(d["games_wr"] - float(games)) < 1e-4
            assert abs(d["mirror_rate"] - float(sum(w for w, _ in mir) / app[deck])) < 1e-5
        want = sorted((deck for deck in app if len(players[deck]) >= 5 and app[deck] >= 30),
                      key=lambda dk: (-app[dk], deck_hash(dk)))[:config.SEASON_DECKS_MAX]
        assert list(published) == want
        other = s["decks"][seg]["other_decks"]
        assert other["count"] == len(app) - len(want)
        assert abs(sum(d["appearances"] for d in published.values()) + other["appearances"]
                   - s["global"][seg]["decks"]) < tol
        # M55 : familles (non exclusif) et partition
        for f in fams:
            fs = [(w, out, set(od) & set(f.card_ids)) for _, dk, od, w, out, _ in sides if set(dk) & set(f.card_ids)]
            got = s["win_conditions"][seg]["families"][f.id]
            assert abs(got["appearances"] - float(sum(w for w, _, _ in fs))) < tol
            wins = sum(w for w, out, mirror in fs if out == 1 and not mirror)
            games = sum(w for w, out, mirror in fs if out != 0 and not mirror)
            assert abs(got["games_wr"] - float(games)) < tol
            if got["winrate"] is not None:
                assert abs(got["winrate"] - float(wins / games)) < 1e-5
        part = s["win_conditions"][seg]["partition"]
        assert abs(sum(v["appearances"] for v in part.values()) - s["global"][seg]["decks"]) < tol
        multi = sum(w for _, dk, _, w, _, _ in sides if sum(bool(set(dk) & set(f.card_ids)) for f in fams) >= 2)
        assert abs(part["multi"]["appearances"] - float(multi)) < tol
        # M54 : archétypes publiés + autres + hors archétype = decks
        arch = s["archetypes"][seg]
        total = (sum(a["appearances"] for a in arch["items"]) + arch["other"]["appearances"]
                 + arch["none"]["appearances"])
        assert abs(total - s["global"][seg]["decks"]) < tol
        # M56 : n_AB, players_AB
        cards_app = {c["card_id"]: c["appearances"] for c in s["cards"][seg]}
        for p in s["pairs"][seg]:
            nab = sum(w for _, dk, _, w, _, _ in sides if p["a"] in dk and p["b"] in dk)
            pl = {t for t, dk, *_ in sides if p["a"] in dk and p["b"] in dk}
            assert abs(p["n_ab"] - float(nab)) < tol and len(pl) >= config.DECK_PUBLISH_MIN_PLAYERS
            assert p["n_a"] == cards_app[p["a"]]
    assert s["archetypes"]["1000"]["items"], "la fixture doit produire au moins un archétype publié"
    assert s["pairs"]["1000"], "la fixture doit produire des paires"
    assert_privacy(s)


def test_determinisme_t62_combats_permutes(random_summary):
    rows, q, _, _, s = random_summary
    shuffled = list(rows)
    random.Random(11).shuffle(shuffled)
    comp = ss.compute_season("2026-12", shuffled, list(reversed(q)), catalog={},
                             win_conditions=ss.load_win_conditions())
    assert analyze.dump_json(ss.summary_blocks(comp)) == analyze.dump_json(s)


def test_saison_non_publiable_blocs_t62_vides():
    days = ss.season_days("2026-11")
    s = summarize("2026-11", _deck_threshold_rows(), quality(days[:3]))
    for key in ("decks", "archetypes", "win_conditions", "pairs"):
        assert s[key] == {}


# =========================================================================== T63 : M58–M60, validation M59

import gzip
import shutil

import jsonschema

from tracker.models import RunMetrics, RunStatus
from tracker.season_replay import (
    ArchiveRead,
    Arrival,
    SeasonBattles,
    season_window,
)

SCHEMA = json.loads((ROOT / "docs" / "season_summary.schema.json").read_text(encoding="utf-8"))
S12 = "2026-12"
LAST_RUN_12 = datetime(2027, 1, 7, 2, 17, 30, tzinfo=UTC)
NOW_12 = datetime(2027, 1, 7, 3, 55, tzinfo=UTC)
RARE = tuple(range(26000960, 26000968))  # deck joué une seule fois (cartes à days_present = 1)


def iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def gel(d: date) -> datetime:
    """Heure de gel synthétique d'un jour (analyse de d + 3 j à 03:50) ; le code la lit dans `computed_at`."""
    return datetime(d.year, d.month, d.day, 3, 50, 12, tzinfo=UTC) + timedelta(days=3)


def make_sb(season: str, rows, arrivals, archives=None) -> SeasonBattles:
    start, end = season_window(season)
    return SeasonBattles(season, start, end, start.date(), end.date(), rows={r.battle_id: r for r in rows},
                         arrivals=dict(arrivals), archives=list(archives or ()))


def archive_reads(n: int = 3, start: datetime = datetime(2026, 12, 7, 8, 17, tzinfo=UTC)) -> list[ArchiveRead]:
    out = []
    for k in range(n):
        t = start + timedelta(hours=2 * k)
        out.append(ArchiveRead(f"archive-{t:%Y-%m}", f"run-{100 + k}-{t:%Y%m%dT%H%M%SZ}.jsonl.gz", 100 + k, t,
                               1000 + k, f"{k:064x}", 0, 0))
    return out


def analysis_rows(sb: SeasonBattles, gels: dict[date, datetime], method: str = config.CARD_STATS_METHOD):
    """Lignes `card_daily_totals` telles que l'analyse quotidienne les aurait écrites au gel de chaque jour
    (état `SeasonBattles.as_of(g)` de T60), au format de `Storage.get_card_totals`."""
    out = []
    for d, g in sorted(gels.items()):
        rows = [r for r in sb.as_of(g) if r.battle_time.date() == d]
        _, totals = analyze.daily_rows(analyze.compute_daily(rows), config.config_hash(), g)
        out += [{**t, "day": t["day"].isoformat(), "computed_at": iso(g), "method": method}
                for t in totals if t["season_id"] == sb.season_id and t["day"] == d]
    return out


def last_run(started: datetime = LAST_RUN_12, status: RunStatus = RunStatus.OK, **notes) -> RunMetrics:
    return RunMetrics(run_id=4242, started_at=started, status=status, notes=dict(notes))


def _t63_fixture():
    """Saison 2026-12 aléatoire (8 jours valides sur 10) + un deck rare joué une fois ; arrivées : 1 h
    après le combat, sauf 5 % des combats du 09/12 arrivés après le gel (écart final, 4b) et des rangs
    du 10/12 remplis après le gel (état au gel sans ce rang)."""
    rows, q, _ = _random_season()
    days = ss.season_days(S12)[:10]
    rows = rows + [mk(at(days[1], 99), (tag(990001), 3, RARE), (tag(990002), None, D1))]
    arrivals = {}
    for r in rows:
        d = r.battle_time.date()
        seen = r.battle_time + timedelta(hours=1)
        a = Arrival(seen, seen if r.rank_a is not None else None, seen if r.rank_b is not None else None)
        if d == days[2] and r.battle_id % 20 == 0:
            late = gel(d) + timedelta(hours=1)
            a = Arrival(late, late if r.rank_a is not None else None, late if r.rank_b is not None else None)
        elif d == days[3] and r.battle_id % 10 == 1 and r.rank_a is not None:
            a.rank_a_at = gel(d) + timedelta(hours=2)
        arrivals[r.battle_id] = a
    sb = make_sb(S12, rows, arrivals, archive_reads())
    gels = {d: gel(d) for d in sorted({r.battle_time.date() for r in sb.battles()})}
    return sb, q, analysis_rows(sb, gels), days


def build(sb, q, totals, **kw):
    args = dict(catalog={}, card_totals=totals, last_run=last_run(), computed_at=NOW_12, git_sha="a" * 40)
    args.update(kw)
    return ss.build_summary(sb, q, **args)


@pytest.fixture(scope="module")
def t63():
    sb, q, totals, days = _t63_fixture()
    return sb, q, totals, days, build(sb, q, totals)


# --------------------------------------------------------------------------- bilan complet, schéma


def test_bilan_complet_valide_contre_le_schema(t63):
    _, _, totals, _, res = t63
    assert res.validated, res.errors
    doc = res.doc
    jsonschema.validate(doc, SCHEMA)
    assert doc["validation"]["checks"] == dict.fromkeys(ss.CHECKS, True)
    assert doc["validation"]["daily_rows_compared"] == len(totals) == 3 * 10
    assert doc["validation"]["daily_rows_other_method"] == 0
    inputs = doc["comparability"]["inputs"]
    assert inputs["source"] == "archive_replay" and inputs["last_run_id"] == 4242
    assert inputs["last_run_started_at"] == "2027-01-07T02:17:30Z" and inputs["runs_read"] == 3
    assert inputs["archives"] == [a.as_input() for a in archive_reads()]
    assert inputs["first_run_started_at"] == "2026-12-07T08:17:00Z"
    comp = doc["comparability"]
    assert comp["card_stats_method"] == config.CARD_STATS_METHOD and comp["config_hash"] == config.config_hash()
    assert set(comp["keys"]) == set(config.SEASON_COMPARABILITY_KEYS)
    assert comp["keys"]["SEGMENT_BOUNDS"] == list(config.SEGMENT_BOUNDS)
    assert comp["season_archetype_method"] == "season_pivot_v1"
    assert comp["archetype_params"]["ARCH_MAX_DISTANCE"] == config.ARCH_MAX_DISTANCE
    assert comp["win_conditions_sha256"] == ss.sha256_hex((ROOT / config.WIN_CONDITIONS_FILE).read_bytes())
    assert doc["vs_previous"] is None
    assert doc["computed_at"] == comp["computed_at"] == "2027-01-07T03:55:00Z"
    assert res.text == analyze.dump_json(doc) and "\n" not in res.text[:-1]
    assert_privacy(doc)


def test_top_decks_share_lit_la_cle_de_config(monkeypatch):
    apps = {1: Decimal(5), 2: Decimal(3), 3: Decimal(2)}
    assert ss.top_decks_share(apps, 10) == 1.0
    monkeypatch.setattr(config, "SEASON_TOP_DECKS_SHARE_N", 1)
    assert ss.top_decks_share(apps, 10) == 0.5


# --------------------------------------------------------------------------- M50 : déterminisme, empreinte


def test_determinisme_et_empreinte(t63):
    sb, q, totals, _, res = t63
    again = build(sb, q, totals, computed_at=NOW_12 + timedelta(hours=5))
    assert again.doc["content_sha256"] == res.doc["content_sha256"]
    assert again.text != res.text
    assert json.loads(again.text.replace("2027-01-07T08:55:00Z", "2027-01-07T03:55:00Z")) == res.doc
    # combats lus dans un ordre permuté, lignes de base dans un autre ordre : même fichier
    rows = list(sb.rows.values())
    random.Random(5).shuffle(rows)
    permuted = make_sb(S12, rows, sb.arrivals, sb.archives)
    other = build(permuted, list(reversed(q)), list(reversed(totals)))
    assert other.text == res.text


def test_empreinte_exclut_computed_at_source_et_elle_meme(t63):
    doc = t63[-1].doc
    sha = doc["content_sha256"]
    assert ss.content_sha256(doc) == sha
    changed = json.loads(analyze.dump_json(doc))
    changed["computed_at"] = changed["comparability"]["computed_at"] = "2030-01-01T00:00:00Z"
    changed["comparability"]["inputs"]["source"] = "autre"
    changed["content_sha256"] = "0" * 64
    assert ss.content_sha256(changed) == sha
    # un seul SHA-256 d'archive différent → autre empreinte (la liste des archives y entre)
    changed["comparability"]["inputs"]["archives"][1]["sha256"] = "f" * 64
    assert ss.content_sha256(changed) != sha
    view = ss._fingerprint_view(doc)
    assert "computed_at" not in view and "content_sha256" not in view
    assert "computed_at" not in view["comparability"] and "source" not in view["comparability"]["inputs"]
    assert view["comparability"]["inputs"]["archives"] == doc["comparability"]["inputs"]["archives"]


def test_ecriture_meme_empreinte_non_reecrite(t63, tmp_path):
    sb, q, totals, _, res = t63
    assert ss.write_summary(tmp_path, res) is True
    path = ss.summary_path(tmp_path, S12)
    assert path.read_text(encoding="utf-8") == res.text
    later = build(sb, q, totals, computed_at=NOW_12 + timedelta(days=1))
    assert ss.write_summary(tmp_path, later) is False  # D143 (3) : même content_sha256
    assert json.loads(path.read_text(encoding="utf-8"))["computed_at"] == "2027-01-07T03:55:00Z"
    other = build(sb, q, totals, git_sha="b" * 40)  # code différent : autre empreinte, réécrit
    assert other.doc["content_sha256"] != res.doc["content_sha256"]
    assert ss.write_summary(tmp_path, other, dry_run=True) is True
    assert path.read_text(encoding="utf-8") == res.text  # simulation : rien d'écrit
    assert ss.write_summary(tmp_path, other) is True
    assert path.read_text(encoding="utf-8") == other.text


# --------------------------------------------------------------------------- M59 (1) taille et schéma


def test_taille_1_500_001_refusee_1_500_000_acceptee(t63, monkeypatch, tmp_path):
    doc = t63[-1].doc
    assert any("1500001 octets" in e for e in ss.schema_errors(doc, 1_500_001, SCHEMA))
    assert ss.schema_errors(doc, 1_500_000, SCHEMA) == []
    sb, q, totals, _, res = t63
    monkeypatch.setattr(config, "SEASON_SUMMARY_MAX_BYTES", res.nbytes - 1)
    big = build(sb, q, totals)
    assert not big.validated and big.errors["schema"] and big.first_error()[0] == "schema"
    with pytest.raises(ValueError):
        ss.write_summary(tmp_path, big)
    assert not ss.summary_path(tmp_path, S12).exists()
    monkeypatch.setattr(config, "SEASON_SUMMARY_MAX_BYTES", res.nbytes)
    assert build(sb, q, totals).validated


def test_schema_refuse_un_bilan_mal_forme(t63):
    doc = json.loads(t63[-1].text)
    doc["decks"]["1000"]["items"][0]["deck_hash"] = 12
    assert any("deck_hash" in e for e in ss.schema_errors(doc, 10, SCHEMA))
    doc = json.loads(t63[-1].text)
    doc["cards"]["1000"][0]["trend"] = {}  # tendance chiffrée hors up / down
    assert ss.schema_errors(doc, 10, SCHEMA)


# --------------------------------------------------------------------------- M59 (2) last_run


def test_last_run_bornes():
    assert ss.last_run_min_start("2026-11") == datetime(2026, 12, 10, 2, 0, tzinfo=UTC)
    assert ss.last_run_min_start(S12) == datetime(2027, 1, 7, 2, 0, tzinfo=UTC)
    assert ss.last_run_errors("2026-11", last_run(datetime(2026, 12, 10, 2, 0, tzinfo=UTC))) == []
    early = ss.last_run_errors("2026-11", last_run(datetime(2026, 12, 10, 1, 59, tzinfo=UTC)))
    assert early and "2026-12-10T01:59:00Z" in early[0]
    assert ss.last_run_errors("2026-11", last_run(datetime(2026, 12, 10, 2, 17, tzinfo=UTC), RunStatus.FAILED))
    assert ss.last_run_errors("2026-11", last_run(datetime(2026, 12, 10, 2, 17, tzinfo=UTC), replay_of={"run_id": 1}))
    assert ss.last_run_errors("2026-11", None)


def test_last_run_par_defaut():
    def run(i, t, status=RunStatus.OK, **notes):
        return RunMetrics(run_id=i, started_at=t, status=status, notes=notes)
    runs = [run(1, datetime(2026, 12, 10, 0, 17, tzinfo=UTC)), run(2, datetime(2026, 12, 10, 2, 17, tzinfo=UTC)),
            run(3, datetime(2026, 12, 10, 3, 0, tzinfo=UTC), RunStatus.FAILED),
            run(4, datetime(2026, 12, 10, 3, 10, tzinfo=UTC), replay_of={"run_id": 2}),
            run(5, datetime(2026, 12, 10, 4, 17, tzinfo=UTC))]
    assert ss.pick_last_run(runs, "2026-11").run_id == 2
    assert ss.pick_last_run(runs, "2026-11", 5).run_id == 5
    assert ss.pick_last_run(runs, "2026-11", 99) is None


def test_last_run_0159_bilan_non_valide(t63):
    sb, q, totals, _, _ = t63
    res = build(sb, q, totals, last_run=last_run(datetime(2027, 1, 7, 1, 59, tzinfo=UTC)))
    assert not res.validated and res.first_error()[0] == "last_run"
    assert res.doc["validation"]["checks"]["last_run"] is False


# --------------------------------------------------------------------------- M59 (3) invariants


def test_invariants_ecart_injecte_de_1e_5(t63):
    """Écart de 10⁻⁵ sur un `wins` : détecté pour une carte dont la somme compte peu de termes arrondis
    (`t` = 5 × `days_present` = 5, tolérance 5·10⁻⁶ ; voir l'écart signalé au director)."""
    _, _, _, _, res = t63
    doc = json.loads(res.text)
    comp_terms = {seg: {"deck_terms": 10**6, "partition_terms": 10**6} for seg in doc["cards"]}
    assert ss.invariant_errors(doc, comp_terms) == []
    rare = next(c for c in doc["cards"]["1000"] if c["card_id"] == RARE[0])
    assert rare["days_present"] == 1
    lhs = sum(Decimal(str(rare[k])) for k in ("wins", "losses", "draws", "mirror_appearances"))
    sign = 1 if lhs >= Decimal(str(rare["appearances"])) else -1
    rare["wins"] = float(Decimal(str(rare["wins"])) + sign * Decimal("1e-5"))
    errors = ss.invariant_errors(doc, comp_terms)
    assert errors and f"carte {RARE[0]}" in errors[0]


def test_invariants_sommes_de_segment_et_emboitement(t63):
    sb, q, _, _, res = t63
    comp = ss.compute_season(S12, sb.battles(), q, catalog={}, win_conditions=ss.load_win_conditions())
    terms = ss.segment_terms(comp)
    assert all(t["deck_terms"] > 0 and t["partition_terms"] > 0 for t in terms.values())
    base = json.loads(res.text)
    assert ss.invariant_errors(base, terms) == []
    for mutate, word in (
            (lambda d: d["decks"]["500"]["other_decks"].update(appearances=d["decks"]["500"]["other_decks"]["appearances"] + 0.01), "other_decks"),
            (lambda d: d["archetypes"]["100"]["none"].update(appearances=d["archetypes"]["100"]["none"]["appearances"] + 0.01), "archétypes"),
            (lambda d: d["win_conditions"]["1000"]["partition"]["none"].update(appearances=d["win_conditions"]["1000"]["partition"]["none"]["appearances"] + 0.01), "partition"),
            (lambda d: d["global"]["100"].update(players=d["global"]["500"]["players"] + 1), "emboîtement"),
            (lambda d: d["cards"]["1000"][0].update(appearances=d["cards"]["1000"][0]["appearances"] + 0.01), "Σ A")):
        doc = json.loads(res.text)
        mutate(doc)
        assert any(word in e for e in ss.invariant_errors(doc, terms)), word


# --------------------------------------------------------------------------- M59 (4a), (4b)


def test_validation_4a_exemple_chiffre():
    """§10 bis.5 « Validation (4a) » : ligne Top 1000 du 28/11, sides_raw 26 410, decks 8 253,0."""
    assert ss.daily_gate(26410, Decimal("8253.0"), 26410, Decimal("8253.000000")) == []
    assert ss.daily_gate(26410, Decimal("8253.0"), 26411, Decimal("8253.000000"))
    assert ss.daily_gate(26410, Decimal("8253.0"), 26410, Decimal("8253.5"))
    # tolérance WEIGHT_TOL_PER_TERM × 2 : un millionième d'écart passe, trois non
    assert ss.daily_gate(1, Decimal("1.000001"), 1, Decimal(1)) == []
    assert ss.daily_gate(1, Decimal("1.000003"), 1, Decimal(1))
    gap = ss.decks_gap(Decimal("8558.4"), Decimal("8253.0"))
    assert round(float(gap) * 100, 2) == 3.70 and gap > ss.DAILY_GAP_REPORT_SHARE
    assert ss.decks_gap(5, 0) is None


def _daily(t63, totals):
    sb, q, _, _, _ = t63
    comp = ss.compute_season(S12, sb.battles(), q, catalog={}, win_conditions=ss.load_win_conditions())
    return ss.daily_check(sb, totals, comp)


def test_4a_passe_et_4b_informatif(t63):
    _, _, totals, days, res = t63
    v = res.doc["validation"]
    # 5 % des combats du 09/12 arrivés après le gel, rangs du 10/12 remplis après le gel : (4a) égal,
    # (4b) écart écrit (le plus grand en valeur absolue, avec son jour et son segment), bilan validé
    assert res.validated and v["checks"]["daily_at_freeze"] is True
    gap = v["max_daily_decks_gap"]
    assert gap["day"] in (days[2].isoformat(), days[3].isoformat()) and gap["value"] > 0.01
    assert v["daily_rows_gap_over_1pct"] >= 2
    late_day = date.fromisoformat(gap["day"])
    final = {(t["day"], t["segment"]): t for t in analysis_rows(t63[0], {late_day: datetime(2030, 1, 1, tzinfo=UTC)})}
    base = next(t for t in totals if t["day"] == gap["day"] and t["segment"] == gap["segment"])
    want = (Fraction(str(final[(gap["day"], gap["segment"])]["decks"])) - Fraction(str(base["decks"]))) / Fraction(str(base["decks"]))
    assert gap["value"] == round(float(want), 6)


def test_4a_ecart_d_une_unite_ou_de_decks(t63):
    totals = t63[2]
    bumped = [dict(t) for t in totals]
    bumped[4]["sides_raw"] += 1
    check = _daily(t63, bumped)
    assert len(check.errors) == 1 and "sides_raw" in check.errors[0]
    bumped = [dict(t) for t in totals]
    bumped[7]["decks"] = Decimal(str(bumped[7]["decks"])) + Decimal("0.5")
    check = _daily(t63, bumped)
    assert len(check.errors) == 1 and "decks" in check.errors[0]


def test_4a_couple_present_d_un_seul_cote(t63):
    totals, days = t63[2], t63[3]
    # ligne absente en base alors que le rejeu au gel a des côtés comptés
    missing = [t for t in totals if not (t["day"] == days[5].isoformat() and t["segment"] == 500)]
    check = _daily(t63, missing)
    assert len(check.errors) == 1 and "aucune ligne en base" in check.errors[0]
    # ligne en base sans côté au gel (jour sans combat dans le rejeu)
    ghost = dict(totals[0], day=ss.season_days(S12)[20].isoformat(), sides_raw=3, decks=Decimal(3))
    check = _daily(t63, [*totals, ghost])
    assert check.errors and "sans côté compté au gel" in check.errors[0]


def test_4a_jour_valide_sans_ligne_bloquant_jour_invalide_mentionne(t63):
    """D147 (2) : un jour **valide** sans aucune ligne en base est un échec bloquant de (4a) ; un jour
    **invalide** sans ligne est seulement mentionné dans le résumé (`days_without_rows`)."""
    sb, q, totals, days, _ = t63
    valid = {date.fromisoformat(r["day"]) for r in q if r["is_valid"]}
    assert days[6] in valid and days[4] not in valid
    # jour valide sans ligne : échec, nommé, pas de simple mention
    check = _daily(t63, [t for t in totals if t["day"] != days[6].isoformat()])
    assert len(check.errors) == 1 and check.days_without_rows == []
    assert days[6].isoformat() in check.errors[0] and "jour valide sans aucune ligne" in check.errors[0]
    res = build(sb, q, [t for t in totals if t["day"] != days[6].isoformat()])
    assert not res.validated and res.first_error()[0] == "daily_at_freeze"
    assert res.doc["validation"]["checks"]["daily_at_freeze"] is False
    # jour invalide sans ligne : mention seulement, (4a) passe
    check = _daily(t63, [t for t in totals if t["day"] != days[4].isoformat()])
    assert check.errors == [] and check.days_without_rows == [days[4].isoformat()]
    # jours invalides sans combat ni ligne (fin de saison hors fixture) : ni échec ni mention
    assert ss.season_days(S12)[20] not in valid
    assert _daily(t63, totals).errors == [] and _daily(t63, totals).days_without_rows == []


def test_4a_jour_valide_sans_combat_ni_ligne_ignore(t63):
    """Jour valide sans aucun côté compté (ni au gel ni à la fin) et sans ligne : rien à comparer, ni échec
    ni mention (seul un jour à côtés comptés sans ligne trahit une publication manquante)."""
    sb, q, totals, _, _ = t63
    extra = ss.season_days(S12)[20]
    comp = ss.compute_season(S12, sb.battles(), [*q, {"day": extra.isoformat(), "is_valid": True}], catalog={},
                             win_conditions=ss.load_win_conditions())
    check = ss.daily_check(sb, totals, comp)
    assert check.errors == [] and check.days_without_rows == []


def test_4a_autre_methode_comptee_non_comparee(t63):
    totals, days = t63[2], t63[3]
    other = [dict(t, method="recent_cap_v1", sides_raw=t["sides_raw"] + 7) if t["day"] == days[1].isoformat()
             else t for t in totals]
    check = _daily(t63, other)
    assert check.errors == [] and check.other_method == 3 and check.compared == len(totals) - 3


def test_4a_heure_de_gel_lue_dans_computed_at(t63):
    """`computed_at` déplacé d'un passage (plus tôt) : le rejeu arrêté là ne retrouve plus la base ;
    avec des lignes recalculées à ce gel, le contrôle suit et passe."""
    sb, totals, days = t63[0], t63[2], t63[3]
    d = days[4]
    earlier = datetime(d.year, d.month, d.day, 10, 17, tzinfo=UTC)  # passage du jour même
    moved = [dict(t, computed_at=iso(earlier)) if t["day"] == d.isoformat() else t for t in totals]
    assert _daily(t63, moved).errors
    recomputed = [t for t in totals if t["day"] != d.isoformat()] + analysis_rows(sb, {d: earlier})
    check = _daily(t63, recomputed)
    assert check.errors == [] and check.compared == len(totals)


def test_4a_rang_rempli_apres_le_gel(t63):
    """Au 10/12, des rangs remplis après le gel : la base (au gel) les ignore ; le rejeu final les
    compte. (4a) passe, l'écart final apparaît au 10/12."""
    sb, totals, days = t63[0], t63[2], t63[3]
    late = [r for r in sb.battles() if r.battle_time.date() == days[3] and sb.arrivals[r.battle_id].rank_a_at
            and sb.arrivals[r.battle_id].rank_a_at > gel(days[3])]
    assert late
    final = analysis_rows(sb, {days[3]: datetime(2030, 1, 1, tzinfo=UTC)})
    at_gel = [t for t in totals if t["day"] == days[3].isoformat()]
    assert sum(t["sides_raw"] for t in final) > sum(t["sides_raw"] for t in at_gel)


# --------------------------------------------------------------------------- M59 (5) vie privée


def test_motif_de_tag_dans_le_fichier_non_valide(t63, tmp_path):
    sb, q, totals, _, _ = t63
    catalog = {HOG: {"name": "Cochon #PYLQGRJ", "icon": None, "elixirCost": 4}}
    res = build(sb, q, totals, catalog=catalog)
    assert not res.validated and res.first_error()[0] == "privacy"
    assert res.doc["validation"]["checks"]["privacy"] is False
    with pytest.raises(ValueError):
        ss.write_summary(tmp_path, res)


def test_vie_privee_entites_et_cles(t63):
    doc = json.loads(t63[-1].text)
    assert ss.privacy_errors(doc) == []
    doc["decks"]["1000"]["items"][0]["players"] = config.DECK_PUBLISH_MIN_PLAYERS - 1
    doc["pairs"]["1000"][0]["n_ab"] = config.PAIR_MIN_N_AB - 1
    doc["global"]["1000"]["rank_a"] = 3
    errors = ss.privacy_errors(doc)
    assert any("sous seuil publiée" in e for e in errors) and any("paire" in e for e in errors)
    assert any("rank_a" in e for e in errors)


# --------------------------------------------------------------------------- M50 : archives d'un bilan existant


def test_archives_absente_ou_modifiee_refusees(t63):
    sb, q, totals, _, res = t63
    archives = res.doc["comparability"]["inputs"]["archives"]
    assert ss.archive_errors(res.doc, archives) == []
    assert ss.archive_errors(None, []) == []
    changed = [dict(a) for a in archives]
    changed[0]["sha256"] = "e" * 64
    assert "SHA-256" in ss.archive_errors(res.doc, changed)[0]
    assert "absente" in ss.archive_errors(res.doc, archives[1:])[0]
    other = make_sb(S12, sb.rows.values(), sb.arrivals, archive_reads(2))
    refused = build(other, q, totals, existing=res.doc)
    assert not refused.validated and refused.first_error()[0] == "inputs"


# --------------------------------------------------------------------------- M58 : comparabilité, vs_previous


def _doc(season_id: str, *, method: str = "player_weight_v1", days_valid: int = 20, coverage: str = "complete",
         cards=None, global_=None) -> dict:
    keys = ss.comparability_keys()
    keys["CARD_STATS_METHOD"] = method
    return {"season_id": season_id, "season": {"days_valid": days_valid, "coverage": coverage},
            "comparability": {"keys": keys, "season_archetype_method": config.SEASON_ARCHETYPE_METHOD,
                              "archetype_params": ss.archetype_params()},
            "cards": {"1000": cards or []}, "global": global_ or {"1000": {}},
            "win_conditions": {"1000": {"families": {}, "partition": {}}},
            "archetypes": {"1000": {"items": [], "other": {}, "none": {}}}}


def test_comparabilite_exemple_methode_differente():
    prev, cur = _doc("2026-11", method="recent_cap_v1"), _doc("2026-12")
    out = ss.vs_previous_block(prev, cur)
    assert out == {"previous_season_id": "2026-11", "comparable": False,
                   "reasons": ["CARD_STATS_METHOD: recent_cap_v1 ≠ player_weight_v1"], "warnings": []}


def test_comparabilite_une_cle_13_jours_et_seuil_hors_regle(monkeypatch):
    prev, cur = _doc("2026-11"), _doc("2026-12")
    cur["comparability"]["keys"]["SEGMENT_BOUNDS"] = [100, 500, 2000]
    out = ss.vs_previous_block(prev, cur)
    assert not out["comparable"] and out["reasons"] == ["SEGMENT_BOUNDS: [100,500,1000] ≠ [100,500,2000]"]
    assert set(out) == {"previous_season_id", "comparable", "reasons", "warnings"}
    out = ss.vs_previous_block(_doc("2026-11", days_valid=13), _doc("2026-12"))
    assert out["reasons"] == ["SEASON_COMPARE_MIN_VALID_DAYS: 13 < 14"] and "cards" not in out
    # USAGE_MIN_DECKS (seuil d'affichage) différent seul : même bloc `keys`, comparable
    before = ss.comparability_keys()
    monkeypatch.setattr(config, "USAGE_MIN_DECKS", config.USAGE_MIN_DECKS + 1)
    assert ss.comparability_keys() == before
    out = ss.vs_previous_block(_doc("2026-11"), _doc("2026-12"))
    assert out["comparable"] is True and out["reasons"] == []
    # saison partielle : comparable avec l'avertissement
    out = ss.vs_previous_block(_doc("2026-11", coverage="partial"), _doc("2026-12"))
    assert out["comparable"] and out["warnings"] == ["partial"]
    assert ss.vs_previous_block(None, cur) is None
    assert ss.previous_season_id("2026-12") == "2026-11" and ss.previous_season_id("2027-01") == "2026-12"


def _card(cid, a, n, wr_rel, rank_end=None):
    return {"card_id": cid, "appearances": a, "decks": n, "usage": round(a / n, 6), "wr_rel": wr_rel,
            "rank_end": rank_end}


def test_ecart_exemple():
    """§10 bis.5 « Écart » : 12,0 % (8 400 / 70 000) → 9,0 % (6 300 / 70 000) ; wr_rel +1,5 → −0,4 pt."""
    prev = _doc("2026-11", cards=[_card(1, 8400, 70000, 0.015, 3), _card(2, 10, 70000, None)])
    cur = _doc("2026-12", cards=[_card(1, 6300, 70000, -0.004, 5), _card(3, 50, 70000, None)])
    out = ss.vs_previous_block(prev, cur)
    assert out["comparable"]
    seg = out["cards"]["1000"]
    (c,) = seg["changes"]
    assert c["d_usage"] == -0.03 and c["rel_d_usage"] == -0.25
    assert round(c["z"], 1) == -18.3 and c["notable"] is True
    assert c["d_wr_rel"] == -0.019 and c["d_rank_end"] == 2
    assert seg["appeared"] == [3] and seg["disappeared"] == [2]
    # variation faible : pas notable (condition (6) : relatif < 20 %)
    small = ss.vs_previous_block(_doc("a", cards=[_card(1, 7000, 70000, None)]),
                                 _doc("b", cards=[_card(1, 7700, 70000, None)]))
    c = small["cards"]["1000"]["changes"][0]
    assert c["notable"] is False and c["d_usage"] == 0.01 and c["d_wr_rel"] is None
    text = analyze.dump_json(out)
    assert "▲" not in text and "▼" not in text


def test_ecart_global_et_familles():
    prev = _doc("2026-11", global_={"1000": {"decks": 100.5, "players": 40, "ref_wr_ci": [0.4, 0.6],
                                             "elixir_avg": None}, "battles_season": 1000})
    cur = _doc("2026-12", global_={"1000": {"decks": 120.25, "players": 35, "ref_wr_ci": [0.4, 0.6],
                                            "elixir_avg": 3.5}, "battles_season": 900})
    fam = {"label": "x", "card_ids": [1, 2], "share": 0.1}
    prev["win_conditions"]["1000"]["families"] = {"f": fam, "g": dict(fam, card_ids=[3])}
    cur["win_conditions"]["1000"]["families"] = {"f": dict(fam, card_ids=[2, 1], share=0.15),
                                                 "g": dict(fam, card_ids=[3, 4])}
    out = ss.vs_previous_block(prev, cur)
    assert out["global"] == {"1000": {"decks": 19.75, "players": -5, "elixir_avg": None}, "battles_season": -100}
    assert out["win_conditions"]["1000"] == {"families": {"f": {"d_share": 0.05}}, "not_compared": ["g"]}


def _arch(cards: str, app, usage=None):
    return {"archetype_id": str(deck_hash(_deck(cards))), "pivot_card_ids": list(_deck(cards)), "appearances": app,
            "usage": usage}


def test_ecart_archetypes_appariement():
    p1, p2, p3 = _arch("abcdefgh", 500, 0.2), _arch("abcdefij", 400, 0.1), _arch("lmnopqrs", 300, 0.05)
    c1, c2, c3 = _arch("abcdefgk", 600, 0.25), _arch("abcdefik", 300, 0.12), _arch("abcdijkl", 200)
    out = ss.archetype_matching([p1, p2, p3], [c2, c1, c3])
    # c1 (600) d'abord : d = 1 de p1, d = 2 de p2 → p1 ; c2 : p1 déjà apparié, p2 à d = 1 ; c3 : nouveau
    assert out["items"] == [
        {"archetype_id": c1["archetype_id"], "previous_archetype_id": p1["archetype_id"], "status": "matched",
         "d_usage": 0.05},
        {"archetype_id": c2["archetype_id"], "previous_archetype_id": p2["archetype_id"], "status": "matched",
         "d_usage": 0.02},
        {"archetype_id": c3["archetype_id"], "previous_archetype_id": None, "status": "new", "d_usage": None}]
    assert out["absent"] == [p3["archetype_id"]]
    # égalité de distance : plus d'appearances en s − 1
    q1, q2 = _arch("abcdefgh", 100), _arch("abcdefgi", 300)
    tie = ss.archetype_matching([q1, q2], [_arch("abcdefgj", 50)])
    assert tie["items"][0]["previous_archetype_id"] == q2["archetype_id"]
    # paramètres de M54 différents : section non comparable
    prev, cur = _doc("2026-11"), _doc("2026-12")
    cur["comparability"]["archetype_params"]["ARCH_MAX_DISTANCE"] = 3
    out = ss.vs_previous_block(prev, cur)
    assert out["comparable"] and out["archetypes"] == {
        "comparable": False, "reasons": ["ARCH_MAX_DISTANCE: 2 ≠ 3"], "segments": {}}


def test_vs_previous_comparable_valide_contre_le_schema(t63):
    doc = json.loads(t63[-1].text)
    prev = json.loads(t63[-1].text)
    prev["season_id"] = "2026-11"
    for d in (doc, prev):
        d["season"]["days_valid"] = 20
    prev["cards"]["1000"] = prev["cards"]["1000"][1:]
    doc["vs_previous"] = ss.vs_previous_block(prev, doc)
    assert doc["vs_previous"]["comparable"] and doc["vs_previous"]["cards"]["1000"]["appeared"]
    assert ss.schema_errors(doc, 10, SCHEMA) == []
    doc["vs_previous"] = ss.vs_previous_block(dict(prev, comparability={"keys": {}}), doc)
    assert doc["vs_previous"]["comparable"] is False
    assert ss.schema_errors(doc, 10, SCHEMA) == []


# --------------------------------------------------------------------------- CLI compute / witness (stockage fichiers)


LATE_ONLY_DAY = date(2026, 12, 6)


@pytest.fixture
def cli_world(tmp_path):
    """Archives réelles de T60 (`make_archives`), stockage d'origine (passages, `archive_ref`) complété des
    lignes `quality_daily` et `card_daily_*` qu'aurait écrites l'analyse au gel de chaque jour."""
    from test_season_replay import LAST_RUN, make_archives

    from tracker import season_replay

    out, origin = make_archives(tmp_path)
    sb = season_replay.replay_season(season_replay.select_archives([out], "2026-11", LAST_RUN), "2026-11")
    for d in ss.season_days("2026-11"):
        # le 06/12 (d_R') : seul combat arrivé après son gel, aucune ligne en base ; invalide ici pour que
        # le bilan passe (D147 (2) : valide, ce serait un échec de (4a), voir le test qui suit)
        origin.upsert_quality_daily(d, {"is_valid": d != LATE_ONLY_DAY})
    for d in sorted({r.battle_time.date() for r in sb.battles()}):
        g = gel(d)
        rows = [r for r in sb.as_of(g) if r.battle_time.date() == d]
        stats, totals = analyze.daily_rows(analyze.compute_daily(rows), config.config_hash(), g)
        origin.upsert_card_daily([d], [s for s in stats if s["day"] == d], [t for t in totals if t["day"] == d])
    root = tmp_path / "repo"
    for rel in (config.WIN_CONDITIONS_FILE, config.CARDS_CATALOG_FILE, ss.SCHEMA_FILE):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, root / rel)
    return out, origin, root, tmp_path


class NoBattles:
    """Stockage dont toute lecture de `battles` échoue (M50 : le bilan ne lit jamais `battles`)."""

    def __init__(self, inner):
        self.inner = inner

    def __getattr__(self, name):
        if name in ("battles_between", "get_battles", "battles_per_day", "count_quasi_duplicates"):
            raise AssertionError(f"lecture de battles : {name}")
        return getattr(self.inner, name)


def test_cli_compute_puis_witness(cli_world, capsys, monkeypatch):
    out, origin, root, tmp = cli_world
    now = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
    path = ss.summary_path(root, "2026-11")
    common = dict(season_id="2026-11", archives_dir=out, root=root, git_sha="c" * 40)
    assert ss.run_compute(NoBattles(origin), now=now, dry_run=True, **common) == 0
    assert not path.exists()
    summary = tmp / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert ss.run_compute(NoBattles(origin), now=now, **common) == 0
    doc = json.loads(path.read_text(encoding="utf-8"))
    jsonschema.validate(doc, SCHEMA)
    inputs = doc["comparability"]["inputs"]
    assert inputs["last_run_started_at"] == "2026-12-10T02:17:30Z" and inputs["runs_read"] == 6
    assert [a["asset"] for a in inputs["archives"]] == sorted(a["asset"] for a in inputs["archives"])
    assert doc["validation"]["daily_rows_compared"] > 0
    # le seul combat du 06/12 (jour invalide) est arrivé avec last_run, après le gel du 06/12 : aucune
    # ligne ce jour-là en base, mentionné dans le résumé, sans bloquer (D147 (2))
    report = summary.read_text(encoding="utf-8")
    assert "Bilan de saison 2026-11" in report and "jours invalides sans ligne en base : ['2026-12-06']" in report
    text = path.read_text(encoding="utf-8")
    # second calcul : même empreinte, fichier inchangé (même computed_at)
    assert ss.run_compute(origin, now=now + timedelta(hours=3), **common) == 0
    assert path.read_text(encoding="utf-8") == text
    assert "inchangé" in capsys.readouterr().out
    # témoin
    assert ss.main(["witness", "--season", "2026-11", "--root", str(root), "--storage", "files",
                    "--data-dir", str(tmp / "origin"), "--git-commit", "d" * 40,
                    "--now", "2026-12-10T09:30:00Z"]) == 0
    w = origin.get_season_summary("2026-11")
    assert w["content_sha256"] == doc["content_sha256"] and w["bytes"] == len(text.encode("utf-8"))
    assert w["last_run_started_at"].startswith("2026-12-10T02:17:30") and w["git_commit"] == "d" * 40
    assert ss.run_witness(origin, season_id="2026-11", root=root, git_commit="e" * 40, now=now) == 0
    assert origin.get_season_summary("2026-11")["git_commit"] == "d" * 40  # même empreinte : pas réécrit


def test_cli_jour_valide_sans_ligne_refus(cli_world, capsys):
    """D147 (2) : le même 06/12 marqué valide (côtés comptés, aucune ligne en base) : (4a) échoue, code 1,
    rien d'écrit, motif dans le résumé."""
    out, origin, root, _ = cli_world
    origin.upsert_quality_daily(LATE_ONLY_DAY, {"is_valid": True})
    now = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
    assert ss.run_compute(origin, season_id="2026-11", archives_dir=out, root=root, now=now, git_sha="c" * 40) == 1
    assert not ss.summary_path(root, "2026-11").exists()
    printed = capsys.readouterr().out
    assert "::error::" in printed and "daily_at_freeze" in printed
    assert "2026-12-06 : jour valide sans aucune ligne card_daily_totals en base" in printed


def test_cli_archive_modifiee_ou_absente_refus(cli_world, capsys):
    out, origin, root, _ = cli_world
    now = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
    common = dict(season_id="2026-11", archives_dir=out, root=root, git_sha="c" * 40)
    assert ss.run_compute(origin, now=now, **common) == 0
    path = ss.summary_path(root, "2026-11")
    text = path.read_text(encoding="utf-8")
    capsys.readouterr()
    # même contenu recompressé : SHA-256 différent → refus, rien d'écrit
    victim = sorted(out.glob("run-*.jsonl.gz"))[2]
    victim.write_bytes(gzip.compress(gzip.decompress(victim.read_bytes()), mtime=12345))
    assert ss.run_compute(origin, now=now, git_sha="f" * 40, **{k: v for k, v in common.items() if k != "git_sha"}) == 1
    err = capsys.readouterr().out
    assert "::error::" in err and "SHA-256" in err
    assert path.read_text(encoding="utf-8") == text
    # archive absente : passage de la fenêtre sans son archive → refus
    victim.unlink()
    assert ss.run_compute(origin, now=now, **common) == 1
    assert "absente" in capsys.readouterr().out
    assert path.read_text(encoding="utf-8") == text


def test_cli_last_run_trop_tot_et_manifeste(cli_world, capsys):
    out, origin, root, tmp = cli_world
    now = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
    runs = origin.list_runs(datetime(2026, 11, 1, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC))
    early = next(r for r in runs if r.started_at.date() == date(2026, 12, 8))
    code = ss.main(["compute", "--season", "2026-11", "--archives", str(out), "--root", str(root),
                    "--storage", "files", "--data-dir", str(tmp / "origin"), "--last-run-id", str(early.run_id),
                    "--now", "2026-12-10T09:00:00Z"])
    assert code == 1 and "last_run" in capsys.readouterr().out
    assert not ss.summary_path(root, "2026-11").exists()
    files = sorted(out.glob("run-*.jsonl.gz"))
    manifest = tmp / "assets.json"
    manifest.write_text(json.dumps([{"release": "archive-2026-11", "asset": files[1].name, "bytes": 1}]))
    assert ss.run_compute(origin, season_id="2026-11", archives_dir=out, root=root, now=now,
                          manifest=manifest) == 1
    assert "manifeste" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# T67 — calcul automatique : bilan dû (M59, ARCHITECTURE §12.6)
# ---------------------------------------------------------------------------


def test_bilan_du_decembre_le_7_janvier_a_3h50():
    """2026-12 (gardée) : dû le 2027-01-07 03:50 (analyse de D = 06/01 = d_R + 2 : garde de gel levée),
    pas le 06/01 (D = 05/01) ; plus dû une fois le témoin écrit ; toujours dû les jours suivants sans
    témoin (la purge est différée par la garde de bilan : chaque exécution réessaie)."""
    jan7 = datetime(2027, 1, 7, 3, 50, tzinfo=UTC)
    jan6 = datetime(2027, 1, 6, 3, 50, tzinfo=UTC)
    assert ss.freeze_lift_day(jan7) == date(2027, 1, 6)
    assert ss.season_summary_due(jan7, True, date(2027, 1, 6), False) == "2026-12"
    assert ss.season_summary_due(jan6, True, date(2027, 1, 5), False) is None
    assert ss.season_summary_due(jan7, True, date(2027, 1, 6), True) is None
    # sans ligne de la saison en cours, ou garde non levée : pas dû
    assert ss.season_summary_due(jan7, True, None, False) is None
    assert ss.season_summary_due(jan7, True, date(2027, 1, 5), False) is None
    # sans ligne card_daily_totals de 2026-12 : rien à figer, pas dû
    assert ss.season_summary_due(jan7, False, date(2027, 1, 6), False) is None
    # après 08:00 et des jours plus tard : toujours dû tant qu'aucun témoin (saison ≥ SEASON_SUMMARY_GUARD_FROM)
    for t in (datetime(2027, 1, 7, 8, 17, tzinfo=UTC), datetime(2027, 1, 20, 3, 50, tzinfo=UTC),
              datetime(2027, 1, 31, 23, 59, tzinfo=UTC)):
        assert ss.season_summary_due(t, True, t.date() - timedelta(days=1), False) == "2026-12", t
    # avant le reset du 2027-01-04 08:00, la saison en cours est 2026-12 : on parle de 2026-11
    before_reset = datetime(2027, 1, 4, 7, 59, tzinfo=UTC)
    assert ss.season_summary_due(before_reset, True, date(2027, 1, 3), False) is None


def test_bilan_du_novembre_seulement_le_10_decembre_avant_8h():
    """2026-11 (hors garde, D143 (2)) : dû le 2026-12-10 avant 08:00 (garde de gel levée par D = 09/12),
    plus dû à 08:00 (purge de 08:17) ni ensuite ; pas dû le 09/12 (D = 08/12)."""
    assert config.SEASON_SUMMARY_GUARD_FROM == "2026-12"
    dec9 = date(2026, 12, 9)
    assert ss.season_summary_due(datetime(2026, 12, 10, 3, 50, tzinfo=UTC), True, dec9, False) == "2026-11"
    assert ss.season_summary_due(datetime(2026, 12, 10, 7, 59, 59, tzinfo=UTC), True, dec9, False) == "2026-11"
    assert ss.season_summary_due(datetime(2026, 12, 10, 8, 0, tzinfo=UTC), True, dec9, False) is None
    assert ss.season_summary_due(datetime(2026, 12, 11, 3, 50, tzinfo=UTC), True, date(2026, 12, 10), False) is None
    assert ss.season_summary_due(datetime(2026, 12, 9, 3, 50, tzinfo=UTC), True, date(2026, 12, 8), False) is None
    assert ss.season_summary_due(datetime(2026, 12, 10, 3, 50, tzinfo=UTC), True, dec9, True) is None


def test_bilan_du_refuse_un_datetime_naif():
    with pytest.raises(ValueError):
        ss.season_summary_due(datetime(2027, 1, 7, 3, 50), True, date(2027, 1, 6), False)


class DueStorage:
    """Stockage simulé : derniers jours `card_daily_totals` par saison et témoins ; lectures journalisées."""

    def __init__(self, last_days: dict[str, date], witnesses: set[str] = frozenset()):
        self.last_days, self.witnesses, self.reads = last_days, set(witnesses), []

    def card_totals_last_day(self, season_id: str) -> date | None:
        self.reads.append(("card_totals_last_day", season_id))
        return self.last_days.get(season_id)

    def get_season_summary(self, season_id: str) -> dict | None:
        self.reads.append(("get_season_summary", season_id))
        return {"season_id": season_id} if season_id in self.witnesses else None

    def __getattr__(self, name):
        raise AssertionError(f"lecture inattendue : {name}")  # ni battles, ni archives, ni écriture

    def close(self) -> None:
        pass


def test_due_lectures_et_sortie(capsys):
    """CLI `due` : `season=AAAA-MM` seul sur la sortie standard quand c'est dû, rien sinon (explication sur
    la sortie d'erreur) ; lectures minimales (s'arrête sans ligne de s − 1 ou de s)."""
    now = datetime(2027, 1, 7, 3, 50, tzinfo=UTC)
    store = DueStorage({"2026-12": date(2027, 1, 3), "2027-01": date(2027, 1, 6)})
    assert ss.run_due(store, now=now) == 0
    out, err = capsys.readouterr()
    assert out == "season=2026-12\n" and "2026-12" in err
    assert store.reads == [("card_totals_last_day", "2026-12"), ("card_totals_last_day", "2027-01"),
                           ("get_season_summary", "2026-12")]
    store.witnesses.add("2026-12")
    assert ss.run_due(store, now=now) == 0
    out, err = capsys.readouterr()
    assert out == "" and "témoin" in err
    store = DueStorage({"2026-12": date(2027, 1, 3), "2027-01": date(2027, 1, 5)})
    assert ss.run_due(store, now=datetime(2027, 1, 6, 3, 50, tzinfo=UTC)) == 0
    out, err = capsys.readouterr()
    assert out == "" and "garde de gel" in err
    store = DueStorage({})
    assert ss.run_due(store, now=now) == 0
    assert capsys.readouterr().out == "" and store.reads == [("card_totals_last_day", "2026-12")]
    store = DueStorage({"2026-12": date(2027, 1, 3)})
    assert ss.run_due(store, now=now) == 0
    assert capsys.readouterr().out == "" and len(store.reads) == 2
    store = DueStorage({"2026-11": date(2026, 12, 6), "2026-12": date(2026, 12, 10)})
    assert ss.run_due(store, now=datetime(2026, 12, 11, 3, 50, tzinfo=UTC)) == 0
    out, err = capsys.readouterr()
    assert out == "" and "purgée" in err


def test_cli_due_stockage_fichiers(tmp_path, capsys):
    """`python -m tracker.season_summary due --storage files` sur un vrai FileStorage : pas dû le 06/01 (dernière
    ligne de 2027-01 au 05/01), dû le 07/01 après l'analyse de D = 06/01 ; aucune option `--season`."""
    from tracker.storage.files import FileStorage

    def analysed(d: date) -> None:
        store = FileStorage(tmp_path / "db")
        g = datetime(d.year, d.month, d.day, tzinfo=UTC) + timedelta(days=1, hours=4)
        stats, totals = analyze.daily_rows(analyze.compute_daily(day_battles(d, [DECK_A, DECK_B])),
                                           config.config_hash(), g)
        store.upsert_card_daily([d], [r for r in stats if r["day"] == d], [r for r in totals if r["day"] == d])
        store.close()

    base = ["due", "--storage", "files", "--data-dir", str(tmp_path / "db"), "--now"]
    analysed(date(2027, 1, 3))  # saison 2026-12 (reset du 2027-01-04 08:00)
    analysed(date(2027, 1, 5))  # saison 2027-01
    assert ss.main(base + ["2027-01-06T03:50:00Z"]) == 0
    assert capsys.readouterr().out == ""
    analysed(date(2027, 1, 6))
    assert ss.main(base + ["2027-01-07T03:50:00Z"]) == 0
    assert capsys.readouterr().out == "season=2026-12\n"
    with pytest.raises(SystemExit):
        ss.main(["due", "--season", "2026-12", "--storage", "postgres"])
