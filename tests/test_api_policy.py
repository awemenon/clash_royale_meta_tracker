"""M4 (seau à jetons) et M5 (backoff, coupe-circuit) — T3. Horloge simulée, aucun vrai sleep."""

import asyncio
import math

import pytest

from tracker import config
from tracker.api import CircuitBreaker, TokenBucket, backoff_delay


class FakeClock:
    """Horloge simulée : `sleep` avance le temps et rend la main à la boucle."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += max(0.0, seconds)
        await asyncio.sleep(0)


def make_bucket(clock: FakeClock, **kwargs) -> TokenBucket:
    return TokenBucket(clock=clock, sleep=clock.sleep, **kwargs)


# ---------------------------------------------------------------------------
# M4 — TokenBucket
# ---------------------------------------------------------------------------


def test_default_rate_comes_from_config():
    clock = FakeClock()
    assert make_bucket(clock).rate_per_s == config.MAX_REQUESTS_PER_SECOND


def test_100_acquires_at_10_per_s_take_at_least_9_9_s():
    clock = FakeClock()
    bucket = make_bucket(clock, rate_per_s=10)
    start = clock.now

    async def main():
        for _ in range(100):
            await bucket.acquire()

    asyncio.run(main())
    elapsed = clock.now - start
    assert elapsed >= 9.9 - 1e-9
    assert elapsed < 10.0  # pas d'attente superflue


def test_100_concurrent_acquires_respect_rate():
    clock = FakeClock()
    bucket = make_bucket(clock, rate_per_s=10)
    start = clock.now
    times: list[float] = []

    async def worker():
        await bucket.acquire()
        times.append(clock.now)

    async def main():
        await asyncio.gather(*(worker() for _ in range(100)))

    asyncio.run(main())
    assert len(times) == 100
    assert clock.now - start >= 9.9 - 1e-9
    # Plafond sur toute fenêtre : jamais plus de 10 acquisitions dans 1 s (moins epsilon).
    times.sort()
    for i in range(len(times) - 10):
        assert times[i + 10] - times[i] >= 1.0 - 1e-9


def test_capacity_allows_burst():
    clock = FakeClock()
    bucket = make_bucket(clock, rate_per_s=10, capacity=5)

    async def main():
        for _ in range(5):
            await bucket.acquire()

    asyncio.run(main())
    assert clock.sleeps == []


def test_pause_blocks_all_callers():
    clock = FakeClock()
    bucket = make_bucket(clock, rate_per_s=10, capacity=10)
    done: list[float] = []

    async def caller():
        await bucket.acquire()
        done.append(clock.now)

    async def main():
        bucket.pause(10)
        pause_end = bucket.paused_until
        await asyncio.gather(*(caller() for _ in range(8)))
        return pause_end

    pause_end = asyncio.run(main())
    assert pause_end == pytest.approx(1010.0)
    assert len(done) == 8
    assert all(t >= pause_end for t in done)


def test_pause_during_wait_delays_waiters():
    clock = FakeClock()
    bucket = make_bucket(clock, rate_per_s=10)
    done: list[float] = []

    async def caller():
        await bucket.acquire()
        done.append(clock.now)

    async def main():
        await bucket.acquire()  # vide le seau
        tasks = [asyncio.create_task(caller()) for _ in range(3)]
        await asyncio.sleep(0)  # les appelants sont en attente d'un jeton
        bucket.pause(config.RATE_LIMIT_COOLDOWN_S)
        end = bucket.paused_until
        await asyncio.gather(*tasks)
        return end

    end = asyncio.run(main())
    assert all(t >= end for t in done)


def test_shorter_pause_does_not_shorten_current_one():
    clock = FakeClock()
    bucket = make_bucket(clock)
    bucket.pause(10)
    bucket.pause(2)
    assert bucket.paused_until == pytest.approx(1010.0)
    bucket.pause(0)
    assert bucket.paused_until == pytest.approx(1010.0)


def test_sync_sleep_is_accepted():
    clock = FakeClock()

    def sync_sleep(seconds: float) -> None:
        clock.now += seconds

    bucket = TokenBucket(rate_per_s=10, clock=clock, sleep=sync_sleep)

    async def main():
        for _ in range(11):
            await bucket.acquire()

    asyncio.run(main())
    assert clock.now - 1000.0 >= 1.0 - 1e-9


# D27 (4) — débits très élevés : l'attente `(1 − jetons) / débit` passait sous l'ULP de
# l'horloge simulée, qui n'avançait plus (boucle infinie). Chaque test est borné par un
# timeout interne : un retour de la boucle infinie fait échouer le test au lieu de le figer.
HIGH_RATE_TIMEOUT_S = 1.0  # secondes réelles
HIGH_RATE_N = 1000
RELATIVE_TOLERANCE = 1e-9


def run_bounded(coro):
    return asyncio.run(asyncio.wait_for(coro, timeout=HIGH_RATE_TIMEOUT_S))


@pytest.mark.parametrize("start", [1000.0, 1e6])
@pytest.mark.parametrize("rate", [1e6, 1e9])
def test_high_rate_sequential_acquires_terminate(rate, start):
    clock = FakeClock(start)
    bucket = make_bucket(clock, rate_per_s=rate)
    times: list[float] = []

    async def main():
        for _ in range(HIGH_RATE_N):
            await bucket.acquire()
            times.append(clock.now)

    run_bounded(main())
    assert len(times) == HIGH_RATE_N
    # Le plafond est respecté et le seau ne prend pas de retard notable : au pire un ULP
    # de l'horloge par départ quand 1/débit n'est pas représentable exactement.
    elapsed = clock.now - start
    assert elapsed >= (HIGH_RATE_N - 1) / rate * (1 - RELATIVE_TOLERANCE)
    assert elapsed <= (HIGH_RATE_N - 1) * (1 / rate + math.ulp(clock.now))


@pytest.mark.parametrize("start", [1000.0, 1e6])
@pytest.mark.parametrize("rate", [1e6, 1e9])
def test_high_rate_concurrent_acquires_terminate(rate, start):
    clock = FakeClock(start)
    bucket = make_bucket(clock, rate_per_s=rate)
    times: list[float] = []

    async def worker():
        await bucket.acquire()
        times.append(clock.now)

    async def main():
        await asyncio.gather(*(worker() for _ in range(HIGH_RATE_N)))

    run_bounded(main())
    assert len(times) == HIGH_RATE_N


@pytest.mark.parametrize("start", [0.0, 1000.0, 1e6])
@pytest.mark.parametrize("rate", [10, 1000, 1e5, 1e6, 1e9])
@pytest.mark.parametrize("concurrent", [False, True])
def test_no_window_of_one_interval_sees_two_departures(rate, start, concurrent):
    """Propriété : seau d'un jeton → départs consécutifs espacés d'au moins 1/débit
    (à 1e-9 près en relatif), donc au plus un départ par fenêtre de 1/débit seconde."""
    clock = FakeClock(start)
    bucket = make_bucket(clock, rate_per_s=rate)
    times: list[float] = []
    n = 200

    async def worker():
        await bucket.acquire()
        times.append(clock.now)

    async def main():
        if concurrent:
            await asyncio.gather(*(worker() for _ in range(n)))
        else:
            for _ in range(n):
                await worker()

    run_bounded(main())
    times.sort()
    interval = 1 / rate
    for earlier, later in zip(times, times[1:]):
        assert later - earlier >= interval * (1 - RELATIVE_TOLERANCE)


def test_late_wakeup_and_pause_refill_without_exceeding_capacity():
    """Réveil tardif : le jeton attendu plus ce qui a coulé depuis, plafonné à la capacité."""
    clock = FakeClock()
    bucket = make_bucket(clock, rate_per_s=10, capacity=2)

    async def main():
        await bucket.acquire()
        await bucket.acquire()  # seau vide
        bucket.pause(100)  # bien plus que le temps de remplissage
        await bucket.acquire()
        await bucket.acquire()  # 2e jeton disponible sans attente (capacité 2)
        sleeps_before = len(clock.sleeps)
        await bucket.acquire()  # 3e : il faut attendre, la capacité plafonne
        return sleeps_before

    sleeps_before = run_bounded(main())
    assert len(clock.sleeps) > sleeps_before


@pytest.mark.parametrize("kwargs", [{"rate_per_s": 0}, {"rate_per_s": -1}, {"capacity": 0.5}])
def test_invalid_bucket_parameters(kwargs):
    with pytest.raises(ValueError):
        TokenBucket(**kwargs, clock=FakeClock())


# ---------------------------------------------------------------------------
# M5 — backoff_delay
# ---------------------------------------------------------------------------


def no_jitter():
    return 0.5


def test_backoff_sequence_without_jitter():
    assert [backoff_delay(n, no_jitter) for n in (1, 2, 3)] == [2, 4, 8]
    assert backoff_delay(4, no_jitter) == 16
    assert backoff_delay(5, no_jitter) == config.RETRY_BACKOFF_MAX_S == 30
    assert backoff_delay(10, no_jitter) == 30
    assert backoff_delay(10_000, no_jitter) == 30  # pas de dépassement


def test_backoff_follows_config(monkeypatch):
    monkeypatch.setattr(config, "RETRY_BACKOFF_BASE_S", 1)
    monkeypatch.setattr(config, "RETRY_BACKOFF_MAX_S", 5)
    monkeypatch.setattr(config, "RETRY_JITTER", 0)
    assert [backoff_delay(n, no_jitter) for n in range(1, 6)] == [1, 2, 4, 5, 5]


@pytest.mark.parametrize("attempt", [1, 2, 3, 4])
@pytest.mark.parametrize("r", [0.0, 0.1, 0.25, 0.5, 0.75, 0.999999])
def test_backoff_jitter_within_20_percent(attempt, r):
    # Sous le plafond, le jitter reste dans ±RETRY_JITTER du délai nominal.
    nominal = backoff_delay(attempt, no_jitter)
    delay = backoff_delay(attempt, lambda: r)
    assert nominal * (1 - config.RETRY_JITTER) - 1e-9 <= delay <= nominal * (1 + config.RETRY_JITTER) + 1e-9


def test_backoff_jitter_bounds_reached():
    assert backoff_delay(1, lambda: 0.0) == pytest.approx(2 * 0.8)
    assert backoff_delay(1, lambda: 1.0) == pytest.approx(2 * 1.2)
    assert backoff_delay(4, lambda: 1.0) == pytest.approx(16 * 1.2)  # 19,2 s < 30 s


@pytest.mark.parametrize("attempt", [1, 2, 3, 4, 5, 6, 8, 100, 10_000])
@pytest.mark.parametrize("r", [0.0, 0.1, 0.25, 0.5, 0.75, 0.999999, 1.0])
def test_backoff_cap_is_absolute(attempt, r):
    # D22 : jitter appliqué, puis plafond. Jamais au-delà de RETRY_BACKOFF_MAX_S.
    assert 0 < backoff_delay(attempt, lambda: r) <= config.RETRY_BACKOFF_MAX_S


def test_backoff_jitter_then_cap():
    # attempt 5 : 2 × 2^4 = 32 s ; jitter −20 % → 25,6 s (sous le plafond) ; +20 % → plafonné à 30.
    assert backoff_delay(5, lambda: 0.0) == pytest.approx(32 * 0.8)
    assert backoff_delay(5, lambda: 0.999999) == config.RETRY_BACKOFF_MAX_S
    # attempt 6 : 64 s × 0,8 = 51,2 s → plafonné quel que soit le jitter.
    assert backoff_delay(6, lambda: 0.0) == config.RETRY_BACKOFF_MAX_S
    # Ancienne sémantique (plafond avant jitter) : 30 × 1,2 = 36 s, désormais impossible.
    assert backoff_delay(10, lambda: 1.0) == config.RETRY_BACKOFF_MAX_S


def test_backoff_rejects_attempt_zero():
    with pytest.raises(ValueError):
        backoff_delay(0, no_jitter)


# ---------------------------------------------------------------------------
# M5 — CircuitBreaker
# ---------------------------------------------------------------------------


def test_breaker_defaults_from_config():
    breaker = CircuitBreaker()
    assert breaker.min_calls == config.ABORT_MIN_CALLS
    assert breaker.error_rate == config.ABORT_ERROR_RATE


def test_breaker_opens_at_25_failures_out_of_50():
    breaker = CircuitBreaker()
    for i in range(50):
        breaker.record(failed=i < 25)
        if i < 49:
            assert not breaker.open
    assert breaker.open


def test_breaker_stays_closed_at_24_failures_out_of_50():
    breaker = CircuitBreaker()
    for i in range(50):
        breaker.record(failed=i < 24)
    assert not breaker.open


def test_breaker_never_opens_before_50_calls():
    breaker = CircuitBreaker()
    for _ in range(49):
        breaker.record(failed=True)
        assert not breaker.open
    breaker.record(failed=True)
    assert breaker.open


def test_breaker_only_first_50_calls_count():
    breaker = CircuitBreaker()
    for _ in range(50):
        breaker.record(failed=False)
    for _ in range(500):
        breaker.record(failed=True)
    assert not breaker.open
    assert (breaker.calls, breaker.failures) == (50, 0)

    late = CircuitBreaker()
    for _ in range(50):
        late.record(failed=True)
    for _ in range(500):
        late.record(failed=False)
    assert late.open


def test_breaker_interleaved_failures():
    breaker = CircuitBreaker()
    for i in range(50):
        breaker.record(failed=i % 2 == 0)  # 25 échecs, répartis
    assert breaker.open


def test_bucket_no_livelock_on_float_rounding():
    # Régression T4 : à ~1028 s, un manque de 1e-13 jeton donnait une attente qui
    # n'avançait pas l'horloge simulée (boucle infinie).
    clock = FakeClock(start=1028.1)
    bucket = make_bucket(clock, rate_per_s=10)

    async def main():
        for _ in range(200):
            await asyncio.wait_for(bucket.acquire(), timeout=1)

    asyncio.run(main())
    assert len(clock.sleeps) < 400
    assert clock.now - 1028.1 >= 19.9 - 1e-6
