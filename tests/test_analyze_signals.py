"""T31, T52 : fenêtres, deltas, Wilson pondéré, références M43, écart M44, signaux, calculabilité (M46) et
snapshot `/2` (spec v2.13 §10.7, §10.9)."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import jsonschema
import pytest

from test_analyze_daily import DECK_1, DECK_2, mk, tag
from tracker import analyze, config
from tracker.models import RunMetrics, RunStatus
from tracker.storage.files import FileStorage

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "docs" / "snapshot.schema.json").read_text())
TAG_RE = re.compile(r"#[0289PYLQGRJCUV]{3,}")
NOW = datetime(2026, 11, 20, 4, 0, tzinfo=timezone.utc)
NOV = "2026-11"  # saison commencée le lundi 2026-11-02 à 08:00 UTC
CARD, OTHER = 26000000, 26000001


def r4(ci):
    return None if ci is None else [round(x, 4) for x in ci]


def totals_row(season, d, seg, decks, wins=None, losses=None, wins_opp_out=0, losses_opp_out=0):
    wins = decks // 2 if wins is None else wins
    losses = decks - wins if losses is None else losses
    return {"season_id": season, "day": d, "segment": seg, "decks": decks, "sides_raw": decks,
            "sides_unranked": wins_opp_out + losses_opp_out, "wins": wins, "losses": losses,
            "draws": decks - wins - losses, "wins_opp_out": wins_opp_out, "losses_opp_out": losses_opp_out,
            "variant_known": 0, "decks_w2": decks, "games_w2": wins + losses,
            "games_opp_out_w2": wins_opp_out + losses_opp_out, "method": config.CARD_STATS_METHOD}


def stats_row(season, d, seg, card, a, wins=None, losses=None, wins_opp_out=0, losses_opp_out=0, mirror=0):
    wins = (a - mirror) // 2 if wins is None else wins
    losses = a - mirror - wins if losses is None else losses
    return {"season_id": season, "day": d, "segment": seg, "card_id": card, "appearances": a,
            "mirror_appearances": mirror, "wins": wins, "losses": losses, "draws": a - mirror - wins - losses,
            "wins_opp_out": wins_opp_out, "losses_opp_out": losses_opp_out, "evo_appearances": 0,
            "hero_appearances": 0, "variant_known": 0, "games_wr_w2": wins + losses,
            "games_opp_out_w2": wins_opp_out + losses_opp_out, "method": config.CARD_STATS_METHOD}


def make_data(days, season=NOV, invalid=(), win_share=0.5):
    """`days` : {jour: {segment: (decks, {carte: A})}} → CardData (tous les jours valides sauf `invalid`)."""
    stats, totals = [], []
    for d, segs in days.items():
        for seg, (decks, cards) in segs.items():
            totals.append(totals_row(season, d, seg, decks))
            for card, a in cards.items():
                wins = round(a * win_share)
                stats.append(stats_row(season, d, seg, card, a, wins=wins, losses=a - wins))
    status = {d: (["jour invalide"] if d in invalid else []) for d in days}
    return analyze.card_data(stats, totals, status)


def span(first, n):
    return [first + timedelta(days=k) for k in range(n)]


# --------------------------------------------------------------------------- Wilson (M37)


def test_wilson_examples():
    assert r4(analyze.wilson(55, 100)) == [0.4524, 0.6439]
    assert r4(analyze.wilson(0, 100)) == [0.0, 0.0370]
    assert analyze.wilson(0, 0) is None
    assert round(analyze.wilson(100, 100)[1], 4) == 1.0


# --------------------------------------------------------------------------- fenêtres (M35)


def test_window_sum_of_ratios():
    d0 = date(2026, 11, 10)
    data = make_data({d0: {100: (100, {CARD: 10})}, d0 + timedelta(1): {100: (300, {CARD: 30})},
                      d0 + timedelta(2): {100: (100, {CARD: 20})}})
    win = analyze.window(data, NOV, 100, d0 + timedelta(2), 3)
    assert win.complete and len(win.used) == 3
    _, cards = analyze.window_cards(win)
    assert cards[CARD]["usage"] == pytest.approx(0.12)  # 60 / 500, pas 13,3 %


def test_window_invalid_days():
    days = span(date(2026, 11, 10), 7)
    full = {d: {100: (100, {CARD: 10})} for d in days}
    three = analyze.window(make_data(full, invalid={days[5]}), NOV, 100, days[-1], 3)
    assert not three.complete and three.invalid == [days[5]]
    seven = analyze.window(make_data(full, invalid={days[2]}), NOV, 100, days[-1], 7)
    assert seven.complete and seven.totals["decks"] == 600 and len(seven.used) == 6
    assert seven.cards[CARD]["appearances"] == 60  # jour invalide exclu des sommes
    two = analyze.window(make_data(full, invalid={days[2], days[4]}), NOV, 100, days[-1], 7)
    assert not two.complete


def test_window_needs_decks_every_day():
    days = span(date(2026, 11, 10), 3)
    data = make_data({days[0]: {100: (100, {})}, days[2]: {100: (100, {})}})
    data.status[days[1]] = []  # jour valide sans ligne de totaux
    assert not analyze.window(data, NOV, 100, days[2], 3).complete


def test_window_never_crosses_reset():
    """§10.9 Saison : fenêtre de 3 j au 2026-12-08 incomplète, `days_used = 2`."""
    dec = "2026-12"
    stats, totals = [], []
    for season, d in ((NOV, date(2026, 12, 6)), (NOV, date(2026, 12, 7)), (dec, date(2026, 12, 7)),
                      (dec, date(2026, 12, 8))):
        totals.append(totals_row(season, d, 100, 100))
        stats.append(stats_row(season, d, 100, CARD, 10))
    data = analyze.card_data(stats, totals, {d: [] for d in span(date(2026, 12, 6), 3)})
    win = analyze.window(data, dec, 100, date(2026, 12, 8), 3)
    assert not win.complete and len(win.used) == 2 and win.days == [date(2026, 12, 7), date(2026, 12, 8)]
    assert win.totals["decks"] == 200  # la ligne 2026-11 du 7/12 n'est pas sommée
    assert analyze.season_days(dec, date(2026, 12, 8))[0] == date(2026, 12, 7)


# --------------------------------------------------------------------------- deltas (M36)


def _two_weeks(first=date(2026, 11, 3), a0=100, a1=120, decks=1000, seg=100):
    days = span(first, 14)
    return days, {d: {seg: (decks, {CARD: a0 if i < 7 else a1})} for i, d in enumerate(days)}


def test_delta_example():
    days, spec = _two_weeks()
    data = make_data(spec)
    cur = analyze.window(data, NOV, 100, days[-1], 7)
    prev = analyze.window(data, NOV, 100, days[6], 7)
    _, cm = analyze.window_cards(cur)
    _, pm = analyze.window_cards(prev)
    out = analyze.card_deltas(CARD, cur, prev, cm, pm)
    assert out["delta"] == pytest.approx(0.02) and out["rel_delta"] == pytest.approx(0.20)
    assert out["winrate_delta"] == pytest.approx(0.0) and out["wr_rel_delta"] is not None


def test_delta_empty_when_previous_window_in_other_season():
    days, spec = _two_weeks(first=date(2026, 10, 27))  # 27/10 → 9/11 : fenêtre précédente avant le reset
    data = make_data(spec)
    snap = analyze.segment_snapshot(data, NOV, 100, days[-1])
    card = next(c for c in snap["windows"]["7"]["cards"] if c["card_id"] == CARD)
    assert card["delta"] is None and card["wr_rel_delta"] is None
    assert snap["windows"]["7"]["window"]["complete"] is True  # 3/11 → 9/11 dans la saison


def test_wr_rel_delta_needs_games_and_complete_windows():
    days, spec = _two_weeks(a0=12, a1=120, decks=1000)  # fenêtre précédente : 84 parties < 100
    data = make_data(spec)
    snap = analyze.segment_snapshot(data, NOV, 100, days[-1])
    card = next(c for c in snap["windows"]["7"]["cards"] if c["card_id"] == CARD)
    assert card["delta"] is not None and card["wr_rel_delta"] is None and card["winrate_delta"] is None
    data2 = make_data(_two_weeks()[1], invalid={days[1], days[2]})  # précédente incomplète
    card2 = next(c for c in analyze.segment_snapshot(data2, NOV, 100, days[-1])["windows"]["7"]["cards"]
                 if c["card_id"] == CARD)
    assert card2["wr_rel_delta"] is None and card2["delta"] is None


def test_delta_needs_usage_min_decks():
    days, spec = _two_weeks(a0=5, a1=6, decks=28)  # 7 × 28 = 196 < 200
    data = make_data(spec)
    card = analyze.segment_snapshot(data, NOV, 100, days[-1])["windows"]["7"]["cards"][0]
    assert card["delta"] is None and card["display"]["usage"] == "insufficient"


# --------------------------------------------------------------------------- affichage (M38)


@pytest.mark.parametrize("games, expected", [(99, "hidden"), (100, "low_confidence"), (399, "low_confidence"),
                                             (400, "shown")])
def test_winrate_display(games, expected):
    assert analyze.winrate_display(games) == expected


def test_usage_display():
    assert analyze.usage_display(199) == "insufficient" and analyze.usage_display(200) == "shown"


# --------------------------------------------------------------------------- références (M43) et écart (M44)

SPEC_TOTALS = {"decks": 10000, "sides_raw": 10000, "sides_unranked": 5000, "wins": 5500, "losses": 4500,
               "draws": 0, "wins_opp_out": 3000, "losses_opp_out": 2000, "variant_known": 0,
               "decks_w2": 10000, "games_w2": 10000, "games_opp_out_w2": 5000}


def test_references_example():
    ref = analyze.references(SPEC_TOTALS)
    assert (round(ref["ref_wr_in"], 3), round(ref["ref_wr_out"], 3), round(ref["ref_wr"], 3)) == (0.5, 0.6, 0.55)
    assert (ref["ref_wr_n"], ref["ref_wr_in_n"], ref["ref_wr_out_n"]) == (10000, 5000, 5000)
    assert ref["stratified"] is True and ref["ref_wr_ci"] == analyze.wilson(5500, 10000)
    empty = analyze.references(dict.fromkeys(SPEC_TOTALS, 0))
    assert empty["ref_wr"] is None and empty["ref_wr_in"] is None and empty["ref_wr_out"] is None


def test_reference_in_stratum_gets_one_win_one_loss():
    counts = analyze.compute_daily([mk(datetime(2026, 11, 10, 12, tzinfo=timezone.utc),
                                       (tag(1), 10, DECK_1), (tag(2), 20, DECK_2))])
    t = counts.totals[(NOV, date(2026, 11, 10), 100)]
    ref = analyze.references(t)
    assert (ref["ref_wr_in_n"], ref["ref_wr_in"], ref["ref_wr_out_n"]) == (2, 0.5, 0)


def test_reference_window_excludes_invalid_days():
    days = span(date(2026, 11, 10), 7)
    stats, totals = [], []
    for i, d in enumerate(days):
        totals.append(totals_row(NOV, d, 100, 100, wins=90 if i == 3 else 50, losses=10 if i == 3 else 50))
    data = analyze.card_data(stats, totals, {d: (["x"] if i == 3 else []) for i, d in enumerate(days)})
    win = analyze.window(data, NOV, 100, days[-1], 7)
    ref = analyze.references(win.totals)
    assert win.complete and ref["ref_wr"] == 0.5 and ref["ref_wr_n"] == 600


def _card(wins, losses, wins_opp_out, losses_opp_out):
    return {**stats_row(NOV, date(2026, 11, 10), 1000, CARD, wins + losses, wins=wins, losses=losses,
                        wins_opp_out=wins_opp_out, losses_opp_out=losses_opp_out)}


def test_card_a_relative_winrate():
    ref = analyze.references(SPEC_TOTALS)
    m = analyze.card_window_metrics(_card(320, 180, 200, 100), SPEC_TOTALS, ref)
    assert (m["games_wr"], m["g_out"], m["g_in"]) == (500, 300, 200)
    assert round(m["winrate"], 3) == 0.64 and round(m["ref_c"], 3) == 0.56 and m["ref_stratified"] is True
    assert round(m["wr_rel"] * 100, 1) == 8.0
    assert r4(m["winrate_ci"]) == [0.5970, 0.6809]
    assert [round(x * 100, 1) for x in m["wr_rel_ci"]] == [3.7, 12.1]
    assert round((m["winrate"] - ref["ref_wr"]) * 100, 1) == 9.0  # écart à ref_wr seule (non publié)
    assert round(m["winrate_in"], 3) == 0.6 and m["display"]["winrate"] == "shown"


def test_card_b_bias_corrected():
    ref = analyze.references(SPEC_TOTALS)
    m = analyze.card_window_metrics(_card(180, 120, 180, 120), SPEC_TOTALS, ref)
    assert m["g_in"] == 0 and round(m["winrate"], 3) == 0.6 and round(m["ref_c"], 3) == 0.6
    assert round(m["wr_rel"] * 100, 1) == 0.0 and m["winrate_in"] is None
    assert round((m["winrate"] - ref["ref_wr"]) * 100, 1) == 5.0


@pytest.mark.parametrize("n_in, stratified", [(399, False), (400, True)])
def test_reference_fallback(n_in, stratified):
    totals = {**SPEC_TOTALS, "wins": 3000 + n_in // 2, "losses": 2000 + n_in - n_in // 2, "games_w2": 5000 + n_in}
    ref = analyze.references(totals)
    assert ref["ref_wr_in_n"] == n_in
    m = analyze.card_window_metrics(_card(320, 180, 200, 100), SPEC_TOTALS, ref)
    assert m["ref_stratified"] is stratified
    if not stratified:
        assert m["ref_c"] == ref["ref_wr"]
    else:
        assert m["ref_c"] == pytest.approx((200 * ref["ref_wr_in"] + 300 * ref["ref_wr_out"]) / 500)


def test_no_games_no_wr_rel():
    ref = analyze.references(SPEC_TOTALS)
    m = analyze.card_window_metrics(_card(0, 0, 0, 0) | {"appearances": 4, "mirror_appearances": 4}, SPEC_TOTALS,
                                    ref)
    assert m["games_wr"] == 0 and m["winrate"] is None and m["wr_rel"] is None and m["wr_rel_ci"] is None
    assert m["ref_c"] is None


# --------------------------------------------------------------------------- signaux (M39, M40)


@pytest.mark.parametrize("a1, n1, a0, n0, kind, z", [
    (150, 1000, 100, 1000, "RISING", 3.38),
    (120, 1000, 100, 1000, None, 1.43),
    (4300, 10000, 4000, 10000, None, 4.31),
    (150, 1000, 100, 999, None, None),
    (100, 1000, 150, 1000, "FALLING", -3.38),
])
def test_trend_signal_examples(a1, n1, a0, n0, kind, z):
    sig = analyze.trend_signal(a0, n0, a1, n1)
    if z is not None:
        assert round(analyze.usage_z(a0, n0, a1, n1), 2) == z
    if kind is None:
        assert sig is None
    else:
        assert sig["type"] == kind and round(sig["z"], 2) == z
        assert round(abs(sig["delta"]), 4) == 0.05
    if kind == "RISING":
        assert round(sig["rel_delta"], 4) == 0.5 and sig["direction"] == "up"
        assert (a0 + a1) / (n0 + n1) == 0.125


def test_anomaly_example():
    sig = analyze.anomaly_signal(0.10, 160, 1000)
    assert sig["type"] == "ANOMALY" and sig["direction"] == "up"
    assert round(sig["z"], 2) == 6.32 and round(sig["delta"], 4) == 0.06 and round(sig["rel_delta"], 4) == 0.6
    assert analyze.anomaly_signal(0.10, 160, 499) is None  # ANOMALY_MIN_DECKS
    assert analyze.anomaly_signal(0.0, 30, 1000)["z"] is None  # carte nouvelle
    assert analyze.anomaly_signal(0.0, 29, 1000) is None


def _rising_data(segments_rising=(100,), win_share=0.5, invalid=()):
    days = span(date(2026, 11, 2), 14)  # 2/11 (reset, partiel) → 15/11
    spec = {d: {seg: (1000, {CARD: (150 if i >= 7 and seg in segments_rising else 100), OTHER: 300})
                for seg in config.SEGMENT_BOUNDS} for i, d in enumerate(days)}
    return days, make_data(spec, invalid=invalid, win_share=win_share)


def test_signals_top100_lead():
    days, data = _rising_data((100,))
    sigs = analyze.compute_signals(data, NOV, days[-1])
    rising = [s for s in sigs if s["type"] == "RISING"]
    assert [(s["segment"], s["window"], s["card_id"]) for s in rising] == [(100, 7, CARD)]
    assert rising[0]["top100_lead"] is True
    assert (rising[0]["a0"], rising[0]["a1"], rising[0]["n0"], rising[0]["n1"]) == (700, 1050, 7000, 7000)
    # contexte M44 porté par le signal (games_wr ≥ WINRATE_MIN_GAMES)
    assert rising[0]["games_wr"] == 1050 and rising[0]["wr_rel"] is not None and rising[0]["wr_rel_ci"] is not None
    _, both = _rising_data((100, 1000))
    lead = {s["segment"]: s["top100_lead"] for s in analyze.compute_signals(both, NOV, days[-1])
            if s["type"] == "RISING"}
    assert lead == {100: False, 1000: False}


def test_signals_ignore_wins_and_losses():
    days, a = _rising_data((100, 500), win_share=0.5)
    _, b = _rising_data((100, 500), win_share=0.8)
    keys = ("type", "card_id", "segment", "window", "z", "u0", "u1", "a0", "a1", "n0", "n1")
    proj = lambda sigs: [tuple(s[k] for k in keys) for s in sigs]  # noqa: E731
    sa, sb = analyze.compute_signals(a, NOV, days[-1]), analyze.compute_signals(b, NOV, days[-1])
    assert proj(sa) == proj(sb) and sa and [s["winrate"] for s in sa] != [s["winrate"] for s in sb]


def test_no_signal_on_invalid_day():
    days, data = _rising_data((100,), invalid={date(2026, 11, 15)})
    assert analyze.compute_signals(data, NOV, days[-1]) == []


def _spike(reference, first=date(2026, 11, 2)):
    days = span(first, (reference - first).days + 1)
    spec = {d: {seg: (1000, {CARD: 160 if d == reference else 100, OTHER: 300}) for seg in config.SEGMENT_BOUNDS}
            for d in days}
    return make_data(spec)


def test_no_anomaly_before_eighth_day():
    d7, d8 = date(2026, 11, 8), date(2026, 11, 9)  # 7e et 8e jours de la saison (reset le 2/11)
    assert [s for s in analyze.compute_signals(_spike(d7), NOV, d7) if s["type"] == "ANOMALY"] == []
    anomalies = [s for s in analyze.compute_signals(_spike(d8), NOV, d8) if s["type"] == "ANOMALY"]
    assert {(s["segment"], s["direction"], s["card_id"]) for s in anomalies} == {
        (b, "up", CARD) for b in config.SEGMENT_BOUNDS}
    a = next(s for s in anomalies if s["segment"] == 100)
    assert round(a["z"], 2) == 6.32 and a["u0"] == 0.1 and a["top100_lead"] is False
    assert (a["a1"], a["n1"], a["a0"], a["n0"]) == (160, 1000, 700, 7000)


def test_no_anomaly_on_partial_day():
    """Jour du reset (partiel) : M40 (0)."""
    dec = "2026-12"
    days = span(date(2026, 11, 29), 9)  # 29/11 → 7/12 (reset)
    stats, totals = [], []
    for d in days:
        totals.append(totals_row(NOV, d, 100, 1000))
        stats.append(stats_row(NOV, d, 100, CARD, 160 if d == days[-1] else 100))
    totals.append(totals_row(dec, days[-1], 100, 1000))
    data = analyze.card_data(stats, totals, {d: [] for d in days})
    assert analyze.compute_signals(data, NOV, days[-1], bounds=(100,)) == []


# --------------------------------------------------------------------------- snapshot et séries


def _battles(days, n=6):
    out = []
    for d in days:
        for i in range(n):
            t = analyze.day_start(d) + timedelta(hours=9 + i)  # après le reset de 08:00
            out.append(mk(t, (tag(10 + i), 10 + i, DECK_1), (tag(100 + i), None if i % 2 else 150 + i, DECK_2),
                          bool(i % 3)))
    return out


def _snapshot_from_battles(now, days):
    counts = analyze.compute_daily(_battles(days))
    stats, totals = analyze.daily_rows(counts, config.config_hash(), now)
    data = analyze.card_data(stats, totals, {d: [] for d in days})
    snap = analyze.build_snapshot(data, days[-1], now=now, source=analyze.SOURCE_COLLECT, certified=True,
                                  last_run_at=NOW - timedelta(hours=1), git_sha="abc",
                                  catalog={DECK_1[0]: {"name": "Knight"}})
    series = analyze.build_series(data, NOV, days[-1], now=now, source=analyze.SOURCE_COLLECT, certified=True)
    return snap, series


def test_snapshot_schema_deterministic_and_tagless():
    days = span(date(2026, 11, 2), 10)
    snap, series = _snapshot_from_battles(NOW, days)
    jsonschema.validate(snap, SCHEMA)
    jsonschema.validate(series, SCHEMA)
    assert snap["schema"] == "card_snapshot/2" and series["schema"] == "card_series/2"
    assert snap["thresholds"]["CARD_STATS_METHOD"] == series["card_stats_method"] == "player_weight_v1"
    assert snap["thresholds"]["ANALYZE_TIME_UTC"] == "03:50" and snap["thresholds"]["WILSON_N_MODE"] == "sum_w"
    text = analyze.dump_json(snap) + analyze.dump_json(series)
    assert "sides_capped" not in text and "capped_share" not in text
    for t in [w["totals"] for seg in snap["segments"].values() for w in seg["windows"].values()] + series["totals"]:
        assert isinstance(t["sides_raw"], int) and {"weight_removed_share", "decks_w2", "games_w2",
                                                    "games_opp_out_w2"} <= set(t)
    assert snap["cards"][str(DECK_1[0])]["name"] == "Knight" and snap["cards"][str(DECK_2[0])]["name"] is None
    assert set(snap["thresholds"]) == set(analyze.SNAPSHOT_THRESHOLD_KEYS)
    assert snap["thresholds"]["WINDOW_MAX_INVALID_DAYS"] == {"1": 0, "3": 0, "7": 1, "14": 2}
    # D59 (3), D67 (1) : cadence de collecte publiée dans le snapshot (lue par M42 et S4)
    assert snap["thresholds"]["COLLECT_INTERVAL_H"] == config.COLLECT_INTERVAL_H == 2
    assert snap["segments"]["1000"]["windows"]["7"]["window"]["complete"] is True
    assert snap["segments"]["1000"]["windows"]["14"]["window"]["complete"] is False
    snap2, series2 = _snapshot_from_battles(NOW + timedelta(hours=3), days)
    strip = analyze._without_computed_at
    assert strip(snap) == strip(snap2) and strip(series) == strip(series2) and snap != snap2
    assert analyze.dump_json(snap) == analyze.dump_json(_snapshot_from_battles(NOW, days)[0])
    for text in (analyze.dump_json(snap), analyze.dump_json(series)):
        assert not TAG_RE.search(text)
    # séries : usage 7 j nul tant que la fenêtre est incomplète (6 premiers jours de la saison)
    rows = [r for r in series["cards"] if r["segment"] == 1000 and r["card_id"] == DECK_1[0]]
    assert [r["usage_7"] is None for r in rows] == [True] * 6 + [False] * 4
    assert all(r["usage_ci"] is not None for r in rows) and rows[-1]["usage_7_ci"] is not None
    assert series["days"][0]["partial_day"] is True and series["totals"][0]["hours"] == 16


def test_snapshot_signal_validates_schema():
    days, data = _rising_data((100,))
    snap = analyze.build_snapshot(data, days[-1], now=NOW, source=analyze.SOURCE_COLLECT, certified=True,
                                  last_run_at=None, git_sha=None, catalog={})
    jsonschema.validate(snap, SCHEMA)
    assert [s["type"] for s in snap["signals"]] == ["RISING"] and snap["signals"][0]["top100_lead"] is True
    assert snap["day_valid"] is True and snap["partial_day"] is False


def test_snapshot_invalid_day_reasons():
    days, data = _rising_data((100,), invalid={date(2026, 11, 15)})
    snap = analyze.build_snapshot(data, days[-1], now=NOW, source=analyze.SOURCE_COLLECT, certified=True,
                                  last_run_at=None, git_sha=None, catalog={})
    assert snap["day_valid"] is False and snap["reasons"] == ["jour invalide"] and snap["signals"] == []


# --------------------------------------------------------------------------- collecte : publication


def test_run_collect_publishes_snapshot(tmp_path):
    store = FileStorage(tmp_path / "db")
    m = RunMetrics(started_at=datetime(2026, 11, 13, 3, 17, tzinfo=timezone.utc), trigger="schedule")
    store.finish_run(replace(m, run_id=store.begin_run(m), status=RunStatus.OK))
    days = [date(2026, 11, 10), date(2026, 11, 11), date(2026, 11, 12)]
    battles = _battles(days)
    for b in battles:
        b.first_run_id = 1
    store.upsert_battles(battles)
    store.upsert_quality_daily(days[0], {"is_valid": True, "reasons": []})
    store.upsert_quality_daily(days[2], {"is_valid": False, "reasons": ["COVERAGE_MIN: x"]})
    root = tmp_path / "repo"
    now = datetime(2026, 11, 13, 3, 50, tzinfo=timezone.utc)
    summary = analyze.run_collect(store, now, root, "sha")
    assert summary["reference_day"] == "2026-11-12" and len(summary["written"]) == 2
    snap = json.loads((root / config.DATA_SNAPSHOTS_DIR / "2026-11-12.json").read_text())
    jsonschema.validate(snap, SCHEMA)
    assert snap["source"] == "collect" and snap["certified"] is True and snap["j0"] is None
    assert snap["day_valid"] is False and snap["reasons"] == ["COVERAGE_MIN: x"]
    w3 = snap["segments"]["1000"]["windows"]["3"]["window"]
    assert w3["days_invalid"] == ["2026-11-11", "2026-11-12"] and w3["complete"] is False  # 11 : pas de ligne
    series = json.loads((root / config.DATA_SITE_DIR / "series-2026-11.json").read_text())
    assert [d["valid"] for d in series["days"] if d["day"] >= "2026-11-10"] == [True, False, False]
    # 2e exécution, seul `computed_at` changerait : aucun fichier réécrit
    again = analyze.run_collect(store, now + timedelta(minutes=5), root, "sha")
    assert again["written"] == []
    assert json.loads((root / config.DATA_SNAPSHOTS_DIR / "2026-11-12.json").read_text())["computed_at"] == \
        "2026-11-13T03:50:00Z"


# --------------------------------------------------------------------------- v2.13 : Wilson pondéré (M37, Q53)


@pytest.fixture(params=["kish", "sum_w"])
def wilson_mode(request, monkeypatch):
    monkeypatch.setattr(config, "WILSON_N_MODE", request.param)
    return request.param


def test_n_eff_single_rule(wilson_mode):
    """Q53 (D110 (3)) : `n_eff` porte seule la règle ; `kish` = W² / W2, `sum_w` = W."""
    assert analyze.n_eff(50, 25) == (100.0 if wilson_mode == "kish" else 50.0)
    assert analyze.n_eff(40, 25) == (64.0 if wilson_mode == "kish" else 40.0)
    assert analyze.n_eff(Decimal("10.75"), Decimal("6.9375")) == pytest.approx(
        16.657658 if wilson_mode == "kish" else 10.75, abs=1e-6)
    assert analyze.n_eff(7, 7) == 7.0  # poids tous à 1 : n = W dans les deux modes


def test_weighted_wilson_examples_kish(monkeypatch):
    """M37 v2.13, exemples (a), (b) et carte `c` du §10.7, en taille effective de Kish."""
    monkeypatch.setattr(config, "WILSON_N_MODE", "kish")
    assert r4(analyze.weighted_wilson(27.5, 50, 25)) == [0.4524, 0.6439]  # (a)
    assert r4(analyze.weighted_wilson(20, 40, 25)) == [0.3810, 0.6190]  # (b)
    assert r4(analyze.weighted_wilson(12, 25, Decimal("12.5"))) == [0.3480, 0.6149]  # usage de c
    assert r4(analyze.weighted_wilson(Decimal("5.75"), Decimal("10.75"), Decimal("6.9375"))) == [0.3123, 0.7444]
    assert analyze.weighted_wilson(0, 0, 0) is None


def test_weighted_wilson_examples_sum_w():
    """M37 v2.14 (D111) : mode publié `sum_w` (n = W) ; (a), (b) et carte `c` du §10.9."""
    assert config.WILSON_N_MODE == config.WILSON_N_MODE_PUBLISHED == "sum_w"
    assert r4(analyze.weighted_wilson(27.5, 50, 25)) == [0.4135, 0.6794]  # (a)
    assert r4(analyze.weighted_wilson(20, 40, 25)) == [0.3520, 0.6480]  # (b)
    assert r4(analyze.weighted_wilson(12, 25, Decimal("12.5"))) == [0.3003, 0.6650]
    assert r4(analyze.weighted_wilson(Decimal("5.75"), Decimal("10.75"), Decimal("6.9375"))) == [0.2696, 0.7818]
    assert analyze.weighted_wilson(27.5, 50, 25) == analyze.wilson(27.5, 50)


def test_sum_w_interval_contains_kish(monkeypatch):
    """§10.9 Wilson v2.14 : chaque intervalle `sum_w` contient l'intervalle `kish` de même `k` (jeu aléatoire)."""
    from test_analyze_daily import T0, heavy_battles

    counts = analyze.compute_daily(heavy_battles())
    stats, totals = analyze.daily_rows(counts, "h", T0)
    by_seg = {(r["day"], r["segment"]): r for r in totals}
    checked = 0
    for r in stats:
        t = by_seg[(r["day"], r["segment"])]
        for k, w, w2 in ((r["appearances"], t["decks"], t["decks_w2"]),
                         (r["wins"], analyze.games_wr(r), r["games_wr_w2"])):
            monkeypatch.setattr(config, "WILSON_N_MODE", "kish")
            kish = analyze.weighted_wilson(k, w, w2)
            monkeypatch.setattr(config, "WILSON_N_MODE", "sum_w")
            wide = analyze.weighted_wilson(k, w, w2)
            if kish is None:
                assert wide is None
                continue
            assert wide[0] <= kish[0] + 1e-12 and kish[1] <= wide[1] + 1e-12
            checked += 1
    assert checked > 100


def test_unknown_wilson_mode_refused(monkeypatch, tmp_path):
    """M37 v2.14 : une autre valeur (`"raw"`) arrête `analyze` en erreur, aucune ligne écrite."""
    monkeypatch.setattr(config, "WILSON_N_MODE", "raw")
    with pytest.raises(ValueError):
        analyze.compute_daily([])
    with pytest.raises(ValueError):
        analyze.n_eff(10, 5)
    store = FileStorage(tmp_path / "db")
    m = RunMetrics(started_at=datetime(2026, 11, 13, 3, 17, tzinfo=timezone.utc), trigger="schedule")
    store.finish_run(replace(m, run_id=store.begin_run(m), status=RunStatus.OK))
    b = mk(datetime(2026, 11, 12, 12, tzinfo=timezone.utc), (tag(1), 10, DECK_1), (tag(2), None, DECK_2))
    b.first_run_id = 1
    store.upsert_battles([b])
    argv = ["--storage", "files", "--data-dir", str(tmp_path / "db"), "--now", "2026-11-13T04:00:00Z"]
    assert analyze.main(argv) == 1
    assert store.get_card_daily(date(2026, 11, 1), date(2026, 12, 1)) == ([], [])


def test_kish_mode_never_published(monkeypatch, tmp_path):
    """Garde-fou D111 : en mode `kish` (mesure), aucun snapshot ni série n'est publié."""
    days, data = _rising_data((100,))
    monkeypatch.setattr(config, "WILSON_N_MODE", "kish")
    snap = analyze.build_snapshot(data, days[-1], now=NOW, source=analyze.SOURCE_COLLECT, certified=True,
                                  last_run_at=None, git_sha=None, catalog={})
    with pytest.raises(ValueError, match="sum_w"):
        analyze.publish(tmp_path, snap, {})
    assert not (tmp_path / config.DATA_SNAPSHOTS_DIR).exists()
    monkeypatch.setattr(config, "WILSON_N_MODE", "sum_w")
    with pytest.raises(ValueError, match="non publié"):  # snapshot calculé en kish : refusé aussi
        analyze.publish(tmp_path, snap, {})
    snap = analyze.build_snapshot(data, days[-1], now=NOW, source=analyze.SOURCE_COLLECT, certified=True,
                                  last_run_at=None, git_sha=None, catalog={})
    assert analyze.publish(tmp_path, snap, {})


def test_weighted_wilson_all_weights_one(wilson_mode):
    """Avec tous les poids à 1 (W2 = W), intervalle identique à la formule v2.12."""
    assert analyze.weighted_wilson(55, 100, 100) == analyze.wilson(55, 100)
    assert r4(analyze.weighted_wilson(55, 100, 100)) == [0.4524, 0.6439]


def test_weighted_card_example_from_battles(monkeypatch):
    """§10.7 « Comptes pondérés » : P1 rang 50 (20 parties), P2 rang 300 (5), P3 rang 800 (40) ; carte c
    en Top 1000 : A = 12, wins 5,75, losses 5, draws 0,25, Mi 1, games_wr_w2 6,9375, usage 0,48."""
    monkeypatch.setattr(config, "WILSON_N_MODE", "kish")
    t0 = datetime(2026, 11, 10, 12, tzinfo=timezone.utc)
    c = 26000099
    deck_c = tuple(sorted((c, *DECK_1[1:])))
    deck_c_opp = tuple(sorted((c, *DECK_2[1:])))
    battles, k = [], 0

    def games(player, rank, n, with_c):
        nonlocal k
        for i in range(n):
            k += 1
            res, deck, opp = with_c[i] if i < len(with_c) else (True, DECK_1, DECK_2)
            battles.append(mk(t0 + timedelta(seconds=k), (player, rank, deck), (tag(70000 + k), None, opp), res))

    games(tag(1), 50, 20, [(True, deck_c, DECK_2)] * 6 + [(False, deck_c, DECK_2)] * 4)
    games(tag(2), 300, 5, [(True, deck_c, DECK_2)] * 2 + [(False, deck_c, DECK_2)] * 2
          + [(True, deck_c, deck_c_opp)])
    games(tag(3), 800, 40, [(True, deck_c, DECK_2)] * 3 + [(False, deck_c, DECK_2)] * 4
          + [(None, deck_c, DECK_2)])
    counts = analyze.compute_daily(battles)
    stats, totals = analyze.daily_rows(counts, "h", t0)
    assert analyze.row_invariants(counts, stats, totals) == []
    tot = next(r for r in totals if r["segment"] == 1000)
    row = next(r for r in stats if r["segment"] == 1000 and r["card_id"] == c)
    assert (tot["sides_raw"], tot["decks"], tot["decks_w2"]) == (65, 25, Decimal("12.5"))
    assert [next(r for r in totals if r["segment"] == s)["decks"] for s in (100, 500)] == [10, 15]
    assert round(analyze.weight_removed_share(tot["decks"], tot["sides_raw"]), 6) == 0.615385
    assert (row["appearances"], row["mirror_appearances"], row["wins"], row["losses"], row["draws"]) == (
        12, 1, Decimal("5.75"), 5, Decimal("0.25"))
    assert row["games_wr_w2"] == Decimal("6.9375") and row["wins_opp_out"] == row["wins"]
    ref = analyze.references(tot)
    m = analyze.card_window_metrics(row, tot, ref)
    assert m["usage"] == 0.48 and r4(m["usage_ci"]) == [0.3480, 0.6149]
    assert round(m["winrate"], 6) == 0.534884 and r4(m["winrate_ci"]) == [0.3123, 0.7444]
    assert m["games_wr"] == Decimal("10.75") and m["g_out_w2"] == Decimal("6.9375")


def test_reference_intervals_use_w2(monkeypatch):
    """§10.9 Références : `ref_wr` sur `games_w2`, `ref_wr_out` sur `games_opp_out_w2`."""
    monkeypatch.setattr(config, "WILSON_N_MODE", "kish")
    totals = {**SPEC_TOTALS, "games_w2": 2500, "games_opp_out_w2": 1000}
    ref = analyze.references(totals)
    assert ref["ref_wr_ci"] == analyze.wilson_p(0.55, 10000 ** 2 / 2500)
    assert ref["ref_wr_out_ci"] == analyze.wilson_p(0.6, 5000 ** 2 / 1000)
    assert ref["ref_wr_in_ci"] == analyze.wilson_p(0.5, 5000 ** 2 / 1500)


# --------------------------------------------------------------------------- v2.13 : seuils pondérés (M38)


def test_weighted_thresholds_on_stored_values():
    """§10.9 Affichage v2.13 : seuils comparés à la valeur stockée (6 décimales)."""
    assert analyze.winrate_display(Decimal("99.999999")) == "hidden"
    assert analyze.winrate_display(Decimal("100.000000")) == "low_confidence"
    assert analyze.usage_display(Decimal("199.6")) == "insufficient"
    stored = analyze.round_weight(Fraction(1999999996, 10 ** 7))  # 199,9999996 en mémoire
    assert stored == Decimal("200.000000") and analyze.usage_display(stored) == "shown"


def test_weighted_signal_same_as_unweighted():
    """§10.9 Signaux v2.13 : mêmes `A` et `N` (pondérés) → même résultat ; le `z` ne dépend pas des Σw²."""
    plain = analyze.trend_signal(100, 1000, 150, 1000)
    weighted = analyze.trend_signal(Decimal("100.000000"), Decimal("1000.000000"), Decimal("150.0"),
                                    Decimal("1000"))
    assert weighted["z"] == plain["z"] and weighted["type"] == "RISING"
    assert analyze.trend_signal(Decimal("100"), Decimal("999.999999"), Decimal("150"), Decimal("1000")) is None
    days, data = _rising_data((100,))
    for key in data.totals:
        data.totals[key]["decks_w2"] = data.totals[key]["decks"] / 4  # autres Σw² : mêmes signaux
    assert analyze.compute_signals(data, NOV, days[-1]) == analyze.compute_signals(_rising_data((100,))[1], NOV,
                                                                                  days[-1])


# --------------------------------------------------------------------------- M46 : signal_readiness


def _readiness(valid_days, reference, source=analyze.SOURCE_COLLECT, invalid=()):
    spec = {d: {1000: (1000, {CARD: 100})} for d in valid_days}
    return analyze.signal_readiness(make_data(spec, invalid=invalid), reference, source)


def test_readiness_example_a():
    """M46 (a) : collecte démarrée le 16/11, jours 16–18 valides, D = 18/11."""
    r = _readiness(span(date(2026, 11, 16), 3), date(2026, 11, 18))
    assert r["reference_segment"] == 1000 and r["valid_streak"] == 3
    assert r["groups"] == {
        "3": {"ready": False, "first_day": "2026-11-21", "first_publication": "2026-11-22"},
        "7": {"ready": False, "first_day": "2026-11-29", "first_publication": "2026-11-30"},
        "anomaly": {"ready": False, "first_day": "2026-11-23", "first_publication": "2026-11-24"},
    }


def test_readiness_example_b_reset():
    """M46 (b) : reset le 07/12, seuls les 05 et 06/12 utilisables avant, D = 06/12."""
    r = _readiness([date(2026, 12, 5), date(2026, 12, 6)], date(2026, 12, 6))
    assert r["valid_streak"] == 2
    assert {g: (v["first_day"], v["first_publication"]) for g, v in r["groups"].items()} == {
        "3": ("2026-12-12", "2026-12-13"), "anomaly": ("2026-12-14", "2026-12-15"), "7": ("2026-12-20", "2026-12-21")}


def test_readiness_example_c_invalid_day():
    """M46 (c) : longue série valide sauf D − 3 invalide."""
    days = span(date(2026, 11, 3), 20)
    reference = days[-1]
    r = _readiness(days, reference, invalid={reference - timedelta(days=3)})
    assert r["valid_streak"] == 3
    assert r["groups"]["7"] == {"ready": True, "first_day": None, "first_publication": None}
    assert r["groups"]["anomaly"]["ready"] is True
    assert r["groups"]["3"] == {"ready": False, "first_day": (reference + timedelta(days=3)).isoformat(),
                                "first_publication": (reference + timedelta(days=4)).isoformat()}


def test_readiness_example_d_j0_and_invalid_reference():
    """M46 (d) : mode J0, dates nulles ; un jour invalide n'a aucun groupe prêt."""
    r = _readiness(span(date(2026, 11, 13), 2), date(2026, 11, 14), source=analyze.SOURCE_J0)
    assert r["valid_streak"] == 2
    assert all(g == {"ready": False, "first_day": None, "first_publication": None} for g in r["groups"].values())
    days = span(date(2026, 11, 3), 20)
    r = _readiness(days, days[-1], invalid={days[-1]})
    assert r["valid_streak"] == 0 and not any(g["ready"] for g in r["groups"].values())


def test_readiness_in_snapshot():
    days, data = _rising_data((100,))
    snap = analyze.build_snapshot(data, days[-1], now=NOW, source=analyze.SOURCE_COLLECT, certified=True,
                                  last_run_at=None, git_sha=None, catalog={})
    jsonschema.validate(snap, SCHEMA)
    assert set(snap["signal_readiness"]["groups"]) == {"3", "7", "anomaly"}
    assert snap["signal_readiness"]["groups"]["7"]["ready"] is True  # signal RISING de 7 j émis ce jour
