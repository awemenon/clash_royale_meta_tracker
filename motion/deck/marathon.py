#!/usr/bin/env python3
"""« La Compo du jour – spécial marathon » (D159) : la journée d'un compte du Top 1000 qui a enchaîné les parties.

Usage : python3 motion/deck/marathon.py <AAAA-MM-JJ> --pseudo "<pseudo du jeu>" > motion/deck/marathon_<date>.js

- Combats `pathOfLegend` du jour J (UTC) dédoublonnés par `battle_id` (mêmes archives que motion/deck/jour.py).
- Les parties sont celles que l'on voit passer dans les historiques relevés : c'est un MINIMUM (« au moins »).
- Heures affichées en heure de Paris. Le rang est le rang mondial indiqué dans chaque combat.
- Aucun tag n'est publié (D153) ; seul le pseudo du jeu, ton neutre ou positif. Rien sur la façon de jouer (ni triche,
  ni robot : les données ne permettent pas de le dire).
"""
import argparse, datetime as dt, gzip, json, importlib.util
from collections import Counter, defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sp = importlib.util.spec_from_file_location("deckjour", HERE / "jour.py"); J = importlib.util.module_from_spec(sp); sp.loader.exec_module(J)
PARIS = ZoneInfo("Europe/Paris")
MARATHON = 150          # parties dans la journée pour compter parmi les « marathoniens »


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("day"); ap.add_argument("--pseudo", required=True); a = ap.parse_args()
    day = dt.date.fromisoformat(a.day)
    t0 = dt.datetime.combine(day, dt.time(0), dt.timezone.utc); t1 = t0 + dt.timedelta(days=1)
    seen, per = set(), defaultdict(list)
    for f in J.runs(t0 - J.LAG, t1 + J.LAG):
        with gzip.open(f, "rt") as fh:
            for l in fh:
                o = json.loads(l)
                if o["kind"] != "battle" or o["battle_id"] in seen: continue
                b = o["body"]
                if b.get("type") != "pathOfLegend": continue
                t = dt.datetime.strptime(b["battleTime"], "%Y%m%dT%H%M%S.%fZ").replace(tzinfo=dt.timezone.utc)
                if not t0 <= t < t1: continue
                seen.add(o["battle_id"]); x, y = b["team"][0], b["opponent"][0]
                for s, v in ((x, y), (y, x)):
                    per[s["tag"]].append({"t": t, "win": s["crowns"] > v["crowns"], "draw": s["crowns"] == v["crowns"],
                                          "rank": s.get("globalRank"), "name": s["name"],
                                          "ids": frozenset(c["id"] for c in s["cards"]),
                                          "evo": {c["id"]: c.get("evolutionLevel") for c in s["cards"]}})
    tags = [t for t, L in per.items() if any(x["name"] == a.pseudo for x in L)]
    assert len(tags) == 1, f"{len(tags)} comptes nommés {a.pseudo!r}"
    L = sorted(per[tags[0]], key=lambda x: x["t"])
    paris = lambda t: t.astimezone(PARIS)
    hm = lambda t: paris(t).strftime("%H:%M")
    gaps = [(b["t"] - x["t"]).total_seconds() / 60 for x, b in zip(L, L[1:])]
    # parties par heure (heure de Paris), de la première à la dernière heure jouée
    h0 = paris(L[0]["t"]).replace(minute=0, second=0, microsecond=0)
    nh = int((paris(L[-1]["t"]) - h0).total_seconds() // 3600) + 1
    hours = [[(h0 + dt.timedelta(hours=i)).hour, 0] for i in range(nh)]
    for x in L: hours[int((paris(x["t"]) - h0).total_seconds() // 3600)][1] += 1
    # rang au fil de la journée (en heures depuis la première partie)
    ranks = [[round((x["t"] - L[0]["t"]).total_seconds() / 3600, 2), x["rank"]] for x in L if x["rank"]]
    best = min(ranks, key=lambda r: (r[1], r[0]))
    best_t = next(x["t"] for x in L if x["rank"] == best[1])
    # decks
    D = Counter(x["ids"] for x in L)
    decks = []
    for k, n in D.most_common(2):
        G = [x for x in L if x["ids"] == k]
        evo = Counter(i for x in G for i, e in x["evo"].items() if e == 1); hero = Counter(i for x in G for i, e in x["evo"].items() if e == 2)
        cards = []
        for cid in k:
            c = J.card(cid, evo_share=round(evo[cid] / n, 3), hero_share=round(hero[cid] / n, 3))
            for suf, sh in (("-ev1", c["evo_share"]), ("-hero", c["hero_share"])):
                if sh >= .5 and c["key"] and (J.ROOT / "motion" / "portrait" / "img" / f"{c['key']}{suf}.png").exists(): c["img"] = c["key"] + suf
            cards.append(c)
        cards.sort(key=lambda c: (c["elixir"] or 0, c["name"]))   # Miroir : coût variable (None)
        decks.append({"cards": cards, "games": n, "wins": sum(x["win"] for x in G), "losses": sum(not x["win"] and not x["draw"] for x in G),
                      "elixir_avg": round(sum(c["elixir"] or 0 for c in cards) / 8, 1), "wincon": J.card(J.wincon(k)) if J.wincon(k) else None})
    decks.sort(key=lambda d: (-d["wins"] + d["losses"], -d["games"]))   # le deck qui lui a le plus rapporté d'abord
    # par tranches de la journée (fatigue ?)
    nd = [x for x in L if not x["draw"]]; q = len(nd) // 5
    blocks = [{"from": hm(B[0]["t"]), "to": hm(B[-1]["t"]), "games": len(B), "wins": sum(x["win"] for x in B)}
              for B in (nd[i * q:(i + 1) * q] if i < 4 else nd[4 * q:] for i in range(5))]
    streak = cur = 0
    for x in nd: cur = cur + 1 if x["win"] else 0; streak = max(streak, cur)
    # les autres marathoniens du Top 1000 ce jour-là
    mar = []
    for t, M in per.items():
        if len(M) < MARATHON or not any(x["rank"] and x["rank"] <= 1000 for x in M): continue
        M = sorted(M, key=lambda x: x["t"]); r = [x["rank"] for x in M if x["rank"]]
        mar.append({"name": M[-1]["name"], "games": len(M), "best_rank": min(r), "me": t == tags[0],
                    "span_h": round((M[-1]["t"] - M[0]["t"]).total_seconds() / 3600, 1)})
    mar.sort(key=lambda m: -m["games"])
    pos = next(i for i, m in enumerate(mar) if m["me"]) + 1
    top = [m for m in mar if J.affichable(m["name"])][:3]
    out = {"DAY": a.day, "NAME": L[-1]["name"], "GAMES": len(L), "WINS": sum(x["win"] for x in L),
           "LOSSES": sum(not x["win"] and not x["draw"] for x in L), "DRAWS": sum(x["draw"] for x in L),
           "FIRST": hm(L[0]["t"]), "LAST": hm(L[-1]["t"]), "SPAN_H": round((L[-1]["t"] - L[0]["t"]).total_seconds() / 3600, 1),
           "MEDIAN_GAP_MIN": round(sorted(gaps)[len(gaps) // 2], 1), "MAX_PAUSE_MIN": round(max(gaps)),
           "HOURS": hours, "RANKS": ranks, "RANK_START": ranks[0][1], "RANK_BEST": best[1], "BEST_AT": hm(best_t),
           "RANK_END": ranks[-1][1], "DECKS": decks, "BLOCKS": blocks, "STREAK": streak,
           "OTHERS": {"count": len(mar), "record": mar[0]["games"], "position": pos, "top": top, "min_games": MARATHON},
           "CARDS": [c for d in decks for c in d["cards"]], "TZ": "heure de Paris"}
    print("window.MARATHON = " + json.dumps(out, ensure_ascii=False, default=str) + ";")


if __name__ == "__main__":
    main()
