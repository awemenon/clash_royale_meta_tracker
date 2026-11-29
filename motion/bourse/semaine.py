"""Données de la vidéo hebdo « Flash Bourse du Méta » : hausses et baisses d'usage sur une semaine.

`python motion/bourse/semaine.py 2026-11-28 --js --a-suivre 28000009,28000007 > motion/bourse/semaine_2026-11-28.js` (chargé par flash.html ;
sans `--js` : JSON brut)

Segment Top 1000, CARD_STATS_METHOD des snapshots (`data/snapshots/<jour>.json`).
- Variation = usage moyen de la fenêtre de 3 jours se terminant le jour J (windows["3"] du snapshot J)
  moins celui de la fenêtre de 3 jours se terminant J−7 (snapshot J−7). Lissage : moins de bruit qu'un jour isolé.
- Signal (P3) : retenu seulement si les intervalles de Wilson à 95 % (`usage_ci`) des deux fenêtres ne se
  chevauchent pas ; au plus 5 hausses et 5 baisses, classées par variation absolue en points.
- Courbe : usage quotidien (windows["1"] de chaque snapshot) de J−9 à J.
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
KEYS = {}  # id -> nom de fichier d'illustration (motion/portrait/img/<key>.png)


def load(day):
    return json.loads((SNAP / f"{day}.json").read_text())


def key_of(name):
    return "".join(ch if ch.isalnum() else "-" for ch in name.lower().replace(".", "")).strip("-").replace("--", "-")


def main(day):
    d = dt.date.fromisoformat(day)
    j0 = (d - dt.timedelta(days=7)).isoformat()
    s1, s0 = load(day), load(j0)
    w1, w0 = s1["segments"]["1000"]["windows"]["3"], s0["segments"]["1000"]["windows"]["3"]
    assert w1["window"]["complete"] and w0["window"]["complete"], "fenêtre de 3 jours incomplète"
    a = {c["card_id"]: c for c in w1["cards"]}
    b = {c["card_id"]: c for c in w0["cards"]}
    days = [(d - dt.timedelta(days=i)).isoformat() for i in range(9, -1, -1)]
    daily = {}
    for x in days:
        w = load(x)["segments"]["1000"]["windows"]["1"]
        daily[x] = {c["card_id"]: c["usage"] for c in w["cards"]}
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
        "after": w1["window"], "before": w0["window"], "series_days": days,
        "decks_after": w1["totals"]["decks"], "decks_before": w0["totals"]["decks"],
        "battles_week": sum(load(x)["calibration"]["days"][x]["battles"] for x in days[-7:]),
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
