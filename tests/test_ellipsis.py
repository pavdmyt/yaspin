from unittest.mock import patch

import shutil
import time

import pytest

from yaspin import yaspin


def test_wo_ellipsis():
    sp = yaspin()
    frame, timer = 2, 10
    max_len = shutil.get_terminal_size().columns - (frame + len(" ") + timer)

    assert sp._get_max_text_length(frame, timer) == max_len


def test_with_ellipsis():
    ellipsis = "..."
    sp = yaspin(ellipsis=ellipsis)
    frame, timer = 2, 10
    max_len = shutil.get_terminal_size().columns - (frame + len(" ") + timer + len(ellipsis))
    assert sp._get_max_text_length(frame, timer) == max_len


@patch("shutil.get_terminal_size")
def test_terminal_size_called_once(mock_get_terminal_size):
    mock_get_terminal_size.return_value.columns = 80
    sp = yaspin(ellipsis="...")

    @sp
    def long_running_function():
        time.sleep(0.2)

    long_running_function()
    mock_get_terminal_size.assert_called_once()


@pytest.fixture
def narrow_spinner():
    with patch("shutil.get_terminal_size") as get_terminal_size:
        get_terminal_size.return_value.columns = 10
        return yaspin(ellipsis="..." * 5)


def test_stop_reports_worker_error_once(narrow_spinner):
    sp = narrow_spinner
    sp.start()
    try:
        sp._spin_thread.join(timeout=1)
    finally:
        with pytest.raises(ValueError, match="Terminal size 10 is too small"):
            sp.stop()

    sp.stop()


def test_context_exit_reports_worker_error(narrow_spinner):
    with pytest.raises(ValueError, match="Terminal size 10 is too small"), narrow_spinner as sp:
        sp._spin_thread.join(timeout=1)
    assert sp._stop_time is not None


def test_worker_error_does_not_mask_body_error(narrow_spinner):
    with pytest.raises(RuntimeError, match="body failed"), narrow_spinner as sp:
        sp._spin_thread.join(timeout=1)
        raise RuntimeError("body failed")
    assert sp._stop_time is not None
    sp.stop()
