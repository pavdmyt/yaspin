"""
tests.test_yaspin
~~~~~~~~~~~~~~~~~

Basic unittests.
"""

from collections import namedtuple

import signal

import pytest

from yaspin import Spinner, yaspin
from yaspin.core import default_spinner


@pytest.mark.parametrize(
    "spinner, expected",
    [
        # None
        (None, default_spinner),
        # hasattr(spinner, "frames") and not hasattr(spinner, "interval")
        (namedtuple("Spinner", "frames")("-\\|/"), default_spinner),
        # not hasattr(spinner, "frames") and hasattr(spinner, "interval")
        (namedtuple("Spinner", "interval")(42), default_spinner),
        # Both attrs, not set
        (Spinner("", 0), default_spinner),
        # Both attrs, not frames
        (Spinner("", 42), default_spinner),
        # Both attrs, not interval
        (Spinner("-\\|/", 0), default_spinner),
        # Both attrs, are set
        (Spinner("-\\|/", 42), Spinner("-\\|/", 42)),
    ],
    ids=[
        "None",
        "no `interval` attr",
        "no `frames` attr",
        "attrs not set",
        "`frames` not set",
        "`interval` not set",
        "both attrs are set",
    ],
)
def test_set_spinner(spinner, expected):
    sp = yaspin(spinner)
    assert sp.spinner == expected


def test_decorator_usage():
    @yaspin()
    def decorated_func(): ...

    decorated_func()


@pytest.mark.parametrize("width", [80, 1], ids=["running", "failed"])
def test_context_exit_retries_incomplete_stop(mocker, width):
    sp = yaspin()
    sp._terminal_width = width
    sp._dfl_sigmap = {signal.SIGINT: signal.SIG_DFL}
    mocker.patch.object(sp, "_reset_signal_handlers", side_effect=[RuntimeError("reset failed"), None])

    try:
        with pytest.raises(RuntimeError, match="reset failed"), sp:
            if width == 1:
                sp._spin_thread.join(timeout=1)
            sp.stop()
        assert sp._stop_spin.is_set()
        assert not sp._spin_thread.is_alive()
    finally:
        sp._dfl_sigmap.clear()
        sp.stop()
