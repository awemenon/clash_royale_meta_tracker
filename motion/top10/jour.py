"""Données du Top 10 quotidien en plateau (« Le Top 10 du jour », présenté par la Biche).

`python motion/top10/jour.py 2026-11-28 > motion/top10/jour_2026-11-28.js` (chargé par journal.html)

Mêmes règles que les vidéos portrait (motion/portrait/index_*.html, T57f) :
- snapshots data/snapshots/<jour>.json et <veille>.json, segment Top 1000, fenêtre 1 jour, tri par usage ;
- par carte : usage, winrate, games_wr, appearances, evo_share, hero_share ; `prev` = mêmes champs la veille
  (rang de la veille, même hors Top 10) ;
- BATTLES / SIDES = calibration.days[jour] ; REF_WR = reference.ref_wr ; N_DECKS = totals.decks ;
- les verdicts (hausse / baisse hors marge, Wilson 95 %) sont calculés dans la page avec la même formule.
Noms français et type de carte : motion/cartes.json (nom anglais de l'API à défaut).

`--fin-de-saison` (D151, sur demande de l'humain) : jour du changement de saison, invalide (journée partielle). On prend
alors la tranche 00:00–08:00 UTC du jour, la fin de la saison précédente (« rush final »), lue dans
data/site/series-<saison précédente>.json (lignes `day` = ce jour, segment 1000), comparée au snapshot complet de la veille.
Nombre de parties inconnu sur la tranche : BATTLES = null ; SIDES = sides_raw de la tranche. PARTIAL décrit la tranche.

`--premier` (D153, sur demande de l'humain) : première journée valide d'une saison, quand la veille (même saison) est
invalide et sans données Top 1000. Pas de comparaison : FIRST = true, PREV = null, `prev` = null par carte, OUT_OF_TOP vide.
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


def fin_de_saison(day, sp):
    """Tranche 00:00–08:00 du jour de changement de saison, lue dans la série de la saison qui finit (= saison de la veille)."""
    season = sp["season_id"]; se = json.loads((ROOT / "data" / "site" / f"series-{season}.json").read_text())
    tot = [t for t in se["totals"] if t["day"] == day and t["segment"] == 1000]
    assert len(tot) == 1 and tot[0]["season_id"] == season, f"pas de tranche de fin de saison {season} pour le {day}"
    tot = tot[0]
    rows = [c for c in se["cards"] if c["day"] == day and c["segment"] == 1000 and c["display"]["usage"] == "shown"]
    assert len(rows) >= 10, "moins de 10 cartes affichables sur la tranche"
    cards = sorted(rows, key=lambda c: -c["usage"])
    w = {"reference": {"ref_wr": tot["reference"]["ref_wr"]}, "totals": {"decks": tot["decks"]}}
    part = {"season": season, "hours": tot["hours"], "from": "00:00", "to": f"{tot['hours']:02d}:00",
            "decks_raw": tot["sides_raw"], "reasons": next(d["reasons"] for d in se["days"] if d["day"] == day)}
    return w, {c["card_id"]: (i + 1, c) for i, c in enumerate(cards)}, cards, tot, part


def main(day, fin=False, premier=False):
    prev = (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
    s, sp = load(day), load(prev)
    part = None
    if premier:
        return main_premier(day, s, sp)
    if fin:
        assert s["partial_day"] and s["season_id"] != sp["season_id"], "--fin-de-saison : seulement le jour du changement de saison"
        w, rk, cards, tot, part = fin_de_saison(day, sp)
        catalog = {c["id"]: c for c in json.loads((ROOT / "data" / "cards" / "catalog.json").read_text())["items"]}
        s = {"cards": {str(k): v for k, v in catalog.items()}}
    else:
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
    calp = sp["calibration"]["days"][prev]
    if part: battles, sides = None, part["decks_raw"]
    else: cal = s["calibration"]["days"][day]; battles, sides = cal["battles"], cal["segments"]["1000"]["sides_raw"]
    data = {"DAY": day, "PREV": prev, "CI_Z": 1.96, "PARTIAL": part,
            "BATTLES": battles, "SIDES": sides,
            "PREV_BATTLES": calp["battles"], "PREV_SIDES": calp["segments"]["1000"]["sides_raw"],
            "REF_WR": w["reference"]["ref_wr"], "N_DECKS": w["totals"]["decks"],
            "PREV_REF_WR": wp["reference"]["ref_wr"], "PREV_N_DECKS": wp["totals"]["decks"],
            "CARDS": out, "OUT_OF_TOP": out_of_top}
    print("window.JOUR = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")


def main_premier(day, s, sp):
    """Premier classement de la saison (D153) : la veille, de la même saison, est invalide et n'a aucune carte."""
    assert s["certified"] and s["day_valid"] and not s["partial_day"], "journée non certifiée"
    assert sp["season_id"] == s["season_id"] and not sp["day_valid"] and not sp["segments"]["1000"]["windows"]["1"]["cards"], \
        "--premier : seulement si la veille, de la même saison, est invalide et sans données Top 1000"
    w, rk, cards = ranked(s)
    out = []
    for i, c in enumerate(cards[:10]):
        cid = c["card_id"]; m = META.get(str(cid), {}); api = s["cards"][str(cid)]
        out.append({"rank": i + 1, "id": cid, "key": m.get("key") or slug(api["name"]),
                    "name": m.get("fr") or api["name"], "name_fr": bool(m.get("fr")),
                    "elixir": api["elixirCost"], "rarity": api["rarity"], "type": m.get("type", "troop"),
                    **fields(c), "prev": None})
    cal = s["calibration"]["days"][day]
    data = {"DAY": day, "PREV": None, "FIRST": True, "SEASON": s["season_id"], "CI_Z": 1.96, "PARTIAL": None,
            "BATTLES": cal["battles"], "SIDES": cal["segments"]["1000"]["sides_raw"],
            "PREV_BATTLES": None, "PREV_SIDES": None, "REF_WR": w["reference"]["ref_wr"], "N_DECKS": w["totals"]["decks"],
            "PREV_REF_WR": None, "PREV_N_DECKS": None, "CARDS": out, "OUT_OF_TOP": []}
    print("window.JOUR = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")


if __name__ == "__main__":
    main(sys.argv[1], "--fin-de-saison" in sys.argv[2:], "--premier" in sys.argv[2:])
