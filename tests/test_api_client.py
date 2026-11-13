"""M5, M18 — ApiClient sur transport simulé (T4). Aucun réseau, horloge simulée."""

import asyncio
import logging

import httpx
import pytest

from conftest import FIXTURES, TAG_A, TAG_B
from tracker import config
from tracker.api import ApiClient, CircuitBreaker, CircuitOpenError, ForbiddenError, TokenBucket
from tracker.fake_api import NETWORK_ERROR, TIMEOUT, Reply, fixture_transport, rate_limited
from tracker.models import CallOutcome

SECRET = "tok-SECRET-0123456789abcdef"
BASE_URL = "https://api.example.test/v1"


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += max(0.0, seconds)
        await asyncio.sleep(0)


def make_client(transport, clock=None, token=SECRET, **kwargs):
    clock = clock or FakeClock()
    bucket = TokenBucket(clock=clock, sleep=clock.sleep)
    return ApiClient(
        token,
        base_url=BASE_URL,
        transport=transport,
        bucket=bucket,
        sleep=clock.sleep,
        rand=lambda: 0.5,  # jitter nul : délais exacts
        **kwargs,
    )


def run(coro):
    return asyncio.run(coro)


async def _one(client, coro_factory):
    async with client as api:
        return await coro_factory(api)


# ---------------------------------------------------------------------------
# Transport simulé
# ---------------------------------------------------------------------------


def test_ranking_pages_follow_after_cursor():
    transport = fixture_transport(FIXTURES)
    client = make_client(transport)

    async def main(api):
        first = await api.get_ranking_page(config.RANKING_PAGE_SIZE)
        cursor = first.payload["paging"]["cursors"]["after"]
        second = await api.get_ranking_page(config.RANKING_PAGE_SIZE, after=cursor)
        return first, second, cursor

    first, second, cursor = run(_one(client, main))
    assert first.outcome == second.outcome == CallOutcome.OK
    assert [p["rank"] for p in first.payload["items"] + second.payload["items"]] == [1, 2, 3, 4, 5]
    assert not second.payload["paging"]["cursors"].get("after")
    assert transport.calls[0].path == config.RANKING_PATH
    assert transport.calls[0].params == {"limit": str(config.RANKING_PAGE_SIZE)}
    assert transport.calls[1].params["after"] == cursor


def test_battlelog_served_from_fixture_and_tag_encoded():
    seen_urls = []
    inner = fixture_transport(FIXTURES)

    async def spy(request):
        seen_urls.append(request.url.raw_path.decode())
        return await inner.handle_async_request(request)

    client = make_client(httpx.MockTransport(spy))
    result = run(_one(client, lambda api: api.get_battlelog(" 20rqj8py")))
    assert result.outcome == CallOutcome.OK
    assert result.status_code == 200 and result.attempts == 1
    assert result.payload[0]["team"][0]["tag"] == TAG_A
    assert seen_urls == ["/v1/players/%2320RQJ8PY/battlelog"]


def test_unknown_tag_is_404_single_attempt():
    transport = fixture_transport(FIXTURES)
    client = make_client(transport)
    result = run(_one(client, lambda api: api.get_battlelog("#YVJ2C8Q0")))
    assert result.outcome == CallOutcome.NOT_FOUND
    assert result.status_code == 404
    assert result.attempts == 1
    assert len(transport.calls) == 1
    assert client.stats.retries_total == 0
    assert client.stats.requests_failed == 0


def test_scripted_404_on_known_tag_not_retried():
    transport = fixture_transport(FIXTURES, {TAG_A: [404]})
    client = make_client(transport)
    result = run(_one(client, lambda api: api.get_battlelog(TAG_A)))
    assert (result.outcome, result.attempts, len(transport.calls)) == (CallOutcome.NOT_FOUND, 1, 1)


# ---------------------------------------------------------------------------
# M5 — retries
# ---------------------------------------------------------------------------


def test_503_three_times_then_200_succeeds():
    transport = fixture_transport(FIXTURES, {TAG_A: [503, 503, 503]})
    clock = FakeClock()
    client = make_client(transport, clock)
    result = run(_one(client, lambda api: api.get_battlelog(TAG_A)))
    assert result.outcome == CallOutcome.OK
    assert result.attempts == 4
    s = client.stats
    assert (s.requests_total, s.http_attempts, s.http_5xx, s.retries_total, s.requests_failed) == (1, 4, 3, 3, 0)
    assert clock.sleeps[:3] == [2, 4, 8]  # backoff_delay(1..3) sans jitter


def test_503_four_times_is_error():
    transport = fixture_transport(FIXTURES, {TAG_A: [503] * 4})
    client = make_client(transport)
    result = run(_one(client, lambda api: api.get_battlelog(TAG_A)))
    assert result.outcome == CallOutcome.ERROR
    assert result.status_code == 503
    assert result.attempts == config.RETRY_MAX_ATTEMPTS == 4
    assert len(transport.calls) == 4
    assert client.stats.retries_total == 3
    assert client.stats.requests_failed == 1
    assert client.breaker.failures == 1


def test_timeouts_and_network_errors_are_retried():
    transport = fixture_transport(FIXTURES, {TAG_A: [TIMEOUT, NETWORK_ERROR, 500]})
    client = make_client(transport)
    result = run(_one(client, lambda api: api.get_battlelog(TAG_A)))
    assert result.outcome == CallOutcome.OK and result.attempts == 4
    assert client.stats.http_timeout == 1
    assert client.stats.http_5xx == 1
    assert client.stats.retries_total == 3


def test_timeout_four_times_is_error():
    transport = fixture_transport(FIXTURES, {TAG_A: [TIMEOUT] * 4})
    client = make_client(transport)
    result = run(_one(client, lambda api: api.get_battlelog(TAG_A)))
    assert result.outcome == CallOutcome.ERROR
    assert result.status_code is None
    assert "timeout" in result.error
    assert client.stats.http_timeout == 4


def test_429_with_retry_after_pauses_everyone_then_retries():
    transport = fixture_transport(FIXTURES, {TAG_A: [rate_limited(retry_after=15)]})
    clock = FakeClock()
    client = make_client(transport, clock)
    done = {}

    async def main(api):
        async def a():
            done["a"] = (await api.get_battlelog(TAG_A), clock.now)

        async def b():
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            await asyncio.sleep(0)  # B part après le 429 de A
            done["b"] = (await api.get_battlelog(TAG_B), clock.now)

        await asyncio.gather(a(), b())

    start = clock.now
    run(_one(client, main))
    result_a, t_a = done["a"]
    result_b, t_b = done["b"]
    assert result_a.outcome == CallOutcome.OK and result_a.attempts == 2
    assert result_b.outcome == CallOutcome.OK and result_b.attempts == 1
    # Pause globale : max(Retry-After, RATE_LIMIT_COOLDOWN_S) = 15 s, pour A comme pour B.
    assert t_a - start >= 15 - 1e-9
    assert t_b - start >= 15 - 1e-9
    assert client.stats.http_429 == 1
    assert client.stats.retries_total == 1


def test_429_short_retry_after_still_pauses_cooldown():
    transport = fixture_transport(FIXTURES, {TAG_A: [rate_limited(retry_after=1)]})
    clock = FakeClock()
    client = make_client(transport, clock)
    start = clock.now
    result = run(_one(client, lambda api: api.get_battlelog(TAG_A)))
    assert result.outcome == CallOutcome.OK
    assert clock.now - start >= config.RATE_LIMIT_COOLDOWN_S - 1e-9


def test_429_without_retry_after_uses_cooldown_and_backoff():
    transport = fixture_transport(FIXTURES, {TAG_A: [429, 429]})
    clock = FakeClock()
    client = make_client(transport, clock)
    start = clock.now
    result = run(_one(client, lambda api: api.get_battlelog(TAG_A)))
    assert result.outcome == CallOutcome.OK and result.attempts == 3
    assert client.stats.http_429 == 2
    # Chaque 429 : pause globale RATE_LIMIT_COOLDOWN_S (≥ backoff 2 s puis 4 s).
    assert clock.now - start >= 2 * config.RATE_LIMIT_COOLDOWN_S - 1e-9
    assert 2 in clock.sleeps and 4 in clock.sleeps


def test_scripted_reply_body_and_headers():
    transport = fixture_transport(FIXTURES, {TAG_A: [Reply(502, {"X-Test": "1"}, {"reason": "bad"})]})
    client = make_client(transport)
    result = run(_one(client, lambda api: api.get_battlelog(TAG_A)))
    assert result.outcome == CallOutcome.OK and result.attempts == 2
    assert client.stats.http_5xx == 1


def test_other_4xx_not_retried():
    transport = fixture_transport(FIXTURES, {TAG_A: [400]})
    client = make_client(transport)
    result = run(_one(client, lambda api: api.get_battlelog(TAG_A)))
    assert (result.outcome, result.status_code, result.attempts) == (CallOutcome.ERROR, 400, 1)
    assert client.stats.requests_failed == 1


def test_invalid_json_is_retried():
    transport = fixture_transport(FIXTURES)

    async def broken_then_ok(request):
        response = await transport.handle_async_request(request)
        if len(transport.calls) == 1:
            return httpx.Response(200, content=b"{tronque")
        return response

    client = make_client(httpx.MockTransport(broken_then_ok))
    result = run(_one(client, lambda api: api.get_battlelog(TAG_A)))
    assert result.outcome == CallOutcome.OK and result.attempts == 2


# ---------------------------------------------------------------------------
# M5 — 403 et coupe-circuit
# ---------------------------------------------------------------------------


def test_403_raises_forbidden_immediately():
    transport = fixture_transport(FIXTURES, {TAG_A: [403]})
    client = make_client(transport)
    with pytest.raises(ForbiddenError) as info:
        run(_one(client, lambda api: api.get_battlelog(TAG_A)))
    assert len(transport.calls) == 1
    assert "403" in str(info.value)


def test_breaker_opens_after_50_failed_requests():
    transport = fixture_transport(FIXTURES, [503] * (4 * config.ABORT_MIN_CALLS))
    client = make_client(transport)

    async def main(api):
        for i in range(config.ABORT_MIN_CALLS - 1):
            assert (await api.get_battlelog(TAG_A)).outcome == CallOutcome.ERROR
        with pytest.raises(CircuitOpenError):
            await api.get_battlelog(TAG_A)
        with pytest.raises(CircuitOpenError):  # verdict figé : plus aucun appel
            await api.get_battlelog(TAG_B)

    run(_one(client, main))
    assert len(transport.calls) == 4 * config.ABORT_MIN_CALLS


def test_50_404_do_not_open_breaker():
    # D24 : un 404 compte comme un succès logique pour le coupe-circuit (D23 : pas un échec M18).
    transport = fixture_transport(FIXTURES)
    client = make_client(transport, breaker=CircuitBreaker())

    async def main(api):
        for _ in range(config.ABORT_MIN_CALLS):
            assert (await api.get_battlelog("#YVJ2C8Q0")).outcome == CallOutcome.NOT_FOUND
        return await api.get_battlelog(TAG_A)

    result = run(_one(client, main))
    assert result.outcome == CallOutcome.OK
    assert client.breaker.calls == config.ABORT_MIN_CALLS
    assert client.breaker.failures == 0
    assert not client.breaker.open
    assert client.stats.requests_failed == 0


# ---------------------------------------------------------------------------
# M4 — concurrence
# ---------------------------------------------------------------------------


def test_never_more_than_max_concurrency_in_flight():
    transport = fixture_transport(FIXTURES)
    client = make_client(transport)

    async def main(api):
        await asyncio.gather(*(api.get_battlelog(TAG_A) for _ in range(30)))

    run(_one(client, main))
    assert len(transport.calls) == 30
    assert 1 <= transport.max_in_flight <= config.MAX_CONCURRENCY


# ---------------------------------------------------------------------------
# Configuration et secret
# ---------------------------------------------------------------------------


def test_token_and_base_url_from_environment(monkeypatch):
    monkeypatch.setenv(config.ENV_API_TOKEN, SECRET)
    monkeypatch.setenv(config.ENV_API_BASE_URL, "https://autre.example.test/v9")
    seen = []

    async def handler(request):
        seen.append((str(request.url), request.headers.get("Authorization")))
        return httpx.Response(200, json=[])

    clock = FakeClock()
    client = ApiClient(
        transport=httpx.MockTransport(handler),
        bucket=TokenBucket(clock=clock, sleep=clock.sleep),
        sleep=clock.sleep,
    )
    run(_one(client, lambda api: api.get_battlelog(TAG_A)))
    assert seen == [("https://autre.example.test/v9/players/%2320RQJ8PY/battlelog", f"Bearer {SECRET}")]


def test_missing_token_error_does_not_leak(monkeypatch):
    monkeypatch.delenv(config.ENV_API_TOKEN, raising=False)
    with pytest.raises(RuntimeError) as info:
        ApiClient()
    assert config.ENV_API_TOKEN in str(info.value)


def test_default_base_url(monkeypatch):
    monkeypatch.delenv(config.ENV_API_BASE_URL, raising=False)
    assert ApiClient(SECRET).base_url == config.API_BASE_URL_DEFAULT


def test_token_never_in_repr_errors_or_logs(caplog):
    caplog.set_level(logging.DEBUG)
    transport = fixture_transport(
        FIXTURES, {TAG_B: [503, TIMEOUT, rate_limited(3), 404], TAG_A: [403], "ranking": [400]}
    )
    client = make_client(transport)
    assert SECRET not in repr(client)
    assert SECRET not in str(vars(client))
    results = {}

    async def main(api):
        assert SECRET not in repr(api)
        results["b"] = await api.get_battlelog(TAG_B)
        results["r"] = await api.get_ranking_page(config.RANKING_PAGE_SIZE)
        await api.get_battlelog(TAG_A)

    with pytest.raises(ForbiddenError) as info:
        run(_one(client, main))
    error = info.value
    assert SECRET not in str(error)
    assert SECRET not in repr(error)
    assert SECRET not in str(error.args)
    for result in results.values():
        assert SECRET not in repr(result)
    assert caplog.records, "le client doit journaliser retries et 403"
    for record in caplog.records:
        assert SECRET not in record.getMessage()
    assert SECRET not in caplog.text


def test_requires_context_manager():
    client = make_client(fixture_transport(FIXTURES))
    with pytest.raises(RuntimeError):
        run(client.get_battlelog(TAG_A))
