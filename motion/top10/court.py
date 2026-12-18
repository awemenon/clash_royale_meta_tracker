"""Données du Top 10 du jour, format court (accroche, places 10→6 en une scène, séries ; essai du 14/12 adopté, D165).

`python motion/top10/court.py 2026-12-13 > motion/top10/jour_2026-12-13.js` (chargé par court.html)

Mêmes données que jour.py (fonction main, sortie reprise telle quelle), plus, par carte du Top 10 :
- `serie.top10` : nombre de jours valides consécutifs (jour compris) où la carte est dans le Top 10 ;
- `serie.rang`  : nombre de jours valides consécutifs (jour compris) où elle occupe exactement ce rang ;
- `serie.debut` : vrai si la série remonte au premier jour valide de la saison (elle ne peut pas être plus longue).
`HAUSSE` : la plus forte hausse d'usage (en points) hors marge (Wilson 95 %) parmi les cartes jouées HORS du Top 10
(le Top 10 a déjà ses scènes) ; null si aucune.
`NIVEAUX` : usage du n°1 du Top 1000 dans les segments Top 100, Top 500 et Top 1000 (même fenêtre 1 jour ; segments
emboîtés : le Top 100 fait partie du Top 500, qui fait partie du Top 1000), avec le nombre de decks pondéré et le
verdict Top 100 contre Top 1000 (Wilson 95 %, chaque segment à son propre n) ; null si un segment n'affiche pas l'usage.
On remonte jour par jour tant que le snapshot existe et est certifié, valide, complet et de la même saison : une série
arrêtée par un jour invalide est donc une borne basse (« au moins »), jamais une valeur gonflée.
"""
import contextlib, datetime as dt, io, json, math, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jour  # noqa: E402

SNAP = jour.ROOT / "data" / "snapshots"


def ok(s, season):
    return s["certified"] and s["day_valid"] and not s["partial_day"] and s["season_id"] == season


def series(day, ids):
    season = jour.load(day)["season_id"]
    res = {cid: {"top10": 0, "rang": 0, "debut": False} for cid in ids}
    alive_t, alive_r, rang0 = set(ids), set(ids), {}
    d, oldest = dt.date.fromisoformat(day), None
    while alive_t or alive_r:
        f = SNAP / f"{d.isoformat()}.json"
        if not f.exists():
            break
        s = json.loads(f.read_text())
        if not ok(s, season):
            break
        _, rk, _ = jour.ranked(s)
        for cid in list(alive_t):
            if cid in rk and rk[cid][0] <= 10: res[cid]["top10"] += 1
            else: alive_t.discard(cid)
        for cid in list(alive_r):
            r = rk.get(cid, (None,))[0]
            if rang0.setdefault(cid, r) == r: res[cid]["rang"] += 1
            else: alive_r.discard(cid)
        oldest = d; d -= dt.timedelta(days=1)
    # premier jour valide de la saison : aucun jour valide de la même saison avant `oldest`
    first = True; e = oldest - dt.timedelta(days=1)
    while True:
        f = SNAP / f"{e.isoformat()}.json"
        if not f.exists(): break
        s = json.loads(f.read_text())
        if s["season_id"] != season: break
        if ok(s, season): first = False; break
        e -= dt.timedelta(days=1)
    for cid in ids:  # la série touche le premier jour valide de la saison
        res[cid]["debut"] = first
    return res, first, oldest.isoformat()


def wilson(p, n, z=1.96):
    """Même formule que la page (journal.html, verdicts) : n = nombre de decks pondéré du jour."""
    d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(max(0, p * (1 - p)) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def hausse(day, prev):
    """Plus forte hausse d'usage (en points) parmi les cartes jouées hors Top 10, seulement hors marge (Wilson 95 %)."""
    s, sp = jour.load(day), jour.load(prev)
    w, rk, _ = jour.ranked(s); wp, rkp, _ = jour.ranked(sp)
    n, n_p = w["totals"]["decks"], wp["totals"]["decks"]
    out = []
    for cid, (r, c) in rk.items():
        if r <= 10 or cid not in rkp: continue
        rp, cp = rkp[cid]
        if wilson(c["usage"], n)[0] <= wilson(cp["usage"], n_p)[1]: continue
        m = jour.META.get(str(cid), {}); api = s["cards"][str(cid)]
        out.append({"id": cid, "key": m.get("key") or jour.slug(api["name"]), "name": m.get("fr") or api["name"],
                    "name_fr": bool(m.get("fr")), "elixir": api["elixirCost"], "rarity": api["rarity"],
                    "type": m.get("type", "troop"), "rank": r, "prev_rank": rp,
                    "usage": round(c["usage"], 6), "prev_usage": round(cp["usage"], 6)})
    out.sort(key=lambda x: x["prev_usage"] - x["usage"])
    return out[0] if out else None


def niveaux(day, cid):
    s = jour.load(day); out = {}
    for seg in ("100", "500", "1000"):
        w = s["segments"][seg]["windows"]["1"]; c = {x["card_id"]: x for x in w["cards"]}.get(cid)
        if not c or c["display"]["usage"] != "shown": return None
        out[seg] = {"usage": round(c["usage"], 6), "decks": round(w["totals"]["decks"], 1),
                    "rank": sorted(w["cards"], key=lambda x: -x["usage"]).index(c) + 1}
    a, b = out["100"], out["1000"]
    lo100, hi100 = wilson(a["usage"], a["decks"]); lo, hi = wilson(b["usage"], b["decks"])
    out["verdict_100"] = "up" if lo100 > hi else "down" if hi100 < lo else "flat"
    return out


def main(day):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        jour.main(day)
    data = json.loads(buf.getvalue().split("=", 1)[1].rstrip().rstrip(";"))
    ser, first, oldest = series(day, [c["id"] for c in data["CARDS"]])
    days = (dt.date.fromisoformat(day) - dt.date.fromisoformat(oldest)).days + 1
    for c in data["CARDS"]:
        s = ser[c["id"]]
        c["serie"] = {"top10": s["top10"], "rang": s["rang"],
                      "debut_top10": first and s["top10"] == days, "debut_rang": first and s["rang"] == days}
    # ancien n°1 détrôné (D167) : nombre de jours valides d'affilée en tête jusqu'à la veille
    for c in data["CARDS"]:
        if c.get("prev") and c["prev"].get("rank") == 1 and c["rank"] != 1:
            sp, firstp, oldp = series(data["PREV"], [c["id"]])
            dp = (dt.date.fromisoformat(data["PREV"]) - dt.date.fromisoformat(oldp)).days + 1
            c["regne"] = {"jours": sp[c["id"]]["rang"], "debut": firstp and sp[c["id"]]["rang"] == dp}
    data["HAUSSE"] = hausse(day, data["PREV"])
    data["NIVEAUX"] = niveaux(day, data["CARDS"][0]["id"])
    data["FORMAT"] = "court"
    print("window.JOUR = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")


if __name__ == "__main__":
    main(sys.argv[1])
