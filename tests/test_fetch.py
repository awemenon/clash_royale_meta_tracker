"""M1, M4, M5, M17, M18 — fetch_ranking, fetch_battlelogs, run_fetch (T5, T6).

Aucun réseau ni vraie attente : transport simulé (`tracker.fake_api`) et horloge simulée
partagée par le seau et les backoffs. Les gros volumes (1 000 joueurs) sont générés dans
`tmp_path`.
"""

import asyncio
import json
import time

import pytest

from conftest import FIXTURES, TAG_A, TAG_B, TAG_D
from tracker import config
from tracker.api import ApiClient, CircuitOpenError, ForbiddenError, TokenBucket
from tracker.fake_api import FixtureTransport, Reply, fixture_transport, rate_limited
from tracker.fetch import (
    FATAL_CIRCUIT_OPEN,
    FATAL_FORBIDDEN,
    FATAL_RANKING_UNREADABLE,
    FATAL_RUN_TIMEOUT,
    RunTimeoutError,
    fetch_battlelogs,
    fetch_ranking,
    run_fetch,
)
from tracker.models import CallOutcome

SECRET = "tok-SECRET-fetch"
BASE_URL = "https://api.example.test/v1"
TAG_C = "#YVJ2C8Q0"
TAG_E = "#LQ8CVPJ2"
FIXTURE_TAGS = [TAG_A, TAG_B, TAG_C, TAG_D, TAG_E]
INTERVAL = 1 / config.MAX_REQUESTS_PER_SECOND
# Débit « illimité » pour les tests de concurrence. Au-delà de ~1e5 req/s, le seau à jetons
# boucle sans fin avec une horloge simulée (attente < ULP de l'horloge, voir rapport T6).
FAST_RATE = 1000


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.start = start
        self.now = start

    def __call__(self) -> float:
        return self.now

    @property
    def elapsed(self) -> float:
        return self.now - self.start

    async def sleep(self, seconds: float) -> None:
        self.now += max(0.0, seconds)
        await asyncio.sleep(0)


class TimedTransport(FixtureTransport):
    """Transport simulé qui note l'heure simulée de chaque requête et ses requêtes en vol.

    `hold` : nombre de tours de boucle pendant lesquels la requête reste en vol.
    """

    def __init__(self, fixtures_dir, clock, script=None, hold: int = 0) -> None:
        super().__init__(fixtures_dir, script)
        self.clock = clock
        self.hold = hold
        self.times: list[tuple[float, str]] = []
        self.active = 0
        self.max_active = 0

    async def handle_async_request(self, request):
        self.times.append((self.clock(), request.url.path))
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        try:
            for _ in range(self.hold):
                await asyncio.sleep(0)
            return await super().handle_async_request(request)
        finally:
            self.active -= 1


def make_client(transport, clock, rate: float | None = None) -> ApiClient:
    bucket = TokenBucket(
        rate_per_s=rate or config.MAX_REQUESTS_PER_SECOND, clock=clock, sleep=clock.sleep
    )
    return ApiClient(
        SECRET, base_url=BASE_URL, transport=transport, bucket=bucket,
        sleep=clock.sleep, rand=lambda: 0.5,
    )


def run_with(client, coro_factory):
    async def main():
        async with client as api:
            return await coro_factory(api)

    return asyncio.run(main())


def synth_tag(i: int) -> str:
    return f"#P{i:06d}"


def write_world(directory, n_players: int, page_size: int, missing: set[int] = frozenset()):
    """Classement de `n_players` en pages de `page_size`, et un battlelog par joueur
    (sauf les rangs de `missing`, qui répondront 404)."""
    pages = [range(s, min(s + page_size, n_players)) for s in range(0, n_players, page_size)]
    for number, ranks in enumerate(pages, start=1):
        last = number == len(pages)
        page = {
            "items": [
                {"tag": synth_tag(i + 1), "eloRating": 4000 - i, "rank": i + 1} for i in ranks
            ],
            "paging": {"cursors": {} if last else {"after": f"cursor-{number}"}},
        }
        (directory / f"ranking_page_{number}.json").write_text(json.dumps(page))
    for rank in range(1, n_players + 1):
        if rank not in missing:
            (directory / f"battlelog_{synth_tag(rank)[1:]}.json").write_text("[]")
    return [synth_tag(r) for r in range(1, n_players + 1)]


# ---------------------------------------------------------------------------
# T5 — classement
# ---------------------------------------------------------------------------


def test_ranking_from_fixtures_two_pages():
    clock = FakeClock()
    transport = fixture_transport(FIXTURES)
    ranking = run_with(make_client(transport, clock), fetch_ranking)
    assert ranking.readable
    assert [e.rank for e in ranking.entries] == [1, 2, 3, 4, 5]
    assert [e.tag for e in ranking.entries] == FIXTURE_TAGS
    assert [e.rating for e in ranking.entries] == [3412, 3398, 3390, 3377, 3371]
    assert len(ranking.raw_pages) == 2
    assert ranking.raw_pages[0] == json.loads((FIXTURES / "ranking_page_1.json").read_text())
    assert len(transport.calls) == 2
    assert transport.calls[0].params == {"limit": str(config.RANKING_PAGE_SIZE)}
    assert "after" in transport.calls[1].params


@pytest.mark.parametrize("target, pages", [(3, 1), (4, 2)])
def test_ranking_stops_at_target_size(monkeypatch, target, pages):
    monkeypatch.setattr(config, "RANKING_TARGET_SIZE", target)
    transport = fixture_transport(FIXTURES)
    ranking = run_with(make_client(transport, FakeClock()), fetch_ranking)
    assert ranking.readable
    assert len(ranking.entries) == target
    assert len(transport.calls) == pages
    # la dernière page ne demande que ce qui manque
    assert transport.calls[-1].params["limit"] == str(min(config.RANKING_PAGE_SIZE, target - 3 * (pages - 1)))


def test_ranking_1000_players_paginated(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RANKING_PAGE_SIZE", 100)
    tags = write_world(tmp_path, 1000, 100)
    transport = fixture_transport(tmp_path)
    ranking = run_with(make_client(transport, FakeClock()), fetch_ranking)
    assert ranking.readable
    assert ranking.tags == tags
    assert len(set(ranking.tags)) == 1000
    assert len(ranking.raw_pages) == 10
    assert all(c.params["limit"] == "100" for c in transport.calls)


def test_ranking_capped_when_api_returns_more(tmp_path):
    write_world(tmp_path, config.RANKING_TARGET_SIZE + 50, config.RANKING_TARGET_SIZE + 50)
    ranking = run_with(make_client(fixture_transport(tmp_path), FakeClock()), fetch_ranking)
    assert len(ranking.entries) == config.RANKING_TARGET_SIZE


def test_ranking_unreadable_after_retries():
    clock = FakeClock()
    transport = fixture_transport(FIXTURES, {"ranking": [503] * config.RETRY_MAX_ATTEMPTS})
    ranking = run_with(make_client(transport, clock), fetch_ranking)
    assert not ranking.readable
    assert ranking.entries == []
    assert len(transport.calls) == config.RETRY_MAX_ATTEMPTS


def test_ranking_unreadable_on_second_page():
    """Un classement partiel n'est pas un classement lu (M1)."""
    page_1 = Reply(200, body=json.loads((FIXTURES / "ranking_page_1.json").read_text()))
    transport = fixture_transport(FIXTURES, {"ranking": [page_1] + [503] * config.RETRY_MAX_ATTEMPTS})
    ranking = run_with(make_client(transport, FakeClock()), fetch_ranking)
    assert not ranking.readable
    assert len(transport.calls) == 1 + config.RETRY_MAX_ATTEMPTS


def test_ranking_page_without_items_is_unreadable():
    transport = fixture_transport(FIXTURES, {"ranking": [Reply(200, body={"oops": 1})]})
    ranking = run_with(make_client(transport, FakeClock()), fetch_ranking)
    assert not ranking.readable


def test_ranking_retry_then_success():
    transport = fixture_transport(FIXTURES, {"ranking": [503, 503]})
    ranking = run_with(make_client(transport, FakeClock()), fetch_ranking)
    assert ranking.readable and len(ranking.entries) == 5


def test_small_ranking_still_collected(tmp_path):
    """M1 : moins de RANKING_MIN_SIZE joueurs → lisible, collecte sur la taille réelle."""
    n = config.RANKING_MIN_SIZE - 1
    write_world(tmp_path, n, config.RANKING_PAGE_SIZE)
    result = run_with(make_client(fixture_transport(tmp_path), FakeClock(), rate=FAST_RATE), run_fetch)
    assert result.fatal is None
    assert result.ranking.readable
    assert result.players_targeted == n
    assert result.players_ok == n


def test_ranking_forbidden_is_fatal():
    transport = fixture_transport(FIXTURES, {"ranking": [403]})
    result = run_with(make_client(transport, FakeClock()), run_fetch)
    assert result.fatal == FATAL_FORBIDDEN
    assert not result.ranking.readable
    assert result.battlelogs == {}
    assert SECRET not in (result.fatal_detail or "")


def test_ranking_unreadable_is_fatal_without_battlelogs():
    transport = fixture_transport(FIXTURES, {"ranking": [503] * config.RETRY_MAX_ATTEMPTS})
    result = run_with(make_client(transport, FakeClock()), run_fetch)
    assert result.fatal == FATAL_RANKING_UNREADABLE
    assert result.battlelogs == {}
    assert len(transport.calls) == config.RETRY_MAX_ATTEMPTS


# ---------------------------------------------------------------------------
# T6 — battlelogs
# ---------------------------------------------------------------------------


def test_fixture_run_three_ok_two_404():
    transport = fixture_transport(FIXTURES)
    result = run_with(make_client(transport, FakeClock()), run_fetch)
    assert result.fatal is None
    assert set(result.battlelogs) == set(FIXTURE_TAGS)
    assert result.players_targeted == 5
    assert result.players_ok == 3
    assert result.players_404 == 2
    assert result.players_error == 0
    assert {t for t, r in result.battlelogs.items() if r.outcome == CallOutcome.NOT_FOUND} == {TAG_C, TAG_E}
    assert result.battlelogs[TAG_A].payload == json.loads((FIXTURES / "battlelog_20RQJ8PY.json").read_text())
    assert transport.max_in_flight <= config.MAX_CONCURRENCY


def test_never_more_than_max_concurrency_in_flight(tmp_path):
    tags = write_world(tmp_path, 200, 200)
    clock = FakeClock()
    transport = TimedTransport(tmp_path, clock, hold=20)
    results = run_with(make_client(transport, clock, rate=FAST_RATE), lambda api: fetch_battlelogs(api, tags))
    assert len(results) == 200
    assert transport.max_active == config.MAX_CONCURRENCY  # parallèle, et plafonné
    assert transport.max_in_flight <= config.MAX_CONCURRENCY


def test_duplicate_tags_read_once(tmp_path):
    tags = write_world(tmp_path, 3, 3)
    transport = fixture_transport(tmp_path)
    results = run_with(make_client(transport, FakeClock()), lambda api: fetch_battlelogs(api, tags + tags))
    assert len(results) == 3
    assert len(transport.calls) == 3


def test_1000_battlelogs_in_about_100_simulated_seconds(tmp_path):
    tags = write_world(tmp_path, 1000, config.RANKING_PAGE_SIZE)
    clock = FakeClock()
    transport = TimedTransport(tmp_path, clock)
    client = make_client(transport, clock)
    results = run_with(client, lambda api: fetch_battlelogs(api, tags))
    assert len(results) == 1000
    assert all(r.outcome == CallOutcome.OK for r in results.values())
    expected = 1000 / config.MAX_REQUESTS_PER_SECOND
    assert expected - 1 <= clock.elapsed <= expected + 1
    starts = [t for t, _ in transport.times]
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    assert min(gaps) >= INTERVAL - 1e-6  # aucune rafale (M4, D22)


def test_429_with_retry_after_pauses_all_traffic(tmp_path):
    tags = write_world(tmp_path, 300, config.RANKING_PAGE_SIZE)
    retry_after = 30
    victim = tags[100]
    clock = FakeClock()
    transport = TimedTransport(tmp_path, clock, script={victim: [rate_limited(retry_after)]})
    client = make_client(transport, clock)
    results = run_with(client, lambda api: fetch_battlelogs(api, tags))
    assert all(r.outcome == CallOutcome.OK for r in results.values())
    assert results[victim].attempts == 2
    assert client.stats.http_429 == 1
    t429 = next(t for t, p in transport.times if p.endswith(f"{victim[1:]}/battlelog"))
    pause = max(retry_after, config.RATE_LIMIT_COOLDOWN_S)
    # Aucune requête (de quelque tâche que ce soit) pendant la pause, hormis celle déjà
    # partie au tick suivant, avant que le 429 ne soit reçu.
    during = [t for t, _ in transport.times if t429 + INTERVAL + 1e-6 < t < t429 + pause]
    assert during == []
    after = [t for t, _ in transport.times if t >= t429 + pause]
    assert len(after) >= 300 - 101 - 1
    expected = 300 / config.MAX_REQUESTS_PER_SECOND + pause
    assert expected - 1 <= clock.elapsed <= expected + 1


def test_403_midway_stops_everything(tmp_path):
    tags = write_world(tmp_path, 1000, config.RANKING_PAGE_SIZE)
    victim = tags[499]
    clock = FakeClock()
    transport = TimedTransport(tmp_path, clock, script={victim: [403]})
    client = make_client(transport, clock)
    result = run_with(client, run_fetch)
    assert result.fatal == FATAL_FORBIDDEN
    assert SECRET not in result.fatal_detail
    assert victim not in result.battlelogs
    battlelog_calls = len(transport.calls) - 1  # moins la page de classement
    assert 500 <= battlelog_calls <= 500 + config.MAX_CONCURRENCY
    assert len(result.battlelogs) < 500 + config.MAX_CONCURRENCY
    assert all(r.outcome == CallOutcome.OK for r in result.battlelogs.values())
    assert clock.elapsed < 60  # pas de lecture des 500 joueurs suivants


def test_fetch_battlelogs_raises_forbidden(tmp_path):
    tags = write_world(tmp_path, 50, 50)
    transport = fixture_transport(tmp_path, {tags[10]: [403]})
    partial: dict = {}
    with pytest.raises(ForbiddenError):
        run_with(make_client(transport, FakeClock()), lambda api: fetch_battlelogs(api, tags, partial))
    assert 0 < len(partial) < 50


def test_scattered_404_do_not_open_breaker(tmp_path):
    # 30 des 50 premiers (au-dessus du seuil du coupe-circuit) + 30 dispersés ensuite.
    missing = set(range(1, 31)) | set(range(100, 1000, 30))
    n404 = len(missing)
    write_world(tmp_path, 1000, config.RANKING_PAGE_SIZE, missing=missing)
    clock = FakeClock()
    client = make_client(fixture_transport(tmp_path), clock)
    result = run_with(client, run_fetch)
    assert result.fatal is None
    assert not client.breaker.open
    assert result.players_404 == n404
    assert result.players_error == 0
    assert result.players_ok / result.players_targeted == (1000 - n404) / 1000
    assert client.stats.requests_failed == 0


def test_circuit_breaker_is_fatal(tmp_path):
    tags = write_world(tmp_path, 200, config.RANKING_PAGE_SIZE)
    n_fail = int(config.ABORT_MIN_CALLS * config.ABORT_ERROR_RATE)
    script = {t: [503] * config.RETRY_MAX_ATTEMPTS for t in tags[:n_fail]}
    clock = FakeClock()
    transport = fixture_transport(tmp_path, script)
    result = run_with(make_client(transport, clock), run_fetch)
    assert result.fatal == FATAL_CIRCUIT_OPEN
    assert len(result.battlelogs) < 200


def test_run_fetch_raises_nothing_and_counts_errors(tmp_path):
    tags = write_world(tmp_path, 100, config.RANKING_PAGE_SIZE)
    script = {tags[80]: [503] * config.RETRY_MAX_ATTEMPTS}  # après la fenêtre du coupe-circuit
    result = run_with(make_client(fixture_transport(tmp_path, script), FakeClock()), run_fetch)
    assert result.fatal is None
    assert result.players_error == 1
    assert result.players_ok == 99


# ---------------------------------------------------------------------------
# T15 — échéance de `run_fetch` (D27 (3), M21 (4)), en temps simulé
# ---------------------------------------------------------------------------


async def poll(_seconds: float) -> None:
    """Garde de l'échéance en temps simulé : revérifie l'horloge à chaque tour de boucle,
    sans avancer le temps (seuls le seau et les backoffs l'avancent)."""
    await asyncio.sleep(0)


HANG_STEP_S = INTERVAL / 10


class HangingTransport(TimedTransport):
    """Les requêtes pour lesquelles `hangs(url)` est vrai ne répondent jamais : elles laissent
    couler le temps simulé par pas de `HANG_STEP_S` (petit devant l'intervalle du seau, pour ne
    pas fausser le débit des autres), ou (`simulated=False`) attendent un événement jamais
    levé, en temps réel."""

    def __init__(self, fixtures_dir, clock, hangs, simulated: bool = True) -> None:
        super().__init__(fixtures_dir, clock)
        self.hangs = hangs
        self.simulated = simulated

    async def handle_async_request(self, request):
        if self.hangs(str(request.url)):
            self.times.append((self.clock(), request.url.path))
            if not self.simulated:
                await asyncio.Event().wait()
            while True:
                await self.clock.sleep(HANG_STEP_S)
        return await super().handle_async_request(request)


def run_deadline(client, clock, deadline, **kw):
    """`run_fetch` avec échéance, sous un garde-fou en temps réel (un blocage fait échouer)."""
    return run_with(
        client,
        lambda api: asyncio.wait_for(
            run_fetch(api, deadline=deadline, monotonic=kw.pop("monotonic", clock), sleep=kw.pop("sleep", poll)),
            timeout=30,
        ),
    )


def test_deadline_mid_battlelogs_returns_partial_responses(tmp_path):
    n = 300
    tags = write_world(tmp_path, n, config.RANKING_PAGE_SIZE)
    clock = FakeClock()
    transport = TimedTransport(tmp_path, clock)
    client = make_client(transport, clock)
    deadline = clock.start + n / config.MAX_REQUESTS_PER_SECOND / 3  # au premier tiers
    result = run_deadline(client, clock, deadline)
    assert result.fatal == FATAL_RUN_TIMEOUT
    assert "battlelogs" in result.fatal_detail
    assert result.ranking.readable and result.players_targeted == n
    fetched = len(result.battlelogs)
    assert 0 < fetched < n
    assert all(r.outcome == CallOutcome.OK for r in result.battlelogs.values())
    assert set(result.battlelogs) <= set(tags)
    assert result.players_ok == fetched
    assert result.players_not_fetched == n - fetched
    # Aucune requête lancée à ou après l'échéance, et le passage s'arrête là.
    assert max(t for t, _ in transport.times) < deadline
    assert clock.now <= deadline + INTERVAL + 1e-6
    # Chaque requête lancée a eu sa réponse, sauf au plus celles annulées en vol.
    assert len(transport.times) - 1 - fetched <= config.MAX_CONCURRENCY


def test_deadline_cancels_hanging_request(tmp_path):
    tags = write_world(tmp_path, 50, config.RANKING_PAGE_SIZE)
    victim = tags[3]
    clock = FakeClock()
    transport = HangingTransport(tmp_path, clock, hangs=lambda url: victim[1:] in url)
    deadline = clock.start + 50 / config.MAX_REQUESTS_PER_SECOND * 2  # bien après les 49 autres
    result = run_deadline(make_client(transport, clock), clock, deadline)
    assert result.fatal == FATAL_RUN_TIMEOUT
    assert victim not in result.battlelogs
    assert len(result.battlelogs) == 49  # les autres lectures ont abouti avant l'échéance
    assert result.players_not_fetched == 1
    assert clock.now <= deadline + HANG_STEP_S + 1e-6  # requête bloquée annulée à l'échéance


def test_deadline_during_ranking_is_unreadable(tmp_path):
    write_world(tmp_path, 50, config.RANKING_PAGE_SIZE)
    clock = FakeClock()
    transport = HangingTransport(tmp_path, clock, hangs=lambda url: config.RANKING_PATH in url)
    deadline = clock.start + 5
    result = run_deadline(make_client(transport, clock), clock, deadline)
    assert result.fatal == FATAL_RUN_TIMEOUT
    assert "classement" in result.fatal_detail
    assert not result.ranking.readable
    assert result.battlelogs == {}
    assert len(transport.times) == 1  # aucune lecture de battlelog


def test_deadline_on_second_ranking_page_keeps_first_page(tmp_path):
    tags = write_world(tmp_path, 4, 2)
    clock = FakeClock()
    transport = HangingTransport(tmp_path, clock, hangs=lambda url: config.RANKING_PATH in url and "after=" in url)
    result = run_deadline(make_client(transport, clock), clock, clock.start + 5)
    assert result.fatal == FATAL_RUN_TIMEOUT
    assert not result.ranking.readable  # classement partiel = illisible (D27 (1))
    assert len(result.ranking.raw_pages) == 1  # la page reçue reste disponible pour l'archive
    assert result.ranking.tags == tags[:2]
    assert result.battlelogs == {}


def test_deadline_already_passed_sends_nothing(tmp_path):
    write_world(tmp_path, 10, config.RANKING_PAGE_SIZE)
    clock = FakeClock()
    transport = TimedTransport(tmp_path, clock)
    result = run_deadline(make_client(transport, clock), clock, clock.now)
    assert result.fatal == FATAL_RUN_TIMEOUT
    assert transport.times == []


def test_far_deadline_changes_nothing():
    clock = FakeClock()
    transport = fixture_transport(FIXTURES)
    result = run_deadline(make_client(transport, clock), clock, clock.start + 3600)
    assert result.fatal is None
    assert set(result.battlelogs) == set(FIXTURE_TAGS)
    assert (result.players_ok, result.players_404, result.players_not_fetched) == (3, 2, 0)


def test_far_deadline_guard_does_not_keep_running():
    """Garde en temps réel (défauts `time.monotonic` / `asyncio.sleep`) : elle s'arrête quand
    les lectures sont finies, sans attendre l'échéance lointaine."""
    clock = FakeClock()
    transport = fixture_transport(FIXTURES)
    started = time.monotonic()
    result = run_with(
        make_client(transport, clock),
        lambda api: asyncio.wait_for(run_fetch(api, deadline=time.monotonic() + 3600), timeout=10),
    )
    assert result.fatal is None
    assert time.monotonic() - started < 5


def test_deadline_real_clock_cancels_blocked_request(tmp_path):
    """Horloge réelle (défauts) : une requête qui ne répond jamais est annulée à l'échéance."""
    tags = write_world(tmp_path, 3, config.RANKING_PAGE_SIZE)
    clock = FakeClock()
    transport = HangingTransport(tmp_path, clock, hangs=lambda url: tags[0][1:] in url, simulated=False)
    result = run_with(
        make_client(transport, clock, rate=FAST_RATE),
        lambda api: asyncio.wait_for(run_fetch(api, deadline=time.monotonic() + 0.2), timeout=10),
    )
    assert result.fatal == FATAL_RUN_TIMEOUT
    assert set(result.battlelogs) == set(tags[1:])
    assert result.players_not_fetched == 1


def test_fetch_battlelogs_deadline_raises_with_partial_results(tmp_path):
    tags = write_world(tmp_path, 100, config.RANKING_PAGE_SIZE)
    clock = FakeClock()
    partial: dict = {}
    deadline = clock.start + 3
    with pytest.raises(RunTimeoutError):
        run_with(
            make_client(TimedTransport(tmp_path, clock), clock),
            lambda api: fetch_battlelogs(api, tags, partial, deadline=deadline, monotonic=clock, sleep=poll),
        )
    assert 0 < len(partial) < 100


def test_no_deadline_no_guard(tmp_path, monkeypatch):
    """Sans `deadline`, ni horloge ni `sleep` de garde ne sont consultés."""
    write_world(tmp_path, 20, config.RANKING_PAGE_SIZE)

    def forbidden_clock() -> float:
        raise AssertionError("horloge consultée sans échéance")

    async def forbidden_sleep(_s: float) -> None:
        raise AssertionError("garde lancée sans échéance")

    result = run_with(
        make_client(fixture_transport(tmp_path), FakeClock()),
        lambda api: run_fetch(api, monotonic=forbidden_clock, sleep=forbidden_sleep),
    )
    assert result.fatal is None
    assert result.players_ok == 20
