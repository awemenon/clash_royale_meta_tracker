"""Données de « La Compo du jour » (D154, D155) : le deck de la veille présenté par le Coach.

`python motion/deck/jour.py 2026-12-13 > motion/deck/jour_2026-12-13.js` (chargé par deck.html)

Source : l'archive brute des passages de collecte (release `archive-AAAA-MM`, un `run-*.jsonl.gz` par passage, téléchargé
dans motion/pionniers/cache/, non versionné). Combats `pathOfLegend` dédoublonnés par `battle_id`, les deux côtés de chaque
combat (joueurs du Top 1000 observés et leurs adversaires), égalités exclues, **sans pondération**.
- Choix (D154) : decks exacts (8 cartes) du jour J (UTC) avec au moins MIN_GAMES parties et MIN_PLAYERS joueurs dont aucun ne pèse plus de MAX_SHARE des parties (D158), taux de
  victoire ≥ MIN_WR et borne basse de Wilson (95 %) > 50 % ; on prend celui qui a le plus de parties.
- Anti-redite (D154 (3), D155) : écarté s'il a ≥ 7 cartes communes avec un deck présenté dans les 7 jours précédents,
  ou la même win condition principale (carte de data/cards/win_conditions.json la plus chère, puis plus petit id),
  les 7 jours comptés avant comme après J (un épisode fabriqué après coup ne répète pas un épisode déjà fait).
  Historique : motion/deck/historique.json ({date: [8 ids]}), complété par `--enregistrer`.
- Miroirs exclus partout (M34) : combat contre le même deck exact (choix) ou contre le deck ou une variante (le reste).
- Forces et faiblesses : sur les 7 derniers jours (sans franchir le début de saison), deck et variantes à une carte près ;
  par win condition principale adverse (au moins MIN_MATCHUP parties) ; force si la borne basse de Wilson dépasse le taux
  moyen du deck, faiblesse si la borne haute est en dessous.
- Joueurs (D153) : pseudos du jour J avec un bilan positif sur le deck (le mieux classé, puis le meilleur bilan),
  dessinables par les polices du rendu ; jamais de tag.
"""
import re
import datetime as dt, gzip, json, math, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "motion" / "pionniers"))
from jour import runs, stamp, season_start  # noqa: E402  (téléchargement des passages, début de saison)

META = json.loads((ROOT / "motion" / "cartes.json").read_text())
CATALOG = {c["id"]: c for c in json.loads((ROOT / "data" / "cards" / "catalog.json").read_text())["items"]}
FAMILLES = json.loads((ROOT / "data" / "cards" / "win_conditions.json").read_text())["families"]
FAM = {cid: f["label"] for f in FAMILLES for cid in f["card_ids"]}
HIST = ROOT / "motion" / "deck" / "historique.json"
MIN_GAMES, MIN_PLAYERS, MIN_WR = 40, 5, .55
MAX_SHARE = .5                         # D158 : un joueur ne pèse pas plus de la moitié des parties du deck
NEAR, REDITE_DAYS, WINDOW_DAYS, MIN_MATCHUP = 7, 7, 7, 20
LAG = dt.timedelta(hours=8)


def wilson(w, n, z=1.96):
    p = w / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d


def wincon(ids):
    w = [i for i in ids if i in FAM]
    return max(w, key=lambda i: (CATALOG[i]["elixirCost"], -i)) if w else None


def card(cid, **kw):
    m, c = META.get(str(cid), {}), CATALOG[cid]
    return {"id": cid, "key": m.get("key"), "name": m.get("fr") or c["name"], "name_fr": bool(m.get("fr")),
            "elixir": c["elixirCost"], "rarity": c["rarity"], "type": m.get("type", "troop"), **kw}


def propre(nom):
    """Pseudo tel qu'affiché en jeu : sans les balises de couleur du jeu (« <c9>NeedMoVodka » → « NeedMoVodka »)."""
    return re.sub(r"</?c\d*>", "", nom or "").strip()


def affichable(nom):
    """Pseudo dessinable par les polices du rendu : latin, grec, cyrillique, symboles et émojis (pas de police CJK, arabe…)."""
    return bool(nom.strip()) and all(ord(c) < 0x530 or 0x2000 <= ord(c) < 0x2C00 or ord(c) >= 0x1F000 or c == "️" for c in nom)


def sides(t0, t1, files):
    """Côtés de combat (hors égalités) dont le combat a lieu dans [t0, t1[."""
    seen, out = set(), []
    for f in files:
        with gzip.open(f, "rt") as fh:
            for l in fh:
                o = json.loads(l)
                if o["kind"] != "battle" or o["battle_id"] in seen: continue
                b = o["body"]
                if b.get("type") != "pathOfLegend": continue
                t = dt.datetime.strptime(b["battleTime"], "%Y%m%dT%H%M%S.%fZ").replace(tzinfo=dt.timezone.utc)
                if not t0 <= t < t1: continue
                seen.add(o["battle_id"])
                a, x = b["team"][0], b["opponent"][0]
                if a["crowns"] == x["crowns"]: continue
                for s, v in ((a, x), (x, a)):
                    out.append({"day": t.date(), "ids": frozenset(c["id"] for c in s["cards"]),
                                "evo": {c["id"]: c.get("evolutionLevel") for c in s["cards"]},
                                "opp": frozenset(c["id"] for c in v["cards"]), "win": s["crowns"] > v["crowns"],
                                "tag": s["tag"], "name": s["name"], "rank": s.get("globalRank")})
    return out


def main(day, enregistrer=False):
    day = dt.date.fromisoformat(day); start = season_start(day)
    d1 = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(0), dt.timezone.utc)
    w0 = max(start, d1 - dt.timedelta(days=WINDOW_DAYS))
    S = sides(w0, d1, runs(w0 - LAG, d1 + LAG))
    J = [s for s in S if s["day"] == day]
    assert J, f"aucun combat le {day}"
    # ---- choix du deck (D154, D155)
    hist = json.loads(HIST.read_text()) if HIST.exists() else {}
    recent = [(d, frozenset(v)) for d, v in hist.items() if 1 <= abs((day - dt.date.fromisoformat(d)).days) <= REDITE_DAYS]   # avant ou après : épisodes faits après coup
    by = defaultdict(lambda: [0, 0, Counter()])
    for s in J:
        if s["opp"] == s["ids"]: continue                              # miroir exclu (M34)
        e = by[s["ids"]]; e[0] += s["win"]; e[1] += 1; e[2][s["tag"]] += 1
    cands = sorted(((n, w, len(p), k) for k, (w, n, p) in by.items()
                    if len(k) == 8 and n >= MIN_GAMES and len(p) >= MIN_PLAYERS and max(p.values()) <= MAX_SHARE * n and w / n >= MIN_WR and wilson(w, n)[0] > .5),
                   key=lambda c: (-c[0], sorted(c[3])))
    ecartes = []
    for n, w, p, k in cands:
        why = next((f"{len(k & r)} cartes communes avec le deck du {d}" if len(k & r) >= NEAR
                    else f"même win condition que le deck du {d}" for d, r in recent
                    if len(k & r) >= NEAR or (wincon(k) and wincon(k) == wincon(r))), None)
        if why: ecartes.append(why); continue
        K = k; day_games, day_wins, day_players = n, w, p; break
    else:
        raise SystemExit(f"aucun deck ne passe les règles le {day} ({len(cands)} candidats)")
    # ---- deck : cartes, évolutions et héros (jour J, deck exact)
    mir = lambda s: len(s["opp"] & K) >= NEAR                          # miroir : adversaire = le deck ou une variante (M34)
    JK = [s for s in J if s["ids"] == K and not mir(s)]
    evo = Counter(i for s in JK for i, e in s["evo"].items() if e == 1)
    hero = Counter(i for s in JK for i, e in s["evo"].items() if e == 2)
    cards = sorted((card(i, evo_share=round(evo[i] / len(JK), 4), hero_share=round(hero[i] / len(JK), 4)) for i in K),
                   key=lambda c: (c["elixir"], c["name"]))
    img = ROOT / "motion" / "portrait" / "img"
    for c in cards:   # illustration évoluée ou héros si la majorité des joueurs la joue ainsi (fichier présent)
        for share, suf in ((c["evo_share"], "-ev1"), (c["hero_share"], "-hero")):
            if share >= .5 and c["key"] and (img / f"{c['key']}{suf}.png").exists(): c["img"] = c["key"] + suf
    # ---- 7 jours : deck et variantes à une carte près
    V = [s for s in S if len(s["ids"] & K) >= NEAR and not mir(s)]
    base_w, base_n = sum(s["win"] for s in V), len(V); base = base_w / base_n
    exact = [s for s in S if s["ids"] == K and not mir(s)]
    swaps = Counter((tuple(K - s["ids"]), tuple(s["ids"] - K)) for s in V if s["ids"] != K and len(s["ids"]) == 8)
    variantes = []
    for (out, inn), n in swaps.most_common(3):
        T = (K - set(out)) | set(inn); vs = [s for s in S if s["ids"] == T and not mir(s)]; w = sum(s["win"] for s in vs)
        lo, hi = wilson(w, len(vs))
        variantes.append({"out": card(out[0]), "in": card(inn[0]), "games": len(vs), "wr": round(w / len(vs), 4),
                          "lo": round(lo, 4), "hi": round(hi, 4)})
    mu = defaultdict(lambda: [0, 0]); fam = defaultdict(lambda: [0, 0])
    for s in V:
        wc = wincon(s["opp"]); e = mu[wc]; e[0] += s["win"]; e[1] += 1
        f = fam[FAM.get(wc, "Sans win condition")]; f[0] += s["win"]; f[1] += 1
    def entry(k, w, n):
        lo, hi = wilson(w, n)
        return {**(card(k) if isinstance(k, int) else {"name": k}), "games": n, "wr": round(w / n, 4), "lo": round(lo, 4), "hi": round(hi, 4),
                "verdict": "force" if lo > base else "faiblesse" if hi < base else "marge"}
    matchups = sorted((entry(k, w, n) for k, (w, n) in mu.items() if k and n >= MIN_MATCHUP), key=lambda e: -e["wr"])
    familles = sorted((entry(k, w, n) for k, (w, n) in fam.items()), key=lambda e: -e["games"])
    # ---- joueurs du jour (pseudos, D153) : bilan positif sur le deck exact
    pl = defaultdict(lambda: {"w": 0, "n": 0, "rank": None, "name": None})
    for s in JK:
        e = pl[s["tag"]]; e["w"] += s["win"]; e["n"] += 1; e["name"] = propre(s["name"])
        if s["rank"]: e["rank"] = min(e["rank"] or s["rank"], s["rank"])
    ok = [e for e in pl.values() if e["w"] * 2 > e["n"] and affichable(e["name"])]
    classe = sorted((e for e in ok if e["rank"]), key=lambda e: e["rank"])[:1]
    gagne = sorted((e for e in ok if e not in classe), key=lambda e: (e["n"] - 2 * e["w"], e["n"]))[:1]   # meilleur bilan (victoires − défaites)
    joueurs = [{"name": e["name"], "rank": e["rank"], "wins": e["w"], "losses": e["n"] - e["w"],
                "role": "classe" if e in classe else "gagne"} for e in classe + gagne]
    data = {"DAY": day.isoformat(), "SEASON_START": start.isoformat().replace("+00:00", "Z"),
            "WINDOW": {"from": w0.date().isoformat(), "to": day.isoformat(), "days": (d1 - w0).days},
            "RULES": {"min_games": MIN_GAMES, "min_players": MIN_PLAYERS, "max_share": MAX_SHARE, "min_wr": MIN_WR, "near": NEAR, "redite_days": REDITE_DAYS},
            "CANDIDATES": len(cands), "EXCLUDED": ecartes,
            "DECK": {"cards": cards, "ids": sorted(K), "elixir_avg": round(sum(c["elixir"] for c in cards) / 8, 2),
                     "cycle4": sum(sorted(c["elixir"] for c in cards)[:4]), "wincon": card(wincon(K)) if wincon(K) else None},
            "DAY_STATS": {"games": day_games, "wins": day_wins, "wr": round(day_wins / day_games, 4), "players": day_players,
                          "decks_day": len(J)},
            "WEEK": {"games": base_n, "wins": base_w, "wr": round(base, 4), "players": len({s["tag"] for s in V}),
                     "exact_games": len(exact), "exact_wr": round(sum(s["win"] for s in exact) / len(exact), 4),
                     "per_day": {d.isoformat(): n for d, n in sorted(Counter(s["day"] for s in V).items())}},
            "VARIANTES": variantes, "MATCHUPS": matchups, "FAMILLES": familles, "JOUEURS": joueurs}
    data["CARDS"] = cards + [m for m in matchups if m["verdict"] != "marge"] + [v["in"] for v in variantes]
    print("window.DECK = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")
    if enregistrer:
        hist[day.isoformat()] = sorted(K); HIST.write_text(json.dumps(dict(sorted(hist.items())), indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], "--enregistrer" in sys.argv[2:])
