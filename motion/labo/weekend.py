"""Données du « Labo de Démolition » (mardi) : win conditions du week-end, par famille.

`python motion/labo/weekend.py <dimanche AAAA-MM-JJ> > motion/labo/weekend_<dimanche>.js`

Segment Top 1000, snapshots du samedi et du dimanche (`data/snapshots/<jour>.json`, fenêtre 1 jour).
- Familles et cartes : motion/labo/familles.json (choix éditorial, D121).
- Usage du week-end = Σ(usage_j × decks_j) / Σ decks_j (decks = totals.decks, somme des poids du jour).
- Victoires du week-end = Σ(winrate_j × games_wr_j) / Σ games_wr_j ; moyenne de référence = même combinaison
  de reference.ref_wr (poids ref_wr_n). Intervalle de Wilson à 95 % sur n = Σ games_wr ; « dans la marge »
  si l'intervalle contient la moyenne de référence (P3 : affiché en gris, sans hausse ni baisse).
- Version provisoire : combinaison de deux journées (la pondération par joueur est calculée jour par jour).
  À remplacer par une vraie fenêtre « week-end » de l'analyse quotidienne (D122).
Pour chaque famille : les 3 cartes les plus utilisées, avec leur taux de victoire en information.
"""
import datetime as dt, json, math, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
META = json.loads((ROOT / "motion" / "cartes.json").read_text())
FAM = json.loads((ROOT / "motion" / "labo" / "familles.json").read_text())["familles"]
Z = 1.96


def load(day):
    return json.loads((ROOT / "data" / "snapshots" / f"{day}.json").read_text())


def wilson(p, n):
    if n <= 0: return [0.0, 1.0]
    den = 1 + Z * Z / n; c = (p + Z * Z / (2 * n)) / den
    h = Z * math.sqrt(max(0.0, p * (1 - p)) / n + Z * Z / (4 * n * n)) / den
    return [max(0.0, c - h), min(1.0, c + h)]


def main(sunday):
    d = dt.date.fromisoformat(sunday)
    assert d.weekday() == 6, "la date doit être un dimanche"
    days = [(d - dt.timedelta(days=1)).isoformat(), sunday]
    acc, N, ref_s, ref_n, battles, sides = {}, 0.0, 0.0, 0.0, 0, 0
    names = {}
    for day in days:
        s = load(day)
        assert s["certified"] and s["day_valid"] and not s["partial_day"], f"journée {day} non certifiée"
        w = s["segments"]["1000"]["windows"]["1"]
        names.update({int(k): v for k, v in s["cards"].items()})
        n = w["totals"]["decks"]; N += n
        ref_s += w["reference"]["ref_wr"] * w["reference"]["ref_wr_n"]; ref_n += w["reference"]["ref_wr_n"]
        cal = s["calibration"]["days"][day]; battles += cal["battles"]; sides += cal["segments"]["1000"]["sides_raw"]
        for c in w["cards"]:
            a = acc.setdefault(c["card_id"], [0.0, 0.0, 0.0])
            a[0] += c["usage"] * n; a[1] += c["winrate"] * c["games_wr"]; a[2] += c["games_wr"]
    ref = ref_s / ref_n
    en2id = {v["name"]: k for k, v in names.items()}
    out = []
    for f in FAM:
        rows = []
        for en in f["cartes"]:
            cid = en2id[en]; a = acc.get(cid, [0, 0, 0]); m = META.get(str(cid), {})
            usage = a[0] / N; games = a[2]; wr = a[1] / games if games else 0.0; ci = wilson(wr, games)
            rows.append({"id": cid, "key": m.get("key"), "name": m.get("fr") or en, "name_fr": bool(m.get("fr")),
                         "elixir": names[cid]["elixirCost"], "rarity": names[cid]["rarity"],
                         "usage": round(usage, 6), "wr": round(wr, 6), "games": round(games, 3),
                         "wr_ci": [round(x, 6) for x in ci], "vs_ref": round(wr - ref, 6),
                         "verdict": "up" if ci[0] > ref else "down" if ci[1] < ref else "flat"})
        rows.sort(key=lambda r: -r["usage"])
        out.append({"id": f["id"], "nom": f["nom"], "desc": f["desc"],
                    "usage_famille": round(sum(r["usage"] for r in rows), 6), "top": rows[:3]})
    data = {"SATURDAY": days[0], "SUNDAY": sunday, "REF_WR": round(ref, 6), "N_DECKS": round(N, 3),
            "BATTLES": battles, "SIDES": sides, "FAMILLES": out}
    print("window.LABO = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")


if __name__ == "__main__":
    main(sys.argv[1])
