"""Données du « Verdict des Paris » (la Renarde) : les 3 paris posés sur la liste provisoire (paris_<J0>.js, paris.py)
vérifiés sur les 7 premiers jours valides du patch.

`python motion/patch/verdict.py <J0 des paris> <J dernier jour> > motion/patch/verdict_<J>.js`

- Avant : valeurs du pari (paris_<J0>.js : Top 1000, fenêtre « saison » du snapshot J0), recopiées telles quelles.
- Après : fenêtre « 7 jours » du snapshot J (Top 1000), qui doit être complète (7 jours valides) et dans la saison du patch.
- Liste finale (`equilibrages/<mois>.json`, clé « finale », recopiée des notes officielles de Supercell) : un changement
  « retire » annule le pari (mise rendue) ; la valeur est montrée quand même, à titre d'information.
- Résultat par règle fixe (P3) : mesure après comparée au seuil du pari, sur la valeur publiée (pas de marge).
Aucune statistique calculée ici : on lit les snapshots et on compare (P2).
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def js(path, var):
    t = path.read_text(); return json.loads(t.split("=", 1)[1].strip().rstrip(";"))


def r6(x):
    return None if x is None else round(x, 6)


def main(j0, day):
    P = js(HERE / f"paris_{j0}.js", "PARIS")
    eq = json.loads((HERE / "equilibrages" / f"{P['EQ']['mois']}.json").read_text())
    fin = {c["id"]: c for c in eq["finale"]["cartes"]}
    s = json.loads((ROOT / "data" / "snapshots" / f"{day}.json").read_text())
    w = s["segments"]["1000"]["windows"]["7"]
    if not (w["window"]["complete"] and w["window"]["days_used"] == 7):
        sys.exit(f"fenêtre 7 jours du {day} incomplète ({w['window']['days_used']} jours valides) : attendre")
    if s["season_id"] == P["SEASON"]:
        sys.exit(f"le {day} est encore dans la saison {P['SEASON']} des paris : le patch n'est pas arrivé")
    c7 = {c["card_id"]: c for c in w["cards"]}
    rank = {c["card_id"]: i + 1 for i, c in enumerate(sorted(w["cards"], key=lambda c: -c["usage"]))}
    by = {c["id"]: c for c in P["CARDS"]}
    paris = []
    for i, q in enumerate(P["PARIS"]):
        c, a, f = by[q["id"]], c7[q["id"]], fin[q["id"]]
        apres = {"usage": r6(a["usage"]), "vs_ref": r6(a["wr_rel"]), "vs_ref_ci": [r6(x) for x in a["wr_rel_ci"]],
                 "rank": rank[q["id"]], "games": round(a["games_wr"]), "shown": a["display"]["winrate"] == "shown"}
        v = apres[q["mesure"]]
        tenu = v < q["seuil"] if q["sens"] == "<" else v > q["seuil"]
        paris.append({**q, "n": i + 1, "key": c["key"], "name": c["name"], "variante": c["variante"], "type": c["type"],
                      "provisoire": c["changement"], "finale": f["changement"], "statut_final": f["statut"],
                      "avant": {k: c[k] for k in ("usage", "vs_ref", "vs_ref_ci", "rank", "games")},
                      "apres": apres, "tenu": tenu,
                      "resultat": "annule" if f["statut"] == "retire" else "gagne" if tenu else "perdu"})
    res = [x["resultat"] for x in paris]
    print("window.VERDICT = " + json.dumps({
        "DAY": day, "PARIS_DAY": j0, "SAISON": P["EQ"]["saison"], "SEASON_AVANT": P["SEASON"], "SEASON": s["season_id"],
        "AVANT": {"start": P["WINDOW"]["start"], "end": P["WINDOW"]["end"], "days_used": P["WINDOW"]["days_used"]},
        "APRES": w["window"], "REF_WR": r6(w["reference"]["ref_wr"]),
        "PROVISOIRE": {k: P["EQ"][k] for k in ("publie", "source")}, "FINALE": {k: eq["finale"][k] for k in ("publie", "source")},
        "PARIS": paris, "BILAN": {k: res.count(k) for k in ("gagne", "perdu", "annule")},
    }, ensure_ascii=False, indent=1) + ";")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
