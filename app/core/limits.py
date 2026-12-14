"""
Limits on signing in, the same as the Ilusia service's (ilusia_sales_manager/server/auth.mjs).
They live in memory: restarting the API forgets them.
"""

import time
from collections.abc import Callable

from app.core.js import js_slice, js_string, js_trim

WINDOW_SECONDS = 15 * 60
# Past this many names, the ones with no recent failures are forgotten at once.
SWEEP_AT = 10_000


class Limiter:
    """
    Counts the failed attempts of each key, such as a user name: after `max_failures` within the
    window, it must wait until the oldest one is that old. Keys with no recent attempts are
    forgotten, so made-up names do not fill the memory.
    """

    def __init__(
        self,
        max_failures: int,
        window: float = WINDOW_SECONDS,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max = max_failures
        self._window = window
        self._now = now
        self._failures: dict[str, list[float]] = {}

    def _recent(self, key: str) -> list[float]:
        oldest = self._now() - self._window
        return [moment for moment in self._failures.get(key, []) if moment > oldest]

    def wait(self, key: str) -> float:
        """Seconds to wait before trying again, or 0."""
        times = self._recent(key)
        if not times:
            self._failures.pop(key, None)
        return 0 if len(times) < self._max else times[0] + self._window - self._now()

    def failed(self, key: str) -> None:
        if len(self._failures) >= SWEEP_AT:
            for stale in [k for k in self._failures if not self._recent(k)]:
                del self._failures[stale]
        self._failures[key] = [*self._recent(key), self._now()][-self._max :]

    def succeeded(self, key: str) -> None:
        self._failures.pop(key, None)

    def undo(self, key: str) -> None:
        """Takes back the last attempt counted, which turned out right."""
        times = self._recent(key)[:-1]
        if times:
            self._failures[key] = times
        else:
            self._failures.pop(key, None)

    def __len__(self) -> int:
        return len(self._failures)


class SignInLimits:
    """
    Each attempt counts as failed before the password is checked, so many attempts sent at once
    cannot slip in before the first one fails. The limits, within 15 minutes:

    - 5 per user name from one device: guessing someone's password.
    - 20 from one device, whatever the user names: trying one password on every user.
    - 50 per user name from all devices together: guessing from several devices.

    Someone else's wrong attempts only lock a user out from their own device, until the third.
    """

    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        self.by_device_and_user = Limiter(5, now=now)
        self.by_device = Limiter(20, now=now)
        self.by_user = Limiter(50, now=now)

    def _keys(self, device: str, username: object) -> list[tuple[Limiter, str]]:
        # As the Node service: `String(username ?? '').trim().toLowerCase().slice(0, 64)`.
        user = js_slice(js_trim(js_string(username)).lower(), 64)
        return [
            (self.by_device_and_user, f"{device} {user}"),
            (self.by_device, device),
            (self.by_user, user),
        ]

    def attempt(self, device: str, username: object) -> float:
        """Seconds to wait, or 0 after counting this attempt as failed until it succeeds."""
        keys = self._keys(device, username)
        wait = max(limiter.wait(key) for limiter, key in keys)
        if wait > 0:
            return wait
        for limiter, key in keys:
            limiter.failed(key)
        return 0

    def succeeded(self, device: str, username: object) -> None:
        """
        The right password: forgets this user's failures, and takes back this attempt from the
        device's, whose earlier failures stay, so a valid account cannot be used to start over.
        """
        (both, both_key), (device_limiter, device_key), (user, user_key) = self._keys(
            device, username
        )
        both.succeeded(both_key)
        device_limiter.undo(device_key)
        user.succeeded(user_key)
