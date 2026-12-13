"""Types de deck (D155) : chaque deck reçoit UN type, par règles fixes sur les rôles de ses cartes (motion/roles.json, D154)
et son coût moyen. Choix éditorial ; le calcul est déterministe et rejouable (P2).

Règles, dans l'ordre (la première qui s'applique l'emporte) :
1. Siège : une carte Siège (Arc-X, Mortier).
2. Beatdown : un Bulldozer.
3. Appât : Fût à gobelins + au moins 2 cartes « cycle et essaims » ou la Princesse.
4. Cycle : un Bélier, coût moyen ≤ CYCLE_MAX (3,0 : p10–p15 du Top 1000, mesuré les 11 et 12/12).
5. Pression au pont : un Bélier, coût moyen > CYCLE_MAX.
6. Contrôle : un Artificier.
7. Sans win condition : aucune carte du groupe win conditions.
Étiquette « hybride » : win conditions d'au moins 2 familles (Bulldozers, Béliers, Artificiers, Siège).
Coût moyen : cartes du catalogue de l'API ayant un coût (Miroir et cartes d'événement exclus).

Mesure : `python3 -I motion/decks/types.py 2026-12-11 2026-12-12` (archive brute de la collecte, comme les Pionniers :
combats Path of Legends du jour, dédoublonnés, deux decks par combat, sans pondération ; passages de J − 8 h à J+1 + 8 h).
"""
import datetime as dt, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
META = json.loads((ROOT / "motion" / "cartes.json").read_text())
CATALOG = {c["id"]: c for c in json.loads((ROOT / "data" / "cards" / "catalog.json").read_text())["items"]}
ROLES = json.loads((ROOT / "motion" / "roles.json").read_text())
ID = {v["en"]: int(k) for k, v in META.items()}
ROLE = {ID[n]: c["id"] for g in ROLES["groupes"] for c in g["categories"] for n in c["cartes"]}
WIN = {"bulldozers", "beliers", "artificiers", "siege"}
GOBLIN_BARREL, PRINCESS = ID["Goblin Barrel"], ID["Princess"]
CYCLE_MAX = 3.0
TYPES = ["Beatdown", "Pression au pont", "Cycle", "Contrôle", "Siège", "Appât", "Sans win condition"]


def elixir(deck):
    v = [CATALOG[c]["elixirCost"] for c in deck if c in CATALOG and CATALOG[c].get("elixirCost") is not None]
    return sum(v) / len(v)


def classify(deck):
    """deck : ids des 8 cartes. Renvoie (type, hybride, coût moyen)."""
    fam = {ROLE.get(c) for c in deck} & WIN; e = elixir(deck)
    if "siege" in fam: t = "Siège"
    elif "bulldozers" in fam: t = "Beatdown"
    elif GOBLIN_BARREL in deck and sum(1 for c in deck if ROLE.get(c) == "cycle" or c == PRINCESS) >= 2: t = "Appât"
    elif "beliers" in fam: t = "Cycle" if e <= CYCLE_MAX else "Pression au pont"
    elif "artificiers" in fam: t = "Contrôle"
    else: t = "Sans win condition"
    return t, len(fam) >= 2, e


def mesure(days):
    sys.path.insert(0, str(ROOT / "motion" / "pionniers")); import jour as P
    days = [dt.date.fromisoformat(d) for d in days]
    files = P.runs(dt.datetime.combine(min(days), dt.time(0), dt.timezone.utc) - P.LAG,
                   dt.datetime.combine(max(days) + dt.timedelta(days=1), dt.time(0), dt.timezone.utc) + P.LAG)
    fr = lambda c: META.get(str(c), {}).get("fr") or str(c)
    for d in days:
        # fenêtre fixe par jour (comme les Pionniers) : passages de J 00:00 − 8 h à J+1 00:00 + 8 h, quelles que soient
        # les autres dates demandées (sinon un jour gagne les combats relevés tard par les passages suivants)
        lo = dt.datetime.combine(d, dt.time(0), dt.timezone.utc); w = [f for f in files if lo - P.LAG <= P.stamp(f.name) < lo + dt.timedelta(days=1) + P.LAG]
        nb, decks = P.day_decks(d, P.season_start(d), w)
        decks = [list(x) for x in decks if len(x) == 8]; cl = [classify(x) for x in decks]; n = len(decks)
        print(f"{d} : {nb} parties, {n} decks ; hybrides {sum(h for _, h, _ in cl) / n * 100:.1f} %")
        T = Counter(t for t, _, _ in cl)
        for t in TYPES:
            sub = [x for x, c in zip(decks, cl) if c[0] == t]
            W = Counter(c for x in sub for c in x if ROLE.get(c) in WIN)
            print(f"  {t:20s} {T[t] / n * 100:5.1f} %  coût {sum(elixir(x) for x in sub) / max(1, len(sub)):.2f}  "
                  + ", ".join(f"{fr(c)} {k / max(1, len(sub)) * 100:.0f} %" for c, k in W.most_common(4)))


if __name__ == "__main__":
    mesure(sys.argv[1:])
