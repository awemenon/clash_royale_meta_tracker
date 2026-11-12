"""Pure functions turning raw battlelog entries into canonical records.

Key property: the same match seen from either player's battlelog produces the
same `battle_id` and the same canonical sides (side 0 / side 1). This is what
makes deduplication possible before any statistics are computed.
"""

from __future__ import annotations

import copy
import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

BATTLE_TIME_FORMAT = "%Y%m%dT%H%M%S.%fZ"


@dataclass(frozen=True)
class CardRecord:
    card_id: int
    name: str
    slot: int
    level: int | None
    evolution_level: int | None


@dataclass(frozen=True)
class ParticipantRecord:
    player_tag: str
    name: str | None
    side: int
    crowns: int
    result: str  # "win" | "loss" | "draw"
    starting_trophies: int | None
    trophy_change: int | None
    elixir_leaked: float | None
    deck_hash: str | None
    cards: tuple[CardRecord, ...]
    support_cards: tuple[CardRecord, ...]


@dataclass(frozen=True)
class BattleRecord:
    battle_id: str
    battle_time: datetime
    battle_type: str
    game_mode_id: int | None
    game_mode_name: str | None
    arena_id: int | None
    arena_name: str | None
    league_number: int | None
    deck_selection: str | None
    is_ladder_tournament: bool | None
    team_size: int
    participants: tuple[ParticipantRecord, ...]
    raw: dict[str, Any] = field(repr=False, compare=False)


def normalize_tag(tag: str) -> str:
    tag = tag.strip().upper()
    return tag if tag.startswith("#") else "#" + tag


def parse_battle_time(value: str) -> datetime:
    return datetime.strptime(value, BATTLE_TIME_FORMAT).replace(tzinfo=timezone.utc)


def deck_hash(card_ids: list[int]) -> str | None:
    """Canonical deck id: order-independent hash of the card ids."""
    if not card_ids:
        return None
    canonical = "-".join(str(c) for c in sorted(card_ids))
    return hashlib.sha1(canonical.encode()).hexdigest()


def compute_battle_id(battle_time: str, battle_type: str, game_mode_id: Any, sides: list[list[str]]) -> str:
    """Deterministic id independent of which player's log the battle came from."""
    canonical_sides = sorted(",".join(sorted(s)) for s in sides)
    key = "|".join([battle_time, battle_type or "", str(game_mode_id or ""), *canonical_sides])
    return hashlib.sha256(key.encode()).hexdigest()


def strip_icons(obj: Any) -> Any:
    """Remove `iconUrls` (large, redundant) from a raw payload, recursively."""
    if isinstance(obj, dict):
        return {k: strip_icons(v) for k, v in obj.items() if k != "iconUrls"}
    if isinstance(obj, list):
        return [strip_icons(v) for v in obj]
    return obj


def _cards(raw_cards: list[dict[str, Any]] | None) -> tuple[CardRecord, ...]:
    out = []
    for slot, c in enumerate(raw_cards or []):
        if "id" not in c:
            continue
        out.append(
            CardRecord(
                card_id=int(c["id"]),
                name=c.get("name", ""),
                slot=slot,
                level=c.get("level"),
                evolution_level=c.get("evolutionLevel"),
            )
        )
    return tuple(out)


def _side_outcome(side_players: list[dict], other_players: list[dict]) -> str:
    mine = max((p.get("crowns", 0) for p in side_players), default=0)
    theirs = max((p.get("crowns", 0) for p in other_players), default=0)
    if mine != theirs:
        return "win" if mine > theirs else "loss"
    # Equal crowns: fall back on the trophy change when the mode provides it.
    changes = [p.get("trophyChange") for p in side_players if p.get("trophyChange") is not None]
    if changes:
        if changes[0] > 0:
            return "win"
        if changes[0] < 0:
            return "loss"
    return "draw"


def parse_battle(raw: dict[str, Any]) -> BattleRecord | None:
    """Parse one battlelog entry. Returns None for entries lacking two sides."""
    team = raw.get("team") or []
    opponent = raw.get("opponent") or []
    if not team or not opponent or "battleTime" not in raw:
        return None

    team_tags = [normalize_tag(p["tag"]) for p in team]
    opp_tags = [normalize_tag(p["tag"]) for p in opponent]
    game_mode = raw.get("gameMode") or {}
    arena = raw.get("arena") or {}
    battle_type = raw.get("type", "")

    battle_id = compute_battle_id(raw["battleTime"], battle_type, game_mode.get("id"), [team_tags, opp_tags])

    # Canonical side 0 = the side whose sorted tag list sorts first.
    team_key, opp_key = ",".join(sorted(team_tags)), ",".join(sorted(opp_tags))
    team_side = 0 if team_key <= opp_key else 1

    participants: list[ParticipantRecord] = []
    for players, others, side in ((team, opponent, team_side), (opponent, team, 1 - team_side)):
        outcome = _side_outcome(players, others)
        for p in players:
            cards = _cards(p.get("cards"))
            participants.append(
                ParticipantRecord(
                    player_tag=normalize_tag(p["tag"]),
                    name=p.get("name"),
                    side=side,
                    crowns=int(p.get("crowns", 0)),
                    result=outcome,
                    starting_trophies=p.get("startingTrophies"),
                    trophy_change=p.get("trophyChange"),
                    elixir_leaked=p.get("elixirLeaked"),
                    deck_hash=deck_hash([c.card_id for c in cards]),
                    cards=cards,
                    support_cards=_cards(p.get("supportCards")),
                )
            )
    participants.sort(key=lambda p: (p.side, p.player_tag))

    # Store the raw entry in canonical orientation so both observers yield identical payloads.
    canonical_raw = copy.deepcopy(raw)
    if team_side == 1:
        canonical_raw["team"], canonical_raw["opponent"] = canonical_raw["opponent"], canonical_raw["team"]

    return BattleRecord(
        battle_id=battle_id,
        battle_time=parse_battle_time(raw["battleTime"]),
        battle_type=battle_type,
        game_mode_id=game_mode.get("id"),
        game_mode_name=game_mode.get("name"),
        arena_id=arena.get("id") if isinstance(arena.get("id"), int) else None,
        arena_name=arena.get("name"),
        league_number=raw.get("leagueNumber"),
        deck_selection=raw.get("deckSelection"),
        is_ladder_tournament=raw.get("isLadderTournament"),
        team_size=len(team),
        participants=tuple(participants),
        raw=strip_icons(canonical_raw),
    )
