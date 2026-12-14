from app.core.limits import Limiter, SignInLimits


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_after_five_failures_it_makes_the_user_wait():
    clock = Clock()
    limiter = Limiter(5, now=clock)
    for _ in range(5):
        assert limiter.wait("ana") == 0
        limiter.failed("ana")
        clock.now += 1
    assert limiter.wait("ana") > 0
    assert limiter.wait("luis") == 0
    clock.now += 15 * 60
    assert limiter.wait("ana") == 0
    limiter.failed("ana")
    limiter.succeeded("ana")
    assert limiter.wait("ana") == 0


def test_attempts_sent_at_once_are_counted_before_the_password_is_checked():
    limits = SignInLimits(now=lambda: 0)
    allowed = [limits.attempt("10.0.0.2", "ana") for _ in range(50)]
    assert allowed.count(0) == 5


def test_someone_else_failing_does_not_lock_a_user_out_of_their_own_device():
    limits = SignInLimits(now=lambda: 0)
    for _ in range(5):
        limits.attempt("10.0.0.9", "ana")
    assert limits.attempt("10.0.0.9", "ana") > 0
    assert limits.attempt("10.0.0.2", "ana") == 0
    limits.succeeded("10.0.0.2", "ana")
    # Many devices together still meet a limit per user.
    for i in range(60):
        limits.attempt(f"10.0.1.{i}", "luis")
    assert limits.attempt("10.0.0.3", "luis") > 0


def test_one_device_cannot_try_a_password_on_every_user():
    limits = SignInLimits(now=lambda: 0)
    for i in range(20):
        assert limits.attempt("10.0.0.9", f"user{i}") == 0
    assert limits.attempt("10.0.0.9", "ana") > 0


def test_signing_in_right_takes_back_that_attempt_from_the_device():
    limits = SignInLimits(now=lambda: 0)
    for _ in range(30):
        assert limits.attempt("10.0.0.2", "ana") == 0
        limits.succeeded("10.0.0.2", "ana")


def test_the_same_user_name_written_differently_counts_as_one():
    limits = SignInLimits(now=lambda: 0)
    for name in ["ana", " Ana", "ANA ", "aNa", "ana"]:
        limits.attempt("10.0.0.9", name)
    assert limits.attempt("10.0.0.9", "ana") > 0


def test_reads_odd_user_names_as_the_node_service():
    limits = SignInLimits(now=lambda: 0)
    for _ in range(5):
        limits.attempt("10.0.0.9", 0)
    # `0` is the name "0" there, not an empty name.
    assert limits.attempt("10.0.0.9", "0") > 0
    assert limits.attempt("10.0.0.9", "") == 0


def test_forgets_names_with_no_recent_failures():
    clock = Clock()
    limiter = Limiter(5, now=clock)
    for i in range(100):
        limiter.failed(f"user{i}")
    clock.now += 16 * 60
    for i in range(100):
        limiter.wait(f"user{i}")
    assert len(limiter) == 0
