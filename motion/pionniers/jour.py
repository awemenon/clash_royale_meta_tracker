"""Données des « Pionniers de la saison » (D152) : quotidienne de début de saison, tant que le Top 1000 n'est pas rempli.

`python motion/pionniers/jour.py 2026-12-08 > motion/pionniers/jour_2026-12-08.js` (chargé par pionniers.html)

Source : l'archive brute des passages de collecte (release `archive-AAAA-MM` du dépôt, un `run-*.jsonl.gz` par passage,
téléchargé dans motion/pionniers/cache/, non versionné). Les données publiées n'ont ni la taille du classement ni les decks
complets ; l'archive a les deux.
- RANKED : nombre de joueurs du classement Path of Legends (pages `ranking_page`) au dernier passage commencé le jour J.
- Combats : type `pathOfLegend`, `battleTime` le jour J (UTC) et après le début de la saison (premier lundi, 08:00 UTC),
  dédoublonnés par `battle_id` ; les deux decks de chaque combat (joueurs classés et leurs adversaires), **sans pondération**.
- Roi des barbares : part des decks qui le contiennent (chaque jour de la saison jusqu'à J : courbe) ; ses 5 compagnons =
  cartes les plus fréquentes dans ses decks (part de ses decks qui les contiennent).
- Évolution de la Reine des archères : decks où la Reine porte `evolutionLevel` ≥ 1 (0 tant que l'API ne la signale pas) ;
  `evo_share` = part de ses decks où elle est évoluée, `usage` = part des decks qui contiennent la Reine.
"""
import datetime as dt, gzip, json, subprocess, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "motion" / "pionniers" / "cache"
REPO = "awemenon/clash_royale_meta_tracker"
META = json.loads((ROOT / "motion" / "cartes.json").read_text())
CATALOG = {c["id"]: c for c in json.loads((ROOT / "data" / "cards" / "catalog.json").read_text())["items"]}
KING, QUEEN = 26000108, 26000072
LAG = dt.timedelta(hours=8)          # combats du jour J encore relevés par les passages du lendemain matin
MIN_DECKS = 30


def season_start(day):
    first = day.replace(day=1)
    monday = first + dt.timedelta(days=(7 - first.weekday()) % 7)
    if day < monday:  # avant le premier lundi : saison du mois précédent
        prev = (first - dt.timedelta(days=1)).replace(day=1)
        monday = prev + dt.timedelta(days=(7 - prev.weekday()) % 7)
    return dt.datetime.combine(monday, dt.time(8), dt.timezone.utc)


def stamp(name):  # run-265-20261209T081844Z.jsonl.gz
    return dt.datetime.strptime(name.split("-")[2].split(".")[0], "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)


def runs(t0, t1):
    """Passages commencés dans [t0, t1[ : téléchargés au besoin depuis les releases du dépôt."""
    CACHE.mkdir(parents=True, exist_ok=True)
    out = []
    for m in sorted({t0.strftime("%Y-%m"), (t1 - dt.timedelta(seconds=1)).strftime("%Y-%m")}):
        assets = json.loads(subprocess.run(["gh", "api", f"repos/{REPO}/releases/tags/archive-{m}", "--jq", "[.assets[]|{id,name}]"],
                                           capture_output=True, text=True, check=True).stdout)
        for a in assets:
            if not a["name"].startswith("run-") or not (t0 <= stamp(a["name"]) < t1): continue
            f = CACHE / a["name"]
            if not f.exists():
                b = subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream", f"repos/{REPO}/releases/assets/{a['id']}"],
                                   capture_output=True, check=True).stdout
                f.with_suffix(".part").write_bytes(b); f.with_suffix(".part").rename(f)
            out.append(f)
    return sorted(out, key=lambda f: stamp(f.name))


def lines(f):
    with gzip.open(f, "rt") as fh:
        for l in fh: yield json.loads(l)


def card(cid, **kw):
    m, c = META.get(str(cid), {}), CATALOG[cid]
    return {"id": cid, "key": m.get("key"), "name": m.get("fr") or c["name"], "name_fr": bool(m.get("fr")),
            "elixir": c["elixirCost"], "rarity": c["rarity"], "type": m.get("type", "troop"), **kw}


def day_decks(day, start, files):
    seen, decks = set(), []
    lo = max(start, dt.datetime.combine(day, dt.time(0), dt.timezone.utc)); hi = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(0), dt.timezone.utc)
    for f in files:
        for o in lines(f):
            if o["kind"] != "battle": continue
            b = o["body"]
            if b.get("type") != "pathOfLegend" or o["battle_id"] in seen: continue
            t = dt.datetime.strptime(b["battleTime"], "%Y%m%dT%H%M%S.%fZ").replace(tzinfo=dt.timezone.utc)
            if not lo <= t < hi: continue
            seen.add(o["battle_id"])
            for side in b["team"] + b["opponent"]:
                decks.append({c["id"]: c.get("evolutionLevel") for c in side["cards"]})
    return len(seen), decks


def main(day):
    day = dt.date.fromisoformat(day); start = season_start(day)
    d0 = dt.datetime.combine(day, dt.time(0), dt.timezone.utc)
    files = runs(max(start - LAG, start.replace(hour=0)), d0 + dt.timedelta(days=1) + LAG)
    same_day = [f for f in files if stamp(f.name).date() == day]
    assert same_day, f"aucun passage de collecte le {day}"
    last = same_day[-1]
    ranked = sum(len(o["body"]["items"]) for o in lines(last) if o["kind"] == "ranking_page")
    curve = []
    d = start.date()
    while d <= day:
        n_b, decks = day_decks(d, start, files)
        k = [x for x in decks if KING in x]
        curve.append({"day": d.isoformat(), "decks": len(decks), "king": len(k), "usage": round(len(k) / len(decks), 6) if decks else None,
                      "hours": round((min(dt.datetime.combine(d + dt.timedelta(days=1), dt.time(0), dt.timezone.utc), d0 + dt.timedelta(days=1))
                                      - max(start, dt.datetime.combine(d, dt.time(0), dt.timezone.utc))).total_seconds() / 3600)})
        if d == day: battles, today = n_b, decks
        d += dt.timedelta(days=1)
    kd = [x for x in today if KING in x]
    assert len(kd) >= MIN_DECKS, f"Roi des barbares : {len(kd)} decks seulement (< {MIN_DECKS})"
    comp = Counter(y for x in kd for y in x if y != KING).most_common(5)
    qd = [x for x in today if QUEEN in x]; qe = [x for x in qd if (x[QUEEN] or 0) >= 1]
    data = {"DAY": day.isoformat(), "SEASON_START": start.isoformat().replace("+00:00", "Z"),
            "RANKED": {"count": ranked, "at": stamp(last.name).isoformat().replace("+00:00", "Z"), "target": 1000},
            "BATTLES": battles, "DECKS": len(today),
            "KING": card(KING, usage=round(len(kd) / len(today), 6), decks=len(kd), curve=curve),
            "COMPANIONS": [card(y, share=round(n / len(kd), 6), decks=n) for y, n in comp],
            "QUEEN": card(QUEEN, decks=len(qd), evo_decks=len(qe), usage=round(len(qd) / len(today), 6),
                          evo_share=round(len(qe) / len(qd), 6) if qd else None, evo_available=bool(qe) or bool(CATALOG[QUEEN].get("maxEvolutionLevel")))}
    data["CARDS"] = [data["KING"], *data["COMPANIONS"], data["QUEEN"]]
    print("window.PIONNIERS = " + json.dumps(data, ensure_ascii=False, indent=1) + ";")


if __name__ == "__main__":
    main(sys.argv[1])
