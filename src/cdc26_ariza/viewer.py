"""Helpers for the ndv viewer in Jupyter notebooks.

Nothing here imports ndv, so the package does not depend on it; the functions
only touch the viewer they are given.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable
from typing import Any

# The jupyter_rfb traits whose changes make the canvas consider drawing.
_DRAW_TRIGGERS = ["_frame_feedback", "_has_visible_views"]


def keep_on_main_thread(viewer: Any) -> bool:
    """Make an ndv viewer handle its mouse events and draws on the main thread.

    JupyterLab 4.4 and later send widget messages to a kernel *subshell*, a
    separate thread (its ``commsOverSubshells`` setting, on by default). The
    viewer then sometimes draws on that thread, and its draw scheduler, which
    waits on the main thread, is never woken: the viewer stops responding to
    pan and zoom until a cell is run. Sending that work back to the main
    thread avoids it.

    This reaches into ndv and jupyter_rfb internals, which have no public way
    to do it, so it does nothing if they have changed.

    Parameters
    ----------
    viewer : ndv.ArrayViewer
        A viewer shown in a Jupyter notebook. Call this from a notebook cell,
        which runs on the main thread.

    Returns
    -------
    bool
        True if the viewer was changed, False if it could not be.
    """
    try:
        canvas = viewer._canvas._canvas
        loop = asyncio.get_running_loop()
        canvas.unobserve(canvas._rfb_schedule_maybe_draw, names=_DRAW_TRIGGERS)
    except (AttributeError, RuntimeError, ValueError):
        return False
    main = threading.current_thread()

    def on_main(func: Callable) -> Callable:
        def run(*args, **kwargs):
            if threading.current_thread() is main:
                return func(*args, **kwargs)
            loop.call_soon_threadsafe(lambda: func(*args, **kwargs))

        return run

    canvas.observe(on_main(canvas._rfb_schedule_maybe_draw), names=_DRAW_TRIGGERS)
    canvas.handle_event = on_main(canvas.handle_event)
    return True
