"""Données du « Diagnostic du Dr Moustache – spécial urgences » (D168) : la Chatte examine un équilibrage d'urgence de
Supercell, avant / après, avec les stats du Top 1000.

`python motion/docteur/urgence.py <date du patch AAAA-MM-JJ> <dernier jour J> > motion/docteur/urgence_<patch>.js`

Aucune statistique calculée ici (P2) : on lit les valeurs des snapshots.
- Changements : `urgences/<patch>.json` (recopiés des notes officielles de Supercell, sourcés).
- **Avant** : fenêtre « 3 jours » du snapshot de la veille du patch (les 3 derniers jours entiers avant le patch).
- **Après** : jours entiers après le patch (le jour du patch, mélangé, est exclu) : la plus longue fenêtre publiée
  (1, 3 ou 7 jours) du snapshot de J qui commence après le patch.
- Verdict (règle fixe, P3) : écart de victoires à la normale hors marge à 95 % au-dessus (« trop fort »), au-dessous
  (« trop faible »), sinon « dans la normale ».
- Moniteur : part des decks et écart de victoires, fenêtre « 1 jour », 14 jours au plus jusqu'à J,
  depuis le début de la saison (jour non valide ou valeur non
  publiée = trou).
- Seul calcul : dégâts par seconde = dégâts / vitesse d'attaque, d'après les valeurs officielles du patch.
"""
import json, sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
META = json.loads((ROOT / "motion" / "cartes.json").read_text())


def snap(day):
    f = ROOT / "data" / "snapshots" / f"{day}.json"
    return json.loads(f.read_text()) if f.exists() else None


def verdict(ci):
    return "fort" if ci[0] > 0 else "faible" if ci[1] < 0 else "normal"


def main(patch, J):
    P = date.fromisoformat(patch); Jd = date.fromisoformat(J)
    veille = (P - timedelta(days=1)).isoformat()
    sv, sj = snap(veille), snap(J)
    if not sv: sys.exit(f"snapshot absent : {veille}")
    if not sj: sys.exit(f"snapshot absent : {J}")
    n_apres = (Jd - P).days
    if n_apres < 1: sys.exit("J doit être au moins le lendemain du patch (le jour du patch est mélangé)")
    L = max(l for l in (1, 3, 7) if l <= n_apres)
    WA, WP = sv["segments"]["1000"]["windows"]["3"], sj["segments"]["1000"]["windows"][str(L)]
    for nom, w, s in (("avant", WA, sv), ("après", WP, sj)):
        if not s.get("day_valid") or w["window"]["days_used"] < w["window"]["length"]:
            sys.exit(f"fenêtre {nom} incomplète ou jour non valide : {w['window']}")
    if date.fromisoformat(WP["window"]["start"]) <= P: sys.exit("la fenêtre après commence avant la fin du jour du patch")
    urg = json.loads((HERE / "urgences" / f"{patch}.json").read_text())
    hist = json.loads((HERE / "historique.json").read_text())["cartes"]
    debut = sj["segments"]["1000"]["windows"]["season"]["window"]["start"]      # pas de mélange avec la saison précédente
    days = [d for d in ((Jd - timedelta(days=k)).isoformat() for k in range(13, -1, -1)) if d >= debut]
    series = {}
    for d in days:
        x = snap(d)
        series[d] = {c["card_id"]: c for c in x["segments"]["1000"]["windows"]["1"]["cards"]} if x and x.get("day_valid") else None

    def etat(w, cid):
        cs = sorted(w["cards"], key=lambda c: -c["usage"]); c = next(c for c in cs if c["card_id"] == cid)
        if c["display"]["winrate"] != "shown": sys.exit(f"ERREUR {cid} : victoires non publiées ({c['display']['winrate']}) sur {w['window']}")
        return {"usage": round(c["usage"], 5), "rank": cs.index(c) + 1, "winrate": round(c["winrate"], 5),
                "rel": round(c["wr_rel"], 5), "rel_ci": [round(v, 5) for v in c["wr_rel_ci"]], "verdict": verdict(c["wr_rel_ci"]),
                "evo": round(c["evo_share"], 4), "n": round(c["appearances"])}

    def patient(e):
        cid = e["id"]; m = META.get(str(cid), {}); api = sj["cards"][str(cid)]
        serie = lambda k, disp: [round(series[d][cid][k], 5) if series[d] and cid in series[d] and series[d][cid]["display"][disp] == "shown"
                                 and series[d][cid][k] is not None else None for d in days]
        ch = {c["levier"]: c for c in e["changements"]}
        dps = None
        if "Dégâts" in ch and "Vitesse d'attaque" in ch:
            a, b = ch["Dégâts"]["avant"] / ch["Vitesse d'attaque"]["avant"], ch["Dégâts"]["apres"] / ch["Vitesse d'attaque"]["apres"]
            dps = {"avant": round(a), "apres": round(b), "variation": round(b / a - 1, 4)}
        return {"id": cid, "key": m.get("key"), "name": m.get("fr") or api["name"], "name_fr": bool(m.get("fr")),
                "rarity": api["rarity"], "elixir": api["elixirCost"], "sens": e["sens"], "variante": e.get("variante"),
                "changements": e["changements"], "court": e["court"], "motif": e["motif"], "dps": dps,
                "avant": etat(WA, cid), "apres": etat(WP, cid),
                "usage_jour": serie("usage", "usage"), "rel_jour": serie("wr_rel", "winrate"), "antecedents": hist.get(str(cid), [])}

    pts = [patient(e) for e in urg["patients"]]
    data = {"PATCH": patch, "DAY": J, "SEASON": sj["season_id"], "AVANT": WA["window"], "APRES": WP["window"],
            "DECKS_AVANT": WA["totals"]["decks"], "DECKS_APRES": WP["totals"]["decks"],
            "ECG_DAYS": days, "SOURCE": urg["source"], "PATIENTS": pts, "CARDS": pts}
    print("window.URG = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
