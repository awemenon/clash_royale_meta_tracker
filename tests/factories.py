"""Builders for realistic battlelog entries (shape of the official API)."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone

DECK_A = [26000000, 26000001, 26000010, 26000014, 27000000, 28000000, 28000011, 26000030]
DECK_B = [26000021, 26000036, 26000055, 26000017, 27000006, 28000008, 28000017, 26000084]


def player(tag, name, crowns, deck, *, elo=None, trophy_change=None, evo_slots=(0,)):
    cards = []
    for i, cid in enumerate(deck):
        c = {"name": f"Card{cid}", "id": cid, "level": 14, "maxLevel": 14, "rarity": "common",
             "elixirCost": 3, "iconUrls": {"medium": f"https://x/{cid}.png"}}
        if i in evo_slots:
            c["evolutionLevel"] = 1
            c["maxEvolutionLevel"] = 1
        cards.append(c)
    p = {"tag": tag, "name": name, "crowns": crowns, "cards": cards,
         "supportCards": [{"name": "Tower Princess", "id": 159000000, "level": 14,
                           "iconUrls": {"medium": "https://x/tp.png"}}],
         "elixirLeaked": 1.5, "kingTowerHitPoints": 4000}
    if elo is not None:
        p["startingTrophies"] = elo
    if trophy_change is not None:
        p["trophyChange"] = trophy_change
    return p


def battle(team, opponent, when: datetime, *, btype="pathOfLegend", mode_id=72000464):
    return {
        "type": btype,
        "battleTime": when.strftime("%Y%m%dT%H%M%S.000Z"),
        "isLadderTournament": False,
        "arena": {"id": 54000031, "name": "Legendary Arena"},
        "gameMode": {"id": mode_id, "name": "Ranked1v1"},
        "deckSelection": "collection",
        "leagueNumber": 7,
        "team": team if isinstance(team, list) else [team],
        "opponent": opponent if isinstance(opponent, list) else [opponent],
        "isHostedMatch": False,
    }


def mirrored(entry):
    """The same battle as it appears in the opponent's battlelog."""
    m = copy.deepcopy(entry)
    m["team"], m["opponent"] = m["opponent"], m["team"]
    return m


T0 = datetime(2026, 11, 12, 10, 15, 30, tzinfo=timezone.utc)


def at(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)
