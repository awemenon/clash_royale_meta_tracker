"""Données du « Diagnostic du Dr Moustache » (la Chatte, D130) : 3 nerfs au bloc, 2 buffs au cabinet.

`python motion/docteur/diagnostic.py <AAAA-MM-JJ> > motion/docteur/diagnostic_<AAAA-MM-JJ>.js`

Snapshot du jour donné (Top 1000). Aucune statistique calculée ici (P2) : on lit les valeurs du snapshot.
- Candidats (règle fixe, P3) : écart de victoires à l'attendu (wr_rel) hors marge à 95 % du même côté sur la fenêtre
  « saison » **et** sur 7 jours ; un nerf doit en plus être joué dans au moins 5 % des decks.
- Choix éditorial : `ordonnances/<date>.json` (cartes retenues, levier, valeur, motif). Le script refuse une carte qui
  n'est pas candidate du bon côté.
- Antécédents : `historique.json` (patchs passés, sourcés à la main).
- Moniteur : wr_rel de la fenêtre « 1 jour » des 14 derniers snapshots valides (points absents si jour non valide ou
  victoires non publiées).
"""
import json, sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
META = json.loads((ROOT / "motion" / "cartes.json").read_text())
NERF_MIN_USAGE = .05


def snap(day):
    f = ROOT / "data" / "snapshots" / f"{day}.json"
    return json.loads(f.read_text()) if f.exists() else None


def main(day):
    s = snap(day)
    if not s: sys.exit(f"snapshot absent : {day}")
    seg = s["segments"]["1000"]["windows"]
    S = {c["card_id"]: c for c in seg["season"]["cards"]}; W7 = {c["card_id"]: c for c in seg["7"]["cards"]}
    rank = {c["card_id"]: i + 1 for i, c in enumerate(sorted(seg["season"]["cards"], key=lambda c: -c["usage"]))}
    ok = lambda c: c and c["display"]["winrate"] == "shown"
    cand = {"nerfs": [], "buffs": []}
    for cid, c in S.items():
        w = W7.get(cid)
        if not (ok(c) and ok(w)): continue
        if c["wr_rel_ci"][0] > 0 and w["wr_rel_ci"][0] > 0 and c["usage"] >= NERF_MIN_USAGE: cand["nerfs"].append(cid)
        if c["wr_rel_ci"][1] < 0 and w["wr_rel_ci"][1] < 0: cand["buffs"].append(cid)
    ordo = json.loads((HERE / "ordonnances" / f"{day}.json").read_text())
    hist = json.loads((HERE / "historique.json").read_text())["cartes"]
    days = [(date.fromisoformat(day) - timedelta(days=k)).isoformat() for k in range(13, -1, -1)]
    series = {}
    for d in days:
        x = snap(d)
        if not x or not x.get("day_valid", True): series[d] = None; continue
        series[d] = {c["card_id"]: c for c in x["segments"]["1000"]["windows"]["1"]["cards"]}

    def patient(e, kind):
        cid = e["id"]
        if cid not in cand[kind]:
            sys.exit(f"ERREUR {cid} n'est pas candidat aux {kind} (règle : hors marge saison et 7 jours)")
        c, w, m, api = S[cid], W7[cid], META.get(str(cid), {}), s["cards"][str(cid)]
        ecg = []
        for d in days:
            x = series[d] and series[d].get(cid)
            ecg.append(round(x["wr_rel"], 5) if x and x["display"]["winrate"] == "shown" and x["wr_rel"] is not None else None)
        key = m.get("key")
        if e.get("variante") == "héros" and (ROOT / "motion" / "portrait" / "img" / f"{key}-hero.png").exists(): key += "-hero"
        return {"id": cid, "key": key, "name": m.get("fr") or api["name"], "name_fr": bool(m.get("fr")),
                "rarity": api["rarity"], "elixir": api["elixirCost"], "variante": e.get("variante"),
                "levier": e["levier"], "valeur": e["valeur"], "motif": e["motif"],
                "usage": round(c["usage"], 5), "rank": rank[cid], "winrate": round(c["winrate"], 5),
                "rel": round(c["wr_rel"], 5), "rel_ci": [round(v, 5) for v in c["wr_rel_ci"]],
                "rel7": round(w["wr_rel"], 5), "rel7_ci": [round(v, 5) for v in w["wr_rel_ci"]],
                "hero": round(c["hero_share"], 4), "evo": round(c["evo_share"], 4),
                "ecg": ecg, "antecedents": hist.get(str(cid), [])}

    data = {"DAY": day, "SEASON": s["season_id"], "WINDOW": seg["season"]["window"], "DECKS": seg["season"]["totals"]["decks"],
            "ECG_DAYS": days, "NERFS": [patient(e, "nerfs") for e in ordo["nerfs"]],
            "BUFFS": [patient(e, "buffs") for e in ordo["buffs"]],
            "CANDIDATS": {k: len(v) for k, v in cand.items()}}
    data["CARDS"] = data["NERFS"] + data["BUFFS"]   # pour les contrôles de fabriquer.sh
    print("window.DIAG = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")


if __name__ == "__main__":
    main(sys.argv[1])
