"""T11 — analyse des passages J0 (`python -m tracker.probe analyze`).

Les passages sont produits par la vraie sonde (`tracker.probe.run_probe`) sur un faux monde
(`tracker.fake_api`), avec une horloge simulée : chaque passage voit les logs tels qu'ils
étaient à son heure de départ. Aucun réseau. Tout est écrit dans `tmp_path`.
"""

import asyncio
import gzip
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tracker import config, probe, probe_analyze as pa
from tracker.api import ApiClient, TokenBucket
from tracker.archive import read_archive
from tracker.fake_api import fixture_transport

BASE_URL = "https://api.example.test/v1"
POL = config.RETAINED_BATTLE_TYPES[0]
DAY = datetime(2026, 11, 13, tzinfo=timezone.utc)
P1, P2, P3, P4 = "#P000001", "#P000002", "#P000003", "#P000004"
Q = "#Q000001"  # adversaire hors classement
JOB_SECONDS = 180  # durée de job écrite dans job.json (3 min facturables)


def at(hour: int, minute: int = 0, second: int = 0) -> datetime:
    return DAY + timedelta(hours=hour, minutes=minute, seconds=second)


def api_time(when: datetime) -> str:
    return when.strftime("%Y%m%dT%H%M%S.000Z")


def iso(when: datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# Faux monde : une chronologie de combats, des logs reconstitués à l'heure du passage
# ---------------------------------------------------------------------------


@dataclass
class Battle:
    time: datetime
    a: str
    b: str
    crowns: tuple[int, int]  # (a, b)
    decks: tuple[int, int]  # base des ids de cartes (a, b)
    type: str = POL
    mutate: Callable[[dict, str], None] | None = None  # (entrée, observateur) → modifie l'entrée


def _player(tag: str, crowns: int, deck: int) -> dict:
    cards = [{"id": 26000000 + deck * 10 + k, "level": 11, "maxLevel": 11} for k in range(config.DECK_SIZE)]
    cards[0]["evolutionLevel"] = 1
    return {"tag": tag, "crowns": crowns, "cards": cards, "supportCards": [{"id": 159000000}]}


def entry_for(battle: Battle, observer: str) -> dict:
    mine = observer == battle.a
    me, other = (battle.a, battle.b) if mine else (battle.b, battle.a)
    c_me, c_other = battle.crowns if mine else battle.crowns[::-1]
    d_me, d_other = battle.decks if mine else battle.decks[::-1]
    entry = {"type": battle.type, "battleTime": api_time(battle.time),
             "team": [_player(me, c_me, d_me)], "opponent": [_player(other, c_other, d_other)]}
    if battle.mutate is not None:
        battle.mutate(entry, observer)
    return entry


def log_at(battles: list[Battle], tag: str, when: datetime) -> list[dict]:
    mine = sorted((b for b in battles if tag in (b.a, b.b) and b.time <= when), key=lambda b: b.time, reverse=True)
    return [entry_for(b, tag) for b in mine[: config.BATTLELOG_CAPACITY]]


def write_world(directory: Path, ranking: list[str], battles: list[Battle], when: datetime) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    page = {"items": [{"tag": t, "eloRating": 3000 - i, "rank": i} for i, t in enumerate(ranking, start=1)],
            "paging": {"cursors": {}}}
    (directory / "ranking_page_1.json").write_text(json.dumps(page))
    for tag in ranking:
        (directory / f"battlelog_{tag[1:]}.json").write_text(json.dumps(log_at(battles, tag, when)))


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self.start = start
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def utc(self) -> datetime:
        return self.start + timedelta(seconds=self.now)

    async def sleep(self, seconds: float) -> None:
        self.now += max(0.0, seconds)
        await asyncio.sleep(0)


def probe_at(root: Path, started_at: datetime, ranking: list[str], battles: list[Battle],
             trigger: str = "schedule", job_seconds: int | None = JOB_SECONDS) -> Path:
    """Un passage de la vraie sonde à `started_at`, + `job.json` comme l'écrit probe.yml."""
    key = started_at.strftime("%Y%m%dT%H%M%SZ")
    world = root / "worlds" / key
    write_world(world, ranking, battles, started_at)
    out = root / "runs" / key
    clock = FakeClock(started_at)

    async def main():
        bucket = TokenBucket(config.MAX_REQUESTS_PER_SECOND, clock=clock, sleep=clock.sleep)
        async with ApiClient("tok-T11-fake", base_url=BASE_URL, transport=fixture_transport(world),
                             bucket=bucket, sleep=clock.sleep, rand=lambda: 0.5) as api:
            return await probe.run_probe(api, out, trigger=trigger, now=clock.utc, env={})

    asyncio.run(main())
    if job_seconds is not None:
        job = {"gh_run_id": 1, "gh_run_attempt": 1, "event": trigger, "schedule": "",
               "job_started_at": iso(started_at - timedelta(seconds=30)),
               "job_finished_at": iso(started_at - timedelta(seconds=30) + timedelta(seconds=job_seconds))}
        (out / "job.json").write_text(json.dumps(job))
    return out


def rows_by_key(report: dict) -> dict[str, dict]:
    return {row["key"]: row for row in report["runs"]}


# ---------------------------------------------------------------------------
# Scénario 1 : 3 passages, un trou, un combat vu des deux côtés à des passages différents,
# une rotation, un créneau manqué, des entrées malformées (D21)
# ---------------------------------------------------------------------------

R1, R2, R3 = at(10, 20), at(11, 27), at(13, 18)  # créneaux 10:17, 11:17, (12:17 sauté), 13:17


def _drop_opponent_crowns(entry: dict, _observer: str) -> None:
    del entry["opponent"][0]["crowns"]


def _self_battle(entry: dict, observer: str) -> None:
    entry["opponent"][0]["tag"] = observer


def _team_not_list(entry: dict, _observer: str) -> None:
    entry["team"] = entry["team"][0]


def scenario_1_battles() -> list[Battle]:
    battles = [
        Battle(at(8, 0), P1, Q, (3, 0), (1, 2), mutate=_drop_opponent_crowns),
        Battle(at(8, 10), P1, Q, (3, 1), (1, 2), mutate=_self_battle),
        Battle(at(8, 20), P1, Q, (3, 1), (1, 2), mutate=_team_not_list),
        Battle(at(9, 30), P1, Q, (1, 1), (1, 2), type="riverRacePvP"),
        Battle(at(10, 5), P1, P2, (1, 0), (10, 20)),  # B1 : vu des deux côtés en R1
        Battle(at(10, 50), P1, P2, (2, 1), (10, 20)),  # B2 : P1 en R2, P2 en R3
        Battle(at(11, 0), P4, Q, (3, 1), (40, 2)),
    ]
    # P3 : 5 combats tôt, puis BATTLELOG_CAPACITY (30, D33) combats en 1 h : le log de R2 en contient
    # exactement 30 (plein, n ≥ capacité) et ne recouvre plus R1
    battles += [Battle(at(9, 0) + timedelta(minutes=2 * k), P3, Q, (2, 1), (30, 200 + k)) for k in range(5)]
    battles += [Battle(at(10, 22) + timedelta(minutes=2 * k), P3, Q, (2, 1), (30, 300 + k)) for k in range(config.BATTLELOG_CAPACITY)]
    return battles


@pytest.fixture
def scenario_1(tmp_path) -> Path:
    battles = scenario_1_battles()
    probe_at(tmp_path, R1, [P1, P2, P3], battles)
    probe_at(tmp_path, R2, [P1, P3, P4], battles)  # P2 sort, P4 entre
    probe_at(tmp_path, R3, [P1, P2, P3, P4], battles)  # P2 revient
    return tmp_path


def key(when: datetime) -> str:
    return when.strftime("%Y%m%dT%H%M%SZ")


def test_scenario_1_inter_run_columns(scenario_1):
    report = pa.analyze(scenario_1 / "runs")
    assert report["input"]["runs_found"] == 3
    assert report["input"]["runs_exploited"] == 3  # degraded (classement court) mais exploités
    rows = rows_by_key(report)
    r1, r2, r3 = rows[key(R1)], rows[key(R2)], rows[key(R3)]

    # M19 : nouveaux / déjà vus entre passages
    assert (r1["battles_new"], r1["battles_dup_prev_runs"], r1["battles_dup_intra_run"]) == (6, 0, 1)
    assert (r2["battles_new"], r2["battles_dup_prev_runs"]) == (32, 1)
    assert (r3["battles_new"], r3["battles_dup_prev_runs"], r3["battles_dup_intra_run"]) == (0, 33, 2)
    assert r3["dup_rate"] == 1.0

    # M20 : P3 a un log plein sans recouvrement en R2 → trou ; estimation M20 (D52)
    # L = 09:08, P = R1 = 10:20, W = 10:20, t_old = 10:22, t_new = 11:20 :
    # (2 min) × 29 / (58 min) × part_pol 1 = 1 (fenêtre depuis L : 37)
    assert (r1["players_new"], r2["players_new"], r3["players_new"]) == (3, 1, 0)
    assert (r1["players_gap_probable"], r2["players_gap_probable"], r3["players_gap_probable"]) == (0, 1, 0)
    assert r2["missed_battles_est"] == pytest.approx(1.0)
    assert r2["missed_battle_rate"] == pytest.approx(1 / (32 + 1))
    assert r2["gap_player_rate"] == pytest.approx(1 / 3)

    # M24 : rotation horaire
    assert (r1["players_entered"], r1["players_left"]) == (0, 0)
    assert (r2["players_entered"], r2["players_left"]) == (1, 1)
    assert (r3["players_entered"], r3["players_left"]) == (1, 0)

    # M22 : retard du cron (PROBE_CRON = 17 * * * *)
    assert (r1["cron_delay_s"], r2["cron_delay_s"], r3["cron_delay_s"]) == (180, 600, 60)
    assert r2["scheduled_at"] == iso(at(11, 17))
    assert r2["job_duration_s"] == JOB_SECONDS

    # cadence horaire : hors premier passage et hors R3, qui suit R2 de 1 h 51 (12:17 sauté) : cet
    # intervalle ne mesure pas une cadence de 1 h (L41)
    hourly = report["metrics"]["M20_cadences"]["1"]
    assert (hourly["runs_evaluated"], hourly["runs_irregular"]) == (1, 1)
    assert (hourly["players_ok"], hourly["players_gap_probable"]) == (3, 1)
    assert hourly["missed_battle_rate"] == pytest.approx(1 / 33)  # trou 1/3 > 5 % : échec
    assert hourly["verdict"] == "fail"
    assert hourly["missed_observed"] == 0  # cadence 1 = référence


def test_scenario_1_battle_seen_from_both_sides_at_different_runs(scenario_1):
    report = pa.analyze(scenario_1 / "runs")
    dt = report["metrics"]["M11_delta_t"]
    # B1 (vu par P1 et P2 en R1) et B2 (P1 en R2, P2 en R3), appariés sans battle_id
    assert dt["pairs"] == 2
    assert dt["zero"] == 2 and dt["zero_share"] == 1.0
    assert dt["p999_s"] == 0 and dt["crowns_mirror_mismatch"] == 0
    j06 = report["measures"]["J0-6"]
    assert j06["value"]["battles_seen_both_sides"] == 2
    assert j06["value"]["cross_seen_rate"] == pytest.approx(2 / 38)  # 2 + 5 + 30 + 1 combats uniques
    assert j06["value"]["merge_conflicts"]["battle_ids_in_conflict"] == 0
    assert j06["verdict"] == pa.VERDICT_GO
    assert report["metrics"]["M12_quasi_duplicates"]["total"] == 0


def test_scenario_1_missed_cron_slot(scenario_1):
    report = pa.analyze(scenario_1 / "runs")
    cron = report["metrics"]["M22_cron"]
    assert cron["slots_expected"] == 4
    assert cron["slots_missed"] == 1
    assert cron["missed_slots"] == [iso(at(12, 17))]
    assert cron["cron_delay_s"] == {"n": 3, "p50": 180, "p95": 600, "max": 600}
    # 1 créneau sur 4 = 25 % > 5 % → no-go (J0-9)
    assert report["measures"]["J0-9"]["verdict"] == pa.VERDICT_NO_GO


def test_scenario_1_malformed_causes_from_raw(scenario_1):
    report = pa.analyze(scenario_1 / "runs")
    j03 = report["measures"]["J0-3"]["value"]
    # 3 entrées malformées dans le log de P1, revues à chacun des 3 passages
    assert j03["rejected_malformed"] == 9
    assert j03["rejected_malformed_causes"] == {"crowns_absent": 3, "same_tag": 3, "team_or_opponent_not_list": 3}
    assert j03["rejected_malformed_causes_distinct"] == {"crowns_absent": 1, "same_tag": 1,
                                                         "team_or_opponent_not_list": 1}
    assert j03["crowns_absent_by_side"] == {"opponent": 3}
    assert j03["crowns_absent_other_side_positive"] == 3
    # crowns = 0 explicite : P2 dans B1, vu par P1 (R1, R2, R3) et par P2 (R1, R3)
    assert j03["crowns_zero_present"] == 5
    assert j03["crowns_zero_present_distinct"] == 2
    assert j03["rejected_other_mode_types"] == {"riverRacePvP": 3}
    assert j03["battlelog_capacity_observed"] == config.BATTLELOG_CAPACITY
    assert j03["cards_with_level_share"] == 1.0 and j03["cards_with_evolution"] > 0
    assert report["measures"]["J0-3"]["verdict"] == pa.VERDICT_GO
    assert report["metrics"]["D21_rejected_malformed_causes"] == j03["rejected_malformed_causes"]


def test_scenario_1_verify_ids_and_cli(scenario_1, capsys):
    out = scenario_1 / "report.json"
    assert probe.main(["analyze", str(scenario_1 / "runs"), "--verify-ids", "--out", str(out)]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    verify = report["metrics"]["verify_ids"]
    assert verify["verdict"] == "identical"
    assert verify["runs_checked"] == 3
    # entrées retenues : R1 = 2 + 5, R2 = 2 + 30 + 1, R3 = 2 + 2 + 30 + 1
    assert verify["battle_ids_checked"] == 7 + 33 + 35
    assert verify["battle_ids_checked"] == sum(r["retained_seen"] for r in report["runs"])
    assert verify["mismatch_with_published"] == verify["mismatch_between_recomputations"] == 0
    stdout = capsys.readouterr().out
    assert "J0-4" in stdout and "verify-ids : identical" in stdout
    # forme nommée de ARCHITECTURE §1
    assert probe.main(["analyze", "--input", str(scenario_1 / "runs")]) == 0


def test_verify_ids_detects_a_tampered_observation(scenario_1):
    path = scenario_1 / "runs" / key(R2) / probe.OBSERVATIONS_FILE
    records = list(read_archive(path))
    target = next(r for r in records if r["tag"] == P1)
    entry = next(e for e in target["entries"] if e["retained"])
    entry["battle_id"] += 1
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record) + "\n")
    assert probe.main(["analyze", str(scenario_1 / "runs"), "--verify-ids"]) == 1
    report = pa.analyze(scenario_1 / "runs", verify_ids=True)
    assert report["metrics"]["verify_ids"]["mismatch_with_published"] == 1
    assert report["metrics"]["verify_ids"]["verdict"] == "failed"


def test_raw_assets_found_in_raw_dir(scenario_1, tmp_path):
    """Sur `j0-results`, l'archive brute n'est pas dans le dossier du passage (release j0-probe)."""
    assets = tmp_path / "assets"
    assets.mkdir()
    for run_dir in sorted((scenario_1 / "runs").iterdir()):
        (run_dir / probe.RAW_FILE).rename(assets / f"raw-{run_dir.name}.jsonl.gz")
    without = pa.analyze(scenario_1 / "runs", verify_ids=True)
    assert without["input"]["runs_with_raw"] == 0
    assert without["metrics"]["verify_ids"]["verdict"] == "failed"
    assert without["measures"]["J0-3"]["verdict"] == pa.VERDICT_NOT_MEASURABLE
    with_dir = pa.analyze(scenario_1 / "runs", verify_ids=True, raw_dir=assets)
    assert with_dir["input"]["runs_with_raw"] == 3
    assert with_dir["metrics"]["verify_ids"]["verdict"] == "identical"


def test_report_is_byte_identical_across_executions(scenario_1, tmp_path):
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    assert pa.main_analyze(scenario_1 / "runs", first, verify_ids=True) == 0
    assert pa.main_analyze(scenario_1 / "runs", second, verify_ids=True) == 0
    assert first.read_bytes() == second.read_bytes()
    assert str(tmp_path) not in first.read_text(encoding="utf-8")  # aucun chemin absolu


# ---------------------------------------------------------------------------
# Scénario 2 : cadences simulées (D10, D11) et verdict J0-4
# ---------------------------------------------------------------------------


def regular_battles(interval_s: int, players: list[str], first_run: datetime, hours: int) -> list[Battle]:
    """Chaque joueur joue un combat toutes les `interval_s` secondes (grille alignée sur minuit)."""
    start = DAY - timedelta(hours=10)
    end = first_run + timedelta(hours=hours)
    battles = []
    for p_index, tag in enumerate(players):
        t = start
        while t <= end:
            battles.append(Battle(t, tag, Q, (1, 0) if p_index % 2 else (2, 1), (50 + p_index, 3)))
            t += timedelta(seconds=interval_s)
    return battles


def run_hourly_campaign(root: Path, interval_s: int, n_runs: int = 7) -> Path:
    players = [P1, P2, P3]
    first = at(0, 17)
    battles = regular_battles(interval_s, players, first, n_runs)
    for h in range(n_runs):
        probe_at(root, first + timedelta(hours=h), players, battles)
    return root / "runs"


@pytest.mark.parametrize(
    ("interval_s", "passing", "verdict", "retained"),
    [
        # 4 combats/h : 24 combats en 6 h → le log de 30 recouvre toujours → go ; la cadence reste
        # 3 h même si 4 et 6 h passent (§8 v2 J0-4)
        (900, {1, 2, 3, 4, 6}, pa.VERDICT_GO, 3),
        # 8 combats/h : 24 en 3 h (recouvrement), 32 en 4 h (trou) → go à 3 h (spec v2 §8 J0-4)
        (450, {1, 2, 3}, pa.VERDICT_GO, 3),
        # 15 combats/h : 30 en 2 h → trou même à 2 h → no-go (cadence laissée à 3 h)
        (240, {1}, pa.VERDICT_NO_GO, 3),
    ],
)
def test_simulated_cadences_verdict(tmp_path, interval_s, passing, verdict, retained):
    runs = run_hourly_campaign(tmp_path, interval_s)
    report = pa.analyze(runs)
    cadences = report["metrics"]["M20_cadences"]
    for cadence in pa.SIMULATED_CADENCES_H:
        item = cadences[str(cadence)]
        expected = "pass" if cadence in passing else "fail"
        assert item["verdict"] == expected, (cadence, item)
        if expected == "fail":
            assert item["gap_player_rate"] == 1.0  # les 3 joueurs en trou à chaque passage évalué
            # D52 : la fenêtre part du passage précédent, l'estimation reste proche des vrais
            # manqués (quelques combats par intervalle), pas forcément au-dessus du seuil
            assert item["missed_battles_est"] > 0
        else:
            assert item["players_gap_probable"] == 0 and item["missed_battles_est"] == 0
    # 6 h, décalage 0 : passages de 0:17 et 6:17 → 1 passage évalué ; 4 h : 3 séries de 2
    assert cadences["6"]["runs_evaluated"] == 1
    assert cadences["4"]["runs_evaluated"] == 3
    assert cadences["3"]["runs_evaluated"] == 4
    j04 = report["measures"]["J0-4"]
    assert j04["verdict"] == verdict
    assert report["retained_cadence_h"] == retained
    # J0-8 : 3 min par passage × 24/c × 30
    assert report["measures"]["J0-8"]["value"]["monthly_minutes"] == pytest.approx(3 * 24 / retained * 30)


def test_cadence_observed_misses_and_m16_archive(tmp_path):
    report = pa.analyze(run_hourly_campaign(tmp_path, 450))
    six = report["metrics"]["M20_cadences"]["6"]
    # 0:17 → 6:17 : 48 combats joués par joueur, dont 30 (BATTLELOG_CAPACITY) dans le log lu à 6:17
    assert six["missed_observed"] == 3 * (48 - config.BATTLELOG_CAPACITY)
    assert six["missed_observed_rate"] > config.MISSED_BATTLE_RATE_MAX
    # M16 : cadence retenue 3 h, série 0:17 / 3:17 / 6:17, hors premier passage
    m16 = report["metrics"]["M16_archive"]
    assert m16["cadence_h"] == 3 and m16["runs_measured"] == 2
    assert m16["bytes_per_run_mean"] > 0
    assert report["measures"]["J0-11"]["verdict"] == pa.VERDICT_GO
    # J0-7 : jobs de 3 min, aucun 429
    assert report["measures"]["J0-7"]["verdict"] == pa.VERDICT_GO
    assert report["measures"]["J0-7"]["value"]["job_duration_s"]["p95"] == JOB_SECONDS
    # J0-10 : estimation §5.2 sur le volume de la fenêtre (aucun jour complet)
    db = report["measures"]["J0-10"]["value"]
    assert db["source"] == "window_estimate" and db["r_max"] > config.RETENTION_DAYS
    assert report["measures"]["J0-5"]["verdict"] == pa.VERDICT_ARBITRATE  # < 2 jours complets


def test_rotation_per_collect_interval_slice(tmp_path):
    """J0-12 v2 : rotation par tranche de J0_GO_CADENCE_H (3 h, cadence de la campagne J0 ; la
    production tourne à 2 h depuis D62)."""
    first = at(0, 17)
    battles = regular_battles(900, [P1, P2, P3, P4], first, 7)
    for h in range(7):
        ranking = [P1, P2, P3] if h < 6 else [P1, P4]  # à 6:17, P2 et P3 sortent, P4 entre
        probe_at(tmp_path, first + timedelta(hours=h), ranking, battles)
    rotation = pa.analyze(tmp_path / "runs")["metrics"]["M24_rotation"]
    sliced = rotation["per_interval"]
    assert sliced["interval_h"] == config.J0_GO_CADENCE_H == 3
    assert sliced["intervals"] == 4  # séries 0:17/3:17/6:17, 1:17/4:17, 2:17/5:17
    moved = [i for i in sliced["items"] if i["entered"] or i["left"]]
    assert len(moved) == 1 and (moved[0]["entered"], moved[0]["left"]) == (1, 2)  # 3:17 → 6:17
    assert rotation["consecutive_runs"]["intervals"] == 6
    assert rotation["consecutive_runs"]["left"]["max"] == 2


# ---------------------------------------------------------------------------
# Δt non nul (M11, M12) et cas limites
# ---------------------------------------------------------------------------


def _shift_for_p2(entry: dict, observer: str) -> None:
    if observer == P2:
        entry["battleTime"] = api_time(at(10, 0, 30))


def test_nonzero_delta_t_is_paired_without_battle_id_and_is_a_quasi_duplicate(tmp_path):
    battles = [Battle(at(10, 0), P1, P2, (1, 0), (10, 20), mutate=_shift_for_p2)]
    probe_at(tmp_path, at(10, 20), [P1, P2], battles)
    report = pa.analyze(tmp_path / "runs")
    dt = report["metrics"]["M11_delta_t"]
    assert dt["pairs"] == 1 and dt["zero"] == 0 and dt["p999_s"] == 30
    assert dt["examples"][0]["delta_s"] == 30
    # deux battle_id distincts pour un même combat → M12 le voit
    assert report["metrics"]["M12_quasi_duplicates"]["total"] == 1
    assert report["runs"][0]["quasi_duplicates"] == 1
    j06 = report["measures"]["J0-6"]
    assert j06["verdict"] == pa.VERDICT_CONDITIONAL  # Δt ≠ 0 mais p99,9 ≤ 60 s
    assert j06["value"]["cross_seen_rate"] == 0  # aucun battle_id vu des deux côtés


def test_failed_run_honours_slot_but_is_not_exploited(tmp_path):
    battles = regular_battles(900, [P1, P2], at(0, 17), 3)
    probe_at(tmp_path, at(0, 17), [P1, P2], battles)
    failed = tmp_path / "runs" / key(at(1, 17))
    failed.mkdir(parents=True)
    (failed / probe.SUMMARY_FILE).write_text(json.dumps({
        "started_at": iso(at(1, 17)), "status": "failed", "trigger": "schedule", "duration_s": 1.0,
        "http_attempts": 1, "players_ok": 0, "notes": {"fatal": "forbidden"}}))
    probe_at(tmp_path, at(2, 17), [P1, P2], battles)
    report = pa.analyze(tmp_path / "runs")
    assert report["input"]["runs_found"] == 3 and report["input"]["runs_exploited"] == 2
    assert report["metrics"]["M22_cron"]["slots_missed"] == 0
    assert report["measures"]["J0-1"]["value"]["runs_403"] == [key(at(1, 17))]
    assert report["measures"]["J0-1"]["value"]["rate_2xx"] == pytest.approx(6 / 7)
    assert report["measures"]["J0-1"]["verdict"] == pa.VERDICT_NO_GO  # < 95 % sur ce petit échantillon
    assert report["runs"][1]["exploited"] is False and "battles_new" not in report["runs"][1]


def _summary_only(root: Path, when: datetime, fatal: str | None) -> None:
    run = root / key(when)
    run.mkdir(parents=True)
    ok = fatal is None
    (run / probe.SUMMARY_FILE).write_text(json.dumps({
        "started_at": iso(when), "status": "ok" if ok else "failed", "trigger": "schedule",
        "http_attempts": 1000 if ok else 1, "players_ok": 999 if ok else 0,
        "notes": {"ranking_pages": 1} if ok else {"fatal": fatal}}))


@pytest.mark.parametrize(("fatal_hours", "verdict"), [
    ((), pa.VERDICT_GO),
    ((1,), pa.VERDICT_GO),  # 403 isolé, taux ≥ 99 % : go (§8 v2, D32 (2))
    ((1, 2), pa.VERDICT_NO_GO),  # 403 sur deux passages consécutifs : persistant
])
def test_j0_1_forbidden_isolated_or_persistent(tmp_path, fatal_hours, verdict):
    for h in range(4):
        _summary_only(tmp_path, at(h, 17), "forbidden" if h in fatal_hours else None)
    assert pa.analyze(tmp_path)["measures"]["J0-1"]["verdict"] == verdict


def test_missed_slots_one_to_one():
    slots = [at(h, 17) for h in range(4)]
    # le passage de 3:18 couvre son créneau, pas celui de 2:17 (sauté)
    assert pa.missed_slots_one_to_one(slots, [at(0, 20), at(1, 30), at(3, 18)]) == [at(2, 17)]
    # un passage très en retard rattrape le créneau précédent resté libre
    assert pa.missed_slots_one_to_one(slots[:2], [at(0, 20), at(2, 10)]) == []
    assert pa.missed_slots_one_to_one(slots, []) == slots


def test_malformed_cause_order():
    good = entry_for(Battle(at(1), P1, P2, (1, 0), (1, 2)), P1)
    assert pa.malformed_cause("x") == ("entry_not_object", None)
    bad = json.loads(json.dumps(good))
    bad["team"][0]["crowns"] = None
    assert pa.malformed_cause(bad) == ("crowns_null", "team")
    bad = json.loads(json.dumps(good))
    bad["opponent"][0]["cards"] = bad["opponent"][0]["cards"][:3]
    del bad["opponent"][0]["crowns"]
    assert pa.malformed_cause(bad) == ("cards_not_deck_size", "opponent")  # premier test qui échoue
    bad = json.loads(json.dumps(good))
    bad["battleTime"] = "hier"
    assert pa.malformed_cause(bad) == ("battle_time_unreadable", None)


def test_percentile_nearest_rank():
    assert pa.percentile([], 50) is None
    assert pa.percentile([3, 1, 2], 50) == 2
    assert pa.percentile(range(1, 1001), 99.9) == 999
    assert pa.percentile([0] * 999 + [90], 99.9) == 0


def test_no_runs_exit_code(tmp_path, capsys):
    assert probe.main(["analyze", str(tmp_path)]) == 2
    assert "0 passages" in capsys.readouterr().out


def test_volume_on_two_complete_days(tmp_path):
    """J0-5 : 3 joueurs à 1 combat/h ; passages à 00:17 de J, J+1, J+2 → J et J+1 complets."""
    players = [P1, P2, P3]
    battles = regular_battles(3600, players, at(0, 17), 49)
    for day in range(3):
        probe_at(tmp_path, at(24 * day, 17), players, battles)
    report = pa.analyze(tmp_path / "runs")
    volume = report["metrics"]["M23_volume"]
    assert volume["complete_days"] == ["2026-11-13", "2026-11-14"]
    assert volume["unique_battles_per_complete_day_mean"] == 3 * 24
    assert volume["per_player_per_day"]["pooled"] == {"p50": 24, "p90": 24, "p99": 24, "max": 24}
    assert volume["per_player_per_day"]["player_days"] == 2 * 3
    assert report["measures"]["J0-5"]["verdict"] == pa.VERDICT_GO
    db = report["metrics"]["M25_db_estimate"]
    assert db["source"] == "complete_days"
    expected = (3 * 24 * pa.BATTLE_ROW_BYTES + 3 * 24 / db["cadence_h"] * pa.RANKING_ROW_BYTES
                + pa.OTHER_TABLES_BYTES_PER_DAY)
    assert db["bytes_per_day"] == pytest.approx(expected)
    # §5.2 : R_max = ⌊(RETENTION_TARGET_RATIO × quota − S_fixe) / S_jour⌋, R_70 idem à 70 %
    assert db["r_max"] == (config.RETENTION_TARGET_RATIO * config.DB_QUOTA_BYTES - config.J0_S_FIXE_BYTES) // expected
    assert db["r_70"] == (config.DB_SIZE_WARN_RATIO * config.DB_QUOTA_BYTES - config.J0_S_FIXE_BYTES) // expected
    assert db["peak"]["days_in_base"] == config.RETENTION_DAYS == 38  # 35 + 3 (D62)
    assert db["peak"]["bytes"] == pytest.approx(config.J0_S_FIXE_BYTES + 38 * expected)


# ---------------------------------------------------------------------------
# D33 : logs plus longs que BATTLELOG_CAPACITY (38 et 40 entrées observées)
# ---------------------------------------------------------------------------


def test_logs_longer_than_capacity_count_as_full(tmp_path, monkeypatch):
    """Un log de 40 entrées est plein (n ≥ 30) : capacité observée, trou et estimation restent cohérents."""
    long_log = 40
    monkeypatch.setattr(
        sys.modules[__name__], "log_at",
        lambda battles, tag, when: [entry_for(b, tag) for b in sorted(
            (b for b in battles if tag in (b.a, b.b) and b.time <= when),
            key=lambda b: b.time, reverse=True)[:long_log]],
        raising=True,
    )
    r1, r2 = at(10, 20), at(11, 20)
    # P1 : 40 combats avant R1, puis 40 combats entre R1 et R2 (1 par minute) → pas de recouvrement
    battles = [Battle(at(9, 0) + timedelta(minutes=k), P1, Q, (2, 1), (1, 100 + k)) for k in range(long_log)]
    battles += [Battle(at(10, 30) + timedelta(minutes=k), P1, Q, (2, 1), (1, 200 + k)) for k in range(long_log)]
    # P2 : 29 combats seulement (pas plein)
    battles += [Battle(at(8, 0) + timedelta(minutes=k), P2, Q, (2, 1), (2, 300 + k))
                for k in range(config.BATTLELOG_CAPACITY - 1)]
    probe_at(tmp_path, r1, [P1, P2], battles)
    probe_at(tmp_path, r2, [P1, P2], battles)
    report = pa.analyze(tmp_path / "runs")

    j03 = report["measures"]["J0-3"]["value"]
    assert j03["battlelog_capacity_observed"] == long_log
    assert j03["logs_at_capacity"] == 2  # P1 en R1 et R2 ; P2 (29) jamais
    assert j03["n_distribution"] == {"29": 2, "40": 2}
    second = rows_by_key(report)[key(r2)]
    assert second["players_gap_probable"] == 1
    # L = 09:39, P = R1 = 10:20, t_old = 10:30, t_new = 11:09 : 10 min × 39 / 39 min = 10 (D52)
    assert second["missed_battles_est"] == pytest.approx(10.0)


# ---------------------------------------------------------------------------
# D41 : passages `workflow_dispatch` (cron-job.org) interprétés comme planifiés
# ---------------------------------------------------------------------------


def _summary_trigger(root: Path, when: datetime, trigger: str) -> None:
    run = root / key(when)
    run.mkdir(parents=True)
    (run / probe.SUMMARY_FILE).write_text(json.dumps({
        "started_at": iso(when), "status": "ok", "trigger": trigger,
        "http_attempts": 1000, "players_ok": 999, "notes": {"ranking_pages": 1}}))


@pytest.fixture
def dispatch_campaign(tmp_path) -> Path:
    _summary_trigger(tmp_path, at(0, 20), "manual")  # test manuel avant la bascule
    _summary_trigger(tmp_path, at(1, 17, 30), "manual")
    # 2:17 sauté
    _summary_trigger(tmp_path, at(3, 18), "manual")
    return tmp_path


def test_without_option_manual_runs_are_not_scheduled(dispatch_campaign):
    report = pa.analyze(dispatch_campaign)
    cron = report["metrics"]["M22_cron"]
    assert cron["cron_delay_s"]["n"] == 0
    assert "dispatch_as_schedule_since" not in cron and "dispatch_as_schedule_since" not in report["input"]
    assert all("scheduled_inferred" not in row and row["scheduled_at"] is None for row in report["runs"])
    assert report["measures"]["J0-9"]["verdict"] == pa.VERDICT_NOT_MEASURABLE


def test_dispatch_as_schedule_since(dispatch_campaign):
    report = pa.analyze(dispatch_campaign, dispatch_as_schedule_since=at(1, 0))
    cron = report["metrics"]["M22_cron"]
    # grille depuis le premier créneau ≥ 1:00 : 1:17, 2:17, 3:17
    assert cron["slots_expected"] == 3
    assert cron["missed_slots"] == [iso(at(2, 17))]
    assert cron["cron_delay_s"] == {"n": 2, "p50": 30, "p95": 60, "max": 60}
    assert cron["dispatch_as_schedule_since"] == iso(at(1, 0)) and cron["scheduled_inferred_runs"] == 2
    assert report["input"]["scheduled_inferred_runs"] == 2
    rows = rows_by_key(report)
    before, first = rows[key(at(0, 20))], rows[key(at(1, 17, 30))]
    assert before["scheduled_inferred"] is False and before["scheduled_at"] is None
    assert before["cron_delay_s"] is None and before["trigger"] == "manual"
    assert first["scheduled_inferred"] is True and first["trigger"] == "manual"
    assert first["scheduled_at"] == iso(at(1, 17)) and first["cron_delay_s"] == 30
    j09 = report["measures"]["J0-9"]
    assert j09["verdict"] == pa.VERDICT_NO_GO  # 1 créneau sur 3 manqué
    assert "--dispatch-as-schedule-since" in j09["note"]


def test_dispatch_slots_counted_from_since_even_without_run(dispatch_campaign):
    # bascule à 0:10 : le passage de 0:20 est inféré, 0:17 est honoré ; 2:17 manque
    cron = pa.analyze(dispatch_campaign, dispatch_as_schedule_since=at(0, 10))["metrics"]["M22_cron"]
    assert cron["slots_expected"] == 4 and cron["missed_slots"] == [iso(at(2, 17))]
    # bascule à 23:00 la veille, aucun passage avant 0:20 : 23:17 compte comme manqué
    cron = pa.analyze(dispatch_campaign, dispatch_as_schedule_since=at(-1, 0))["metrics"]["M22_cron"]
    assert cron["missed_slots"] == [iso(at(-1, 17)), iso(at(2, 17))]


def test_dispatch_keeps_real_schedule_runs(tmp_path):
    _summary_trigger(tmp_path, at(0, 19), "schedule")
    _summary_trigger(tmp_path, at(1, 40), "manual")  # avant la bascule : ignoré, mais honore 1:17
    _summary_trigger(tmp_path, at(2, 17, 5), "manual")
    report = pa.analyze(tmp_path, dispatch_as_schedule_since=at(2, 0))
    cron = report["metrics"]["M22_cron"]
    assert cron["cron_delay_s"] == {"n": 2, "p50": 5, "p95": 120, "max": 120}
    assert cron["slots_expected"] == 3 and cron["slots_missed"] == 0
    assert cron["scheduled_inferred_runs"] == 1
    assert rows_by_key(report)[key(at(0, 19))]["scheduled_inferred"] is False


def test_dispatch_option_cli_and_determinism(dispatch_campaign, tmp_path, capsys):
    outs = []
    for name in ("a.json", "b.json"):
        out = tmp_path / "out" / name
        assert probe.main(["analyze", str(dispatch_campaign), "--out", str(out),
                           "--dispatch-as-schedule-since", "2026-11-13T01:00:00Z"]) == 0
        outs.append(out.read_bytes())
    assert outs[0] == outs[1]
    assert "dispatch planifié depuis 2026-11-13T01:00:00Z" in capsys.readouterr().out
    assert pa.parse_utc("2026-11-13T01:00:00+00:00") == at(1, 0) == pa.parse_utc("2026-11-13T01:00:00")
    with pytest.raises(SystemExit):
        probe.main(["analyze", str(dispatch_campaign), "--dispatch-as-schedule-since", "hier"])


# ---------------------------------------------------------------------------
# T27 : §8 v2.2 (J0-4, J0-6, J0-9, J0-10), M11 recalculé, seuils en config (D32 (4))
# ---------------------------------------------------------------------------


def _cadences(passing: set[int]) -> dict:
    return {str(c): {"gap_player_rate": 0.0 if c in passing else 1.0,
                     "missed_battle_rate": 0.0 if c in passing else 1.0, "missed_observed_rate": None,
                     "runs_irregular": 0,
                     "runs_evaluated": 4, "verdict": "pass" if c in passing else "fail"}
            for c in config.J0_SIMULATED_CADENCES_H}


@pytest.mark.parametrize(("passing", "minutes_per_run", "verdict", "retained"), [
    ({1, 2, 3}, 3, pa.VERDICT_GO, 3),
    ({1, 2, 3, 4, 6}, 3, pa.VERDICT_GO, 3),  # 4 et 6 h signalés, cadence 3 h
    ({1, 2}, 3, pa.VERDICT_CONDITIONAL, 2),  # 3 × 12 × 30 = 1 080 min ≤ 1 500
    ({1, 2}, 5, pa.VERDICT_ARBITRATE, 3),  # 5 × 12 × 30 = 1 800 min > 1 500 : décision de l'humain
    ({1, 2}, None, pa.VERDICT_ARBITRATE, 3),  # minutes inconnues
    ({1}, 3, pa.VERDICT_NO_GO, 3),
    ({1, 4, 6}, 3, pa.VERDICT_NO_GO, 3),  # ni 3 h ni 2 h
])
def test_j0_4_v2_verdicts(passing, minutes_per_run, verdict, retained):
    measure, cadence = pa.j0_4(_cadences(passing), minutes_per_run)
    assert (measure["verdict"], cadence) == (verdict, retained)
    if 4 in passing:
        assert "4" in measure["note"]
    if verdict == pa.VERDICT_CONDITIONAL:
        assert measure["value"]["actions_minutes_at_conditional_cadence"] == 1080


def _dt(p999, pairs=10, mirror=0, decks=0) -> dict:
    return {"pairs": pairs, "p999_s": p999, "crowns_mirror_mismatch": mirror, "decks_mismatch": decks}


def _conflicts(crowns=0, decks=0) -> dict:
    return {"battle_ids_in_conflict": max(crowns, decks), "crowns_differ": crowns, "decks_differ": decks,
            "examples": []}


@pytest.mark.parametrize(("dt", "conflicts", "verdict"), [
    (_dt(0), _conflicts(), pa.VERDICT_GO),
    (_dt(config.DEDUP_TIME_TOLERANCE_S), _conflicts(), pa.VERDICT_GO),  # p99,9 = 2 s : go (égalité)
    (_dt(3), _conflicts(), pa.VERDICT_CONDITIONAL),
    (_dt(60), _conflicts(), pa.VERDICT_CONDITIONAL),
    (_dt(1, mirror=1), _conflicts(), pa.VERDICT_CONDITIONAL),  # couronnes non miroir = conflit
    (_dt(61), _conflicts(), pa.VERDICT_NO_GO),
    (_dt(0), _conflicts(decks=1), pa.VERDICT_NO_GO),  # decks incohérents
    (_dt(0, decks=1), _conflicts(), pa.VERDICT_NO_GO),
    (_dt(None, pairs=0), _conflicts(), pa.VERDICT_NOT_MEASURABLE),
])
def test_j0_6_v2_verdicts(dt, conflicts, verdict):
    assert pa.j0_6([], dt, conflicts, pa.Collected())["verdict"] == verdict


def _cron(p95_s, missed, expected=100) -> dict:
    return {"cron_delay_s": {"n": expected, "p50": 0, "p95": p95_s, "max": p95_s},
            "slots_expected": expected, "slots_missed": missed, "slots_missed_rate": missed / expected}


@pytest.mark.parametrize(("cron", "verdict"), [
    (_cron(30 * 60, 0), pa.VERDICT_GO),
    (_cron(30 * 60 + 1, 0), pa.VERDICT_CONDITIONAL),  # p95 > 30 min
    (_cron(90 * 60, 0), pa.VERDICT_CONDITIONAL),  # plus de branche « à arbitrer » au-delà de 60 min
    (_cron(60, 5), pa.VERDICT_CONDITIONAL),  # 5 % de créneaux manqués
    (_cron(60, 6), pa.VERDICT_NO_GO),  # 6 % > 5 %
])
def test_j0_9_v2_verdicts(cron, verdict):
    assert pa.j0_9(cron)["verdict"] == verdict


def _volume(per_day) -> dict:
    return {"unique_battles_per_complete_day_mean": per_day, "unique_battles_per_day_window_estimate": None}


class _RankedRun:
    exploited = True
    summary = {"ranking_size": config.RANKING_TARGET_SIZE}
    started_at = datetime(2026, 11, 14, 11, 17, tzinfo=timezone.utc)


@pytest.mark.parametrize(("per_day", "r_max", "r_70", "verdict"), [
    # tableau de §5.2 (S_fixe ≈ 20 Mo, 3 h : cadence de J0-4 go) : préliminaire, bas, haut
    (14_700, 48, 57, pa.VERDICT_GO),
    (10_000, 67, 80, pa.VERDICT_GO),
    (20_000, 37, 43, pa.VERDICT_CONDITIONAL),
    (24_000, 31, 36, pa.VERDICT_NO_GO),
])
def test_j0_10_v2_r_max(per_day, r_max, r_70, verdict):
    db = pa.db_estimate(_volume(per_day), [_RankedRun()], config.J0_GO_CADENCE_H)
    s_day = per_day * 343 + 8 * 1000 * 80 + 50_000
    assert db["bytes_per_day"] == pytest.approx(s_day)
    assert (db["r_max"], db["r_70"]) == (r_max, r_70)
    assert db["r_max"] == int((config.RETENTION_TARGET_RATIO * config.DB_QUOTA_BYTES - config.J0_S_FIXE_BYTES)
                              // s_day)
    assert pa.j0_10(db)["verdict"] == verdict
    # pic par saison (grâce 3 j, D62) : 28 j (31 j en base) et 35 j (38 j en base) ; saisons depuis
    # celle du dernier passage
    assert db["peak_by_season_days"]["28"]["days_in_base"] == 31
    assert db["peak_by_season_days"]["35"]["bytes"] == pytest.approx(config.J0_S_FIXE_BYTES + 38 * s_day)
    assert [(s["start"], s["days"], s["peak_at"]) for s in db["seasons"]] == [
        ("2026-11-02T08:00:00Z", 35, "2026-12-10T08:00:00Z"),
        ("2026-12-07T08:00:00Z", 28, "2027-01-07T08:00:00Z"),
        ("2027-01-04T08:00:00Z", 28, "2027-02-04T08:00:00Z"),
    ]
    if per_day == 14_700:  # §5.2 à 3 h : ≈ 238 Mo au pic de 38 j (≈ 261 Mo à 42 j)
        assert db["peak"]["mb"] == pytest.approx(238, abs=1)


def test_j0_10_not_measurable_without_volume():
    db = pa.db_estimate(_volume(None), [_RankedRun()], config.COLLECT_INTERVAL_H)
    assert pa.j0_10(db)["verdict"] == pa.VERDICT_NOT_MEASURABLE


def _shift_1s_for_p2(entry: dict, observer: str) -> None:
    if observer == P2:
        entry["battleTime"] = api_time(at(10, 0, 1))


def test_m11_merges_one_second_shift_across_runs(tmp_path):
    """D39 : un combat vu à 1 s d'écart par les deux côtés est un seul combat (M11), même quand le
    2e côté n'arrive qu'au passage suivant ; |Δt| = 1 s ≤ 2 s → J0-6 go."""
    battles = [Battle(at(10, 0), P1, P2, (1, 0), (10, 20), mutate=_shift_1s_for_p2),
               Battle(at(10, 5), P1, Q, (2, 1), (10, 30))]
    probe_at(tmp_path, at(10, 20), [P1], battles)
    probe_at(tmp_path, at(11, 20), [P1, P2], battles)
    report = pa.analyze(tmp_path / "runs")
    j06 = report["measures"]["J0-6"]
    m11 = j06["value"]["m11"]
    assert (m11["strict_battle_ids"], m11["unique_battles"], m11["merged_ids"]) == (3, 2, 1)
    assert m11["dt_hist"] == {"1": 1}
    assert j06["value"]["battles_seen_both_sides"] == 1
    assert j06["value"]["delta_t"]["p999_s"] == 1
    assert j06["verdict"] == pa.VERDICT_GO
    assert report["metrics"]["M12_quasi_duplicates"]["total"] == 0
    rows = rows_by_key(report)
    # le 2e passage revoit les deux combats déjà en base : rien de nouveau
    assert rows[key(at(11, 20))]["battles_new"] == 0
    assert rows[key(at(11, 20))]["battles_dup_prev_runs"] == 2
    assert report["metrics"]["M23_volume"]["unique_battles_total"] == 2


def test_rematch_with_other_decks_is_not_paired(tmp_path):
    """J0-6 : deux combats de la même paire à 90 s d'écart, decks différents : revanche écartée."""
    battles = [Battle(at(10, 0), P1, P2, (1, 0), (10, 20)), Battle(at(10, 1, 30), P1, P2, (0, 1), (11, 21))]
    probe_at(tmp_path, at(10, 20), [P1, P2], battles)
    dt = pa.analyze(tmp_path / "runs")["metrics"]["M11_delta_t"]
    assert dt["pairs"] == 2 and dt["p999_s"] == 0 and dt["rematches_excluded"] == 2


def test_j0_thresholds_live_in_config():
    """D32 (4) : seuils de §8 et tailles unitaires de §5.2 en config, aux valeurs de la spec v2.2."""
    # J0-4 : go à 3 h (grille historique de §8), constante découplée de la cadence de production
    # (2 h, D62, D65 (3)) ; le verdict final « go sous condition : 2 h » reste reproductible
    assert config.J0_GO_CADENCE_H == 3 and config.COLLECT_INTERVAL_H == 2
    assert config.J0_GO_CADENCE_H != config.J0_CONDITIONAL_CADENCE_H
    assert config.J0_CONDITIONAL_CADENCE_H == 2
    assert config.J0_ACTIONS_MINUTES_GO == 1500
    assert config.J0_DT_P999_GO_MAX_S == config.DEDUP_TIME_TOLERANCE_S == 2
    assert config.J0_DT_P999_MAX_S == 60 and config.J0_DT_PAIR_WINDOW_S == 120
    assert (config.J0_CRON_P95_GO_MIN, config.J0_SLOTS_MISSED_RATE_NO_GO) == (30, 0.05)
    assert (config.J0_BATTLE_ROW_BYTES, config.J0_RANKING_ROW_BYTES) == (343, 80)
    assert config.J0_S_FIXE_BYTES == 20_000_000
    assert pa.SIMULATED_CADENCES_H is config.J0_SIMULATED_CADENCES_H
    names = {n for n in config.config_values() if n.startswith("J0_")}
    assert "J0_DB_DAYS_GO" not in names  # critère v1.2 (days_to_warn ≥ 90) retiré


# ---------------------------------------------------------------------------
# L41 : enquête J0-4 — estimateur M20 sur des cas construits à la main
# ---------------------------------------------------------------------------

CAP = config.BATTLELOG_CAPACITY


def _sim_run(started_at: datetime, players: list[pa.PlayerRead]) -> pa.Run:
    return pa.Run(key=key(started_at), directory=Path("."), summary={}, job=None, started_at=started_at,
                  status="ok", trigger="schedule", slot=started_at, raw_path=None, players=players,
                  has_observations=True)


def _log(times: list[datetime], retained: int | None = None) -> tuple[tuple[datetime, ...], tuple[int, ...]]:
    """Log tel que lu : les CAP entrées les plus récentes ; `retained` premières retenues (tout si None)."""
    log = sorted(times)[-CAP:]
    count = len(log) if retained is None else retained
    return tuple(log), tuple(range(count))


def _read(tag: str, times: list[datetime], at_time: datetime, retained_every: int = 1) -> pa.PlayerRead:
    """Lecture à `at_time` d'un joueur dont les combats (tout mode) sont `times`.

    Une entrée sur `retained_every` est un Path of Legends (les autres : autres modes, non retenues).
    """
    log = sorted(t for t in times if t <= at_time)[-CAP:]
    retained = tuple(i for i, _ in enumerate(log) if i % retained_every == 0)
    return pa.PlayerRead(tag, "ok", len(log), tuple(log), retained)


def _every(start: datetime, step_s: float, count: int) -> list[datetime]:
    return [start + timedelta(seconds=step_s * k) for k in range(count)]


def test_l41_10_battles_per_hour_hourly_reads_overlap():
    """10 combats/h, lecture toutes les heures : le log (3 h) recouvre la lecture précédente."""
    times = _every(at(0, 0), 360, 60)  # 0:00 → 5:54, un combat toutes les 6 min
    series = [_sim_run(at(h, 17), [_read(P1, times, at(h, 17))]) for h in (3, 4, 5)]
    sims = pa.simulate_series(series, 1)
    assert [s.players_gap_probable for s in sims] == [0, 0, 0]
    assert [s.missed_battles_est for s in sims] == [0.0, 0.0, 0.0]


def test_l41_40_battles_per_hour_hourly_reads_gap():
    """40 combats/h (un toutes les 90 s), lecture toutes les heures : 40 nouveaux combats, 30 lus.

    L = 3:16:30 (dernier combat vu à 3:17) ; log de 4:17 : 3:33:00 → 4:16:30 (30 entrées).
    Vrais manqués : 3:18:00 … 3:31:30 = 10 combats. M20 (D52), fenêtre W = max(L, 3:17:00) =
    3:17:00 : (3:33:00 − 3:17:00) × 29 / 2 610 s = 960 / 90 = 10,67 (l'ancienne fenêtre depuis L
    donnait 990 s × 29 / 2 610 s = 11).
    """
    times = _every(at(0, 0), 90, 4 * 40 + 20)  # 0:00 → 4:28:30
    series = [_sim_run(at(h, 17), [_read(P1, times, at(h, 17))]) for h in (3, 4)]
    sim = pa.simulate_series(series, 1)[1]
    assert sim.players_gap_probable == 1
    assert sim.missed_battles_est == pytest.approx(960 / 90)
    assert sim.missed_battles_est_reentry == 0.0


def test_l41_mixed_types_apply_part_pol():
    """40 combats/h dont un sur deux hors Path of Legends : la capacité de 30 porte sur tous les
    modes (cadence calculée sur toutes les entrées), puis part_pol = 15/30 → 10,67 × 0,5."""
    times = _every(at(0, 0), 90, 4 * 40 + 20)
    series = [_sim_run(at(h, 17), [_read(P1, times, at(h, 17), retained_every=2)]) for h in (3, 4)]
    sim = pa.simulate_series(series, 1)[1]
    assert len(series[1].players[0].retained) == CAP // 2
    assert sim.missed_battles_est == pytest.approx(960 / 90 / 2)


def test_d52_idle_player_window_starts_at_previous_run():
    """L est le dernier combat **vu**, pas l'heure de la lecture (enquête L41, D52 (1)).

    Joueur inactif depuis 2:00, lu à 8:17 (L = 2:00), puis 30 combats à 12/h de 8:30 à 10:55,
    lu à 11:17 (cadence 3 h). Aucun combat n'a pu être manqué entre 2:00 et 8:17 (la lecture de
    8:17 les aurait vus). Fenêtre depuis 8:17 : 13 × 29 / 145 = 2,6 (la fenêtre depuis L étendait
    la cadence de session sur 6 h 30 : 78 combats « manqués »).
    """
    times = [at(2, 0)] + _every(at(8, 30), 300, CAP)
    series = [_sim_run(at(8, 17), [_read(P1, times, at(8, 17))]),
              _sim_run(at(11, 17), [_read(P1, times, at(11, 17))])]
    sim = pa.simulate_series(series, 3)[1]
    assert sim.players_gap_probable == 1
    assert sim.missed_battles_est == pytest.approx(2.6)


def test_d52_reentry_counted_apart_and_capped_at_previous_run():
    """Joueur lu à 0:17, sorti du classement à 1:17, revenu à 2:17 : sa fenêtre M20 part du
    passage précédent (1:17), pas de L ; la part est isolée dans `missed_battles_est_reentry`. Un combat à 0:00 (seul vu
    à 0:17, donc L = 0:00), puis 40 combats/h de 0:30 à 2:13:30."""
    times = [at(0, 0)] + _every(at(0, 30), 90, 70)  # 0:30 → 2:13:30
    series = [_sim_run(at(0, 17), [_read(P1, times, at(0, 17))]),
              _sim_run(at(1, 17), []),
              _sim_run(at(2, 17), [_read(P1, times, at(2, 17))])]
    sims = pa.simulate_series(series, 1)
    sim = sims[2]
    # log de 2:17 : 70 − 30 = 40e combat → t_old = 0:30 + 40 × 90 s = 1:30:00 ; L = 0:00
    # fenêtre depuis 1:17 : 13 min / 90 s = 8,67 (depuis L : 90 min × 29 / (29 × 90 s) = 60)
    assert sim.missed_battles_est == pytest.approx(780 / 90)
    assert sim.missed_battles_est_reentry == pytest.approx(780 / 90)


@pytest.mark.parametrize(("delay_min", "regular"), [(0, True), (30, True), (31, False), (-31, False)])
def test_l41_regular_interval_tolerance(delay_min, regular):
    first = _sim_run(at(8, 17), [])
    second = _sim_run(at(9, 17) + timedelta(minutes=delay_min), [])
    assert pa.is_regular_interval(first, second, 1) is regular
    assert config.J0_CADENCE_INTERVAL_TOLERANCE_MIN == config.J0_CRON_P95_GO_MIN


def test_l41_spaced_runs_before_protocol_do_not_measure_hourly_cadence(tmp_path):
    """Passages à 0:17 puis 5:17, 6:17, 7:17 ; 15 combats/h : à 1 h, le log de 30 (2 h) recouvre
    toujours. L'intervalle de 5 h n'est pas évalué à 1 h (avant L41 il y créait des trous)."""
    players = [P1, P2, P3]
    battles = regular_battles(240, players, at(0, 17), 8)
    for h in (0, 5, 6, 7):
        probe_at(tmp_path, at(h, 17), players, battles)
    hourly = pa.analyze(tmp_path / "runs")["metrics"]["M20_cadences"]["1"]
    assert (hourly["runs_evaluated"], hourly["runs_irregular"]) == (2, 1)
    assert hourly["players_gap_probable"] == 0 and hourly["missed_battles_est"] == 0
    assert hourly["verdict"] == "pass"
