"""Long work outside the page."""

from __future__ import annotations

import threading

from photoseder.ui import jobs
from photoseder.ui.jobs import Job


def test_a_job_reports_progress_and_result() -> None:
    def work(job: Job) -> str:
        job.progress(1, 2, "a.jpg")
        return "done"

    job = Job("title", work, lambda _: None).start()

    assert job.wait(10)
    assert (job.result, job.error, job.done, job.total) == ("done", None, 1, 2)


def test_a_failing_job_keeps_the_error() -> None:
    def work(job: Job) -> None:
        raise OSError("disk full")

    job = Job("title", work, lambda _: None).start()

    assert job.wait(10)
    assert str(job.error) == "disk full"


def test_a_job_can_be_asked_to_stop() -> None:
    reached = threading.Event()

    def work(job: Job) -> None:
        reached.set()
        while not job.should_stop():
            threading.Event().wait(0.01)

    job = Job("title", work, lambda _: None, can_stop=True).start()
    assert reached.wait(10) and job.running
    job.stopping = True

    assert job.wait(10)


def test_a_reloaded_page_finds_its_work_again() -> None:
    page = {"pipeline": object()}
    token = jobs.remember(None, page)

    assert jobs.recall(token) is page
    assert jobs.remember(token, page) == token
    assert jobs.recall("made-up") is None and jobs.recall(None) is None
