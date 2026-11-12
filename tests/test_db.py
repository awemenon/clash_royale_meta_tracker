from crmeta import db
from crmeta.parsing import parse_battle
from crmeta.quality import run_checks

from factories import DECK_A, DECK_B, at, battle, mirrored, player


def _count(conn, sql):
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchone()[0]


def test_battle_seen_by_both_players_is_stored_once(conn):
    run_id = db.start_run(conn, "pathoflegend", "global")
    entry = battle(player("#AAA", "A", 2, DECK_A), player("#BBB", "B", 0, DECK_B), at(0))
    assert db.store_battles(conn, run_id, "#AAA", [parse_battle(entry)]) == 1
    assert db.store_battles(conn, run_id, "#BBB", [parse_battle(mirrored(entry))]) == 0
    # A later pass sees it again: still nothing new.
    run2 = db.start_run(conn, "pathoflegend", "global")
    assert db.store_battles(conn, run2, "#AAA", [parse_battle(entry)]) == 0

    assert _count(conn, "SELECT count(*) FROM battles") == 1
    assert _count(conn, "SELECT count(*) FROM battle_participants") == 2
    assert _count(conn, "SELECT count(*) FROM battle_cards") == 16
    assert _count(conn, "SELECT count(*) FROM battle_support_cards") == 2
    assert _count(conn, "SELECT count(*) FROM decks") == 2
    assert _count(conn, "SELECT count(*) FROM battle_observations") == 2
    assert _count(conn, "SELECT count(*) FROM v_sampled_battles") == 1

    checks = run_checks(conn)
    assert checks["double_observed_share"][1][0][0] == 100
    assert checks["suspected_duplicates"][1] == []
    assert checks["decks_without_8_cards"][1][0][0] == 0


def test_sampling_keeps_10_most_recent_per_player_day_and_type(conn):
    run_id = db.start_run(conn, "pathoflegend", "global")
    ranked = [battle(player("#AAA", "A", 1, DECK_A), player(f"#OPP{i}", "O", 0, DECK_B), at(i))
              for i in range(12)]
    casual = [battle(player("#AAA", "A", 1, DECK_A), player(f"#CAS{i}", "O", 0, DECK_B), at(100 + i),
                     btype="PvP", mode_id=72000006) for i in range(3)]
    db.store_battles(conn, run_id, "#AAA", [parse_battle(e) for e in ranked + casual])

    with conn.cursor() as cur:
        cur.execute("SELECT battle_type, count(*), min(battle_time) FROM v_sampled_battles GROUP BY 1")
        rows = {t: (n, tmin) for t, n, tmin in cur.fetchall()}
    assert rows["pathOfLegend"][0] == 10
    assert rows["pathOfLegend"][1] == at(2)  # the 2 oldest are dropped
    assert rows["PvP"][0] == 3
    assert _count(conn, "SELECT count(*) FROM battles") == 15  # raw data kept in full


def test_ranking_snapshot_and_cards(conn):
    run_id = db.start_run(conn, "pathoflegend", "global")
    from datetime import datetime, timezone
    items = [{"tag": "#AAA", "name": "A", "expLevel": 60, "eloRating": 3000, "rank": 1,
              "clan": {"tag": "#C1", "name": "Clan"}},
             {"tag": "#BBB", "name": "B", "expLevel": 55, "eloRating": 2990, "rank": 2}]
    assert db.store_ranking(conn, run_id, datetime.now(timezone.utc), items) == 2
    assert db.upsert_cards(conn, {"items": [{"id": 26000000, "name": "Knight", "rarity": "common",
                                             "elixirCost": 3, "maxLevel": 16, "maxEvolutionLevel": 1}],
                                  "supportItems": [{"id": 159000000, "name": "Tower Princess"}]}) == 2
    assert _count(conn, "SELECT count(*) FROM ranking_snapshots WHERE elo_rating IS NOT NULL") == 2
    assert _count(conn, "SELECT count(*) FROM cards WHERE is_support") == 1
