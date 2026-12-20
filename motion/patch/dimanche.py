"""Données des « Paris du Dimanche » (la Renarde) : chaque dimanche, 3 paris sur des decks pour la semaine suivante.

`python motion/patch/dimanche.py <dimanche AAAA-MM-JJ> [--enregistrer] > motion/patch/dimanche_<dimanche>.js` (chargé par dimanche.html)

Concept validé par l'humain le 2026-12-20 (doc « Concept : Les Paris du Dimanche ») :
- Semaine observée : du dimanche S−7 au samedi S−1 (jours UTC), Path of Legends, Top 1000 observé et ses adversaires, combats
  dédoublonnés, égalités exclues, sans franchir le début de saison (archive brute, comme motion/deck/jour.py).
- « Un deck » = un deck de référence et ses variantes à une carte près (≥ 7 cartes communes). Références : les decks exacts
  les plus joués de la semaine, pris dans l'ordre, en écartant ceux qui ont ≥ 7 cartes communes avec une référence déjà prise.
  Un côté de combat compte pour la première référence (la plus jouée) dont il est variante.
- Mesure du pari : part des decks (côtés de combat) qui jouent le deck ou une variante sur 7 jours. Taux de victoire : miroirs
  exclus (adversaire variante du même deck, M34).
- Pari 1 « ça va monter » : hors des 10 decks les plus joués, ≥ 300 parties et 30 joueurs, aucun joueur > 50 % des parties
  (D158), borne basse de Wilson (95 %) > 52 %, usage en hausse (3 derniers jours > 4 premiers) ; on prend la plus forte hausse.
  Seuil : au-dessus de son usage de la semaine.
- Pari 2 « ça va baisser » : parmi les 10 plus joués, taux de victoire < 50 % ; on prend le plus bas. Seuil : sous son usage.
- Pari 3 « audacieux » : un autre candidat du pari 1 (win condition principale différente des deux autres), le plus gagnant ;
  seuil : au-dessus de 1,5 fois son usage.
- Anti-redite : pas le même deck (≥ 7 cartes communes) ni la même win condition principale que le pari du même type de la
  semaine précédente (historique motion/patch/dimanche.json, complété par `--enregistrer`).
- Seuils arrondis au centième de point (ce qui est écrit sur le ticket est ce qui sera vérifié), sans marge.
"""
import datetime as dt, json, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("deck_jour", ROOT / "motion" / "deck" / "jour.py")
_dj = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_dj)   # motion/deck/jour.py (importe lui-même pionniers/jour.py)
sides, wilson, wincon, card, runs, season_start, LAG, NEAR = (_dj.sides, _dj.wilson, _dj.wincon, _dj.card, _dj.runs, _dj.season_start, _dj.LAG, _dj.NEAR)

HIST = ROOT / "motion" / "patch" / "dimanche.json"
N_REF, TOP = 60, 10
MIN_GAMES, MIN_PLAYERS, MAX_SHARE, MIN_LO = 300, 30, .5, .52
AUDACE = 1.5


def main(sunday, enregistrer=False):
    S_ = dt.date.fromisoformat(sunday)
    assert S_.weekday() == 6, f"{S_} n'est pas un dimanche"
    d0 = dt.datetime.combine(S_ - dt.timedelta(days=7), dt.time(0), dt.timezone.utc)
    d1 = dt.datetime.combine(S_, dt.time(0), dt.timezone.utc)
    start = season_start(S_ - dt.timedelta(days=1)); w0 = max(start, d0)
    S = sides(w0, d1, runs(w0 - LAG, d1 + LAG))
    days = sorted({s["day"] for s in S}); per_day = Counter(s["day"] for s in S)
    assert len(days) >= 5, f"semaine incomplète : {len(days)} jours"
    # ---- références et familles
    exact = Counter(s["ids"] for s in S if len(s["ids"]) == 8)
    refs = []
    for k, _ in exact.most_common():
        if all(len(k & r) < NEAR for r in refs): refs.append(k)
        if len(refs) >= N_REF: break
    fam = defaultdict(list)
    for s in S:
        r = next((r for r in refs if len(s["ids"] & r) >= NEAR), None)
        if r is not None: fam[r].append(s)
    total = len(S); half = days[:4], days[4:]
    decks = []
    for r, L in fam.items():
        nm = [s for s in L if len(s["opp"] & r) < NEAR]; w = sum(s["win"] for s in nm); lo, hi = wilson(w, len(nm)) if nm else (0, 1)
        pd = {d.isoformat(): round(sum(1 for s in L if s["day"] == d) / per_day[d], 5) for d in days}
        u_a = sum(sum(1 for s in L if s["day"] == d) for d in half[0]) / sum(per_day[d] for d in half[0])
        u_b = sum(sum(1 for s in L if s["day"] == d) for d in half[1]) / sum(per_day[d] for d in half[1])
        tags = Counter(s["tag"] for s in L)
        decks.append({"ids": r, "n": len(L), "usage": len(L) / total, "games": len(nm), "wins": w, "wr": w / len(nm) if nm else 0,
                      "lo": lo, "hi": hi, "players": len(tags), "share": max(tags.values()) / len(L), "per_day": pd,
                      "debut": u_a, "fin": u_b, "trend": u_b / u_a if u_a else 9, "wc": wincon(r)})
    decks.sort(key=lambda d: -d["n"])
    for i, d in enumerate(decks): d["rang"] = i + 1
    # ---- anti-redite (semaine précédente)
    hist = json.loads(HIST.read_text()) if HIST.exists() else {}
    prev = hist.get((S_ - dt.timedelta(days=7)).isoformat(), {})
    def redite(d, typ):
        p = prev.get(typ); return bool(p) and (len(d["ids"] & set(p["ids"])) >= NEAR or d["wc"] == p.get("wc"))
    ok1 = lambda d: (d["rang"] > TOP and d["games"] >= MIN_GAMES and d["players"] >= MIN_PLAYERS and d["share"] <= MAX_SHARE
                     and d["lo"] > MIN_LO and d["trend"] > 1)
    c1 = [d for d in decks if ok1(d)]
    p1 = next(d for d in sorted(c1, key=lambda d: -d["trend"]) if not redite(d, "monte"))
    c2 = [d for d in decks[:TOP] if d["wr"] < .5 and d["wc"] != p1["wc"]]
    p2 = next(d for d in sorted(c2, key=lambda d: d["wr"]) if not redite(d, "baisse"))
    c3 = [d for d in c1 if d is not p1 and d["wc"] not in (p1["wc"], p2["wc"])]
    p3 = next(d for d in sorted(c3, key=lambda d: -d["lo"]) if not redite(d, "audace"))
    img = ROOT / "motion" / "portrait" / "img"
    def sortie(d, typ, n):
        L = fam[d["ids"]]
        evo = Counter(i for s in L for i, e in s["evo"].items() if e == 1); hero = Counter(i for s in L for i, e in s["evo"].items() if e == 2)
        cards = sorted((card(i) for i in d["ids"]), key=lambda c: (c["elixir"], c["name"]))
        for c in cards:
            for k_, suf in ((evo, "-ev1"), (hero, "-hero")):
                if k_[c["id"]] >= .5 * sum(1 for s in L if c["id"] in s["ids"]) and c["key"] and (img / f"{c['key']}{suf}.png").exists(): c["img"] = c["key"] + suf
        if typ == "audace": seuil, sens = round(d["usage"] * AUDACE, 4), ">"
        else: seuil, sens = round(d["usage"], 4), ">" if typ == "monte" else "<"
        return {"n": n, "type": typ, "sens": sens, "seuil": seuil, "ids": sorted(d["ids"]), "cards": cards,
                "wincon": card(d["wc"]) if d["wc"] else None, "elixir_avg": round(sum(c["elixir"] for c in cards) / 8, 2),
                "rang": d["rang"], "usage": round(d["usage"], 5), "parties": d["n"], "games": d["games"], "wr": round(d["wr"], 4),
                "lo": round(d["lo"], 4), "hi": round(d["hi"], 4), "players": d["players"], "per_day": d["per_day"],
                "debut": round(d["debut"], 5), "fin": round(d["fin"], 5)}
    paris = [sortie(p1, "monte", 1), sortie(p2, "baisse", 2), sortie(p3, "audace", 3)]
    data = {"DIMANCHE": S_.isoformat(), "SEMAINE": {"from": w0.date().isoformat(), "to": (d1 - dt.timedelta(days=1)).date().isoformat(), "days": len(days)},
            "VERIF": {"from": S_.isoformat(), "to": (S_ + dt.timedelta(days=6)).isoformat(), "le": (S_ + dt.timedelta(days=7)).isoformat()},
            "TOTAL": total, "DECKS_SUIVIS": len(decks), "TOP10": [{"rang": d["rang"], "usage": round(d["usage"], 4), "wr": round(d["wr"], 4), "wc": d["wc"]} for d in decks[:TOP]],
            "CANDIDATS": {"monte": len(c1), "baisse": len(c2)},
            "REGLES": {"min_games": MIN_GAMES, "min_players": MIN_PLAYERS, "max_share": MAX_SHARE, "min_lo": MIN_LO, "top": TOP, "audace": AUDACE, "near": NEAR},
            "PARIS": paris}
    data["CARDS"] = [c for p in paris for c in p["cards"]]
    print("window.DIMANCHE = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")
    if enregistrer:
        hist[S_.isoformat()] = {p["type"]: {"ids": p["ids"], "wc": p["wincon"]["id"] if p["wincon"] else None, "sens": p["sens"], "seuil": p["seuil"]} for p in paris}
        HIST.write_text(json.dumps(dict(sorted(hist.items())), indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], "--enregistrer" in sys.argv[2:])
