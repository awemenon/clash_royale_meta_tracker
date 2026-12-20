"""Données des « Paris du Patch » (la Renarde) : à chaque équilibrage provisoire, ce que valaient les cartes touchées
avant le patch, et trois paris vérifiables après une semaine de patch.

`python motion/patch/paris.py <AAAA-MM-JJ> motion/patch/equilibrages/<AAAA-MM>.json > motion/patch/paris_<AAAA-MM-JJ>.js`

Entrées : le snapshot du jour (fenêtre « saison », Top 1000 ; repères 7 jours et Top 100) et la liste provisoire,
saisie à la main d'après la source citée dans le fichier (seule donnée qui ne vient pas des snapshots).
Aucune statistique calculée ici : on lit les valeurs du snapshot et on choisit avec des règles fixes (P2).
- Tableau : chaque carte placée selon son usage (Top 1000) et son écart de victoires à la référence (wr_rel) ;
  « très jouée » = au moins 8 % des decks (seuil des Bizarreries, D129).
- Zoom 1, « le nerf mérité » : nerf au plus haut bas d'intervalle d'écart (il doit être > 0 pour être affirmé).
- Zoom 2, « le nerf discuté » : nerf très joué (≥ 5 % des decks) au plus faible écart ; repère Top 100.
- Zoom 3, « le buff suffira-t-il ? » : buff au plus faible écart parmi ceux mesurés sur au moins 2 000 parties.
- Paris (vérifiés sur les 7 premiers jours du patch, Top 1000) : zoom 1, l'écart perd au moins la moitié de son avance ;
  zoom 2, l'usage baisse d'au moins 2 points ; zoom 3, l'écart repasse au-dessus de 0.
"""
import json, math, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
META = json.loads((ROOT / "motion" / "cartes.json").read_text())
TRES_JOUEE, ZOOM2_MIN_USAGE, ZOOM3_MIN_GAMES = .08, .05, 2000
VARIANTE = {"hero": "héros", "evo": "évolution", "toutes": None}


def r6(x):
    return None if x is None else round(x, 6)


def main(day, eq_path):
    s = json.loads((ROOT / "data" / "snapshots" / f"{day}.json").read_text())
    eq = json.loads(Path(eq_path).read_text())
    seg = lambda k, w: {c["card_id"]: c for c in s["segments"][k]["windows"][w]["cards"]}
    w1 = s["segments"]["1000"]["windows"]["season"]
    c1, c7, c100 = seg("1000", "season"), seg("1000", "7"), seg("100", "season")
    rank = {c["card_id"]: i + 1 for i, c in enumerate(sorted(w1["cards"], key=lambda c: -c["usage"]))}

    cards = []
    for e in eq["cartes"]:
        cid = e["id"]; c = c1[cid]; m = META.get(str(cid), {}); api = s["cards"][str(cid)]
        var = e["variante"]
        key = m["key"] + ("-hero" if var == "hero" else "-ev1" if var == "evo" else "")
        if not (ROOT / "motion" / "portrait" / "img" / f"{key}.png").exists():
            key = m["key"]
        part = c["hero_share"] if var == "hero" else c["evo_share"] if var == "evo" else None
        cards.append({
            "id": cid, "key": key, "name": m.get("fr") or api["name"], "name_fr": bool(m.get("fr")),
            "variante": VARIANTE[var], "type": e["type"], "changement": e["changement"],
            "usage": r6(c["usage"]), "rank": rank[cid], "wr": r6(c["winrate"]), "vs_ref": r6(c["wr_rel"]),
            "vs_ref_ci": [r6(x) for x in c["wr_rel_ci"]], "games": round(c["games_wr"]), "shown": c["display"]["winrate"] == "shown",
            "part_variante": r6(part),
            "usage_7j": r6(c7[cid]["usage"]) if cid in c7 else None, "vs_ref_7j": r6(c7[cid]["wr_rel"]) if cid in c7 else None,
            "usage_top100": r6(c100[cid]["usage"]) if cid in c100 else None,
            "tres_jouee": c["usage"] >= TRES_JOUEE, "gagne_plus": c["wr_rel"] > 0,
        })
    by = {c["id"]: c for c in cards}
    nerfs = [c for c in cards if c["type"] == "nerf"]; buffs = [c for c in cards if c["type"] == "buff"]

    z1 = max(nerfs, key=lambda c: c["vs_ref_ci"][0])
    z2 = min([c for c in nerfs if c["usage"] >= ZOOM2_MIN_USAGE and c["id"] != z1["id"]], key=lambda c: c["vs_ref"])
    z3 = min([c for c in buffs if c["games"] >= ZOOM3_MIN_GAMES], key=lambda c: c["vs_ref"])
    half = round(z1["vs_ref"] * 100 / 2 * 2) / 2          # moitié de l'avance, au demi-point
    u2 = math.floor((z2["usage"] - .02) * 1000) / 1000    # usage − 2 points, arrondi au dixième inférieur
    paris = [
        {"id": z1["id"], "mesure": "vs_ref", "sens": "<", "seuil": round(half / 100, 4),
         "texte": f"son avance fond de moitié : sous +{half:.1f} pt".replace(".", ",")},
        {"id": z2["id"], "mesure": "usage", "sens": "<", "seuil": u2,
         "texte": f"son usage baisse d'au moins 2 points : sous {u2 * 100:.1f} %".replace(".", ",")},
        {"id": z3["id"], "mesure": "vs_ref", "sens": ">", "seuil": 0,
         "texte": "son écart repasse au-dessus de la moyenne"},
    ]
    data = {
        "DAY": day, "SEASON": s["season_id"], "WINDOW": w1["window"], "REF_WR": r6(w1["reference"]["ref_wr"]),
        "EQ": {k: eq[k] for k in ("saison", "mois", "statut", "publie", "source")},
        "HORS_DONNEES": eq.get("hors_donnees", []), "TRES_JOUEE": TRES_JOUEE,
        "COMPTES": {"nerf": len(nerfs), "buff": len(buffs), "retouche": sum(c["type"] == "retouche" for c in cards),
                    "total": len(cards) + len(eq.get("hors_donnees", [])),
                    "nerf_tres_joues": sum(c["tres_jouee"] for c in nerfs),
                    "buff_peu_joues_perdants": sum((not c["tres_jouee"]) and c["vs_ref"] < 0 for c in buffs)},
        "CARDS": cards, "ZOOMS": [z1["id"], z2["id"], z3["id"]], "PARIS": paris,
        "Z2_TOP100": {"usage1000": by[z2["id"]]["usage"], "usage100": by[z2["id"]]["usage_top100"]},
    }
    print("window.PARIS = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
