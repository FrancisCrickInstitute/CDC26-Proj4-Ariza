"""keep_on_main_thread: events and draws from another thread run on the main one.

JupyterLab delivers widget messages on a kernel subshell thread. The stand-in
canvas below is wired up like jupyter_rfb's: a change to `_frame_feedback`
calls `_rfb_schedule_maybe_draw`, and mouse events arrive at `handle_event`.
"""

import asyncio
import threading
from types import SimpleNamespace

import pytest

traitlets = pytest.importorskip("traitlets")

from cdc26_ariza.viewer import keep_on_main_thread  # noqa: E402


class FakeCanvas(traitlets.HasTraits):
    _frame_feedback = traitlets.Dict()
    _has_visible_views = traitlets.Bool(False)

    def __init__(self):
        super().__init__()
        self.calls = []  # (what, thread name)
        self.observe(self._rfb_schedule_maybe_draw, names=["_frame_feedback", "_has_visible_views"])

    def _rfb_schedule_maybe_draw(self, *args):
        self.calls.append(("draw", threading.current_thread().name))

    def handle_event(self, event):
        self.calls.append((event["event_type"], threading.current_thread().name))


def viewer_with(canvas):
    return SimpleNamespace(_canvas=SimpleNamespace(_canvas=canvas))


def from_other_thread(canvas):
    """Confirm a frame and send a wheel event, as a subshell thread would."""

    def work():
        canvas._frame_feedback = {"index": 1}
        canvas.handle_event({"event_type": "wheel"})

    thread = threading.Thread(target=work, name="subshell")
    thread.start()
    thread.join()


async def run_on_loop(fix):
    canvas = FakeCanvas()
    if fix:
        assert keep_on_main_thread(viewer_with(canvas))
    from_other_thread(canvas)
    await asyncio.sleep(0.05)  # let callbacks posted to this loop run
    return canvas.calls


def test_without_it_the_work_runs_on_the_other_thread():
    calls = asyncio.run(run_on_loop(fix=False))
    assert calls == [("draw", "subshell"), ("wheel", "subshell")]


def test_events_and_draws_run_on_the_main_thread():
    main = threading.current_thread().name
    calls = asyncio.run(run_on_loop(fix=True))
    assert calls == [("draw", main), ("wheel", main)]


def test_calls_on_the_main_thread_still_run_straight_away():
    async def run():
        canvas = FakeCanvas()
        keep_on_main_thread(viewer_with(canvas))
        canvas.handle_event({"event_type": "pointer_down"})
        return canvas.calls  # no await: it must already have happened

    assert asyncio.run(run()) == [("pointer_down", threading.current_thread().name)]


def test_does_nothing_without_a_running_loop_or_the_internals():
    assert keep_on_main_thread(viewer_with(FakeCanvas())) is False  # no event loop
    assert asyncio.run(_async(keep_on_main_thread, SimpleNamespace())) is False


async def _async(func, *args):
    return func(*args)
