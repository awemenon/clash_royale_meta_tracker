"""Données des « Bizarreries du mois » (la Fouine) : 1 énigme posée au début, 2 bizarreries, la réponse à la fin (D127).

`python motion/curios/mois.py <AAAA-MM-JJ> > motion/curios/mois_<AAAA-MM-JJ>.js`

Snapshot du jour donné, fenêtre « saison » (le mois de jeu jusqu'à ce jour). Aucune statistique calculée ici : on
choisit dans les valeurs du snapshot avec des règles fixes (P2), et seulement des écarts hors marge à 95 % (P3).
- Énigme : « Laquelle de ces 2 win conditions gagne le plus ? » (familles de motion/labo/familles.json, Top 1000).
  Parmi les win conditions jouées dans au moins 5 % des decks, **sauf la plus jouée du mois** (réponse trop évidente
  quand elle gagne aussi le plus, D128) : réponse = meilleur taux de victoire ; leurre = la plus jouée des autres dont
  l'intervalle de victoires est entièrement sous celui de la réponse.
- Bizarrerie 1, « la carte surcotée » : parmi les 20 cartes les plus jouées du Top 1000, celle dont l'écart de victoires
  à la moyenne (wr_rel) est le plus bas, intervalle entièrement sous 0 (si aucune : la plus basse, `significant` faux).
- Bizarrerie 2, « le secret des pros » : carte jouée dans au moins 5 % des decks du Top 100, au plus fort rapport
  usage Top 100 / usage Top 1000, intervalles d'usage disjoints.
- Bizarrerie 3, « l'évolution qui ne décolle pas » : carte jouée dans au moins 8 % des decks du Top 1000, ayant une
  évolution, à la plus faible part d'évolution ; option `--evo ID` pour imposer la carte (choix éditorial, ex. une
  évolution récente). Repères : part d'évolution sur 7 jours, dans le Top 100, et médiane des autres cartes très jouées.
Le côté (A ou B) de la réponse dépend de la date.
"""
import hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
META = json.loads((ROOT / "motion" / "cartes.json").read_text())
FAMILLES = json.loads((ROOT / "motion" / "labo" / "familles.json").read_text())["familles"]


def main(day):
    s = json.loads((ROOT / "data" / "snapshots" / f"{day}.json").read_text())
    w1, w100 = s["segments"]["1000"]["windows"]["season"], s["segments"]["100"]["windows"]["season"]
    c1 = {c["card_id"]: c for c in w1["cards"]}
    c100 = {c["card_id"]: c for c in w100["cards"]}
    rank = {c["card_id"]: i + 1 for i, c in enumerate(sorted(w1["cards"], key=lambda c: -c["usage"]))}

    def info(cid, **extra):
        m = META.get(str(cid), {}); api = s["cards"][str(cid)]
        return {"id": cid, "key": m.get("key"), "name": m.get("fr") or api["name"], "name_fr": bool(m.get("fr")),
                "rarity": api["rarity"], "elixir": api["elixirCost"], **extra}

    # Énigme
    en2id = {v["name"]: int(k) for k, v in s["cards"].items()}
    wc = [c1[en2id[n]] for f in FAMILLES for n in f["cartes"]
          if en2id.get(n) in c1 and c1[en2id[n]]["display"]["winrate"] == "shown" and c1[en2id[n]]["usage"] >= .05]
    star = max(wc, key=lambda c: c["usage"])
    wc = [c for c in wc if c["card_id"] != star["card_id"]]
    a = max(wc, key=lambda c: c["winrate"])
    d = next(c for c in sorted(wc, key=lambda c: -c["usage"])
             if c["card_id"] != a["card_id"] and c["winrate_ci"][1] < a["winrate_ci"][0])
    pair = [info(c["card_id"], wr=round(c["winrate"], 6), usage=round(c["usage"], 6)) for c in (a, d)]
    h = int(hashlib.sha1(day.encode()).hexdigest(), 16)
    answer = h & 1
    if answer: pair.reverse()

    # Bizarrerie 1 : surcotée
    top20 = sorted(w1["cards"], key=lambda c: -c["usage"])[:20]
    sig = [c for c in top20 if c["display"]["winrate"] == "shown" and c["wr_rel_ci"][1] < 0]
    o = min(sig or top20, key=lambda c: c["wr_rel"])
    over = info(o["card_id"], usage=round(o["usage"], 6), rank=rank[o["card_id"]], wr=round(o["winrate"], 6),
                vs_ref=round(o["wr_rel"], 6), significant=bool(sig))

    # Bizarrerie 2 : secret des pros
    cand = [(c["usage"] / c1[cid]["usage"], cid) for cid, c in c100.items()
            if cid in c1 and c["usage"] >= .05 and c1[cid]["usage"] > 0 and c["usage_ci"][0] > c1[cid]["usage_ci"][1]]
    ratio, pid = max(cand)
    pro = info(pid, usage100=round(c100[pid]["usage"], 6), usage1000=round(c1[pid]["usage"], 6), ratio=round(ratio, 4))

    # Bizarrerie 3 : évolution qui ne décolle pas
    w7 = {c["card_id"]: c for c in s["segments"]["1000"]["windows"]["7"]["cards"]}
    evo = [c for c in w1["cards"] if c["usage"] >= .08 and c["evo_share"] > 0 and c["appearances"] >= 300]
    opt = next((sys.argv[sys.argv.index(x) + 1] for x in sys.argv if x == "--evo"), None)
    e = c1[int(opt)] if opt else min(evo, key=lambda c: c["evo_share"])
    others = sorted(c["evo_share"] for c in evo if c["card_id"] != e["card_id"])
    med = (others[(len(others) - 1) // 2] + others[len(others) // 2]) / 2
    eid = e["card_id"]
    evolution = info(eid, usage=round(e["usage"], 6), evo=round(e["evo_share"], 6),
                     evo_7j=round(w7[eid]["evo_share"], 6) if eid in w7 else None,
                     evo_top100=round(c100[eid]["evo_share"], 6) if eid in c100 else None,
                     evo_median_autres=round(med, 6), editorial=bool(opt))

    data = {"DAY": day, "SEASON": s["season_id"], "WINDOW": w1["window"], "REF_WR": w1["reference"]["ref_wr"],
            "ENIGME": {"question": "Laquelle gagne le plus ?", "cards": pair, "answer": answer},
            "SURCOTEE": over, "PRO": pro, "EVO": evolution}
    print("window.MOIS = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")


if __name__ == "__main__":
    main(sys.argv[1])
