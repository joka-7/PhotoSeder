"""Long work that does not depend on the page that started it.

Streamlit runs the page from top to bottom and starts over at every click, so
work done inside the page freezes the screen and can be cut off or started
twice by an impatient click. A :class:`Job` runs in a thread of its own: the
page only looks at it, a second one cannot be started while it runs, and a page
that was reloaded finds it again (:func:`remember` / :func:`recall`).

This module keeps state, so it must stay importable (Streamlit re-executes the
page script itself at every run, but not the modules it imports).
"""

from __future__ import annotations

import secrets
import threading
import time
import traceback
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

#: How long the page waits for a job before it shows the progress screen, so a
#: quick one does not flash by.
GRACE_SECONDS = 0.4
_MAX_PAGES = 5


class Job:
    """One piece of work, its progress and its outcome."""

    def __init__(
        self,
        title: str,
        work: Callable[[Job], Any],
        on_done: Callable[[Any], None],
        *,
        on_error: Callable[[Exception], None] | None = None,
        can_stop: bool = False,
    ) -> None:
        """Prepare a job; :meth:`start` runs it.

        Args:
            title: What is being done, in the user's words.
            work: The work itself. It runs outside the page: it must not call
                Streamlit, and reports through :meth:`progress`.
            on_done: Called with the result by the page, once.
            on_error: Called with the error by the page, once, if ``work`` failed.
            can_stop: ``work`` looks at :attr:`stopping` and may be asked to stop.
        """
        self.title = title
        self.on_done = on_done
        self.on_error = on_error
        self.can_stop = can_stop
        self.done = 0
        self.total = 0
        self.item = ""
        self.stopping = False
        self.result: Any = None
        self.error: Exception | None = None
        self.started = time.monotonic()
        self._work = work
        self._thread = threading.Thread(target=self._run, name="photoseder-job", daemon=True)

    def start(self) -> Job:
        """Begin."""
        self._thread.start()
        return self

    def _run(self) -> None:
        try:
            self.result = self._work(self)
        except Exception as exc:  # shown to the user by the page
            traceback.print_exc()
            self.error = exc

    def progress(self, done: int, total: int, item: str) -> None:
        """Report how far the work is."""
        self.done, self.total, self.item = done, total, item

    def should_stop(self) -> bool:
        """Whether the user asked to stop."""
        return self.stopping

    @property
    def running(self) -> bool:
        """Whether the work still goes on."""
        return self._thread.is_alive()

    @property
    def seconds_left(self) -> float | None:
        """A rough estimate, once there is something to base it on."""
        elapsed = time.monotonic() - self.started
        if elapsed < 5 or not self.done or not self.total:
            return None
        return elapsed * (self.total - self.done) / self.done

    def wait(self, seconds: float) -> bool:
        """Wait a little; ``True`` when the work is finished."""
        self._thread.join(seconds)
        return not self.running


_pages: OrderedDict[str, dict[str, Any]] = OrderedDict()


def remember(token: str | None, page: dict[str, Any]) -> str:
    """Keep what a page works on; returns the token that finds it again."""
    token = token if token in _pages else secrets.token_urlsafe(16)
    _pages[token] = page
    _pages.move_to_end(token)
    while len(_pages) > _MAX_PAGES:
        _pages.popitem(last=False)
    return token


def recall(token: str | None) -> dict[str, Any] | None:
    """What :func:`remember` kept (``None`` for an unknown token)."""
    return _pages.get(token) if token else None
