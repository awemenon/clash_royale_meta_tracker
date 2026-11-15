"""Agrégats de cartes de démonstration (lot L45) : petite fixture J0 fabriquée."""

import json

from tracker import demo_aggregates as demo
from tracker.archive import ArchiveWriter

# Tags valides (alphabet M8). Rangs : A = 50 (Top 100), B = 300 (Top 500), C = 800 (Top 1000) ;
# X est hors classement.
A, B, C, X = "#20RQJ8PY", "#9CYV2L0G", "#8QVU2CGL", "#YVJ2C8Q0"
DECK_1 = list(range(26000000, 26000008))
DECK_2 = list(range(26000004, 26000012))  # 4 cartes communes avec DECK_1 (26000004–26000007)


def _player(tag, deck, crowns):
    cards = [{"id": c, "name": f"Carte {c}", "rarity": "common", "elixirCost": 3, "maxLevel": 16,
              "level": 16, "iconUrls": {"medium": f"https://example.invalid/{c}.png"}} for c in deck]
    return {"tag": tag, "crowns": crowns, "cards": cards}


def _entry(time, me, my_deck, my_crowns, opp, opp_deck, opp_crowns, kind="pathOfLegend"):
    return {"type": kind, "battleTime": time,
            "team": [_player(me, my_deck, my_crowns)], "opponent": [_player(opp, opp_deck, opp_crowns)]}


def _write_run(root, key, logs, status="ok"):
    run = root / "runs" / key
    run.mkdir(parents=True)
    started = f"{key[0:4]}-{key[4:6]}-{key[6:8]}T{key[9:11]}:{key[11:13]}:{key[13:15]}Z"
    (run / "summary.json").write_text(json.dumps({"started_at": started, "status": status, "trigger": "manual"}))
    with ArchiveWriter(run / "raw.jsonl.gz") as w:
        w.write("meta", started_at=started)
        w.write("ranking_page", page=1, body={"items": [
            {"tag": A, "rank": 50}, {"tag": B, "rank": 300}, {"tag": C, "rank": 800}]})
        for tag, log in logs.items():
            w.write("battlelog", tag=tag, status=200, outcome="ok", body=log)


def _fixture(tmp_path):
    # Passage 1 : A bat B le 13/11, vu des deux côtés, avec 1 s d'écart (M11) ; C fait nul contre X
    # (hors classement) le 14/11 ; une entrée d'un autre mode, ignorée.
    _write_run(tmp_path, "20261114T091718Z", {
        A: [_entry("20261113T120000.000Z", A, DECK_1, 2, B, DECK_2, 1),
            _entry("20261113T130000.000Z", A, DECK_1, 1, B, DECK_2, 0, kind="riverRacePvP")],
        B: [_entry("20261113T120001.000Z", B, DECK_2, 1, A, DECK_1, 2)],
        C: [_entry("20261114T080000.000Z", C, DECK_1, 1, X, DECK_1, 1)],
    })
    # Passage 2 : revoit le combat A–B (même heure que le 1er côté) et ajoute B bat C le 14/11.
    _write_run(tmp_path, "20261114T101718Z", {
        A: [_entry("20261113T120000.000Z", A, DECK_1, 2, B, DECK_2, 1)],
        B: [_entry("20261114T090000.000Z", B, DECK_2, 3, C, DECK_1, 0)],
    })
    # Passage en échec : ignoré même s'il a une archive.
    _write_run(tmp_path, "20261114T111717Z", {A: [_entry("20261114T100000.000Z", A, DECK_1, 1, B, DECK_2, 0)]},
               status="failed")
    return tmp_path / "runs"


def test_demo_aggregates_counts(tmp_path):
    result = demo.build(_fixture(tmp_path))
    src = result["source"]
    assert src["runs_used"] == ["20261114T091718Z", "20261114T101718Z"]
    assert src["runs_skipped"] == {"20261114T111717Z": "status_failed"}
    assert src["observations_retained"] == 5
    assert src["battles_unique"] == 3  # A–B une seule fois malgré 3 observations et 1 s d'écart

    d13, d14 = result["days"]["2026-11-13"], result["days"]["2026-11-14"]
    assert d13["battles"] == 1
    assert d13["decks"] == {"top100": 1, "top500": 2, "top1000": 2}  # A (50) et B (300)
    shared = d13["cards"]["26000004"]  # carte des deux decks
    assert shared["top100"] == {"appearances": 1, "mirror": 1, "wins": 0, "losses": 0, "draws": 0}
    assert shared["top500"] == {"appearances": 2, "mirror": 2, "wins": 0, "losses": 0, "draws": 0}
    only_a = d13["cards"]["26000000"]
    assert set(only_a) == {"top100", "top500", "top1000"}
    assert only_a["top1000"] == {"appearances": 1, "mirror": 0, "wins": 1, "losses": 0, "draws": 0}
    only_b = d13["cards"]["26000011"]
    assert set(only_b) == {"top500", "top1000"}
    assert only_b["top500"] == {"appearances": 1, "mirror": 0, "wins": 0, "losses": 1, "draws": 0}

    # 14/11 : C–X nul (seul C compte, Top 1000) ; B (Top 500) bat C (Top 1000).
    assert d14["battles"] == 2
    assert d14["decks"] == {"top100": 0, "top500": 1, "top1000": 3}
    first = d14["cards"]["26000000"]  # DECK_1 : C deux fois (nul miroir contre X, défaite) ; X ne compte pas
    assert first == {"top1000": {"appearances": 2, "mirror": 1, "wins": 0, "losses": 1, "draws": 0}}
    assert d14["cards"]["26000011"]["top500"] == {"appearances": 1, "mirror": 0, "wins": 1, "losses": 0, "draws": 0}

    assert result["cards"]["26000000"]["name"] == "Carte 26000000"
    assert result["cards"]["26000000"]["icon"] == "https://example.invalid/26000000.png"
    for day in result["days"].values():  # invariants M33
        for per_seg in day["cards"].values():
            for c in per_seg.values():
                assert c["wins"] + c["losses"] + c["draws"] + c["mirror"] == c["appearances"]
        for seg in ("top100", "top500", "top1000"):
            assert sum(p[seg]["appearances"] for p in day["cards"].values() if seg in p) == 8 * day["decks"][seg]
    assert "#" not in json.dumps(result)  # aucun tag joueur dans la sortie


def test_demo_aggregates_cli_deterministic(tmp_path, capsys):
    runs = _fixture(tmp_path)
    out1, out2, rows = tmp_path / "a.json", tmp_path / "b.json", tmp_path / "rows.jsonl"
    assert demo.main(["--runs", str(runs), "--out", str(out1), "--rows", str(rows)]) == 0
    assert demo.main(["--runs", str(runs), "--out", str(out2)]) == 0
    assert out1.read_bytes() == out2.read_bytes()
    lines = [json.loads(line) for line in rows.read_text().splitlines()]
    line = next(r for r in lines if r["day"] == "2026-11-14" and r["segment"] == "top1000" and r["card_id"] == 26000000)
    assert line["usage"] == round(2 / 3, 4) and line["winrate"] == 0.0
    assert "2 passages lus" in capsys.readouterr().out


def test_demo_aggregates_without_raw(tmp_path):
    run = tmp_path / "runs" / "20261114T091718Z"
    run.mkdir(parents=True)
    (run / "summary.json").write_text(json.dumps({"started_at": "2026-11-14T09:17:18Z", "status": "ok"}))
    result = demo.build(tmp_path / "runs")
    assert result["source"]["runs_skipped"] == {"20261114T091718Z": "no_raw_archive"}
    assert result["days"] == {}
    assert demo.main(["--runs", str(tmp_path / "runs"), "--out", str(tmp_path / "o.json")]) == 1


def test_j0_aggregates_workflow_is_manual_only():
    """D36 : aucune planification ; seul GITHUB_TOKEN ; sortie sur j0-results (Q13)."""
    from pathlib import Path

    text = (Path(__file__).resolve().parent.parent / ".github/workflows/j0-aggregates.yml").read_text()
    assert "cron" not in text and "schedule" not in text
    assert "workflow_dispatch:" in text
    assert "secrets." not in text and "GH_TOKEN: ${{ github.token }}" in text
    assert "permissions:\n  contents: write" in text
    assert "python -m tracker.demo_aggregates" in text and "origin j0-results" in text
