"""Étude L82 (D97) — tableaux Markdown à partir du JSON produit par `measure_decks.py`.

Usage : python -I docs/etudes/scripts/summarize.py mesures.json

Imprime, pour chaque jour (et l'union des jours si elle existe) et chaque segment, les chiffres
repris dans `docs/etudes/DECKS_TECHNIQUE.md`, et les extrapolations à 7 j et à une saison :
- seuils à 7 j par stationnarité : un deck à ≥ X apparitions sur 7 j ≈ un deck à ≥ X/7 par jour
  (seuils journaliers 14, 29, 57 pour X = 100, 200, 400) ;
- decks distincts : loi de puissance `D(t) = D(1) · t^β` avec β tiré de l'union de deux jours
  (`β = log2(D(union) / D(jour 1))`), et borne haute linéaire `D(1) + (t − 1) · nouveaux par jour`.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path


def row(cells: list) -> str:
    return "| " + " | ".join(str(c) for c in cells) + " |"


def main(path: str) -> int:
    r = json.loads(Path(path).read_text(encoding="utf-8"))
    print(f"Combats uniques lus : {r['battles_unique']} ; par jour : {r['battles_by_day']}\n")
    for label, v in r["per_day"].items():
        print(f"### {label}\n")
        print(row(["Segment", "côtés comptés", "joueurs", "decks distincts", "decks/joueur/jour",
                   "top 10", "top 50", "top 100", "≥ 50 app.", "≥ 100 app.", "≥ 200", "≥ 400",
                   "jouées par ≥ 5 joueurs", "≥ 10 joueurs"]))
        print(row(["---"] * 14))
        for s in v["segments"]:
            g, t, p = s["decks_apps_ge"], s["top_share"], s["decks_players_ge"]
            print(row([f"Top {s['segment']}", s["sides"], s["players"], s["distinct_decks"],
                       s.get("distinct_decks_per_player_day", ""), f"{t['10']:.1%}", f"{t['50']:.1%}",
                       f"{t['100']:.1%}", g["50"], g["100"], g["200"], g["400"], p["5"], p["10"]]))
        print()
        print(row(["Segment", "archétypes (ancre ≥ 20, d ≤ 2)", "couverture", "≥ 100 app.", "≥ 200",
                   "≥ 400", "paires ≥ 100", "paires ≥ 400", "P(B|A) exploitables"]))
        print(row(["---"] * 9))
        for s in v["segments"]:
            a = next(x for x in s["archetypes"] if x["anchor_min"] == 20 and x["max_distance"] == 2)
            print(row([f"Top {s['segment']}", a["archetypes"], f"{a['sides_covered_share']:.1%}",
                       a["archetypes_ge"]["100"], a["archetypes_ge"]["200"], a["archetypes_ge"]["400"],
                       s["pairs_apps_ge"]["100"], s["pairs_apps_ge"]["400"],
                       s["conditional_pairs_A200_AB100"]]))
        print()
        if "+" not in label:
            print("Extrapolation 7 j par stationnarité (decks ≥ X sur 7 j ≈ decks ≥ X/7 par jour) :")
            for s in v["segments"]:
                g = s["decks_apps_ge"]
                if "14" in g:
                    print(f"  Top {s['segment']} : ≥ 100 → {g['14']}, ≥ 200 → {g['29']}, ≥ 400 → {g['57']}")
            print()
        ov = v.get("overlap_first_last")
        if ov:
            first = r["per_day"][label.split("+")[0]]["segments"]
            print("Croissance des decks distincts (β entre jours) et extrapolation :")
            for s0, su, o in zip(first, v["segments"], ov):
                d1, du = s0["distinct_decks"], su["distinct_decks"]
                beta = math.log2(du / d1)
                new = du - d1
                print(f"  Top {s0['segment']} : D(1) = {d1}, D(2 j) = {du}, β = {beta:.2f}, "
                      f"7 j ≈ {d1 * 7 ** beta:.0f} (linéaire {d1 + 6 * new}), "
                      f"35 j ≈ {d1 * 35 ** beta:.0f} (linéaire {d1 + 34 * new}) ; "
                      f"côtés du 2e jour avec un deck déjà vu : {o['sides_d1_with_deck_seen_d0']:.1%}")
            print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
