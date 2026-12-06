"""T60 — rejeu de saison en flux, horloge du passage (M50 v2.17, M10, M11, M16 ; ARCHITECTURE §12.2, §5.2).

Aucun réseau. Les archives sont produites par de vraies collectes hors ligne (transport simulé de
`tracker.fake_api`) sur des « mondes » synthétiques écrits dans `tmp_path` : classement d'une page et
battlelogs fabriqués à partir de l'entrée type de `tests/fixtures/battlelog_20RQJ8PY.json`.

Saison `2026-11` : debut(s) = 2026-11-02 08:00, debut(s + 1) = 2026-12-07 08:00 (d_R' = 2026-12-07),
purge calendaire de novembre le 2026-12-10 08:00. Passages d'origine (`PASSAGES`) :

- P0 2026-11-01 20:17 : avant `date(debut(s))` 00:00 → hors fenêtre, jamais lu ;
- P1 2026-11-02 00:17 : un combat d'octobre (antérieur à la coupure de l'époque, écarté par les deux
  rejeux) et un combat du 02/11 05:00 (jour partiel, poids M30) ;
- P2 2026-11-20 10:17 : combat A–C vu des deux côtés avec Δt = 1 s (fusion M11 dans le passage),
  combat A–X avec X hors classement (rang vide) ;
- P3 2026-11-20 12:17 : X classé revoit A–X (1 s plus tard, rattaché) → rang rempli par un passage
  ultérieur ;
- P4 2026-12-07 10:17 : combats du 07/12 à 07:00 (dans la saison) et à 09:00 (`d_R'` après 08:00) ;
- P5 2026-12-08 10:17 : combat du 08/12 (jour > d_R', jeté) ;
- P6 2026-12-10 02:17:30 : `last_run` ; apporte un combat du 06/12 arrivé tard ;
- P7 2026-12-10 10:17 : après `last_run` → jamais lu.
"""

import copy
import json
from dataclasses import astuple, fields
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import FIXTURES, TAG_A, TAG_B, TAG_D, load_fixture
from test_collect import run
from tracker import collect, config, season_replay
from tracker.archive import ArchiveWriter, read_archive
from tracker.models import BattleRow, RunMetrics
from tracker.season_replay import SeasonReplayError
from tracker.storage.files import FileStorage

UTC = timezone.utc
SEASON = "2026-11"
TAG_C = "#YVJ2C8Q0"
TAG_X = "#PPGQ2RLV"
AFTER_PURGE = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)  # horloge réelle du rejeu : saison purgée

LAST_RUN = datetime(2026, 12, 10, 2, 17, 30, tzinfo=UTC)
P2_AT = datetime(2026, 11, 20, 10, 17, tzinfo=UTC)
P3_AT = datetime(2026, 11, 20, 12, 17, tzinfo=UTC)
T_AC = datetime(2026, 11, 20, 9, 0, 0, tzinfo=UTC)
T_AX = datetime(2026, 11, 20, 9, 30, 0, tzinfo=UTC)
T_LATE = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)


def at(*args) -> datetime:
    return datetime(*args, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Mondes synthétiques
# ---------------------------------------------------------------------------

_TEMPLATE = load_fixture("battlelog_20RQJ8PY.json")[0]  # A–B, `pathOfLegend`, decks complets


def entry(t: datetime, observer: str, opponent: str, crowns: tuple[int, int] = (1, 0)) -> dict:
    """Entrée de battlelog vue par `observer` ; decks attribués par ordre des tags (miroir cohérent),
    `crowns` = (couronnes de `observer`, couronnes de `opponent`)."""
    e = copy.deepcopy(_TEMPLATE)
    low, high = sorted((observer, opponent))
    sides = {low: copy.deepcopy(_TEMPLATE["team"][0]), high: copy.deepcopy(_TEMPLATE["opponent"][0])}
    for tag, side in sides.items():
        side["tag"] = tag
    sides[observer]["crowns"], sides[opponent]["crowns"] = crowns
    e["team"], e["opponent"] = [sides[observer]], [sides[opponent]]
    e["battleTime"] = t.strftime("%Y%m%dT%H%M%S.000Z")
    return e


def world(root: Path, ranked: list[str], logs: dict[str, list[dict]]) -> Path:
    root.mkdir(parents=True)
    items = [{"tag": tag, "name": f"P{i}", "expLevel": 70, "eloRating": 3400 - i, "rank": i}
             for i, tag in enumerate(ranked, start=1)]
    (root / "ranking_page_1.json").write_text(json.dumps({"items": items, "paging": {"cursors": {}}}),
                                              encoding="utf-8")
    for name in ("error_404.json", "error_403.json", "error_429.json"):
        (root / name).write_bytes((FIXTURES / name).read_bytes())
    for tag, log in logs.items():
        (root / f"battlelog_{tag.lstrip('#')}.json").write_text(json.dumps(log), encoding="utf-8")
    return root


def passages(with_old: bool = True) -> list[tuple[datetime, list[str], dict[str, list[dict]]]]:
    old = [entry(at(2026, 10, 3, 10, 0), TAG_A, TAG_B)] if with_old else []
    return [
        (at(2026, 11, 1, 20, 17), [TAG_A, TAG_B], {TAG_A: [entry(at(2026, 11, 1, 19, 0), TAG_A, TAG_B)]}),
        (at(2026, 11, 2, 0, 17), [TAG_A, TAG_B],
         {TAG_A: [entry(at(2026, 11, 2, 5, 0), TAG_A, TAG_B), *old]}),
        (P2_AT, [TAG_A, TAG_B, TAG_C],
         {TAG_A: [entry(T_AX, TAG_A, TAG_X), entry(T_AC, TAG_A, TAG_C, (3, 1))],
          TAG_C: [entry(T_AC + timedelta(seconds=1), TAG_C, TAG_A, (1, 3))]}),
        (P3_AT, [TAG_A, TAG_X],
         {TAG_X: [entry(T_AX + timedelta(seconds=1), TAG_X, TAG_A, (0, 1))],
          TAG_A: [entry(T_AX, TAG_A, TAG_X), entry(T_AC, TAG_A, TAG_C, (3, 1)),
                  *([entry(at(2026, 11, 1, 19, 0), TAG_A, TAG_B)] if with_old else [])]}),
        (at(2026, 12, 7, 10, 17), [TAG_A, TAG_B],
         {TAG_A: [entry(at(2026, 12, 7, 9, 0), TAG_A, TAG_B), entry(at(2026, 12, 7, 7, 0), TAG_A, TAG_B)],
          TAG_B: [entry(at(2026, 12, 7, 9, 0), TAG_B, TAG_A, (0, 1))]}),
        (at(2026, 12, 8, 10, 17), [TAG_A, TAG_B, TAG_D],
         {TAG_A: [entry(at(2026, 12, 8, 9, 0), TAG_A, TAG_B), entry(at(2026, 12, 7, 9, 0), TAG_A, TAG_B)]}),
        (LAST_RUN, [TAG_A, TAG_C], {TAG_A: [entry(T_LATE, TAG_A, TAG_C)]}),
        (at(2026, 12, 10, 10, 17), [TAG_A, TAG_B], {TAG_A: [entry(at(2026, 12, 6, 13, 0), TAG_A, TAG_B)]}),
    ]


def make_archives(tmp_path: Path, with_old: bool = True) -> tuple[Path, FileStorage]:
    """Collectes d'origine hors ligne → dossier d'archives (un fichier par passage)."""
    origin, out = FileStorage(tmp_path / "origin"), tmp_path / "archives"
    for i, (t, ranked, logs) in enumerate(passages(with_old)):
        outcome, _ = run(origin, out, world(tmp_path / f"world{i}", ranked, logs), at=t)
        assert outcome.metrics.archive_ref, outcome.metrics.notes
    (out / collect.ARCHIVE_REF_FILE).unlink()
    return out, origin


@pytest.fixture
def archives(tmp_path):
    return make_archives(tmp_path)


def selected(out: Path) -> list[Path]:
    return season_replay.select_archives([out], SEASON, LAST_RUN)


def collect_passage_clock(tmp_path: Path, paths: list[Path], monkeypatch, name="rebuilt") -> FileStorage:
    """`collect --replay --passage-clock` sur un `FileStorage` vide, horloge réelle après la purge."""
    monkeypatch.setattr(collect, "_utcnow", lambda: AFTER_PURGE)
    db = tmp_path / name
    code = collect.main(["--replay", *map(str, paths), "--passage-clock", "--storage", "files",
                         "--data-dir", str(db)])
    assert code == 0
    return FileStorage(db)


def all_runs(storage: FileStorage) -> list[RunMetrics]:
    return storage.list_runs(at(1970, 1, 1), at(9999, 1, 1), include_replays=True)


def comparable(row: BattleRow, run_ids: dict | None = None) -> tuple:
    """Tous les champs ; `first_run_id` ramené au `run_id` d'origine (le rejeu `collect` en crée)."""
    first = row.first_run_id if run_ids is None else run_ids[row.first_run_id]
    return astuple(BattleRow(**{**{f.name: getattr(row, f.name) for f in fields(row)}, "first_run_id": first}))


# ---------------------------------------------------------------------------
# Choix des archives
# ---------------------------------------------------------------------------


def test_season_window_and_days():
    assert season_replay.season_window(SEASON) == (at(2026, 11, 2, 8), at(2026, 12, 7, 8))
    assert season_replay.first_day(SEASON) == date(2026, 11, 2)
    assert season_replay.last_day(SEASON) == date(2026, 12, 7)
    assert season_replay.default_until(SEASON) == at(2026, 12, 10, 3, 50)  # M50 : avant d_R'+3 j 03:50
    with pytest.raises(ValueError):
        season_replay.season_window("2026/11")


def test_asset_names_in_range_bounds_and_order():
    names = [
        "run-300-20261210T021730Z.jsonl.gz",  # last_run (inclus)
        "run-301-20261210T041700Z.jsonl.gz",  # après last_run
        "run-2-20261102T000000Z.jsonl.gz",  # 00:00 du premier jour (inclus)
        "run-1-20261101T235959Z.jsonl.gz",  # veille
        "snapshots-2026-11.tar.gz",  # autre asset
        "run-10-20261120T101700Z.jsonl.gz",
        "run-9-20261120T101700Z.jsonl.gz",  # même seconde : ordre par run_id
    ]
    assert season_replay.asset_names_in_range(names, SEASON, LAST_RUN) == [
        "run-2-20261102T000000Z.jsonl.gz", "run-9-20261120T101700Z.jsonl.gz",
        "run-10-20261120T101700Z.jsonl.gz", "run-300-20261210T021730Z.jsonl.gz",
    ]
    exclusive = season_replay.asset_names_in_range(names, SEASON, at(2026, 12, 10, 2, 17, 30), until_inclusive=False)
    assert "run-300-20261210T021730Z.jsonl.gz" not in exclusive
    with pytest.raises(ValueError):
        season_replay.asset_names_in_range(names, SEASON, datetime(2026, 12, 10))


def test_cli_assets_filters_names(capsys, monkeypatch):
    names = ["run-1-20261101T235959Z.jsonl.gz", "run-2-20261102T001700Z.jsonl.gz",
             "run-3-20261210T021730Z.jsonl.gz", "run-4-20261210T035000Z.jsonl.gz"]
    assert season_replay.main(["assets", "--season", SEASON, *names]) == 0
    # borne par défaut : passages démarrés avant le 2026-12-10 03:50 (exclue)
    assert capsys.readouterr().out.split() == names[1:3]
    assert season_replay.main(["assets", "--season", SEASON, "--until", "2026-11-30T00:00:00Z", *names]) == 0
    assert capsys.readouterr().out.split() == names[1:2]
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO("\n".join(names) + "\n"))
    assert season_replay.main(["assets", "--season", SEASON]) == 0
    assert capsys.readouterr().out.split() == names[1:3]
    assert season_replay.main(["assets", "--season", "x"]) == 1
    assert "::error::" in capsys.readouterr().out


def test_select_archives_excludes_out_of_window_passages(archives):
    out, _ = archives
    paths = selected(out)
    stamps = [season_replay.parse_asset_name(p.name)[1] for p in paths]
    assert len(paths) == 6  # P1…P6 ; P0 (veille du premier jour) et P7 (après last_run) exclus
    assert stamps[0] == at(2026, 11, 2, 0, 17) and stamps[-1] == LAST_RUN
    assert stamps == sorted(stamps)


# ---------------------------------------------------------------------------
# (a) Équivalence : rejeu en flux = collect --replay --passage-clock sur base vide
# ---------------------------------------------------------------------------


def test_stream_replay_equals_collect_passage_clock_on_empty_base(archives, tmp_path, monkeypatch):
    out, _ = archives
    paths = selected(out)
    season = season_replay.replay_season(paths, SEASON)
    rebuilt = collect_passage_clock(tmp_path, paths, monkeypatch)
    lo = season_replay._day_start(season.first_day)
    hi = season_replay._day_start(season.last_day + timedelta(days=1))
    expected = rebuilt.battles_between(lo, hi)
    run_ids = {r.run_id: r.notes["replay_of"]["run_id"] for r in all_runs(rebuilt)}
    mine = season.battles()
    assert [b.battle_id for b in mine] == [b.battle_id for b in expected]
    assert [comparable(b) for b in mine] == [comparable(b, run_ids) for b in expected]  # champ par champ

    # les cas exigés sont bien présents (sinon le test ne prouve rien)
    by_time = {b.battle_time: b for b in mine}
    ac = by_time[T_AC]
    assert ac.seen_by_a and ac.seen_by_b  # Δt = 1 s, même passage : une seule ligne
    assert T_AC + timedelta(seconds=1) not in by_time
    ax = by_time[T_AX]
    x_rank = ax.rank_a if ax.tag_a == TAG_X else ax.rank_b
    assert x_rank == 2  # rang de X rempli par P3
    assert T_AX + timedelta(seconds=1) not in by_time
    assert at(2026, 12, 7, 9, 0) in by_time  # d_R' après 08:00 : gardé (poids M30)
    assert at(2026, 11, 2, 5, 0) in by_time  # date(debut(s)) avant 08:00 : gardé (poids M30)
    assert at(2026, 12, 8, 9, 0) not in by_time and season.dropped_after_last_day == 1
    assert at(2026, 12, 6, 13, 0) not in by_time  # P7 non lu
    assert at(2026, 11, 1, 19, 0) not in by_time  # P0 non lu ; revu en P3 mais écarté (coupure)
    assert [b.battle_time for b in season.in_season()] == [
        t for t in sorted(by_time) if at(2026, 11, 2, 8) <= t < at(2026, 12, 7, 8)
    ]

    # mêmes observations écartées par la coupure de l'époque, passage par passage
    replayed = sorted(all_runs(rebuilt), key=lambda r: r.notes["replay_of"]["started_at"])
    assert [r.notes["retention_skipped"] for r in replayed] == [a.retention_skipped for a in season.archives]
    # À l'horloge du passage, une archive ne contient aucun JSON antérieur à sa propre coupure (la
    # collecte d'origine ne l'a pas archivé) : rien d'écarté ; l'observation d'octobre (P1) et celle du
    # 01/11 19:00 (P3, combat de P0 non lu) restent dans le manifeste sous leur id strict → non résolues.
    assert season.retention_skipped == 0
    assert [r.notes.get("battles_unresolved", 0) for r in replayed] == [a.unresolved for a in season.archives]
    assert season.unresolved == 2
    assert all(r.notes[collect.NOTE_PASSAGE_CLOCK] for r in replayed)


def test_stream_replay_shifted_ids_attached(archives):
    """Le JSON de C (strict, +1 s) est archivé sous l'id rattaché : `_shifted_ids` le rattache."""
    out, _ = archives
    p2 = next(p for p in selected(out) if season_replay.parse_asset_name(p.name)[1] == P2_AT)
    battles = [r for r in read_archive(p2) if r["kind"] == "battle"]
    assert len({r["battle_id"] for r in battles}) < len(battles)  # deux JSON sous le même id
    season = season_replay.replay_season([p2], SEASON)
    assert len([b for b in season.battles() if b.tag_a in (TAG_A, TAG_C) and b.tag_b in (TAG_A, TAG_C)]) == 1


def test_stream_replay_order_independent_of_arguments(archives):
    out, _ = archives
    paths = selected(out)
    a = season_replay.replay_season(paths, SEASON)
    b = season_replay.replay_season(list(reversed(paths)), SEASON)
    assert [astuple(r) for r in a.battles()] == [astuple(r) for r in b.battles()]
    assert a.inputs() == b.inputs()


def test_archives_list_with_sha256(archives):
    out, _ = archives
    import hashlib

    paths = selected(out)
    season = season_replay.replay_season(paths, SEASON, releases={paths[-1].name: "archive-2026-12-bis"})
    inputs = season.inputs()
    assert [i["asset"] for i in inputs] == [p.name for p in paths]
    for item, path in zip(inputs, paths, strict=True):
        data = path.read_bytes()
        assert item["sha256"] == hashlib.sha256(data).hexdigest() and item["bytes"] == len(data)
        run_id, stamp = season_replay.parse_asset_name(path.name)
        assert item["run_id"] == run_id
        assert item["started_at"] == stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
    assert [i["release"] for i in inputs[:-1]] == ["archive-2026-11"] * 3 + ["archive-2026-12"] * 2
    assert inputs[-1]["release"] == "archive-2026-12-bis"
    assert set(inputs[0]) == {"release", "asset", "run_id", "started_at", "bytes", "sha256"}


# ---------------------------------------------------------------------------
# (b) Rejeu « après la purge » : horloge du passage, pas l'heure réelle
# ---------------------------------------------------------------------------


def test_replay_after_purge_skips_nothing_with_passage_clock(tmp_path, monkeypatch, capsys):
    out, _ = make_archives(tmp_path, with_old=False)
    paths = selected(out)
    season = season_replay.replay_season(paths, SEASON)
    assert [a.retention_skipped for a in season.archives] == [0] * len(paths)
    rebuilt = collect_passage_clock(tmp_path, paths, monkeypatch)
    runs = all_runs(rebuilt)
    assert all(r.started_at == AFTER_PURGE for r in runs)  # la ligne garde l'heure réelle
    assert [r.notes["retention_skipped"] for r in runs] == [0] * len(paths)
    assert all(collect.NOTE_SKIPPED_REAL_CLOCK not in r.notes for r in runs)
    assert "--passage-clock" not in capsys.readouterr().out
    assert len(season.in_season()) == len([b for b in rebuilt.all_battles()
                                           if at(2026, 11, 2, 8) <= b.battle_time < at(2026, 12, 7, 8)]) > 0


def test_replay_after_purge_without_passage_clock_warns(tmp_path, monkeypatch, capsys):
    """Même situation sans `--passage-clock` : la coupure de l'heure réelle (07/12 08:00) écarte la
    saison de novembre → `::warning::` qui nomme `--passage-clock`, note sur chaque passage touché.
    (Un rejeu prenant l'heure réelle comme horloge ferait donc échouer le test précédent.)"""
    out, _ = make_archives(tmp_path, with_old=False)
    paths = selected(out)
    monkeypatch.setattr(collect, "_utcnow", lambda: AFTER_PURGE)
    db = tmp_path / "real_clock"
    assert collect.main(["--replay", *map(str, paths), "--storage", "files", "--data-dir", str(db)]) == 0
    stdout = capsys.readouterr().out
    assert "::warning::M27 rejeu" in stdout and "--passage-clock" in stdout
    runs = sorted(all_runs(FileStorage(db)), key=lambda r: r.notes["replay_of"]["started_at"])
    lost = [r.notes.get(collect.NOTE_SKIPPED_REAL_CLOCK, 0) for r in runs]
    assert lost[0] == 1 and sum(lost) == sum(r.notes["retention_skipped"] for r in runs) > 0
    assert all(collect.NOTE_PASSAGE_CLOCK not in r.notes for r in runs)
    assert "calendar_warnings" not in runs[0].notes or all(
        "M27" not in w for w in runs[0].notes["calendar_warnings"])


def test_replay_before_purge_without_passage_clock(tmp_path, monkeypatch, capsys):
    """Réparation T17 avant la purge (heure réelle 2026-12-06) : coupure de la base = début de
    novembre. Seul le combat du 02/11 05:00 (saison d'octobre, gardé à l'époque de P1) est écarté et
    signalé ; les passages suivants n'écartent rien et restent silencieux."""
    out, _ = make_archives(tmp_path, with_old=False)
    monkeypatch.setattr(collect, "_utcnow", lambda: at(2026, 12, 6, 9, 0))
    db = tmp_path / "repair"
    assert collect.main(["--replay", *map(str, selected(out)), "--storage", "files", "--data-dir", str(db)]) == 0
    assert capsys.readouterr().out.count("::warning::M27 rejeu") == 1
    runs = sorted(all_runs(FileStorage(db)), key=lambda r: r.notes["replay_of"]["started_at"])
    assert [r.notes["retention_skipped"] for r in runs] == [1] + [0] * (len(runs) - 1)
    assert [r.notes.get(collect.NOTE_SKIPPED_REAL_CLOCK) for r in runs] == [1] + [None] * (len(runs) - 1)


def test_skipped_by_real_clock_is_pure():
    processed = collect.Processed()
    read = collect.PlayerRead(TAG_A, 1, "ok")
    for t in (at(2026, 10, 1), at(2026, 11, 10), at(2026, 12, 1)):
        row = BattleRow(1, t, "pathOfLegend", TAG_A, TAG_B, 1, 0, 1, (), (), 0, 0)
        processed.observations.append(collect.Observation(read, 0, row))
    processed.observations.append(collect.Observation(read, 0, None))
    origin, cutoff = at(2026, 11, 20), at(2026, 12, 7, 8)  # époque : coupure 02/11 08:00
    assert collect.skipped_by_real_clock(processed, origin, cutoff) == 2


# ---------------------------------------------------------------------------
# (c) État « au gel g »
# ---------------------------------------------------------------------------


def test_state_as_of_freeze(archives):
    out, _ = archives
    season = season_replay.replay_season(selected(out), SEASON)
    arrival = season.arrivals
    by_time = {b.battle_time: b for b in season.battles()}
    ax = by_time[T_AX]
    assert arrival[ax.battle_id].seen_at == P2_AT
    x_side = "a" if ax.tag_a == TAG_X else "b"
    assert getattr(arrival[ax.battle_id], f"rank_{x_side}_at") == P3_AT
    assert arrival[by_time[T_LATE].battle_id].seen_at == LAST_RUN

    def state(g):
        return {b.battle_time: b for b in season.as_of(g)}

    before = state(P2_AT)  # vu au passage de g : absent (seen_at < g strict)
    assert T_AX not in before and T_AC not in before and at(2026, 11, 2, 5, 0) in before
    between = state(P2_AT + timedelta(hours=1))  # entre P2 et P3 : rang de X pas encore connu
    assert getattr(between[T_AX], f"rank_{x_side}") is None
    assert getattr(between[T_AX], "rank_b" if x_side == "a" else "rank_a") == 1  # rang de A, connu en P2
    after = state(P3_AT + timedelta(minutes=1))
    assert getattr(after[T_AX], f"rank_{x_side}") == 2
    gel = at(2026, 12, 9, 3, 50)  # gel du 06/12 : le combat arrivé à P6 est absent
    assert T_LATE not in state(gel) and T_LATE in state(LAST_RUN + timedelta(seconds=1))
    assert len(season.as_of(at(2027, 1, 1))) == len(season.battles())
    assert [astuple(b) for b in season.as_of(at(2027, 1, 1))] == [astuple(b) for b in season.battles()]
    with pytest.raises(ValueError):
        season.as_of(datetime(2026, 12, 9))


def test_as_of_equals_collect_replay_stopped_at_g(archives, tmp_path, monkeypatch):
    """Contre-épreuve : l'état au gel `g` = rejeu `--passage-clock` des seuls passages démarrés avant `g`."""
    out, _ = archives
    paths = selected(out)
    season = season_replay.replay_season(paths, SEASON)
    g = P3_AT - timedelta(minutes=1)
    prefix = [p for p in paths if season_replay.parse_asset_name(p.name)[1] < g]
    rebuilt = collect_passage_clock(tmp_path, prefix, monkeypatch, name="until_g")
    lo = season_replay._day_start(season.first_day)
    hi = season_replay._day_start(season.last_day + timedelta(days=1))
    expected = rebuilt.battles_between(lo, hi)
    strip = lambda b: (b.battle_id, b.battle_time, b.deck_a, b.deck_b, b.rank_a, b.rank_b)  # noqa: E731
    assert [strip(b) for b in season.as_of(g)] == [strip(b) for b in expected]


# ---------------------------------------------------------------------------
# Erreurs et avertissements
# ---------------------------------------------------------------------------


def test_name_and_meta_started_at_must_match(archives, tmp_path):
    out, _ = archives
    p2 = selected(out)[1]
    run_id, stamp = season_replay.parse_asset_name(p2.name)
    other = tmp_path / "renamed" / f"run-{run_id}-{(stamp + timedelta(seconds=1)).strftime('%Y%m%dT%H%M%SZ')}.jsonl.gz"
    other.parent.mkdir()
    other.write_bytes(p2.read_bytes())
    with pytest.raises(SeasonReplayError, match="horodatage du nom"):
        season_replay.replay_season([other], SEASON)
    wrong_id = tmp_path / "renamed" / f"run-{run_id + 1000}-{stamp.strftime('%Y%m%dT%H%M%SZ')}.jsonl.gz"
    wrong_id.write_bytes(p2.read_bytes())
    with pytest.raises(SeasonReplayError, match="run_id"):
        season_replay.replay_season([wrong_id], SEASON)
    with pytest.raises(SeasonReplayError, match="nom d'archive"):
        season_replay.replay_season([tmp_path / "x.jsonl.gz"], SEASON)


def test_unreadable_archive_is_an_error(tmp_path):
    bad = tmp_path / "run-5-20261120T101700Z.jsonl.gz"
    bad.write_bytes(b"pas du gzip")
    with pytest.raises(SeasonReplayError, match="illisible"):
        season_replay.replay_season([bad], SEASON)
    j0 = tmp_path / "j0" / "run-6-20261120T101700Z.jsonl.gz"
    with ArchiveWriter(j0) as writer:
        writer.write("meta", run_id=6, started_at=at(2026, 11, 20, 10, 17))
        writer.write("battlelog", tag=TAG_A, status=200, body=[])
    with pytest.raises(SeasonReplayError):
        season_replay.replay_season([j0], SEASON)


def test_deferred_purge_at_epoch_warns(archives):
    out, origin = archives
    paths = selected(out)
    runs = origin.list_runs(at(2026, 1, 1), at(2027, 1, 1))
    target = next(r for r in runs if r.started_at == LAST_RUN)
    target.notes["retention"] = {"cutoff": "2026-11-02T08:00:00Z", "deferred": "freeze"}
    season = season_replay.replay_season(paths, SEASON, origin_runs=runs)
    assert len(season.warnings) == 1
    assert "purge différée" in season.warnings[0] and paths[-1].name in season.warnings[0]
    assert season_replay.replay_season(paths, SEASON).warnings == []


# ---------------------------------------------------------------------------
# collect --passage-clock : refus
# ---------------------------------------------------------------------------


def test_passage_clock_refused_with_postgres(archives, monkeypatch, capsys):
    out, _ = archives
    monkeypatch.setattr(collect, "_open", lambda *a: pytest.fail("aucun stockage ouvert"))
    monkeypatch.setattr(collect, "find_archives", lambda *a: pytest.fail("aucune archive lue"))
    assert collect.main(["--replay", str(out), "--passage-clock", "--storage", "postgres"]) == 1
    assert collect.main(["--replay", str(out), "--passage-clock"]) == 1  # postgres par défaut
    stdout = capsys.readouterr().out
    assert stdout.count("::error::") == 2 and "postgres" in stdout


def test_passage_clock_refused_on_non_empty_storage(archives, tmp_path, capsys):
    out, _ = archives
    db = tmp_path / "filled"
    run(FileStorage(db), tmp_path / "o", at=at(2026, 11, 13, 12, 17))
    before = all_runs(FileStorage(db))
    assert collect.main(["--replay", str(out), "--passage-clock", "--storage", "files", "--data-dir", str(db)]) == 1
    assert "vide" in capsys.readouterr().out
    assert all_runs(FileStorage(db)) == before


def test_passage_clock_requires_replay(tmp_path):
    with pytest.raises(SystemExit):
        collect.main(["--passage-clock", "--storage", "files", "--data-dir", str(tmp_path / "db")])
