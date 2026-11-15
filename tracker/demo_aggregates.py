"""Agrégats de cartes de démonstration à partir des passages de sonde J0 (lot L45, site v1, D53).

`python -m tracker.demo_aggregates --runs DIR [--raw-dir DIR] --out FILE`

Entrée : les passages `runs/<AAAAMMJJTHHMMSSZ>/` de la branche `j0-results` (pour la liste des
passages et leur statut) et, pour les cartes, l'archive brute de chaque passage :
`raw.jsonl.gz` ou `raw-<clé>.jsonl.gz` dans le dossier du passage ou dans `--raw-dir` (assets de
la release `j0-probe`). `observations.jsonl.gz` ne contient que les `deck_hash`, pas les
identifiants de cartes : un passage sans archive brute est ignoré et listé dans `skipped`.

Traitement (mêmes règles que la collecte MVP, aucune règle de v0.2) :
- entrées retenues par `classify_entry` (M7), normalisées par `normalize_battle` (M8, M15 : rang
  du passage, rang vide hors classement) ;
- déduplication de tous les passages ensemble : `battle_id` strict, puis regroupement tolérant
  ±`DEDUP_TIME_TOLERANCE_S` de la collecte (`collect.group_observations`, M11) ;
- jour = date UTC de `battle_time` ; segment d'un côté = rang ≤ borne de `SEGMENT_BOUNDS` (M2),
  segments emboîtés ; un côté sans rang (adversaire hors Top 1000) n'entre dans aucun segment.

Sortie : comptes **bruts**, sans seuil (pas de plafond M6, pas d'échantillon minimal, pas de
signal) : par jour et par segment, `decks` (côtés comptés, dénominateur de l'usage) et, par
carte, `appearances` (A), `mirror` (Mi : l'adversaire joue aussi la carte) et, sur les côtés non
miroirs, `wins`, `losses`, `draws` (M33, M34 : wins + losses + draws + mirror = appearances).
Variantes fusionnées avec la carte de base (M31).
Plus un catalogue `cards` (nom, rareté, coût, icône) relevé dans les logs eux-mêmes. Aucun tag
de joueur dans la sortie. Déterministe : mêmes entrées → même fichier (P2).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from tracker import config
from tracker.archive import read_archive
from tracker.collect import Observation, PlayerRead, group_observations
from tracker.models import BattleRow
from tracker.normalize import classify_entry, normalize_battle, normalize_ranks
from tracker.probe_analyze import _EXPLOITED, Run, discover_runs

SCHEMA = "demo_card_aggregates/1"
COUNT_KEYS = ("appearances", "mirror", "wins", "losses", "draws")
_CATALOG_FIELDS = ("name", "rarity", "elixirCost", "maxLevel")


def segment_names(bounds: Sequence[int] = config.SEGMENT_BOUNDS) -> list[str]:
    return [f"top{b}" for b in bounds]


# ---------------------------------------------------------------------------
# Logique pure
# ---------------------------------------------------------------------------


def read_raw_records(records: Iterable[dict[str, Any]]) -> tuple[list[BattleRow], dict[int, dict[str, Any]]]:
    """Enregistrements d'une archive brute J0 → lignes retenues (une par observation) et catalogue."""
    ranks: dict[str, int] = {}
    logs: list[tuple[str, list[Any]]] = []
    for record in records:
        kind = record.get("kind")
        if kind == "ranking_page":
            body = record.get("body")
            for item in (body.get("items") if isinstance(body, dict) else None) or []:
                if isinstance(item, dict) and isinstance(item.get("tag"), str) and isinstance(item.get("rank"), int):
                    ranks.setdefault(item["tag"], item["rank"])
        elif kind == "battlelog" and isinstance(record.get("body"), list) and isinstance(record.get("tag"), str):
            logs.append((record["tag"], record["body"]))
    battle_ranks = normalize_ranks(ranks)
    rows: list[BattleRow] = []
    catalog: dict[int, dict[str, Any]] = {}
    for observer, log in logs:
        for entry in log:
            if classify_entry(entry) is not None:
                continue
            rows.append(normalize_battle(entry, observer, battle_ranks, None, ranks_normalized=True))
            for side in (entry["team"][0], entry["opponent"][0]):
                for card in side.get("cards") or []:
                    if isinstance(card, dict) and isinstance(card.get("id"), int) and card["id"] not in catalog:
                        info = {k: card.get(k) for k in _CATALOG_FIELDS}
                        icons = card.get("iconUrls") if isinstance(card.get("iconUrls"), dict) else {}
                        info["icon"] = icons.get("medium")
                        catalog[card["id"]] = info
    return rows, catalog


def merge_strict(unique: dict[int, BattleRow], rows: Iterable[BattleRow]) -> int:
    """Fusion par `battle_id` strict (M10 : rang rempli s'il était vide). Rend le nombre de lignes lues.

    Les passages sont lus dans l'ordre chronologique : le rang gardé est celui du premier passage
    qui a vu le combat avec un rang (M15, M29).
    """
    n = 0
    for row in rows:
        n += 1
        kept = unique.get(row.battle_id)
        if kept is None:
            unique[row.battle_id] = replace(row)
            continue
        if kept.rank_a is None:
            kept.rank_a = row.rank_a
        if kept.rank_b is None:
            kept.rank_b = row.rank_b
    return n


def dedup(rows: Iterable[BattleRow]) -> list[BattleRow]:
    """`battle_id` strict, puis regroupement M11 ±`DEDUP_TIME_TOLERANCE_S` (`collect.group_observations`)."""
    unique: dict[int, BattleRow] = {}
    merge_strict(unique, rows)
    return group_unique(unique)


def group_unique(unique: dict[int, BattleRow]) -> list[BattleRow]:
    reader = PlayerRead(tag="", rank=None, outcome="ok")
    observations = [Observation(reader, 0, row) for row in unique.values()]
    return sorted((g.row for g in group_observations(observations)), key=lambda r: (r.battle_time, r.battle_id))


def _empty_day(segments: list[str]) -> dict[str, Any]:
    return {"battles": 0, "decks": {s: 0 for s in segments}, "cards": {}}


def aggregate(battles: Iterable[BattleRow], bounds: Sequence[int] = config.SEGMENT_BOUNDS) -> dict[str, Any]:
    """Combats dédupliqués → `{jour: {battles, decks: {segment: n}, cards: {id: {segment: comptes}}}}`."""
    segments = segment_names(bounds)
    days: dict[str, Any] = {}
    for row in battles:
        day = days.setdefault(row.battle_time.date().isoformat(), _empty_day(segments))
        day["battles"] += 1
        sides = ((row.deck_a, row.rank_a, row.deck_b, 1), (row.deck_b, row.rank_b, row.deck_a, 2))
        for deck, rank, other, me in sides:
            if rank is None:
                continue
            in_segments = [s for s, b in zip(segments, bounds) if rank <= b]
            if not in_segments:
                continue
            other_cards = set(other)
            for seg in in_segments:
                day["decks"][seg] += 1
            for card in sorted(set(deck)):
                per_card = day["cards"].setdefault(str(card), {})
                for seg in in_segments:
                    counts = per_card.setdefault(seg, dict.fromkeys(COUNT_KEYS, 0))
                    counts["appearances"] += 1
                    if card in other_cards:
                        counts["mirror"] += 1
                    elif row.winner == 0:
                        counts["draws"] += 1
                    elif row.winner == me:
                        counts["wins"] += 1
                    else:
                        counts["losses"] += 1
    for day in days.values():
        day["cards"] = {k: day["cards"][k] for k in sorted(day["cards"], key=int)}
    return {k: days[k] for k in sorted(days)}


def flat_rows(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Une ligne par (jour, segment, carte), avec usage et winrate bruts (lecture, rapports)."""
    out = []
    for day, info in result["days"].items():
        for card, per_seg in info["cards"].items():
            for seg, c in per_seg.items():
                decks = info["decks"][seg]
                decided = c["wins"] + c["losses"]  # games_wr (M33)
                out.append({
                    "day": day, "segment": seg, "card_id": int(card),
                    "name": result["cards"].get(card, {}).get("name"), **c,
                    "usage": round(c["appearances"] / decks, 4) if decks else None,
                    "winrate": round(c["wins"] / decided, 4) if decided else None,
                })
    return out


# ---------------------------------------------------------------------------
# Effets : lecture des passages, écriture du JSON
# ---------------------------------------------------------------------------


@dataclass
class J0Data:
    """Combats J0 dédupliqués (tags compris : usage interne, jamais publiés) et leur provenance."""

    runs: list[Run]  # tous les passages découverts, triés par `started_at`
    used: list[str]  # clés des passages lus (exploités avec archive brute)
    skipped: dict[str, str]  # clé → motif
    observed: int  # observations retenues lues
    battles: list[BattleRow]  # combats uniques, triés par (battle_time, battle_id)
    catalog: dict[int, dict[str, Any]] = field(default_factory=dict)

    @property
    def used_starts(self) -> list[datetime]:
        used = set(self.used)
        return [r.started_at for r in self.runs if r.key in used]


def load_j0(runs_dir: Path, raw_dir: Path | None = None) -> J0Data:
    """Effets : lecture des passages et des archives brutes, puis déduplication de tous ensemble."""
    runs, unreadable = discover_runs(Path(runs_dir), raw_dir)
    used: list[str] = []
    skipped: dict[str, str] = {key: "summary_unreadable" for key in unreadable}
    unique: dict[int, BattleRow] = {}
    observed = 0
    catalog: dict[int, dict[str, Any]] = {}
    for run in runs:
        if run.status not in _EXPLOITED:
            skipped[run.key] = f"status_{run.status}"
            continue
        if run.raw_path is None:
            skipped[run.key] = "no_raw_archive"
            continue
        run_rows, run_catalog = read_raw_records(read_archive(run.raw_path))
        observed += merge_strict(unique, run_rows)
        for card_id, info in run_catalog.items():
            catalog.setdefault(card_id, info)
        used.append(run.key)
    return J0Data(runs, used, dict(sorted(skipped.items())), observed, group_unique(unique),
                  {k: catalog[k] for k in sorted(catalog)})


def build(runs_dir: Path, raw_dir: Path | None = None) -> dict[str, Any]:
    data = load_j0(runs_dir, raw_dir)
    runs, used, skipped, observed, catalog = data.runs, data.used, data.skipped, data.observed, data.catalog
    battles = data.battles
    return {
        "schema": SCHEMA,
        "segments": dict(zip(segment_names(), config.SEGMENT_BOUNDS)),
        "source": {
            "runs_used": used,
            "runs_skipped": dict(sorted(skipped.items())),
            "first_run_started_at": next((r.started_at.isoformat() for r in runs if r.key in used), None),
            "last_run_started_at": next((r.started_at.isoformat() for r in reversed(runs) if r.key in used), None),
            "observations_retained": observed,
            "battles_unique": len(battles),
            "notes": "comptes bruts : sans plafond M6, sans échantillon minimal ; jours aux bords "
                     "de la campagne partiellement observés",
        },
        "cards": {str(k): catalog[k] for k in sorted(catalog)},
        "days": aggregate(battles),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tracker.demo_aggregates", description=__doc__.splitlines()[0])
    parser.add_argument("--runs", required=True, help="dossier des passages (runs/ de j0-results)")
    parser.add_argument("--raw-dir", help="dossier des assets raw-<clé>.jsonl.gz de la release j0-probe")
    parser.add_argument("--out", required=True, help="fichier JSON de sortie")
    parser.add_argument("--rows", help="facultatif : JSON Lines à plat (jour, segment, carte, usage, winrate)")
    args = parser.parse_args(argv)
    result = build(Path(args.runs), Path(args.raw_dir) if args.raw_dir else None)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    if args.rows:
        with Path(args.rows).open("w", encoding="utf-8") as handle:
            for line in flat_rows(result):
                handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    src = result["source"]
    print(f"{len(src['runs_used'])} passages lus, {len(src['runs_skipped'])} ignorés ; "
          f"{src['observations_retained']} observations → {src['battles_unique']} combats ; "
          f"{len(result['cards'])} cartes ; jours : {', '.join(result['days'])}")
    return 0 if src["runs_used"] else 1


if __name__ == "__main__":
    sys.exit(main())
