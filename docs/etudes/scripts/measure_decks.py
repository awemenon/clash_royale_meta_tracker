"""Étude L82 (D97) — mesures sur les decks à partir des archives brutes de collecte.

Usage (lancer avec `python -I`, les archives sont des données non fiables, jamais exécutées) :

    python -I docs/etudes/scripts/measure_decks.py --days 2026-11-14 --out mesures.json DIR [DIR ...]

- `DIR` : dossier(s) contenant des archives `*.jsonl.gz` (MVP `run-*.jsonl.gz`, format M16 :
  enregistrements `battle` ; ou J0 `raw-*.jsonl.gz` : enregistrements `battlelog`). Les fichiers sont
  lus dans l'ordre de `meta.started_at`.
- `--days` : jour(s) UTC mesurés, séparés par des virgules. Si plusieurs jours sont donnés, une
  mesure « cumulée » sur leur union est ajoutée (croissance du nombre de decks distincts).
- `--out` : fichier JSON de résultats (aucun tag ni nom de joueur n'y est écrit).
- `--catalog` (option) : écrit le référentiel des cartes observé dans les battlelogs.

Reproduit la chaîne de la spec sans dépendre de `tracker/` (script autonome, bibliothèque standard) :
- M7 : `type == "pathOfLegend"`, 1 contre 1, 8 cartes à `id` entier, tags différents ;
- M11 (approché) : même paire de tags et `battleTime` à ±2 s = même combat ;
- M10/M15 : rang = rang du joueur dans le classement du passage qui a vu le combat le premier,
  rempli plus tard s'il était vide ;
- M28–M30 : côté compté si rang ≤ 1000, plafond de 10 combats par joueur et par jour UTC
  (les plus récents) ; segments emboîtés Top 100/500/1000 ;
- M13 : `deck_hash` = 8 premiers octets signés du SHA-256 de `id1-…-id8` triés.
Les miroirs (même deck des deux côtés) et égalités sont exclus des parties de winrate (M34).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import itertools
import json
import math
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

SEGMENTS = (100, 500, 1000)
RANKING_TARGET_SIZE = 1000
PER_PLAYER_DAILY_CAP = 10
RETAINED = "pathOfLegend"
TOLERANCE_S = 2
APP_THRESHOLDS = (3, 5, 7, 10, 14, 20, 29, 50, 57, 100, 200, 400)
GAMES_THRESHOLDS = (100, 400)  # WINRATE_MIN_GAMES, WINRATE_CONFIDENT_GAMES (M38)
PAIR_THRESHOLDS = (50, 100, 200, 400, 1000)
PLAYER_THRESHOLDS = (1, 2, 3, 5, 10)


def deck_hash(ids: tuple[int, ...]) -> int:
    text = "-".join(str(i) for i in sorted(ids))
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big", signed=True)


def parse_time(raw: str) -> datetime:
    return datetime.strptime(raw, "%Y%m%dT%H%M%S.%fZ").replace(tzinfo=timezone.utc)


def norm_tag(raw: str) -> str:
    t = raw.strip().upper()
    return t if t.startswith("#") else "#" + t


def well_formed(p: object) -> bool:
    if not isinstance(p, dict) or not isinstance(p.get("tag"), str):
        return False
    if not isinstance(p.get("crowns"), int):
        return False
    cards = p.get("cards")
    return isinstance(cards, list) and len(cards) == 8 and all(
        isinstance(c, dict) and isinstance(c.get("id"), int) for c in cards
    )


# --------------------------------------------------------------------------- lecture des archives


def iter_runs(dirs: list[Path]):
    """Rend (started_at, [records]) par archive, dans l'ordre chronologique."""
    runs = []
    for d in dirs:
        for f in sorted(d.glob("*.jsonl.gz")):
            with gzip.open(f, "rt", encoding="utf-8") as fh:
                first = json.loads(fh.readline())
            if first.get("kind") != "meta":
                raise SystemExit(f"{f.name} : premier enregistrement non `meta`")
            runs.append((first["started_at"], f))
    runs.sort()
    for started, f in runs:
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            yield started, f.name, [json.loads(line) for line in fh]


class Store:
    """Table `battles` approchée : combats dédupliqués, rangs M10."""

    def __init__(self) -> None:
        self.battles: list[dict] = []
        self.by_pair: dict[tuple[str, str], list[int]] = defaultdict(list)
        self.catalog: dict[int, dict] = {}
        self.towers: Counter = Counter()
        self.evo_pairs: Counter = Counter()  # (maxEvolutionLevel, evolutionLevel) observés
        self.entries_seen = 0
        self.entries_retained = 0
        self.merged = 0

    def _learn_card(self, c: dict) -> None:
        e = self.catalog.setdefault(c["id"], {"id": c["id"], "icons": set()})
        for k in ("name", "rarity", "elixirCost", "maxLevel", "maxEvolutionLevel"):
            if k in c and k not in e:
                e[k] = c[k]
        e["icons"].update((c.get("iconUrls") or {}).keys())
        self.evo_pairs[(c.get("maxEvolutionLevel"), c.get("evolutionLevel"))] += 1

    def add(self, entry: dict, ranks: dict[str, int]) -> None:
        self.entries_seen += 1
        if entry.get("type") != RETAINED:
            return
        team, opp = entry.get("team"), entry.get("opponent")
        if not (isinstance(team, list) and isinstance(opp, list) and len(team) == 1 and len(opp) == 1):
            return
        p1, p2 = team[0], opp[0]
        if not (well_formed(p1) and well_formed(p2)):
            return
        t1, t2 = norm_tag(p1["tag"]), norm_tag(p2["tag"])
        if t1 == t2:
            return
        try:
            bt = parse_time(entry["battleTime"])
        except (KeyError, ValueError, TypeError):
            return
        self.entries_retained += 1
        if t1 > t2:
            t1, t2, p1, p2 = t2, t1, p2, p1
        key = (t1, t2)
        ts = bt.timestamp()
        for idx in self.by_pair.get(key, ()):
            b = self.battles[idx]
            if abs(b["ts"] - ts) <= TOLERANCE_S:
                self.merged += 1
                if b["rank"][0] is None:
                    b["rank"][0] = ranks.get(t1)
                if b["rank"][1] is None:
                    b["rank"][1] = ranks.get(t2)
                return
        sides = []
        for p in (p1, p2):
            for c in p["cards"]:
                self._learn_card(c)
            sup = p.get("supportCards") or []
            tower = sup[0].get("id") if sup and isinstance(sup[0], dict) else None
            if sup and isinstance(sup[0], dict):
                self.towers[(tower, sup[0].get("name"))] += 1
            ids = tuple(sorted(c["id"] for c in p["cards"]))
            var = {c["id"]: c.get("evolutionLevel", 0) for c in p["cards"]}
            sides.append({"ids": ids, "hash": deck_hash(ids), "crowns": p["crowns"],
                          "evo": tuple(var[i] for i in ids), "tower": tower})
        self.by_pair[key].append(len(self.battles))
        self.battles.append({"ts": ts, "day": bt.date().isoformat(), "tags": (t1, t2),
                             "rank": [ranks.get(t1), ranks.get(t2)], "sides": sides})


def load(dirs: list[Path]) -> tuple[Store, list[dict]]:
    store = Store()
    runs_info = []
    for started, name, records in iter_runs(dirs):
        ranks: dict[str, int] = {}
        for r in records:
            if r.get("kind") == "ranking_page":
                for it in r["body"].get("items", []):
                    if isinstance(it.get("tag"), str) and isinstance(it.get("rank"), int):
                        t = norm_tag(it["tag"])
                        ranks[t] = min(it["rank"], ranks.get(t, 10**9))
        n_before = len(store.battles)
        for r in records:
            k = r.get("kind")
            if k == "battle":
                store.add(r["body"], ranks)
            elif k == "battlelog" and isinstance(r.get("body"), list):
                for e in r["body"]:
                    if isinstance(e, dict):
                        store.add(e, ranks)
        runs_info.append({"archive": name, "started_at": started, "ranking": len(ranks),
                          "battles_new": len(store.battles) - n_before})
    return store, runs_info


# --------------------------------------------------------------------------- côtés comptés (M28–M30)


def counted_sides(store: Store, days: set[str]) -> list[dict]:
    """Côtés comptés : rang ≤ 1000, plafond 10 par joueur et par jour. Le tag sert au plafond
    et au comptage de joueurs distincts par deck ; il n'est jamais écrit en sortie."""
    cand: dict[tuple[str, str], list[tuple[float, int, int]]] = defaultdict(list)
    for i, b in enumerate(store.battles):
        if b["day"] not in days:
            continue
        for x in (0, 1):
            r = b["rank"][x]
            if r is not None and r <= RANKING_TARGET_SIZE:
                cand[(b["tags"][x], b["day"])].append((-b["ts"], i, x))
    out = []
    for (tag, day), lst in cand.items():
        lst.sort()
        for _, i, x in lst[:PER_PLAYER_DAILY_CAP]:
            b = store.battles[i]
            me, op = b["sides"][x], b["sides"][1 - x]
            res = "draw" if me["crowns"] == op["crowns"] else ("win" if me["crowns"] > op["crowns"] else "loss")
            out.append({"player": tag, "day": day, "rank": b["rank"][x], "opp_rank": b["rank"][1 - x],
                        "ids": me["ids"], "hash": me["hash"], "evo": me["evo"], "tower": me["tower"],
                        "res": res, "mirror": me["hash"] == op["hash"]})
    return out


# --------------------------------------------------------------------------- mesures


def share(counter: Counter, k: int, total: int) -> float:
    return round(sum(v for _, v in counter.most_common(k)) / total, 4) if total else 0.0


def dist(a: tuple[int, ...], b: tuple[int, ...]) -> int:
    return 8 - len(set(a) & set(b))


def archetypes(freq: Counter, ids_of: dict[int, tuple], anchor_min: int, max_d: int) -> dict:
    """Regroupement glouton : les decks sont pris par fréquence décroissante ; un deck à ≤ `max_d`
    cartes d'une ancre existante rejoint l'ancre la plus fréquente ; sinon, s'il a ≥ `anchor_min`
    apparitions, il devient une ancre. Index par sous-ensembles de 8 − max_d cartes."""
    keep = 8 - max_d
    index: dict[tuple, list[int]] = defaultdict(list)
    anchors: list[int] = []
    assign: dict[int, int] = {}
    for h, _ in freq.most_common():
        ids = ids_of[h]
        cands = set()
        for sub in itertools.combinations(ids, keep):
            cands.update(index.get(sub, ()))
        best = None
        for a in cands:
            if dist(ids, ids_of[a]) <= max_d and (best is None or anchors.index(a) < anchors.index(best)):
                best = a
        if best is not None:
            assign[h] = best
        elif freq[h] >= anchor_min:
            anchors.append(h)
            assign[h] = h
            for sub in itertools.combinations(ids, keep):
                index[sub].append(h)
    size: Counter = Counter()
    variants: Counter = Counter()
    for h, a in assign.items():
        size[a] += freq[h]
        variants[a] += 1
    total = sum(freq.values())
    covered = sum(size.values())
    return {
        "anchor_min": anchor_min, "max_distance": max_d, "archetypes": len(anchors),
        "sides_covered_share": round(covered / total, 4) if total else 0.0,
        "decks_assigned": len(assign),
        "archetypes_ge": {str(t): sum(1 for v in size.values() if v >= t) for t in APP_THRESHOLDS},
        "top10_archetype_share": share(size, 10, total),
        "median_variants_per_archetype": sorted(variants.values())[len(variants) // 2] if variants else 0,
    }


def neighbours(freq: Counter, ids_of: dict[int, tuple], min_apps: int) -> dict:
    """Pour chaque deck fréquent (≥ `min_apps`), nombre de decks distincts à 1 et 2 cartes,
    et part des apparitions de ces voisins rapportée à celles du deck."""
    by7: dict[tuple, list[int]] = defaultdict(list)
    by6: dict[tuple, list[int]] = defaultdict(list)
    for h in freq:
        ids = ids_of[h]
        for sub in itertools.combinations(ids, 7):
            by7[sub].append(h)
        for sub in itertools.combinations(ids, 6):
            by6[sub].append(h)
    rows = []
    for h, n in freq.items():
        if n < min_apps:
            continue
        ids = ids_of[h]
        d1, d2 = set(), set()
        for sub in itertools.combinations(ids, 7):
            d1.update(by7[sub])
        for sub in itertools.combinations(ids, 6):
            d2.update(by6[sub])
        d1.discard(h)
        d2 -= d1
        d2.discard(h)
        rows.append((n, len(d1), sum(freq[x] for x in d1), len(d2), sum(freq[x] for x in d2)))
    if not rows:
        return {"min_apps": min_apps, "frequent_decks": 0}

    def med(vals):
        s = sorted(vals)
        return s[len(s) // 2]

    return {
        "min_apps": min_apps, "frequent_decks": len(rows),
        "median_d1_decks": med(r[1] for r in rows), "median_d2_decks": med(r[3] for r in rows),
        "max_d1_decks": max(r[1] for r in rows), "max_d2_decks": max(r[3] for r in rows),
        "median_d1_apps_ratio": round(med(r[2] / r[0] for r in rows), 3),
        "median_d2_apps_ratio": round(med(r[4] / r[0] for r in rows), 3),
    }


def heaps(sides: list[dict], seed: int = 1) -> dict:
    """Decks distincts en fonction du nombre de côtés (sous-échantillons aléatoires) et exposant β
    de distinct ≈ K·N^β (ajustement log-log entre 25 % et 100 %)."""
    rnd = random.Random(seed)
    order = list(range(len(sides)))
    rnd.shuffle(order)
    pts = []
    for frac in (0.1, 0.25, 0.5, 0.75, 1.0):
        n = int(len(order) * frac)
        pts.append((n, len({sides[i]["hash"] for i in order[:n]})))
    (n0, d0), (n1, d1) = pts[1], pts[-1]
    beta = math.log(d1 / d0) / math.log(n1 / n0) if d0 and n1 > n0 else None
    return {"points": pts, "beta": round(beta, 3) if beta else None}


def segment_stats(sides: list[dict], seg: int, catalog: dict) -> dict:
    s = [x for x in sides if x["rank"] <= seg]
    n = len(s)
    freq: Counter = Counter(x["hash"] for x in s)
    ids_of = {x["hash"]: x["ids"] for x in s}
    games: Counter = Counter(x["hash"] for x in s if not x["mirror"] and x["res"] != "draw")
    players: dict[int, set] = defaultdict(set)
    for x in s:
        players[x["hash"]].add(x["player"])
    # distribution
    out: dict = {
        "segment": seg, "sides": n, "players": len({x["player"] for x in s}),
        "distinct_decks": len(freq),
        "distinct_decks_per_player_day": round(len({(x["player"], x["day"], x["hash"]) for x in s})
                                               / max(1, len({(x["player"], x["day"]) for x in s})), 3),
        "singletons": sum(1 for v in freq.values() if v == 1),
        "top_share": {str(k): share(freq, k, n) for k in (1, 10, 50, 100, 500)},
        "decks_apps_ge": {str(t): sum(1 for v in freq.values() if v >= t) for t in APP_THRESHOLDS},
        "sides_in_decks_apps_ge": {str(t): round(sum(v for v in freq.values() if v >= t) / n, 4)
                                   for t in APP_THRESHOLDS} if n else {},
        "decks_games_wr_ge": {str(t): sum(1 for v in games.values() if v >= t) for t in GAMES_THRESHOLDS},
        "mirror_share": round(sum(1 for x in s if x["mirror"]) / n, 4) if n else 0,
        "draw_share": round(sum(1 for x in s if x["res"] == "draw") / n, 4) if n else 0,
    }
    # vie privée : joueurs distincts par deck
    out["decks_players_ge"] = {str(t): sum(1 for h in freq if len(players[h]) >= t) for t in PLAYER_THRESHOLDS}
    pp = {}
    for t in (20, 50, 100):
        sel = [h for h, v in freq.items() if v >= t]
        pp[str(t)] = {"decks": len(sel),
                      "with_1_player": sum(1 for h in sel if len(players[h]) == 1),
                      "with_lt5_players": sum(1 for h in sel if len(players[h]) < 5),
                      "median_players": sorted(len(players[h]) for h in sel)[len(sel) // 2] if sel else 0,
                      "max_share_one_player": round(max(
                          (max(Counter(x["player"] for x in s if x["hash"] == h).values()) / freq[h])
                          for h in sel), 3) if sel and len(sel) <= 400 else None}
    out["frequent_decks_players"] = pp
    # distance et archétypes
    out["neighbours"] = [neighbours(freq, ids_of, m) for m in (20, 50)]
    out["archetypes"] = [archetypes(freq, ids_of, a, d) for a, d in ((20, 1), (20, 2), (50, 2))]
    # co-occurrence
    card_freq: Counter = Counter()
    pair_freq: Counter = Counter()
    for x in s:
        card_freq.update(x["ids"])
        pair_freq.update(itertools.combinations(x["ids"], 2))
    out["cards_seen"] = len(card_freq)
    out["cards_apps_ge"] = {str(t): sum(1 for v in card_freq.values() if v >= t) for t in (100, 200, 400)}
    out["pairs_seen"] = len(pair_freq)
    out["pairs_apps_ge"] = {str(t): sum(1 for v in pair_freq.values() if v >= t) for t in PAIR_THRESHOLDS}
    # P(B|A) exploitable : A avec ≥ 200 apparitions et paire ≥ 100
    out["conditional_pairs_A200_AB100"] = sum(
        1 for (a, b), v in pair_freq.items() if v >= 100 for z in (a, b) if card_freq[z] >= 200)
    # constitution
    elix, cyc, champs, evos, heroes, unknown_cost = [], [], Counter(), Counter(), Counter(), 0
    for x in s:
        costs = [catalog.get(i, {}).get("elixirCost") for i in x["ids"]]
        known = [c for c in costs if isinstance(c, int)]
        if len(known) < 8:
            unknown_cost += 1
        if known:
            elix.append(sum(known) / len(known))
            cyc.append(sum(sorted(known)[:4]))
        champs[sum(1 for i in x["ids"] if catalog.get(i, {}).get("rarity") == "champion")] += 1
        evos[sum(1 for v in x["evo"] if v == 1)] += 1
        heroes[sum(1 for v in x["evo"] if v == 2)] += 1
    elix.sort()
    cyc.sort()

    def q(v, p):
        return round(v[min(len(v) - 1, int(p * len(v)))], 2) if v else None

    out["constitution"] = {
        "avg_elixir": {"p10": q(elix, .1), "median": q(elix, .5), "p90": q(elix, .9),
                       "mean": round(sum(elix) / len(elix), 3) if elix else None},
        "cycle4": {"p10": q(cyc, .1), "median": q(cyc, .5), "p90": q(cyc, .9)},
        "sides_with_unknown_cost_card": unknown_cost,
        "champions_per_deck": dict(sorted(champs.items())),
        "evolutions_played_per_deck": dict(sorted(evos.items())),
        "heroes_played_per_deck": dict(sorted(heroes.items())),
        "towers": {str(k): v for k, v in Counter(x["tower"] for x in s).most_common()},
    }
    out["heaps"] = heaps(s)
    return out


def snapshot_estimate(sides: list[dict], seg_min: int = 50) -> dict:
    """Taille JSON compacte d'une liste de decks publiables (≥ seg_min apparitions en Top 1000),
    une entrée par deck × segment, pour estimer un snapshot de decks."""
    rows = []
    for seg in SEGMENTS:
        s = [x for x in sides if x["rank"] <= seg]
        agg: dict[int, Counter] = defaultdict(Counter)
        ids_of = {}
        for x in s:
            agg[x["hash"]]["n"] += 1
            agg[x["hash"]][x["res"]] += 1
            agg[x["hash"]]["m"] += x["mirror"]
            ids_of[x["hash"]] = x["ids"]
        for h, c in agg.items():
            if c["n"] >= seg_min:
                rows.append({"h": str(h), "s": seg, "c": list(ids_of[h]), "n": c["n"], "w": c["win"],
                             "l": c["loss"], "d": c["draw"], "m": c["m"], "u": round(c["n"] / len(s), 5),
                             "wr": [0.512, 0.47, 0.55], "rel": [0.012, -0.03, 0.05]})
    text = json.dumps(rows, separators=(",", ":"))
    return {"min_apps": seg_min, "entries": len(rows), "bytes": len(text),
            "bytes_gzip": len(gzip.compress(text.encode())),
            "bytes_per_entry": round(len(text) / len(rows)) if rows else 0}


def overlap(sides: list[dict], d0: str, d1: str) -> list[dict]:
    """Recouvrement entre deux jours : decks communs, part des côtés de `d1` dont le deck
    était joué en `d0`, et part des decks fréquents (≥ 20 apparitions) de `d1` déjà fréquents en `d0`."""
    res = []
    for seg in SEGMENTS:
        f0 = Counter(x["hash"] for x in sides if x["day"] == d0 and x["rank"] <= seg)
        f1 = Counter(x["hash"] for x in sides if x["day"] == d1 and x["rank"] <= seg)
        n1 = sum(f1.values())
        common = set(f0) & set(f1)
        top1 = {h for h, v in f1.items() if v >= 20}
        res.append({"segment": seg, "decks_d0": len(f0), "decks_d1": len(f1), "common": len(common),
                    "union": len(set(f0) | set(f1)),
                    "sides_d1_with_deck_seen_d0": round(sum(f1[h] for h in common) / n1, 4) if n1 else 0,
                    "frequent_d1": len(top1),
                    "frequent_d1_also_ge20_d0": sum(1 for h in top1 if f0[h] >= 20),
                    "frequent_d1_seen_d0": sum(1 for h in top1 if f0[h] > 0)})
    return res


def catalog_report(store: Store) -> dict:
    cat = store.catalog
    rar = Counter(c.get("rarity") for c in cat.values())
    mev = Counter(c.get("maxEvolutionLevel") for c in cat.values())
    return {
        "cards": len(cat),
        "rarity": dict(rar),
        "maxEvolutionLevel": {str(k): v for k, v in mev.items()},
        "missing_elixirCost": sorted(c.get("name", str(c["id"])) for c in cat.values() if "elixirCost" not in c),
        "icons_hero": sum(1 for c in cat.values() if "heroMedium" in c["icons"]),
        "icons_evolution": sum(1 for c in cat.values() if "evolutionMedium" in c["icons"]),
        "maxEvolutionLevel_x_evolutionLevel": {f"{k[0]}|{k[1]}": v for k, v in sorted(
            store.evo_pairs.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1])))},
        "id_prefixes": dict(Counter(str(c["id"])[:2] for c in cat.values())),
        "towers": {f"{k[0]} {k[1]}": v for k, v in store.towers.most_common()},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("dirs", nargs="+", type=Path)
    ap.add_argument("--days", required=True)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--catalog", type=Path)
    a = ap.parse_args(argv)
    days = [d.strip() for d in a.days.split(",") if d.strip()]
    store, runs = load(a.dirs)
    result: dict = {"days": days, "runs": runs, "entries_seen": store.entries_seen,
                    "entries_retained": store.entries_retained, "merged_observations": store.merged,
                    "battles_unique": len(store.battles),
                    "battles_by_day": dict(sorted(Counter(b["day"] for b in store.battles).items())),
                    "catalog": catalog_report(store), "per_day": {}}
    groups = [[d] for d in days] + ([days] if len(days) > 1 else [])
    for g in groups:
        sides = counted_sides(store, set(g))
        label = "+".join(g)
        result["per_day"][label] = {"segments": [segment_stats(sides, seg, store.catalog) for seg in SEGMENTS],
                                    "snapshot_estimate": [snapshot_estimate(sides, m) for m in (20, 50, 100)]}
        if len(g) > 1:
            result["per_day"][label]["overlap_first_last"] = overlap(sides, g[0], g[-1])
        print(f"{label}: {len(sides)} côtés comptés", file=sys.stderr)
    a.out.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    if a.catalog:
        cat = [{k: (sorted(v) if isinstance(v, set) else v) for k, v in c.items()}
               for _, c in sorted(store.catalog.items())]
        a.catalog.write_text(json.dumps(cat, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
