"""Prototype de bilan de saison (mesure de taille, L101) : vrais comptes, valeurs dérivées approchées."""
import asyncio, json, sys, random, time, hashlib
from collections import defaultdict
from dataclasses import replace
from itertools import combinations
from pathlib import Path
from tracker import analyze, config
from tracker.collect import load_archive, replay_fetch, _run_ranks
from tracker.normalize import classify_entry, normalize_battle
random.seed(1)
t0 = time.time()
files = sorted(Path(sys.argv[1]).glob("run-*.jsonl.gz"), key=lambda p: p.name.split("-")[2])
acc = {}
for f in files:
    r = load_archive(f); fetch = asyncio.run(replay_fetch(r)); _, br = _run_ranks(fetch)
    for tag, man in r.manifests.items():
        for bid in man.get("battle_ids") or []:
            srcs = r.battles.get(bid)
            if srcs:
                rows = [normalize_battle(e, tag, br, r.run_id, ranks_normalized=True) for o, e in srcs if classify_entry(e) is None]
                row = replace(rows[0], battle_id=bid)
            elif bid in acc:
                s = acc[bid]; row = replace(s, rank_a=br.get(s.tag_a), rank_b=br.get(s.tag_b))
            else: continue
            ex = acc.get(bid)
            acc[bid] = row if ex is None else replace(ex, rank_a=ex.rank_a if ex.rank_a is not None else row.rank_a,
                                                      rank_b=ex.rank_b if ex.rank_b is not None else row.rank_b)
t_replay = time.time() - t0
t1 = time.time()
cat = {c["id"]: c for c in json.load(open(sys.argv[2]))["items"]} if len(sys.argv) > 2 else {}
sides = [s for b in acc.values() if b.battle_type in config.CARD_STATS_BATTLE_TYPES for s in analyze.sides_of(b) if analyze.is_ranked(s.rank)]
n = defaultdict(int)
for s in sides: n[(s.tag, s.battle_time.date())] += 1
f6 = lambda: round(random.random(), 6)
ci = lambda: [f6(), f6()]
def wr_block():
    return {"games_wr": round(random.uniform(100, 9000), 6), "winrate": f6(), "winrate_ci": ci(), "ref_c": f6(),
            "ref_stratified": True, "wr_rel": round(random.uniform(-0.05, 0.05), 6), "wr_rel_ci": ci(), "low_confidence": False}
out = {"schema": "season_summary/1", "season": {"season_id": "2026-11", "days_total": 36}, "comparability": {"k": "x" * 2000},
       "validation": {}, "global": {}, "cards": {}, "decks": {}, "archetypes": {}, "win_conditions": {}, "pairs": {}, "vs_previous": None}
counts = {}
pivots = None
for bound in sorted(config.SEGMENT_BOUNDS, reverse=True):
    dw = defaultdict(float); dp = defaultdict(set); cw = defaultdict(float); pw = defaultdict(float); pp = defaultdict(set); cdays = defaultdict(set)
    tot = 0.0
    for s in sides:
        if not analyze.in_segment(s.rank, bound): continue
        w = min(1.0, config.PER_PLAYER_DAILY_CAP / n[(s.tag, s.battle_time.date())])
        tot += w; dw[s.deck] += w; dp[s.deck].add(s.tag)
        for c in s.deck: cw[c] += w; cdays[c].add(s.battle_time.date())
        for p in combinations(s.deck, 2): pw[p] += w; pp[p].add(s.tag)
    seg = str(bound)
    # cartes (M51 + M52)
    out["cards"][seg] = [{"card_id": c, "days_present": len(cdays[c]), "appearances": round(a, 6), "decks": round(tot, 6),
        "usage": round(a / tot, 6), "usage_ci": ci(), **wr_block(), "winrate_in": f6(), "winrate_in_ci": ci(), "g_in": round(a / 3, 6),
        "mirror_rate": f6(), "evo_share": f6(), "hero_share": f6(), "variant_known": round(a, 6),
        "rank_start": random.randint(1, 120), "rank_start_day": "2026-11-23", "rank_end": random.randint(1, 120), "rank_end_day": "2026-12-07",
        "rank_peak": random.randint(1, 120), "rank_peak_day": "2026-11-25", "trend_status": random.choice(["none", "none", "up", "down"])}
        for c, a in sorted(cw.items())]
    for e in out["cards"][seg]:
        if e["trend_status"] in ("up", "down"):
            e["trend"] = {k: f6() for k in ("U0", "U1", "delta", "rel_delta", "z", "A0", "N0", "A1", "N1")} | {"start": ["2026-11-17", "2026-11-23"], "end": ["2026-12-01", "2026-12-07"]}
    # decks (M53)
    pub = sorted([d for d in dw if len(dp[d]) >= 5 and dw[d] >= 30], key=lambda d: -dw[d])
    counts[seg] = {"decks_distinct": len(dw), "decks_publishable": len(pub), "cards": len(cw)}
    out["decks"][seg] = {"items": [{"deck_hash": str(random.randint(-2**63, 2**63 - 1)), "card_ids": sorted(d), "appearances": round(dw[d], 6),
        "usage": round(dw[d] / tot, 6), "usage_ci": ci(), "players": len(dp[d]), "elixir_avg": f6() * 5, "archetype_id": str(random.randint(-2**63, 2**63 - 1)),
        **wr_block()} for d in pub[:150]], "other_decks": {"count": len(dw) - min(150, len(pub)), "appearances": f6()}}
    # archétypes (M54) : pivots sur le Top 1000
    if pivots is None:
        pivots = []
        for d in sorted([d for d in dw if dw[d] >= 200 and len(dp[d]) >= 5], key=lambda d: -dw[d]):
            if all(8 - len(set(d) & set(p)) > 2 for p in pivots): pivots.append(d)
    arch = defaultdict(float); ap = defaultdict(set)
    for d, w in dw.items():
        best = min(((8 - len(set(d) & set(p)), i) for i, p in enumerate(pivots)), default=(9, -1))
        if best[0] <= 2: arch[best[1]] += w; ap[best[1]] |= dp[d]
    apub = sorted([a for a in arch if len(ap[a]) >= 5 and arch[a] >= 30], key=lambda a: -arch[a])
    counts[seg].update(pivots=len(pivots), archetypes_publishable=len(apub), arch_cover=round(sum(arch.values()) / tot, 3))
    out["archetypes"][seg] = {"items": [{"archetype_id": str(random.randint(-2**63, 2**63 - 1)), "name_card_ids": list(pivots[a][:3]),
        "appearances": round(arch[a], 6), "usage": round(arch[a] / tot, 6), "usage_ci": ci(), "players": len(ap[a]), "decks_distinct": random.randint(2, 80),
        "core": [{"card_id": c, "share": f6()} for c in pivots[a][:6]], "flex": [{"card_id": c, "share": f6()} for c in pivots[a][:4]],
        "elixir_avg": f6() * 5, **wr_block()} for a in apub[:60]], "other": {"count": 0, "appearances": f6()}, "none": {"appearances": f6()}}
    # paires (M56)
    pairs = []
    for a in cw:
        if cw[a] < 200: continue
        comp = []
        for b in cw:
            if a == b: continue
            k = (a, b) if a < b else (b, a)
            if pw.get(k, 0) >= 30 and len(pp[k]) >= 5: comp.append((pw[k] / cw[a], b, pw[k]))
        comp.sort(key=lambda x: (-x[0], x[1]))
        pairs += [{"a": a, "b": b, "n_a": round(cw[a], 6), "n_ab": round(nab, 6), "p_b_given_a": round(p, 6), "p_ci": ci(), "lift": round(random.uniform(0.5, 4), 6)} for p, b, nab in comp[:5]]
    counts[seg]["pairs"] = len(pairs)
    out["pairs"][seg] = pairs
    out["win_conditions"][seg] = {f: {"appearances": f6(), "share": f6(), **wr_block()} for f in ("bulldozers", "beliers", "artificiers")} | {"partition": {k: f6() for k in ("only_bulldozers", "only_beliers", "only_artificiers", "multi", "none")}}
    out["global"][seg] = {k: f6() for k in ("battles", "sides_raw", "decks", "weight_removed_share", "players", "decks_distinct", "deck_diversity", "card_diversity", "top10_deck_share", "elixir_avg", "elixir_partial_share", "ref_wr", "ref_wr_in", "ref_wr_out", "unranked_share")}
ids = sorted({c for seg in out["cards"].values() for c in (e["card_id"] for e in seg)})
out["card_ref"] = [{"id": i, "name": cat.get(i, {}).get("name", "Card name xx"), "icon": cat.get(i, {}).get("iconUrls", {}).get("medium", "https://api-assets.clashroyale.com/cards/300/" + "x" * 43 + ".png"), "elixirCost": 4} for i in ids]
blob = json.dumps(out, separators=(",", ":"), ensure_ascii=False).encode()
import gzip
sizes = {k: len(json.dumps(v, separators=(",", ":")).encode()) for k, v in out.items()}
print(json.dumps({"t_replay_s": round(t_replay), "t_compute_s": round(time.time() - t1), "bytes": len(blob), "gzip": len(gzip.compress(blob)), "blocks": sizes, "counts": counts}, indent=1))
Path(sys.argv[3]).write_bytes(blob)
