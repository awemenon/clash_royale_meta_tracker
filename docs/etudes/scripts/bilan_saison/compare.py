import json, sys
from decimal import Decimal
r = json.load(open(sys.argv[1])); s = json.load(open(sys.argv[2]))
mine = {(t["day"], t["segment"]): t for t in r["totals"] if t["season_id"] == "2026-11"}
pub = {(t["day"], t["segment"]): t for t in s["totals"]}
exact = diff = 0; rows = []
for k in sorted(pub):
    p = pub[k]; m = mine.get(k)
    if m is None: rows.append((k, "absent", p["sides_raw"])); continue
    ds = int(m["sides_raw"]) - p["sides_raw"]; dd = float(Decimal(m["decks"])) - p["decks"]
    if ds == 0 and abs(dd) < 1e-6: exact += 1
    else: diff += 1; rows.append((k, ds, round(dd, 3), p["sides_raw"]))
print("exact", exact, "diff", diff)
for x in rows: print(x)
print(json.dumps(r["diversity"]))
print({k:v for k,v in r["battles_per_day"].items()})
