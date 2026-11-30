"""Données des « Bizarreries du mois » (quiz, la Fouine) : 3 énigmes à 2 cartes, réponses en fin de vidéo.

`python motion/curios/mois.py <AAAA-MM-JJ> > motion/curios/mois_<AAAA-MM-JJ>.js`

Snapshot du jour donné, segment Top 1000, fenêtre « saison » (le mois de jeu en cours jusqu'à ce jour ;
jours invalides exclus, nombre de jours utilisés dans `window.days_used`). Aucun calcul de statistique ici :
on choisit des paires dans les valeurs du snapshot, avec des règles fixes (P2) :
1. « Laquelle est la MOINS jouée ? » : réponse = carte à l'usage le plus faible (usage affiché) ;
   leurre = la moins jouée parmi celles au moins 5 fois plus jouées (une carte rare, mais nettement moins).
2. « Laquelle GAGNE le plus ? » : réponse = meilleur écart à la moyenne (wr_rel) dont l'intervalle est > 0 ;
   leurre = la carte la plus jouée dont l'intervalle de victoires est entièrement sous celui de la réponse (P3).
3. « Laquelle est le plus souvent jouée en ÉVOLUTION ? » (parmi les copies de la carte) : réponse = plus forte
   part d'évolution (≥ 300 apparitions) ; leurre = parmi les 15 cartes les plus jouées ayant une évolution,
   celle à la plus faible part.
Le côté (A ou B) de la réponse dépend de la date, pour qu'elle ne soit pas toujours au même endroit.
"""
import hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
META = json.loads((ROOT / "motion" / "cartes.json").read_text())


def main(day):
    s = json.loads((ROOT / "data" / "snapshots" / f"{day}.json").read_text())
    w = s["segments"]["1000"]["windows"]["season"]
    cards = w["cards"]

    def info(c, value, label):
        cid = c["card_id"]; m = META.get(str(cid), {}); api = s["cards"][str(cid)]
        return {"id": cid, "key": m.get("key"), "name": m.get("fr") or api["name"], "name_fr": bool(m.get("fr")),
                "rarity": api["rarity"], "elixir": api["elixirCost"], "value": round(value, 6), "label": label}

    shown = [c for c in cards if c["display"]["usage"] == "shown"]
    by_usage = sorted(shown, key=lambda c: c["usage"])
    q1a = by_usage[0]
    q1d = next(c for c in by_usage if c["usage"] >= 5 * q1a["usage"])

    wr = [c for c in cards if c["display"]["winrate"] == "shown" and c["wr_rel_ci"][0] > 0]
    q2a = max(wr, key=lambda c: c["wr_rel"])
    pop = sorted((c for c in cards if c["display"]["winrate"] == "shown"), key=lambda c: -c["usage"])
    q2d = next(c for c in pop if c["card_id"] != q2a["card_id"] and c["winrate_ci"][1] < q2a["winrate_ci"][0])

    evo = [c for c in cards if c["appearances"] >= 300 and c["evo_share"] > 0]
    q3a = max(evo, key=lambda c: c["evo_share"])
    top15 = sorted(evo, key=lambda c: -c["usage"])[:15]
    q3d = min((c for c in top15 if c["card_id"] != q3a["card_id"]), key=lambda c: c["evo_share"])

    h = int(hashlib.sha1(day.encode()).hexdigest(), 16)
    PATTERNS = [(0, 1, 0), (1, 0, 1), (0, 0, 1), (1, 1, 0), (0, 1, 1), (1, 0, 0)]
    qs = []
    for i, (kind, q, a, d, va, vd) in enumerate([
        ("usage", "Laquelle est la MOINS jouée ?", q1a, q1d, q1a["usage"], q1d["usage"]),
        ("winrate", "Laquelle GAGNE le plus ?", q2a, q2d, q2a["winrate"], q2d["winrate"]),
        ("evo", "Laquelle est le plus souvent jouée en ÉVOLUTION ?", q3a, q3d, q3a["evo_share"], q3d["evo_share"]),
    ]):
        label = {"usage": "des decks", "winrate": "de victoires", "evo": "des copies en évolution"}[kind]
        pair = [info(a, va, label), info(d, vd, label)]
        answer = PATTERNS[h % len(PATTERNS)][i]  # 0 : réponse à gauche (A), 1 : à droite (B) ; jamais 3 fois le même côté
        if answer: pair.reverse()
        qs.append({"kind": kind, "question": q, "cards": pair, "answer": answer})
    data = {"DAY": day, "SEASON": s["season_id"], "WINDOW": w["window"], "REF_WR": w["reference"]["ref_wr"],
            "QUESTIONS": qs}
    print("window.MOIS = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")


if __name__ == "__main__":
    main(sys.argv[1])
