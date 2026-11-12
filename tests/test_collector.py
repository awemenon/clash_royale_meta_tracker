import asyncio

import httpx
import respx

from crmeta.api import ClashRoyaleClient, encode_tag
from crmeta.collector import collect_once
from crmeta.config import Settings

from factories import DECK_A, DECK_B, at, battle, mirrored, player

BASE = "https://api.test/v1"


def test_encode_tag():
    assert encode_tag("abc") == "%23ABC"
    assert encode_tag("#Q2") == "%23Q2"


@respx.mock
def test_rankings_pagination_and_retry():
    route = respx.get(f"{BASE}/locations/global/pathoflegend/players")
    route.side_effect = [
        httpx.Response(429, headers={"Retry-After": "0"}),
        httpx.Response(200, json={"items": [{"tag": "#A"}, {"tag": "#B"}], "paging": {"cursors": {"after": "c1"}}}),
        httpx.Response(200, json={"items": [{"tag": "#C"}], "paging": {"cursors": {}}}),
    ]

    async def go():
        async with ClashRoyaleClient("t", BASE, max_rps=0) as c:
            return await c.get_rankings("pathoflegend", "global", 5)

    items = asyncio.run(go())
    assert [i["tag"] for i in items] == ["#A", "#B", "#C"]
    assert route.calls[-1].request.url.params["after"] == "c1"


@respx.mock
def test_full_pass_dedups_and_survives_player_failure(conn):
    ab = battle(player("#AAA", "A", 2, DECK_A), player("#BBB", "B", 1, DECK_B), at(0))
    a_other = battle(player("#AAA", "A", 0, DECK_A), player("#ZZZ", "Z", 1, DECK_B), at(5))
    respx.get(f"{BASE}/cards").respond(json={"items": [{"id": 26000000, "name": "Knight"}]})
    respx.get(f"{BASE}/locations/global/pathoflegend/players").respond(
        json={"items": [{"tag": "#AAA", "rank": 1, "eloRating": 3100},
                        {"tag": "#BBB", "rank": 2, "eloRating": 3000},
                        {"tag": "#CCC", "rank": 3, "eloRating": 2900}]})
    respx.get(f"{BASE}/players/%23AAA/battlelog").respond(json=[a_other, ab])
    respx.get(f"{BASE}/players/%23BBB/battlelog").respond(json=[mirrored(ab)])
    respx.get(f"{BASE}/players/%23CCC/battlelog").respond(404, json={"reason": "notFound"})

    settings = Settings(api_token="t", database_url="", api_base_url=BASE, top_n=1000, max_requests_per_second=0)

    async def go():
        async with ClashRoyaleClient("t", BASE, max_rps=0, max_retries=0) as c:
            return await collect_once(settings, conn, c)

    stats = asyncio.run(go())
    assert (stats.players_ok, stats.players_failed) == (2, 1)
    assert (stats.battles_seen, stats.battles_new) == (3, 2)

    with conn.cursor() as cur:
        cur.execute("SELECT status, battles_new, players_failed FROM collection_runs")
        assert cur.fetchone() == ("partial", 2, 1)
        cur.execute("SELECT count(*) FROM ranking_snapshots")
        assert cur.fetchone()[0] == 3

    # Second pass with the same data: nothing new.
    stats2 = asyncio.run(go())
    assert stats2.battles_new == 0
