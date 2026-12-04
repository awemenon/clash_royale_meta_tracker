"""Données du Top 10 quotidien en plateau (« Le Top 10 du jour », présenté par la Biche).

`python motion/top10/jour.py 2026-11-28 > motion/top10/jour_2026-11-28.js` (chargé par journal.html)

Mêmes règles que les vidéos portrait (motion/portrait/index_*.html, T57f) :
- snapshots data/snapshots/<jour>.json et <veille>.json, segment Top 1000, fenêtre 1 jour, tri par usage ;
- par carte : usage, winrate, games_wr, appearances, evo_share, hero_share ; `prev` = mêmes champs la veille
  (rang de la veille, même hors Top 10) ;
- BATTLES / SIDES = calibration.days[jour] ; REF_WR = reference.ref_wr ; N_DECKS = totals.decks ;
- les verdicts (hausse / baisse hors marge, Wilson 95 %) sont calculés dans la page avec la même formule.
Noms français et type de carte : motion/cartes.json (nom anglais de l'API à défaut).
"""
import datetime as dt, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
META = json.loads((ROOT / "motion" / "cartes.json").read_text())


def load(day):
    return json.loads((ROOT / "data" / "snapshots" / f"{day}.json").read_text())


def slug(name):
    return "".join(ch if ch.isalnum() else "-" for ch in name.lower().replace(".", "")).strip("-")


def ranked(s):
    w = s["segments"]["1000"]["windows"]["1"]
    cards = sorted(w["cards"], key=lambda c: -c["usage"])
    return w, {c["card_id"]: (i + 1, c) for i, c in enumerate(cards)}, cards


def fields(c):
    return {"usage": round(c["usage"], 6), "wr": round(c["winrate"], 6), "games": round(c["games_wr"], 6),
            "app": round(c["appearances"], 6), "evo": round(c["evo_share"], 6), "hero": round(c["hero_share"], 6)}


def main(day):
    prev = (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
    s, sp = load(day), load(prev)
    assert s["certified"] and s["day_valid"] and not s["partial_day"], "journée non certifiée"
    w, rk, cards = ranked(s)
    wp, rkp, _ = ranked(sp)
    out = []
    for i, c in enumerate(cards[:10]):
        cid = c["card_id"]; m = META.get(str(cid), {}); api = s["cards"][str(cid)]
        pr, pc = rkp[cid]
        out.append({"rank": i + 1, "id": cid, "key": m.get("key") or slug(api["name"]),
                    "name": m.get("fr") or api["name"], "name_fr": bool(m.get("fr")),
                    "elixir": api["elixirCost"], "rarity": api["rarity"], "type": m.get("type", "troop"),
                    **fields(c), "prev": {"rank": pr, **fields(pc)}})
    top = {r["id"] for r in out}
    out_of_top = [{"name": (META.get(str(cid), {}).get("fr") or sp["cards"][str(cid)]["name"]), "rank": rk[cid][0],
                   "key": META.get(str(cid), {}).get("key") or slug(sp["cards"][str(cid)]["name"]),
                   "prev_rank": r, "usage": round(rk[cid][1]["usage"], 6)}
                  for cid, (r, _) in sorted(rkp.items(), key=lambda x: x[1][0]) if r <= 10 and cid not in top]
    cal, calp = s["calibration"]["days"][day], sp["calibration"]["days"][prev]
    data = {"DAY": day, "PREV": prev, "CI_Z": 1.96,
            "BATTLES": cal["battles"], "SIDES": cal["segments"]["1000"]["sides_raw"],
            "PREV_BATTLES": calp["battles"], "PREV_SIDES": calp["segments"]["1000"]["sides_raw"],
            "REF_WR": w["reference"]["ref_wr"], "N_DECKS": w["totals"]["decks"],
            "PREV_REF_WR": wp["reference"]["ref_wr"], "PREV_N_DECKS": wp["totals"]["decks"],
            "CARDS": out, "OUT_OF_TOP": out_of_top}
    print("window.JOUR = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")


if __name__ == "__main__":
    main(sys.argv[1])
