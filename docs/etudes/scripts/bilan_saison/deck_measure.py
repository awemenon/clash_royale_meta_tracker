import json, sys, pickle, time
sys.path.insert(0, sys.argv[3])
from light_replay import *  # noqa
from tracker.collect import load_archive, replay_fetch, _run_ranks
from tracker.normalize import classify_entry, normalize_battle
from dataclasses import replace
import asyncio
from pathlib import Path
from collections import defaultdict
from itertools import combinations
from tracker import analyze, config
import light_replay as L

def run(folder):
    # réutilise la boucle de light_replay en capturant acc
    import types
    files = sorted(Path(folder).glob("run-*.jsonl.gz"), key=lambda p: p.name.split("-")[2])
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
    return list(acc.values())

battles = run(sys.argv[1])
# poids M30 comme analyze
sides = [s for b in battles if b.battle_type in config.CARD_STATS_BATTLE_TYPES for s in analyze.sides_of(b) if analyze.is_ranked(s.rank)]
n = defaultdict(int)
for s in sides: n[(s.tag, s.battle_time.date())] += 1
out = {}
for bound in config.SEGMENT_BOUNDS:
    deck_w = defaultdict(float); deck_p = defaultdict(set); deck_games = defaultdict(float); pair_w = defaultdict(float)
    for s in sides:
        if not analyze.in_segment(s.rank, bound): continue
        w = min(1.0, config.PER_PLAYER_DAILY_CAP / n[(s.tag, s.battle_time.date())])
        deck_w[s.deck] += w; deck_p[s.deck].add(s.tag)
        if s.outcome != 0 and s.deck != s.opp_deck: deck_games[s.deck] += w
        for p in combinations(s.deck, 2): pair_w[p] += w
    tot = sum(deck_w.values())
    pub = [d for d in deck_w if len(deck_p[d]) >= 5]
    out[bound] = {"decks_w": round(tot), "distinct": len(deck_w),
        "pub_ge5p": len(pub), "pub_ge5p_ge100g": sum(1 for d in pub if deck_games[d] >= 100),
        "pub_ge5p_ge400g": sum(1 for d in pub if deck_games[d] >= 400),
        "share_pub_ge5p": round(sum(deck_w[d] for d in pub) / tot, 3),
        "pairs_ge100": sum(1 for v in pair_w.values() if v >= 100), "pairs_all": len(pair_w),
        "pairs_ge400": sum(1 for v in pair_w.values() if v >= 400),
        "top1_share": round(max(deck_w.values()) / tot, 4),
        "hhi_eff_decks": round(1 / sum((v / tot) ** 2 for v in deck_w.values()), 1)}
print(json.dumps(out, indent=1))
