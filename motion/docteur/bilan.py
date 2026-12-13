"""Données du « Bilan de santé de la méta » du Dr Moustache (D156) : constat sans traitement, sur tous les combats
Path of Legends relevés depuis le début de la saison, y compris les jours où le Top 1000 n'était pas complet.

`python3 -I motion/docteur/bilan.py <AAAA-MM-JJ> > motion/docteur/bilan_<AAAA-MM-JJ>.js`
`python3 -I motion/docteur/bilan.py --reference <début> <fin>` : écrit motion/docteur/reference_<début>_<fin>.json
(saison précédente, mêmes calculs ; versionné pour ne pas relire l'archive à chaque aperçu).

Source : archive brute de la collecte (comme les Pionniers, D152) : combats `pathOfLegend` relevés chez les joueurs
classés du moment, dédoublonnés, **deux decks par combat (joueurs classés et adversaires), sans pondération** ; un jour J
= combats datés de J (UTC), à partir du début de saison (premier lundi, 08:00 UTC), lus dans les passages de J − 8 h à
J+1 + 8 h. Types de deck : motion/decks/types.py (D155). Tous les chiffres sont calculés ici (P2) ; la page met en scène.
- Pouls : parties par jour ; joueurs classés au dernier passage du jour.
- Tension (diversité) : sur les jours d'au moins DIV_N decks, échantillon fixe des DIV_N premiers decks (ordre des
  identifiants de combat), pour comparer des jours de tailles différentes : decks distincts pour 1000 decks, part des
  100 decks exacts les plus joués ; moyenne des jours.
- Prise de sang : par type de deck, usage et victoires (couronnes, nuls exclus), intervalle de Wilson à 95 %.
- Constat (règle fixe) : un type « en forme » si sa borne basse de victoires dépasse 50 % + MARGE_FORME, « affaibli » si
  sa borne haute est sous 50 % − MARGE_FORME, « équilibré » sinon ; « à surveiller » si un type joué dans au moins
  USAGE_MIN des decks est en forme ou affaibli ; « bonne santé » sinon.
"""
import datetime as dt, hashlib, importlib.util, json, math, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "motion" / "pionniers")); import jour as P
_s = importlib.util.spec_from_file_location("types_deck", ROOT / "motion" / "decks" / "types.py"); T = importlib.util.module_from_spec(_s); _s.loader.exec_module(T)
U = dt.timezone.utc
DIV_N = 30000; MARGE_FORME = .02; USAGE_MIN = .05


def wilson(k, n, z=1.96):
    if not n: return [None, None]
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 5), round(c + h, 5)]


def periode(d0, d1):
    files = P.runs(dt.datetime.combine(d0, dt.time(0), U) - P.LAG, dt.datetime.combine(d1 + dt.timedelta(days=1), dt.time(0), U) + P.LAG)
    jours, use, win, n = [], Counter(), Counter(), Counter(); div = []; cache = {}
    d = d0
    while d <= d1:
        lo = dt.datetime.combine(d, dt.time(0), U); hi = lo + dt.timedelta(days=1); lo2 = max(lo, P.season_start(d))
        w = [f for f in files if lo - P.LAG <= P.stamp(f.name) < hi + P.LAG]
        same = [f for f in files if P.stamp(f.name).date() == d]
        ranked = sum(len(o["body"]["items"]) for o in P.lines(same[-1]) if o["kind"] == "ranking_page") if same else None
        seen, decks = {}, []
        for f in w:
            for o in P.lines(f):
                if o["kind"] != "battle": continue
                b = o["body"]
                if b.get("type") != "pathOfLegend" or o["battle_id"] in seen: continue
                t = dt.datetime.strptime(b["battleTime"], "%Y%m%dT%H%M%S.%fZ").replace(tzinfo=U)
                if not lo2 <= t < hi: continue
                A, B = b["team"][0], b["opponent"][0]
                da, db = tuple(sorted(c["id"] for c in A["cards"])), tuple(sorted(c["id"] for c in B["cards"]))
                seen[o["battle_id"]] = 1
                if len(da) != 8 or len(db) != 8: continue
                decks.append((o["battle_id"], da, db))
                ta = cache.setdefault(da, T.classify(list(da))[0]); tb = cache.setdefault(db, T.classify(list(db))[0])
                use[ta] += 1; use[tb] += 1
                if A["crowns"] == B["crowns"]: continue
                wa = A["crowns"] > B["crowns"]; n[ta] += 1; n[tb] += 1; win[ta] += wa; win[tb] += not wa
        nd = 2 * len(decks)
        if nd >= DIV_N:
            ech = Counter()
            for _, da, db in sorted(decks, key=lambda x: hashlib.sha1(str(x[0]).encode()).hexdigest())[:DIV_N // 2]: ech[da] += 1; ech[db] += 1
            div.append({"day": str(d), "distincts_1000": len(ech) / DIV_N * 1000, "top100": sum(k for _, k in ech.most_common(100)) / DIV_N})
        jours.append({"day": str(d), "parties": len(seen), "decks": nd, "ranked": ranked})
        d += dt.timedelta(days=1)
    tot = sum(use.values())
    types = [{"type": t, "usage": round(use[t] / tot, 5), "wr": round(win[t] / n[t], 5) if n[t] else None, "wr_ci": wilson(win[t], n[t]),
              "decks": use[t], "games": n[t]} for t in T.TYPES]
    dv = {"jours": len(div), "distincts_1000": round(sum(x["distincts_1000"] for x in div) / len(div), 1) if div else None,
          "top100": round(sum(x["top100"] for x in div) / len(div), 4) if div else None, "detail": div}
    return {"debut": str(d0), "fin": str(d1), "jours": jours, "parties": sum(j["parties"] for j in jours), "decks": tot,
            "types": types, "diversite": dv}


def etat(t):
    lo, hi = t["wr_ci"]
    if lo is None: return "inconnu"
    return "en forme" if lo > .5 + MARGE_FORME else "affaibli" if hi < .5 - MARGE_FORME else "équilibré"


KEYS = {c: T.META[str(T.ID[c])]["key"] for c in ["Ram Rider", "Royal Hogs", "Golem", "Goblin Drill", "X-Bow"]}   # générique : une carte par grande famille


def main(day):
    day = dt.date.fromisoformat(day); start = P.season_start(day)
    refs = sorted(HERE.glob("reference_*.json")); assert refs, "référence de la saison précédente absente (--reference)"
    ref = json.loads(refs[-1].read_text())
    cur = periode(start.date(), day)
    R = {t["type"]: t for t in ref["types"]}
    for t in cur["types"]:
        t["etat"] = etat(t); r = R[t["type"]]; t["ref_usage"] = r["usage"]; t["ref_wr"] = r["wr"]
    alerte = [t["type"] for t in cur["types"] if t["usage"] >= USAGE_MIN and t["etat"] in ("en forme", "affaibli")]
    by = {t["type"]: t for t in cur["types"]}
    main_ = max(cur["types"], key=lambda t: t["usage"])
    forme = sorted([t for t in cur["types"] if t["usage"] >= USAGE_MIN], key=lambda t: -t["wr"])
    data = {"DAY": str(day), "SEASON": start.strftime("%Y-%m"), "START": start.isoformat(), "PERIODE": cur, "REF": {k: ref[k] for k in ("debut", "fin", "parties", "decks", "diversite")},
            "CONSTAT": {"etat": "à surveiller" if alerte else "bonne santé", "types": alerte},
            "PLUS_JOUE": main_["type"], "MEILLEUR": forme[0]["type"], "MOINS_BON": forme[-1]["type"],
            "REGLES": {"marge_forme": MARGE_FORME, "usage_min": USAGE_MIN, "div_n": DIV_N},
            "CARDS": [{"key": k, "name": T.META[str(T.ID[c])]["fr"]} for c, k in KEYS.items()]}
    print("window.BILAN = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")


if __name__ == "__main__":
    if sys.argv[1] == "--reference":
        d0, d1 = (dt.date.fromisoformat(x) for x in sys.argv[2:4])
        r = periode(d0, d1); (HERE / f"reference_{d0}_{d1}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1))
        print("référence écrite", r["parties"], "parties", r["diversite"]["distincts_1000"], r["diversite"]["top100"])
    else:
        main(sys.argv[1])
