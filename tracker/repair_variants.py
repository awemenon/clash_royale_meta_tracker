"""Réparation D99 (E1) : `variants_a/b` des combats écrits avant le correctif de M14 v2.12.

Avant le correctif (lot L84), `normalize.card_variant` rangeait tout `evolutionLevel ≥ 1` en
évolution : un héros (`evolutionLevel = 2`) était stocké `1`, et une valeur inconnue (≥ 3) aussi.
Les autres colonnes de `battles` sont justes. Le JSON brut de chaque combat est dans l'archive M16
du passage qui l'a créé (`kind: battle`, avec le `battle_id` rattaché), ce qui permet de recalculer
`variants_*` sans rien deviner.

Étapes :
1. **Plan** (pur, `plan_one` / `plan_archive`) : pour chaque combat archivé présent en base, on renormalise chaque
   JSON archivé (un par observateur) et on ne garde que ceux dont le contenu (type, tags, couronnes,
   decks) est celui de la ligne. Puis :
   - ligne déjà égale à la nouvelle règle → `ok` (rien à faire ; c'est le cas après réparation :
     idempotent) ;
   - ligne égale à l'**ancienne** règle appliquée à ce JSON → `fix` (ancienne valeur → nouvelle) ;
   - sinon `mismatch` (ligne écrite par autre chose : on n'y touche pas) ; JSON du même combat
     dont la nouvelle règle donne des valeurs différentes → `ambiguous` (jamais modifié) ; aucun
     JSON au contenu de la ligne → `mismatch` ; combat absent de la base
     (purgé, ou passage non écrit) → `absent`.
2. **Écriture** (`Storage.repair_battle_variants`) : compare-and-set sur `variants_a/b` seulement,
   en une transaction. Une ligne modifiée entre le plan et l'écriture n'est pas touchée. C'est la
   seule exception à M10 (« ne jamais réécrire un combat existant »), décidée par D99.
3. **Recalcul** (`recompute`, comptes pondérés D108, colonnes `_w2`, `sides_raw`, `method` ; comparaison
   des colonnes en `Decimal`) : `card_daily_stats` / `card_daily_totals` de la fenêtre normale
   `D − CARD_STATS_RECOMPUTE_DAYS … D` (M41) et des jours corrigés qui ont **déjà** des lignes,
   sans les jours figés (coupure effective M27) ; un jour jamais calculé n'est pas créé. Les tables seulement : la publication
   (snapshot, séries) est faite par `site-data.yml`, relancé ensuite.

`--dry-run` : plan, puis recalcul **en mémoire** avec les corrections appliquées, comparé aux
tables ; rien n'est écrit. Le rapport sépare les lignes dont seules les colonnes de variantes
changent de celles dont une autre colonne changerait (combats arrivés après le dernier calcul d'un
jour sorti de la fenêtre M41).

Usage : `python -m tracker.repair_variants --storage postgres --archives DOSSIER [--dry-run]`.
"""

from __future__ import annotations

import sys
import traceback
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from tracker import analyze, cli, config
from tracker.collect import REPLAY_GLOB, load_archive
from tracker.models import BattleRow, VariantFix
from tracker.normalize import _is_int, classify_entry, normalize_battle, normalize_tag, pack_variants
from tracker.season_cutoff import effective_cutoff, pending_reset_day

# Colonnes de `card_daily_*` qui dépendent des variantes (M31) : les seules que la réparation doit
# changer. Toute autre différence est signalée à part.
VARIANT_COLUMNS = frozenset({"evo_appearances", "hero_appearances", "variant_known"})
_IGNORED_COLUMNS = frozenset({"computed_at", "config_hash"})
_DAY = timedelta(days=1)

# Statuts du plan, par combat archivé.
OK, FIX, MISMATCH, AMBIGUOUS, ABSENT = "ok", "fix", "mismatch", "ambiguous", "absent"


def legacy_card_variant(card: Mapping[str, Any]) -> int | None:
    """Règle **antérieure** au correctif (code jusqu'à L84 exclu), gardée pour la seule vérification
    de la réparation : absent → 0 ; non entier ou négatif → `None` ; 0 → 0 ; ≥ 1 → 1."""
    evolution = card.get("evolutionLevel")
    if evolution is None:
        return 0
    if not _is_int(evolution) or evolution < 0:
        return None
    return 1 if evolution >= 1 else 0


def legacy_variants(entry: Mapping[str, Any]) -> tuple[int | None, int | None]:
    """`(variants_a, variants_b)` d'une entrée retenue selon l'ancienne règle (orientation M8)."""
    sides = sorted((entry["team"][0], entry["opponent"][0]), key=lambda p: normalize_tag(p["tag"]))
    a, b = (pack_variants(sorted(p["cards"], key=lambda c: c["id"]), legacy_card_variant) for p in sides)
    return a, b


def _same_content(row: BattleRow, stored: BattleRow) -> bool:
    return (row.battle_type, row.tag_a, row.tag_b, row.crowns_a, row.crowns_b, row.deck_a, row.deck_b) == (
        stored.battle_type, stored.tag_a, stored.tag_b, stored.crowns_a, stored.crowns_b, stored.deck_a,
        stored.deck_b)


def plan_one(stored: BattleRow | None, sources: Sequence[tuple[str, Any]]) -> tuple[str, VariantFix | None]:
    """Statut d'un combat archivé et, si `fix`, la correction à appliquer (pur)."""
    if stored is None:
        return ABSENT, None
    current = (stored.variants_a, stored.variants_b)
    candidates: list[tuple[tuple[int | None, int | None], tuple[int | None, int | None]]] = []
    for observer, entry in sources:
        if classify_entry(entry) is not None:
            continue
        row = normalize_battle(entry, observer, {}, None)
        if _same_content(row, stored):
            candidates.append(((row.variants_a, row.variants_b), legacy_variants(entry)))
    if not candidates:
        return MISMATCH, None
    news = {new for new, _ in candidates}
    if len(news) > 1:
        return AMBIGUOUS, None  # JSON du même combat lus différemment : on ne sait pas lequel est en base
    (new_a, new_b), = news
    if (new_a, new_b) == current:
        return OK, None
    if all(legacy != current for _, legacy in candidates):
        return MISMATCH, None
    return FIX, VariantFix(stored.battle_id, current[0], current[1], new_a, new_b)


@dataclass
class Plan:
    status: Counter[str] = field(default_factory=Counter)
    fixes: dict[int, VariantFix] = field(default_factory=dict)
    fix_days: Counter[date] = field(default_factory=Counter)  # combats corrigés par jour UTC
    hero_cards_fixed: int = 0  # cartes passées de 1 à 2
    unknown_sides: int = 0  # côtés passés d'une valeur à vide (evolutionLevel ≥ 3)
    archives: int = 0
    samples: dict[str, list[int]] = field(default_factory=dict)  # quelques ids par statut anormal


def _count_cards(old: int | None, new: int | None) -> tuple[int, int]:
    """(cartes 1 → 2, côté devenu inconnu) entre deux valeurs compactées."""
    if old == new:
        return 0, 0
    if new is None:
        return 0, 1
    if old is None:
        return 0, 0
    mask = (1 << config.VARIANT_BITS) - 1
    heroes = sum(
        1 for i in range(config.DECK_SIZE)
        if (old >> (i * config.VARIANT_BITS)) & mask == 1 and (new >> (i * config.VARIANT_BITS)) & mask == 2
    )
    return heroes, 0


def plan_archive(
    plan: Plan, battles: Mapping[int, Sequence[tuple[str, Any]]], stored: Mapping[int, BattleRow],
    since: datetime | None = None,
) -> None:
    """Ajoute au plan les combats d'une archive (`load_archive(...).battles`) ; pur sur `stored`."""
    plan.archives += 1
    for battle_id, sources in battles.items():
        row = stored.get(battle_id)
        if row is not None and since is not None and row.battle_time < since:
            plan.status["before_since"] += 1
            continue
        status, fix = plan_one(row, sources)
        plan.status[status] += 1
        if status in (MISMATCH, AMBIGUOUS):
            plan.samples.setdefault(status, [])
            if len(plan.samples[status]) < 5:
                plan.samples[status].append(battle_id)
        if fix is None or battle_id in plan.fixes:
            continue
        assert row is not None
        plan.fixes[battle_id] = fix
        plan.fix_days[row.battle_time.date()] += 1
        for old, new in ((fix.old_a, fix.new_a), (fix.old_b, fix.new_b)):
            heroes, unknown = _count_cards(old, new)
            plan.hero_cards_fixed += heroes
            plan.unknown_sides += unknown


def archive_files(paths: Iterable[str | Path]) -> list[Path]:
    """Fichiers d'archive (`REPLAY_GLOB` dans un dossier), triés, sans doublon."""
    files: list[Path] = []
    for item in paths:
        path = Path(item)
        if path.is_dir():
            files.extend(sorted(path.glob(REPLAY_GLOB)))
        elif path.is_file():
            files.append(path)
        else:
            raise FileNotFoundError(f"archive introuvable : {path}")
    return list(dict.fromkeys(files))


def build_plan(storage: Any, paths: Iterable[str | Path], since: datetime | None = None) -> Plan:
    """Lit les archives une à une (mémoire bornée par une archive) et construit le plan."""
    plan = Plan()
    for path in archive_files(paths):
        run = load_archive(path)
        stored = storage.get_battles(run.battles)
        plan_archive(plan, run.battles, stored, since)
    return plan


# --------------------------------------------------------------------------- recalcul


def _row_key(row: Mapping[str, Any], key: Sequence[str]) -> tuple[Any, ...]:
    return tuple(str(row[k]) for k in key)


def diff_rows(
    old: Iterable[Mapping[str, Any]], new: Iterable[Mapping[str, Any]], key: Sequence[str]
) -> dict[str, int]:
    """Lignes ajoutées, retirées, changées sur les variantes seulement, changées ailleurs."""
    before = {_row_key(r, key): r for r in old}
    after = {_row_key(r, key): r for r in new}
    out = Counter(added=len(after.keys() - before.keys()), removed=len(before.keys() - after.keys()))
    for k in after.keys() & before.keys():
        cols = {c for c in after[k] if c not in _IGNORED_COLUMNS and c not in key
                and _json(after[k][c]) != _json(before[k].get(c))}
        if not cols:
            continue
        out["variants_only" if cols <= VARIANT_COLUMNS else "other_columns"] += 1
    return dict(out)


def _json(value: Any) -> Any:
    return value.isoformat() if isinstance(value, (date, datetime)) else value


def select_days(
    storage: Any, reference: date, cutoff: datetime, first_day: date | None, pending_reset: date | None,
) -> list[date]:
    """Jours à recalculer : la fenêtre normale de M41 (`analyze.recompute_days`), plus les jours de
    `first_day … D` qui ont **déjà** une ligne `card_daily_totals`, sans les jours figés (`< C`).

    Un jour sans ligne n'est jamais créé : M41 ne l'a pas calculé (par exemple les jours antérieurs
    au premier passage, dont la collecte n'a lu que la fin des logs) ; la réparation ne change que ce
    qui a été publié."""
    days = set(analyze.recompute_days(reference, cutoff, pending_reset=pending_reset))
    if first_day is not None and first_day <= reference:
        _, totals = storage.get_card_daily(first_day, reference + _DAY)
        days |= {d for d in (analyze._as_date(r["day"]) for r in totals) if analyze.day_start(d) >= cutoff}
    return sorted(days)


def recompute(
    storage: Any, now: datetime, first_day: date | None, fixes: Mapping[int, VariantFix], *, dry_run: bool,
) -> dict[str, Any]:
    """Recalcule `card_daily_*` de `first_day` (au plus tôt) à `D`, sans les jours figés (M27).

    Mêmes fonctions que `analyze.run_collect` (`compute_daily`, `daily_rows`, invariants M33).
    En `dry_run`, les corrections `fixes` sont appliquées en mémoire aux combats lus et rien n'est
    écrit ; sinon les tables des jours sont remplacées (`upsert_card_daily`)."""
    state = effective_cutoff(storage, now)
    runs = storage.list_runs(state.effective - _DAY, now + timedelta(microseconds=1))
    exploited = [r.started_at for r in runs if r.status in analyze._EXPLOITED]
    reference = analyze.reference_day(exploited)
    out: dict[str, Any] = {"reference_day": None, "days": [], "stats": {}, "totals": {}}
    if reference is None:
        return out
    days = select_days(storage, reference, state.effective, first_day, pending_reset_day(state, now))
    out.update(reference_day=reference.isoformat(), days=[d.isoformat() for d in days])
    if not days:
        return out
    battles = storage.battles_between(analyze.day_start(days[0]), analyze.day_start(days[-1]) + _DAY)
    if dry_run:
        battles = [replace(b, variants_a=fixes[b.battle_id].new_a, variants_b=fixes[b.battle_id].new_b)
                   if b.battle_id in fixes else b for b in battles]
    wanted = set(days)
    counts = analyze.compute_daily(battles)  # D108 : poids par (joueur, jour UTC), jours indépendants
    stats, totals = analyze.daily_rows(counts, config.config_hash(), now)
    stats = [r for r in stats if r["day"] in wanted]  # jours non contigus : rien hors de `days`
    totals = [r for r in totals if r["day"] in wanted]
    exact_stats, exact_totals = analyze.daily_rows(counts, "", now, exact=True)
    errors = analyze.check_invariants([r for r in exact_stats if r["day"] in wanted],
                                      [r for r in exact_totals if r["day"] in wanted], exact=True,
                                      player_days=counts.player_days) + analyze.check_invariants(stats, totals)
    if errors:
        raise RuntimeError(f"invariants M33 violés : {errors[:5]}")
    old_stats, old_totals = storage.get_card_daily(days[0], days[-1] + _DAY)
    old_stats = [r for r in old_stats if analyze._as_date(r["day"]) in wanted]
    old_totals = [r for r in old_totals if analyze._as_date(r["day"]) in wanted]
    # M41 v2.13 : lignes d'une autre méthode (bascule D108 non faite) → toutes leurs colonnes changent
    out["methods_before"] = sorted({r.get("method") or analyze.LEGACY_METHOD for r in (*old_stats, *old_totals)})
    out["stats"] = diff_rows(old_stats, stats, ("season_id", "day", "segment", "card_id"))
    out["totals"] = diff_rows(old_totals, totals, ("season_id", "day", "segment"))
    out["hero_appearances"] = sum(r["hero_appearances"] for r in stats)
    out["evo_appearances"] = sum(r["evo_appearances"] for r in stats)
    out["evo_appearances_before"] = sum(r["evo_appearances"] for r in old_stats)
    out["hero_appearances_before"] = sum(r["hero_appearances"] for r in old_stats)
    if not dry_run:
        storage.upsert_card_daily(days, stats, totals)
    return out


# --------------------------------------------------------------------------- CLI


def _parse_day(value: str) -> date:
    return date.fromisoformat(value)


def run(storage: Any, archives: Sequence[str], now: datetime, *, dry_run: bool, since: date | None,
        skip_analyze: bool) -> dict[str, Any]:
    since_t = analyze.day_start(since) if since is not None else None
    plan = build_plan(storage, archives, since_t)
    applied = 0
    if not dry_run and plan.fixes:
        applied = storage.repair_battle_variants(plan.fixes.values())
    summary: dict[str, Any] = {
        "dry_run": dry_run, "archives": plan.archives, "status": dict(sorted(plan.status.items())),
        "fixes_planned": len(plan.fixes), "fixes_applied": applied, "hero_cards_fixed": plan.hero_cards_fixed,
        "sides_unknown": plan.unknown_sides,
        "fix_days": {d.isoformat(): n for d, n in sorted(plan.fix_days.items())}, "samples": plan.samples,
    }
    if not skip_analyze:
        first = min(plan.fix_days) if plan.fix_days else since
        if since is not None and first is not None:
            first = max(first, since)
        summary["analyze"] = recompute(storage, now, first, plan.fixes, dry_run=dry_run)
    return summary


def _print(summary: Mapping[str, Any]) -> None:
    mode = "SIMULATION (--dry-run, rien n'est écrit)" if summary["dry_run"] else "ÉCRITURE"
    print(f"repair_variants : {mode}")
    print(f"  archives lues : {summary['archives']} ; combats archivés par statut : {summary['status']}")
    print(f"  corrections : {summary['fixes_planned']} prévues, {summary['fixes_applied']} appliquées ; "
          f"cartes évolution → héros : {summary['hero_cards_fixed']} ; côtés devenus inconnus : "
          f"{summary['sides_unknown']}")
    print(f"  combats corrigés par jour : {summary['fix_days']}")
    if summary["samples"]:
        print(f"  exemples (battle_id) non corrigés : {summary['samples']}")
    a = summary.get("analyze")
    if a is not None:
        print(f"  analyze : D = {a['reference_day']} ; jours recalculés {a['days']}")
        print(f"    card_daily_stats : {a['stats']} ; card_daily_totals : {a['totals']}")
        if a.get("methods_before") and a["methods_before"] != [config.CARD_STATS_METHOD]:
            cli.gh_warning(f"repair_variants : lignes existantes de méthode {a['methods_before']} (bascule D108 "
                           f"non faite ?) : toutes leurs colonnes changent ; voir ARCHITECTURE §11.10")
        if a.get("days"):
            print(f"    evo_appearances {a['evo_appearances_before']} → {a['evo_appearances']} ; "
                  f"hero_appearances {a['hero_appearances_before']} → {a['hero_appearances']}")
    for status in (MISMATCH, AMBIGUOUS):
        if summary["status"].get(status):
            cli.gh_warning(f"repair_variants : {summary['status'][status]} combats {status}, non modifiés")
    if a is not None and (a.get("stats", {}).get("other_columns") or a.get("totals", {}).get("other_columns")):
        cli.gh_warning("repair_variants : le recalcul change aussi des colonnes hors variantes "
                       "(combats arrivés après le dernier calcul d'un jour) ; voir le résumé")


def main(argv: list[str] | None = None, now: datetime | None = None) -> int:
    parser = cli.base_parser("tracker.repair_variants",
                             "Réparation D99 : variants_a/b depuis l'archive M16, puis card_daily_*.")
    parser.add_argument("--storage", choices=["files", "postgres"], default="postgres")
    parser.add_argument("--data-dir", help="répertoire du stockage fichiers")
    parser.add_argument("--archives", nargs="+", help="archives M16 (fichiers ou dossiers)")
    parser.add_argument("--dry-run", action="store_true", help="plan et recalcul en mémoire, rien n'est écrit")
    parser.add_argument("--since", type=_parse_day, help="ignorer les combats antérieurs à ce jour (AAAA-MM-JJ)")
    parser.add_argument("--skip-analyze", action="store_true", help="ne pas recalculer card_daily_*")
    parser.add_argument("--now", help="instant de calcul ISO 8601 (défaut : maintenant)")
    args = parser.parse_args(argv)
    if args.check:
        return cli.run_check(parser.prog)
    if not args.archives:
        parser.error("--archives est obligatoire")
    if args.storage == "files" and not args.data_dir:
        parser.error("--storage files exige --data-dir")
    try:
        current = now or analyze._parse_now(args.now)
    except ValueError as exc:
        parser.error(str(exc))
    try:
        from tracker.storage import open_storage

        storage = open_storage(args.storage, args.data_dir)
        try:
            summary = run(storage, args.archives, current, dry_run=args.dry_run, since=args.since,
                          skip_analyze=args.skip_analyze)
        finally:
            storage.close()
        _print(summary)
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc(file=sys.stderr)
        cli.gh_error(f"tracker.repair_variants : échec ({type(exc).__name__})")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
