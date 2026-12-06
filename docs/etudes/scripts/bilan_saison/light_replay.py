"""Rejeu léger en mémoire d'archives M16 (mesure L101). Usage : python -I light_replay.py DOSSIER OUT.json"""
import asyncio, json, resource, sys, time
from dataclasses import replace
from pathlib import Path
from tracker import analyze, config
from tracker.collect import load_archive, replay_fetch, _run_ranks
from tracker.normalize import classify_entry, normalize_battle

def rss_mb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

def main(folder, out_path, limit=None):
    files = sorted(Path(folder).glob("run-*.jsonl.gz"), key=lambda p: p.name.split("-")[2])
    if limit: files = files[:int(limit)]
    acc = {}
    t0 = time.time(); stats = {"archives": 0, "obs": 0, "missing_json": 0, "json_records": 0, "raw_bytes_gz": 0}
    per_archive = []
    for f in files:
        ta = time.time()
        run = load_archive(f)
        fetch = asyncio.run(replay_fetch(run))
        _, br = _run_ranks(fetch)
        run_id = run.run_id
        stats["archives"] += 1; stats["raw_bytes_gz"] += f.stat().st_size
        stats["json_records"] += sum(len(v) for v in run.battles.values())
        for tag, man in run.manifests.items():
            for bid in man.get("battle_ids") or []:
                stats["obs"] += 1
                srcs = run.battles.get(bid)
                if srcs:
                    rows = [normalize_battle(e, tag, br, run_id, ranks_normalized=True) for o, e in srcs if classify_entry(e) is None]
                    own = [r for r, (o, e) in zip(rows, srcs) if o == tag]
                    row = (own or rows)[0]
                    row = replace(row, battle_id=bid)
                elif bid in acc:
                    s = acc[bid]
                    row = replace(s, seen_by_a=tag == s.tag_a, seen_by_b=tag == s.tag_b,
                                  rank_a=br.get(s.tag_a), rank_b=br.get(s.tag_b))
                else:
                    stats["missing_json"] += 1; continue
                ex = acc.get(bid)
                if ex is None:
                    acc[bid] = row
                else:
                    acc[bid] = replace(ex, seen_by_a=ex.seen_by_a or row.seen_by_a, seen_by_b=ex.seen_by_b or row.seen_by_b,
                                       rank_a=ex.rank_a if ex.rank_a is not None else row.rank_a,
                                       rank_b=ex.rank_b if ex.rank_b is not None else row.rank_b)
        per_archive.append(time.time() - ta)
    t_read = time.time() - t0
    rss_after_read = rss_mb()
    start, end = analyze.season_bounds("2026-11")
    season = [b for b in acc.values() if start <= b.battle_time < end]
    t1 = time.time()
    counts = analyze.compute_daily(season)
    stats_rows, totals = analyze.daily_rows(counts, "", analyze.day_start(end.date()))
    t_compute = time.time() - t1
    # diversité / decks / joueurs sur la saison (non pondéré, côtés classés ≤ seuil)
    seg = {}
    for b in season:
        for s in analyze.sides_of(b):
            for bound in config.SEGMENT_BOUNDS:
                if analyze.in_segment(s.rank, bound):
                    d = seg.setdefault(bound, {"sides": 0, "players": set(), "decks": {}})
                    d["sides"] += 1; d["players"].add(s.tag)
                    k = s.deck; d["decks"][k] = d["decks"].get(k, set()); d["decks"][k].add(s.tag)
    div = {b: {"sides": d["sides"], "players": len(d["players"]), "decks_distinct": len(d["decks"]),
               "decks_ge5_players": sum(1 for v in d["decks"].values() if len(v) >= 5),
               "decks_ge10_players": sum(1 for v in d["decks"].values() if len(v) >= 10)} for b, d in seg.items()}
    res = {"stats": stats, "battles_total": len(acc), "battles_season": len(season),
           "t_read_s": round(t_read, 1), "t_compute_s": round(t_compute, 1), "rss_after_read_mb": round(rss_after_read),
           "rss_peak_mb": round(rss_mb()), "archive_s_median": sorted(per_archive)[len(per_archive)//2],
           "archive_s_max": max(per_archive),
           "first_battle": min(b.battle_time for b in acc.values()).isoformat(),
           "last_battle": max(b.battle_time for b in acc.values()).isoformat(),
           "battles_per_day": {d.isoformat(): n for d, n in sorted(counts.battles.items())},
           "totals": [{k: (str(v) if not isinstance(v, (int, str, bool, type(None))) else v) for k, v in r.items()} for r in totals],
           "diversity": div}
    Path(out_path).write_text(json.dumps(res, default=str))
    print(json.dumps({k: v for k, v in res.items() if k not in ("totals", "battles_per_day")}, default=str, indent=1))

if __name__ == "__main__":
    main(*sys.argv[1:])
