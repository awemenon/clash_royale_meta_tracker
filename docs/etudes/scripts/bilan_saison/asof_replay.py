"""Rejeu « à l'instant de gel » : une observation du jour d n'est prise que si son passage a démarré avant gel(d)."""
import asyncio, json, sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone, time as dtime
from decimal import Decimal
from pathlib import Path
from tracker import analyze
from tracker.collect import load_archive, replay_fetch, _run_ranks
from tracker.normalize import classify_entry, normalize_battle
BASCULE = datetime(2026, 11, 19, 22, 4, 37, tzinfo=timezone.utc)
def freeze(d):
    return max(datetime.combine(d + timedelta(days=3), dtime(3, 50), tzinfo=timezone.utc), BASCULE)
files = sorted(Path(sys.argv[1]).glob("run-*.jsonl.gz"), key=lambda p: p.name.split("-")[2])
acc = {}
for f in files:
    r = load_archive(f); fetch = asyncio.run(replay_fetch(r)); _, br = _run_ranks(fetch); t = r.started_at
    for tag, man in r.manifests.items():
        for bid in man.get("battle_ids") or []:
            srcs = r.battles.get(bid)
            if srcs:
                rows = [normalize_battle(e, tag, br, r.run_id, ranks_normalized=True) for o, e in srcs if classify_entry(e) is None]
                row = replace(rows[0], battle_id=bid)
            elif bid in acc:
                s = acc[bid]; row = replace(s, rank_a=br.get(s.tag_a), rank_b=br.get(s.tag_b))
            else: continue
            if t >= freeze(row.battle_time.date()): continue
            ex = acc.get(bid)
            acc[bid] = row if ex is None else replace(ex, rank_a=ex.rank_a if ex.rank_a is not None else row.rank_a,
                                                      rank_b=ex.rank_b if ex.rank_b is not None else row.rank_b)
counts = analyze.compute_daily(acc.values())
_, totals = analyze.daily_rows(counts, "", datetime.now(timezone.utc))
s = json.load(open(sys.argv[2]))
m = {(str(t["day"]), t["segment"]): t for t in totals if t["season_id"] == "2026-11"}
exact = 0; diffs = []
for p in s["totals"]:
    k = (p["day"], p["segment"])
    if p["day"] >= "2026-12-03": continue
    mm = m.get(k)
    sr = int(mm["sides_raw"]) if mm else 0; dk = float(Decimal(mm["decks"])) if mm else 0.0
    if sr == p["sides_raw"] and abs(dk - p["decks"]) < 1e-6: exact += 1
    else: diffs.append((k, sr - p["sides_raw"], round(dk - p["decks"], 3), p["decks"]))
print("exact", exact, "diff", len(diffs)); [print(x) for x in diffs]
