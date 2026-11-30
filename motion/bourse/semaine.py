"""Données de la vidéo hebdo « Flash Bourse du Méta » : hausses et baisses d'usage sur une semaine.

`python motion/bourse/semaine.py <dimanche> --js [--a-suivre ID_HAUSSE,ID_BAISSE] > motion/bourse/semaine_<dimanche>.js` (chargé par flash.html ;
sans `--js` : JSON brut)

Segment Top 1000, CARD_STATS_METHOD des snapshots (`data/snapshots/<jour>.json`).
- Semaine du lundi au dimanche (D123) : J est un dimanche. Variation = usage moyen de la semaine J−6 → J
  (windows["7"] du snapshot J, complète) moins celui de la semaine précédente (windows["7"] du snapshot J−7).
  La semaine précédente peut être incomplète (jours invalides) : sa moyenne porte alors sur ses jours valides,
  et `before.days_used` < 7 est affiché à l'écran.
- Signal (P3) : retenu seulement si les intervalles de Wilson à 95 % (`usage_ci`) des deux fenêtres ne se
  chevauchent pas ; au plus 5 hausses et 5 baisses, classées par variation absolue en points.
- Courbe : usage quotidien (windows["1"] de chaque snapshot) sur les deux semaines, J−13 à J ; les jours sans
  snapshot valide en tête de courbe sont omis, `split` = nombre de points de la semaine précédente.
- « À suivre » : choix éditorial (interprétation, pas un calcul) passé en option `--a-suivre ID_HAUSSE,ID_BAISSE` ;
  par défaut, la n°1 des hausses et la n°1 des baisses. Les deux cartes doivent figurer dans le classement.
Aucun chiffre n'est calculé ailleurs : la vidéo lit ce fichier tel quel.
"""
import datetime as dt, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNAP = ROOT / "data" / "snapshots"
# Noms français (jeu en français) ; les autres gardent le nom anglais de l'API, signalé par "name_fr": false.
FR = {26000000: "Chevalier", 26000010: "Squelettes", 28000015: "Fût à barbare", 28000000: "Boule de feu",
      28000008: "Électrocution", 28000001: "Flèches", 28000011: "La bûche", 27000000: "Canon",
      26000083: "Mère sorcière", 26000034: "Bouliste", 26000023: "Sorcier de glace", 27000010: "Fournaise",
      28000007: "Foudre", 26000042: "Électro-sorcier", 28000009: "Poison", 26000052: "Zappies",
      27000001: "Cabane de gobelins", 26000050: "Fantôme royal", 26000026: "Princesse",
      28000016: "Esprit guérisseur", 26000059: "Cochons royaux", 26000033: "Sparky"}
# Complété par motion/cartes.json (champ "fr"), source commune aux trois émissions.
for _k, _v in json.loads((ROOT / "motion" / "cartes.json").read_text()).items():
    if _v.get("fr"): FR.setdefault(int(_k), _v["fr"])


def load(day):
    return json.loads((SNAP / f"{day}.json").read_text())


def key_of(name):
    return "".join(ch if ch.isalnum() else "-" for ch in name.lower().replace(".", "")).strip("-").replace("--", "-")


def main(day):
    d = dt.date.fromisoformat(day)
    j0 = (d - dt.timedelta(days=7)).isoformat()
    s1, s0 = load(day), load(j0)
    assert d.weekday() == 6, "la date doit être un dimanche (semaine du lundi au dimanche)"
    w1, w0 = s1["segments"]["1000"]["windows"]["7"], s0["segments"]["1000"]["windows"]["7"]
    assert w1["window"]["complete"], "semaine incomplète"
    assert w0["window"]["days_used"] >= 4, "semaine précédente trop incomplète (moins de 4 jours valides)"
    a = {c["card_id"]: c for c in w1["cards"]}
    b = {c["card_id"]: c for c in w0["cards"]}
    all_days = [(d - dt.timedelta(days=i)).isoformat() for i in range(13, -1, -1)]
    daily = {}
    for x in all_days:
        f = SNAP / f"{x}.json"
        if not f.exists(): continue
        sx = json.loads(f.read_text())
        if not sx.get("day_valid"): continue
        daily[x] = {c["card_id"]: c["usage"] for c in sx["segments"]["1000"]["windows"]["1"]["cards"]}
    first = next(i for i, x in enumerate(all_days) if x in daily)
    days = all_days[first:]
    assert all(x in daily for x in days), "jour manquant au milieu de la courbe"
    split = 7 - first
    rows = []
    for cid, c in a.items():
        if cid not in b:
            continue
        p = b[cid]
        delta = c["usage"] - p["usage"]
        sig = c["usage_ci"][0] > p["usage_ci"][1] or c["usage_ci"][1] < p["usage_ci"][0]
        meta = s1["cards"][str(cid)]
        rows.append({
            "id": cid, "name": FR.get(cid, meta["name"]), "name_fr": cid in FR, "key": key_of(meta["name"]),
            "rarity": meta["rarity"], "elixir": meta["elixirCost"],
            "before": round(p["usage"], 6), "after": round(c["usage"], 6), "delta": round(delta, 6),
            "ratio": round(c["usage"] / p["usage"], 4) if p["usage"] else None, "significant": sig,
            "series": [round(daily[x].get(cid, 0.0), 6) for x in days]})
    up = sorted((r for r in rows if r["significant"] and r["delta"] > 0), key=lambda r: -r["delta"])[:5]
    down = sorted((r for r in rows if r["significant"] and r["delta"] < 0), key=lambda r: r["delta"])[:5]
    cal = s1["calibration"]["days"]
    out = {
        "day": day, "method": s1["thresholds"].get("CARD_STATS_METHOD"), "segment": 1000,
        "after": w1["window"], "before": w0["window"], "series_days": days, "split": split,
        "decks_after": w1["totals"]["decks"], "decks_before": w0["totals"]["decks"],
        "battles_week": sum(load(x)["calibration"]["days"][x]["battles"] for x in all_days[-7:]),
        "up": up, "down": down}
    ids = next((a.split("=", 1)[1] if "=" in a else sys.argv[sys.argv.index(a) + 1]
                for a in sys.argv if a.startswith("--a-suivre")), None)
    pick = [int(x) for x in ids.split(",")] if ids else [up[0]["id"], down[0]["id"]]
    assert pick[0] in [r["id"] for r in up] and pick[1] in [r["id"] for r in down], "--a-suivre hors classement"
    out["a_suivre"] = {"up": pick[0], "down": pick[1]}
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    print(f"window.SEMAINE = {txt};" if "--js" in sys.argv else txt)


if __name__ == "__main__":
    main(sys.argv[1])
