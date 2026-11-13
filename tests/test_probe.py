"""T9 — un passage de sonde J0 (`python -m tracker.probe run`) : M1, M7, M9, M17, M18, M19 intra, M23.

Aucun réseau : transport simulé (`tracker.fake_api`). Les sorties vont dans `tmp_path`.
Le monde de 1 000 joueurs est généré dans `tmp_path`, avec une horloge simulée partagée par
le seau à jetons, les backoffs et l'horodatage du passage (`now`).
"""

import asyncio
import gzip
import json
import logging
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import FIXTURES, TAG_A, TAG_B, TAG_D
from tracker import config, normalize, probe
from tracker.api import ApiClient, TokenBucket
from tracker.archive import read_archive
from tracker.fake_api import FixtureTransport, fixture_transport
from tracker.fetch import FATAL_CIRCUIT_OPEN, FATAL_FORBIDDEN, FATAL_RANKING_UNREADABLE, run_fetch

REPO = Path(__file__).resolve().parent.parent
FAKE_TOKEN = "tok-T9-FAKE-7f3c9e1d-SECRET"  # reconnaissable, jamais un vrai jeton
BASE_URL = "https://api.example.test/v1"
TAG_C = "#YVJ2C8Q0"
TAG_E = "#LQ8CVPJ2"
T0 = datetime(2026, 11, 13, 12, 17, 0, tzinfo=timezone.utc)
FILES = (probe.SUMMARY_FILE, probe.OBSERVATIONS_FILE, probe.RAW_FILE)


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.start = start
        self.now = start

    def __call__(self) -> float:
        return self.now

    @property
    def elapsed(self) -> float:
        return self.now - self.start

    def utc(self) -> datetime:
        return T0 + timedelta(seconds=self.elapsed)

    async def sleep(self, seconds: float) -> None:
        self.now += max(0.0, seconds)
        await asyncio.sleep(0)


def make_client(transport, clock: FakeClock, token: str = FAKE_TOKEN) -> ApiClient:
    bucket = TokenBucket(config.MAX_REQUESTS_PER_SECOND, clock=clock, sleep=clock.sleep)
    return ApiClient(token, base_url=BASE_URL, transport=transport, bucket=bucket,
                     sleep=clock.sleep, rand=lambda: 0.5)


def probe_with(transport, out_dir, clock=None, **kwargs):
    clock = clock or FakeClock()

    async def main():
        async with make_client(transport, clock) as api:
            return await probe.run_probe(api, out_dir, now=clock.utc, env={}, **kwargs)

    return asyncio.run(main()), clock


def load_summary(out_dir) -> dict:
    return json.loads((Path(out_dir) / probe.SUMMARY_FILE).read_text(encoding="utf-8"))


def load_observations(out_dir) -> dict[str, dict]:
    return {rec["tag"]: rec for rec in read_archive(Path(out_dir) / probe.OBSERVATIONS_FILE)}


def battle_ids_at(observation: dict, battle_time: str) -> list[int]:
    return [e["battle_id"] for e in observation["entries"] if e["battle_time"] == battle_time]


def all_output_text(out_dir) -> str:
    """Contenu de tous les fichiers produits : bruts et décompressés."""
    chunks = []
    for path in Path(out_dir).rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            chunks.append(data.decode("latin-1"))
            if path.suffix == ".gz":
                chunks.append(gzip.decompress(data).decode("utf-8"))
    return "\n".join(chunks)


def synth_tag(i: int) -> str:
    return f"#P{i:06d}"


def _player(tag: str, crowns: int, first_card: int) -> dict:
    cards = [{"id": 26000000 + first_card + k, "level": 11, "maxLevel": 11} for k in range(config.DECK_SIZE)]
    return {"tag": tag, "crowns": crowns, "cards": cards, "supportCards": [{"id": 159000000}]}


def _battle_time(minutes: int) -> str:
    return (datetime(2026, 11, 13, 0, 0, tzinfo=timezone.utc) + timedelta(minutes=minutes)).strftime(
        "%Y%m%dT%H%M%S.000Z"
    )


def write_world(directory: Path, n_players: int, page_size: int, missing: set[int]) -> None:
    """Classement de `n_players` en pages de `page_size`. Le joueur i joue un combat contre
    i+1 (horodatage i minutes) : ce combat figure dans les logs de i et de i+1. Chaque log
    contient aussi une entrée `riverRacePvP`. Les rangs de `missing` n'ont pas de log (404)."""
    starts = range(0, n_players, page_size)
    for number, start in enumerate(starts, start=1):
        last = number == len(starts)
        page = {
            "items": [
                {"tag": synth_tag(i), "eloRating": 4000 - i, "rank": i}
                for i in range(start + 1, min(start + page_size, n_players) + 1)
            ],
            "paging": {"cursors": {} if last else {"after": f"cursor-{number}"}},
        }
        (directory / f"ranking_page_{number}.json").write_text(json.dumps(page))
    for i in range(1, n_players + 1):
        if i in missing:
            continue
        log = []
        for low in (i, i - 1):  # combats (i, i+1) et (i-1, i)
            high = low + 1
            if low < 1 or high > n_players:
                continue
            me, other = (low, high) if low == i else (high, low)
            # le plus petit indice gagne 2–1 ; vu en miroir dans le log de l'autre
            crowns = {low: 2, high: 1}
            log.append({
                "type": config.RETAINED_BATTLE_TYPES[0],
                "battleTime": _battle_time(low),
                "team": [_player(synth_tag(me), crowns[me], me % 50)],
                "opponent": [_player(synth_tag(other), crowns[other], other % 50)],
            })
        log.append({
            "type": "riverRacePvP",
            "battleTime": _battle_time(5000 + i),
            "team": [_player(synth_tag(i), 1, 0)],
            "opponent": [_player("#Q0000000", 0, 1)],
        })
        (directory / f"battlelog_{synth_tag(i)[1:]}.json").write_text(json.dumps(log))


# ---------------------------------------------------------------------------
# Critère de fin T9 : passage sur les fixtures
# ---------------------------------------------------------------------------


def test_fixture_run_produces_three_files_and_counters(tmp_path):
    out = tmp_path / "out" / "t"
    assert probe.main(["run", "--offline", str(FIXTURES), "--out", str(out)]) == 0
    for name in FILES:
        assert (out / name).is_file(), name

    s = load_summary(out)
    assert s["players_targeted"] == 5
    assert s["players_ok"] == 3
    assert s["players_404"] == 2
    assert s["players_error"] == 0
    assert s["ranking_size"] == 5
    # M7 : A = 2 autres modes, 1 non-1v1, 2 malformées ; D = 4 riverRacePvP ; B = 0 rejet
    assert s["rejected_other_mode"] == 6
    assert s["rejected_not_1v1"] == 1
    assert s["rejected_malformed"] == 2
    assert s["notes"]["rejected_other_mode_types"] == {"friendly": 1, "riverRacePvP": 5}
    assert s["entries_seen"] == 8 + 3 + 25
    assert s["retained_seen"] == 3 + 3 + 21
    # M19 intra : les deux combats A–B sont vus des deux côtés
    assert s["battles_dup_intra_run"] == 2
    assert s["cross_seen"] == 2
    assert s["merge_conflicts"] == 0
    assert s["notes"]["battles_unique"] == 27 - 2
    assert s["players_log_full"] == 0  # D : 25 entrées < BATTLELOG_CAPACITY (30, D33)
    # M18 : 2 pages + 5 battlelogs, sans retry ; 404 non comptés en échec
    assert (s["requests_total"], s["http_attempts"], s["retries_total"]) == (7, 7, 0)
    assert s["notes"]["requests_failed"] == 0
    # M1 : 5 < RANKING_MIN_SIZE et M17 : 3/5 → degraded, pas failed
    assert s["status"] == "degraded"
    assert any(t.startswith("RANKING_MIN_SIZE") for t in s["notes"]["thresholds"])
    assert s["config_hash"] == config.config_hash()
    assert s["duration_s"] >= 0 and s["started_at"] <= s["finished_at"]
    # colonnes inter-passages : calculées par T11, pas par le passage
    for name in probe.DEFERRED_FIELDS:
        assert s[name] is None, name

    obs = load_observations(out)
    assert list(obs) == [TAG_A, TAG_B, TAG_C, TAG_D, TAG_E]  # ordre des rangs
    assert [obs[t]["rank"] for t in obs] == [1, 2, 3, 4, 5]
    assert obs[TAG_C]["outcome"] == "not_found" and obs[TAG_C]["status_code"] == 404
    assert obs[TAG_C]["n"] is None and obs[TAG_C]["entries"] == []
    assert (obs[TAG_A]["n"], obs[TAG_B]["n"], obs[TAG_D]["n"]) == (8, 3, 25)
    # M9 : le combat A–B a le même battle_id dans les observations de A et de B
    for when in ("2026-11-10T18:32:45Z", "2026-11-10T18:36:57Z"):
        ids_a, ids_b = battle_ids_at(obs[TAG_A], when), battle_ids_at(obs[TAG_B], when)
        assert len(ids_a) == len(ids_b) == 1
        assert ids_a == ids_b and isinstance(ids_a[0], int)
    a_vs_b = next(e for e in obs[TAG_A]["entries"] if e["battle_time"] == "2026-11-10T18:32:45Z")
    b_vs_a = next(e for e in obs[TAG_B]["entries"] if e["battle_time"] == "2026-11-10T18:32:45Z")
    assert a_vs_b["opponent"] == TAG_B and b_vs_a["opponent"] == TAG_A
    assert a_vs_b["crowns"] == b_vs_a["crowns"][::-1]  # couronnes en miroir (J0-6)
    assert a_vs_b["deck_hash"] == b_vs_a["deck_hash"][::-1]
    rejected = [e for e in obs[TAG_A]["entries"] if not e["retained"]]
    assert sorted(e["rejection"] for e in rejected) == sorted(
        ["rejected_other_mode"] * 2 + ["rejected_not_1v1"] + ["rejected_malformed"] * 2
    )
    assert all(e["battle_id"] is None for e in rejected)

    # D17 : archive brute = pages de classement + logs complets
    raw = list(read_archive(out / probe.RAW_FILE))
    assert raw[0]["kind"] == "meta"
    assert [r["page"] for r in raw if r["kind"] == "ranking_page"] == [1, 2]
    logs = {r["tag"]: r for r in raw if r["kind"] == "battlelog"}
    assert set(logs) == {TAG_A, TAG_B, TAG_C, TAG_D, TAG_E}
    assert logs[TAG_D]["body"] == json.loads((FIXTURES / "battlelog_8QVU2CGL.json").read_text())
    assert logs[TAG_E]["status"] == 404 and logs[TAG_E]["body"] is None
    assert s["archive_bytes"] == (out / probe.RAW_FILE).stat().st_size


def test_cli_command_of_the_task_card(tmp_path):
    """La commande de la fiche, telle quelle (sous-processus), avec un faux jeton dans l'environnement."""
    out = tmp_path / "out" / "t"
    env = {**os.environ, config.ENV_API_TOKEN: FAKE_TOKEN, "PYTHONPATH": str(REPO)}
    proc = subprocess.run(
        [sys.executable, "-m", "tracker.probe", "run", "--offline", str(FIXTURES), "--out", str(out)],
        capture_output=True, text=True, env=env, cwd=REPO, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert all((out / name).is_file() for name in FILES)
    assert "status=degraded" in proc.stdout
    assert "::warning::RANKING_MIN_SIZE" in proc.stdout
    assert FAKE_TOKEN not in proc.stdout + proc.stderr
    assert FAKE_TOKEN not in all_output_text(out)


# ---------------------------------------------------------------------------
# Passages `failed` : summary.json présent, code de sortie 1
# ---------------------------------------------------------------------------


def _scripted_fixture_transport(script):
    def factory(directory, _script=None):
        return fixture_transport(directory, script)

    return factory


def test_forbidden_on_ranking_writes_failed_summary_and_exits_1(tmp_path, monkeypatch):
    monkeypatch.setattr(probe, "fixture_transport", _scripted_fixture_transport({"ranking": [403]}))
    out = tmp_path / "run"
    assert probe.main(["run", "--offline", str(FIXTURES), "--out", str(out)]) == 1
    s = load_summary(out)
    assert s["status"] == "failed"
    assert s["notes"]["fatal"] == FATAL_FORBIDDEN
    assert "403" in s["notes"]["fatal_detail"]
    assert any(t.startswith("FATAL: forbidden") for t in s["notes"]["thresholds"])
    assert (s["players_targeted"], s["players_ok"], s["requests_total"]) == (0, 0, 1)
    assert s["finished_at"] is not None and s["duration_s"] is not None
    # les deux autres fichiers existent aussi (archive réduite à `meta`, aucune observation)
    assert [r["kind"] for r in read_archive(out / probe.RAW_FILE)] == ["meta"]
    assert list(read_archive(out / probe.OBSERVATIONS_FILE)) == []


def test_unreadable_ranking_exits_1(tmp_path):
    empty = tmp_path / "no_fixtures"
    empty.mkdir()
    out = tmp_path / "run"
    assert probe.main(["run", "--offline", str(empty), "--out", str(out)]) == 1
    s = load_summary(out)
    assert s["status"] == "failed"
    assert s["notes"]["fatal"] == FATAL_RANKING_UNREADABLE


def test_forbidden_midway_keeps_partial_observations(tmp_path):
    transport = fixture_transport(FIXTURES, {TAG_B: [403]})
    summary, _ = probe_with(transport, tmp_path)
    assert summary["status"] == "failed"
    assert summary["notes"]["fatal"] == FATAL_FORBIDDEN
    obs = load_observations(tmp_path)
    assert list(obs) == [TAG_A, TAG_B, TAG_C, TAG_D, TAG_E]  # tous les joueurs visés
    assert obs[TAG_B]["outcome"] == probe.NOT_FETCHED
    assert summary["notes"]["players_not_fetched"] >= 1
    assert summary["players_targeted"] == 5


def test_circuit_breaker_is_fatal(tmp_path):
    write_world(tmp_path, 100, 100, missing=set())
    failing = {synth_tag(i): [503] * config.RETRY_MAX_ATTEMPTS for i in range(1, 41)}
    out = tmp_path / "run"
    summary, _ = probe_with(fixture_transport(tmp_path, failing), out)
    assert summary["status"] == "failed"
    assert summary["notes"]["fatal"] == FATAL_CIRCUIT_OPEN
    assert summary["players_error"] >= config.ABORT_MIN_CALLS * config.ABORT_ERROR_RATE - 1
    assert summary["http_5xx"] >= summary["players_error"] * config.RETRY_MAX_ATTEMPTS
    assert summary["notes"]["players_not_fetched"] > 0
    assert (out / probe.SUMMARY_FILE).is_file()


class HangingTransport(FixtureTransport):
    """Les battlelogs ne répondent jamais dans le délai (temps réel de la boucle)."""

    async def handle_async_request(self, request):
        if "battlelog" in request.url.path:
            await asyncio.sleep(30)
        return await super().handle_async_request(request)


def test_run_timeout_is_fatal(tmp_path):
    summary, _ = probe_with(HangingTransport(FIXTURES), tmp_path, timeout_s=0.2)
    assert summary["status"] == "failed"
    assert summary["notes"]["fatal"] == probe.FATAL_RUN_TIMEOUT
    assert (tmp_path / probe.SUMMARY_FILE).is_file()


def test_missing_token_in_real_mode_exits_1(tmp_path, monkeypatch):
    monkeypatch.delenv(config.ENV_API_TOKEN, raising=False)
    out = tmp_path / "run"
    assert probe.main(["run", "--out", str(out), "--trigger", "schedule"]) == 1
    s = load_summary(out)
    assert s["status"] == "failed" and s["trigger"] == "schedule"
    assert s["notes"]["fatal"] == probe.FATAL_NO_TOKEN


def test_internal_error_still_writes_summary(tmp_path, monkeypatch):
    def boom(_fetch):
        raise RuntimeError(f"échec simulé avec {FAKE_TOKEN} dans le message")

    monkeypatch.setattr(probe, "build_observations", boom)
    summary, _ = probe_with(fixture_transport(FIXTURES), tmp_path, secrets=(FAKE_TOKEN,))
    assert summary["status"] == "failed"
    assert summary["notes"]["fatal"] == probe.FATAL_INTERNAL
    assert "RuntimeError" in summary["notes"]["fatal_detail"]
    assert FAKE_TOKEN not in (tmp_path / probe.SUMMARY_FILE).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Le jeton n'apparaît nulle part
# ---------------------------------------------------------------------------


def test_token_never_written_nor_printed(tmp_path, monkeypatch, capfd, caplog):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv(config.ENV_API_TOKEN, FAKE_TOKEN)
    seen_headers = []

    def recording(directory, _script=None):
        transport = fixture_transport(directory, {TAG_D: [403]})
        handler = transport.handle_async_request

        async def spy(request):
            seen_headers.append(request.headers.get("Authorization"))
            return await handler(request)

        transport.handle_async_request = spy
        return transport

    monkeypatch.setattr(probe, "fixture_transport", recording)
    ok_out, failed_out = tmp_path / "ok", tmp_path / "failed"
    assert probe.main(["run", "--offline", str(FIXTURES), "--out", str(failed_out)]) == 1
    monkeypatch.setattr(probe, "fixture_transport", fixture_transport)
    assert probe.main(["run", "--offline", str(FIXTURES), "--out", str(ok_out)]) == 0

    # le jeton a bien été envoyé (sinon le test ne prouverait rien)…
    assert f"Bearer {FAKE_TOKEN}" in seen_headers
    # … mais il n'est dans aucun fichier, ni sur stdout / stderr, ni dans les logs
    captured = capfd.readouterr()
    assert FAKE_TOKEN not in captured.out
    assert FAKE_TOKEN not in captured.err
    assert FAKE_TOKEN not in caplog.text
    assert "::error::" in captured.out  # le passage failed est bien signalé
    for out in (ok_out, failed_out):
        assert all((out / name).is_file() for name in FILES)
        assert FAKE_TOKEN not in all_output_text(out)


def test_scrub_replaces_secrets_recursively():
    data = {"a": f"x{FAKE_TOKEN}y", "b": [FAKE_TOKEN, 3], "c": None}
    assert probe._scrub(data, (FAKE_TOKEN,)) == {"a": "x<redacted>y", "b": ["<redacted>", 3], "c": None}
    assert probe._scrub("rien", ()) == "rien"


# ---------------------------------------------------------------------------
# Monde généré de 1 000 joueurs, horloge simulée
# ---------------------------------------------------------------------------


def test_world_of_1000_players_with_simulated_clock(tmp_path):
    n = config.RANKING_TARGET_SIZE
    missing = {7, 500, 999}
    world = tmp_path / "world"
    world.mkdir()
    write_world(world, n, 100, missing)
    out = tmp_path / "run"
    clock = FakeClock()
    summary, clock = probe_with(fixture_transport(world), out, clock=clock, trigger="schedule")

    assert summary["players_targeted"] == n
    assert summary["ranking_size"] == n
    assert summary["players_ok"] == n - len(missing)
    assert summary["players_404"] == len(missing)
    assert summary["notes"]["ranking_pages"] == 10
    present = [i for i in range(1, n + 1) if i not in missing]
    pairs = [(i, i + 1) for i in range(1, n)]
    both = [p for p in pairs if p[0] not in missing and p[1] not in missing]
    one = [p for p in pairs if (p[0] in missing) != (p[1] in missing)]
    assert summary["rejected_other_mode"] == len(present)
    assert summary["notes"]["rejected_other_mode_types"] == {"riverRacePvP": len(present)}
    assert summary["rejected_not_1v1"] == summary["rejected_malformed"] == 0
    assert summary["retained_seen"] == 2 * len(both) + len(one)
    assert summary["battles_dup_intra_run"] == len(both)
    assert summary["cross_seen"] == len(both)
    assert summary["notes"]["battles_unique"] == len(both) + len(one)
    assert summary["merge_conflicts"] == 0
    # M17 : 997/1000 ≥ COVERAGE_MIN, classement complet → ok
    assert summary["status"] == "ok", summary["notes"]["thresholds"]
    # M4 / M23 : ≈ 1 010 requêtes à MAX_REQUESTS_PER_SECOND, en temps simulé
    requests = n + 10
    assert summary["requests_total"] == requests
    expected = requests / config.MAX_REQUESTS_PER_SECOND
    assert expected - 1 <= summary["duration_s"] <= expected + 1
    assert summary["duration_s"] == pytest.approx(clock.elapsed)
    assert summary["started_at"] == "2026-11-13T12:17:00Z"
    assert summary["trigger"] == "schedule"

    obs = load_observations(out)
    assert len(obs) == n
    # symétrie M9 sur tout le monde généré : chaque combat vu des deux côtés a le même id
    for low, high in both:
        when = datetime.strptime(_battle_time(low), "%Y%m%dT%H%M%S.000Z").strftime("%Y-%m-%dT%H:%M:%SZ")
        assert battle_ids_at(obs[synth_tag(low)], when) == battle_ids_at(obs[synth_tag(high)], when)
    raw = list(read_archive(out / probe.RAW_FILE))
    assert sum(1 for r in raw if r["kind"] == "battlelog") == n


# ---------------------------------------------------------------------------
# D32 (6) : coût d'un passage linéaire en joueurs + combats
# ---------------------------------------------------------------------------


def test_normalize_tag_calls_stay_linear_on_1000_players(tmp_path, monkeypatch):
    n = config.RANKING_TARGET_SIZE
    world = tmp_path / "world"
    world.mkdir()
    write_world(world, n, 100, missing=set())
    calls = 0
    original = normalize.normalize_tag

    def counting(raw):
        nonlocal calls
        calls += 1
        return original(raw)

    monkeypatch.setattr(normalize, "normalize_tag", counting)
    monkeypatch.setattr(probe, "normalize_tag", counting)
    summary, _ = probe_with(fixture_transport(world), tmp_path / "run")
    assert summary["status"] == "ok"
    assert summary["entries_seen"] == 3 * n - 2
    # avant correctif : len(ranks) appels par combat retenu ≈ 2 × 10⁶
    assert calls < 50_000, calls


def _fetch_fixtures():
    async def main():
        async with make_client(fixture_transport(FIXTURES), FakeClock()) as api:
            return await run_fetch(api)

    return asyncio.run(main())


def _ranks(fetch) -> dict[str, int]:
    ranks: dict[str, int] = {}
    for item in fetch.ranking.entries:
        ranks.setdefault(item.tag, item.rank)
    return ranks


def _logs(fetch):
    for tag in fetch.ranking.tags:
        response = fetch.battlelogs.get(tag)
        if response is not None and isinstance(response.payload, list):
            yield tag, response.payload


def test_build_observations_identical_to_per_entry_normalization():
    """Ancien chemin (rangs bruts renormalisés à chaque entrée) = nouveau chemin, sur les fixtures."""
    fetch = _fetch_fixtures()
    ranks = _ranks(fetch)
    once = normalize.normalize_ranks(ranks)
    reference = [(tag, [probe.observe_entry(e, tag, ranks) for e in log]) for tag, log in _logs(fetch)]
    rows = 0
    for tag, pairs in reference:
        log = dict(_logs(fetch))[tag]
        for entry, expected in zip(log, pairs, strict=True):
            assert probe.observe_entry(entry, tag, once, ranks_normalized=True) == expected
            rows += expected[1] is not None
    assert rows == 3 + 3 + 21
    lines, _ = probe.build_observations(fetch)
    entries = {line["tag"]: line["entries"] for line in lines}
    for tag, pairs in reference:
        assert entries[tag] == [obs for obs, _ in pairs]


@pytest.mark.parametrize("n_entries", [29, 30, 40])
def test_players_log_full_counts_logs_at_or_above_capacity(tmp_path, n_entries):
    """D33 : `players_log_full` compte les logs de `n ≥ BATTLELOG_CAPACITY` (30) ; 40 reste plein."""
    import shutil

    src = tmp_path / "fixtures"
    shutil.copytree(FIXTURES, src)
    base = json.loads((FIXTURES / "t27_full30.json").read_text(encoding="utf-8"))
    oldest = min(normalize.parse_battle_time(e["battleTime"]) for e in base)
    log = list(base)
    for k in range(1, n_entries - len(base) + 1):  # entrées plus anciennes, même cadence
        extra = json.loads(json.dumps(base[-1]))
        extra["battleTime"] = (oldest - timedelta(minutes=14 * k)).strftime("%Y%m%dT%H%M%S.000Z")
        log.append(extra)
    log = log[:n_entries]
    (src / f"battlelog_{TAG_D[1:]}.json").write_text(json.dumps(log), encoding="utf-8")

    out = tmp_path / "out"
    assert probe.main(["run", "--offline", str(src), "--out", str(out)]) == 0
    s = load_summary(out)
    assert s["players_ok"] == 3
    assert s["entries_seen"] == 8 + 3 + n_entries
    assert s["players_log_full"] == (1 if n_entries >= config.BATTLELOG_CAPACITY else 0)
    assert load_observations(out)[TAG_D]["n"] == n_entries
