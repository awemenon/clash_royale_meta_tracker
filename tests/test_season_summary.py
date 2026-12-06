"""T61 : `tracker.season_summary`, bilan de saison — jours, cartes, rangs, tendance, méta global
(spec v2.18 §10 bis : M49, M51, M52, M57 ; exemples §10 bis.5, critères §10 bis.7)."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction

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


def test_structure_blocs_reserves(trend_summary):
    _, _, s = trend_summary
    assert s["schema"] == config.SEASON_SUMMARY_SCHEMA and s["season_id"] == "2026-12"
    for key in ("decks", "archetypes", "win_conditions", "pairs"):
        assert s[key] == {}
    assert set(s["global"]) == {"100", "500", "1000", "battles_season"}
    assert [c["id"] for c in s["card_ref"]] == sorted({X, Y, *SHARED})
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
