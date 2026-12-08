"""
tests.test_in_out
~~~~~~~~~~~~~~~~~

Checks that all input data is converted to unicode.
And all output data is converted to builtin str type.
"""

import re
import sys
import threading
import time

from termcolor import can_colorize

import pytest

from yaspin import Spinner, yaspin


@pytest.fixture
def force_color(monkeypatch):
    """Force and isolate termcolor's process-cached color decision."""
    monkeypatch.delenv("ANSI_COLORS_DISABLED", raising=False)
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("TERM", raising=False)
    monkeypatch.setenv("FORCE_COLOR", "1")
    can_colorize.cache_clear()

    yield

    can_colorize.cache_clear()


def test_input_converted_to_unicode(text, frames, interval, reversal, side):
    sp = Spinner(frames, interval)
    sp = yaspin(sp, text, side=side, reversal=reversal)

    assert not isinstance(sp._frames, bytes)

    if isinstance(frames, bytes) and frames:
        expected_frames = frames.decode()
        assert sp._frames == (expected_frames[::-1] if reversal else expected_frames)

    if isinstance(sp._frames, list | tuple):
        assert isinstance(sp._frames[0], str)

    assert isinstance(sp._text, str)


def test_out_converted_to_builtin_str(text, frames, interval, reversal, side):
    sp = Spinner(frames, interval)
    sp = yaspin(sp, text, side=side, reversal=reversal)

    for _ in range(len(frames)):
        frame = next(sp._cycle)
        out = sp._compose_out(frame)
        assert isinstance(out, str)


def test_repr(text, frames, interval):
    sp = Spinner(frames, interval)
    sp = yaspin(sp, text)

    assert isinstance(repr(sp), str)


def test_compose_out_with_color(force_color, color_test_cases, on_color_test_cases, attrs_test_cases):
    color, color_exp = color_test_cases
    on_color, on_color_exp = on_color_test_cases
    attrs, attrs_exp = attrs_test_cases

    # Skip non relevant cases
    empty = not color_exp or not on_color_exp or not attrs_exp
    is_exc = any(
        [
            isinstance(color_exp, Exception),
            isinstance(on_color_exp, Exception),
            isinstance(attrs_exp, Exception),
        ]
    )
    if empty or is_exc:
        items = [repr(color_exp), repr(on_color_exp), repr(attrs_exp)]
        pytest.skip(f"{items} - unsupported case")

    # Actual test
    sp = yaspin(color=color, on_color=on_color, attrs=attrs)
    assert sp._color == color
    assert sp._on_color == on_color
    assert sp._attrs == set(attrs)

    out = sp._compose_out(frame="/")
    assert out.startswith("\r\033")
    assert isinstance(out, str)


@pytest.mark.parametrize("stream_isatty", [True, False], ids=["tty", "non-tty"])
def test_spinner_does_not_write_frame_after_hide(monkeypatch, capsys, stream_isatty):
    frame = "frame composed before hide"
    compose_started = threading.Event()
    allow_compose = threading.Event()
    monkeypatch.setattr(sys.stdout, "isatty", lambda: stream_isatty)
    sp = yaspin()

    def compose_out(_spin_phase):
        compose_started.set()
        allow_compose.wait()
        return frame

    monkeypatch.setattr(sp, "_compose_out", compose_out)
    sp.start()

    try:
        assert compose_started.wait(timeout=1)
        sp.hide()

        assert sp._stop_spin is not None
        assert sp._spin_thread is not None
        sp._stop_spin.set()
        allow_compose.set()
        sp._spin_thread.join(timeout=1)

        assert not sp._spin_thread.is_alive()
    finally:
        allow_compose.set()
        sp.stop()

    out, _ = capsys.readouterr()
    assert frame not in out


def test_color_jupyter(monkeypatch):
    monkeypatch.setattr(sys.stdout, "isatty", lambda: False)
    with pytest.warns(UserWarning):
        sp = yaspin(color="red")

    out = sp._compose_out(frame="/")
    assert "\033" not in out


def test_write(monkeypatch, capsys, text, isatty_fixture):
    monkeypatch.setattr(sys.stdout, "isatty", lambda: isatty_fixture)
    sp = yaspin()
    sp.write(text)

    out, _ = capsys.readouterr()
    # cleans stdout from _clear_line
    out = out.replace("\r\x1b[K", "") if isatty_fixture else out.replace("\r", "")

    assert isinstance(out, str | bytes)
    assert out[-1] == "\n"
    if text:
        assert out[:-1] == text


def test_show_jupyter(monkeypatch, capsys):
    monkeypatch.setattr(sys.stdout, "isatty", lambda: False)
    with yaspin(text="12345") as sp:
        sp.start()
        sp.write("123")

    out, _ = capsys.readouterr()
    # check spinner line was correctly overridden with whitespaces
    # r = \r, s = spinner char, w = space, 12345 = printed chars
    assert "12345\r" + " " * len("rsw12345") + "\r123" in out


def test_hide_show(monkeypatch, capsys, text, request, isatty_fixture):
    # Setup
    monkeypatch.setattr(sys.stdout, "isatty", lambda: isatty_fixture)
    sp = yaspin()
    sp.start()

    # Ensure that sp.stop() will be executed
    def teardown():
        # Stop the spinner in teardown to ensure cleanup
        sp.stop()

    request.addfinalizer(teardown)

    #
    # Actual test
    #
    sp.hide()

    # ensure that hidden spinner flag was set
    assert sp._hide_spin.is_set()
    out, _ = capsys.readouterr()

    # ensure that text was cleared with the hide method
    if isatty_fixture:
        assert out[-4:] == "\r\033[K"
    else:
        assert out[-1:] == "\r"

    # ``\n`` is required to flush stdout during
    # the hidden state of the spinner
    sys.stdout.write(f"{text}\n")
    out, _ = capsys.readouterr()

    # cleans stdout from _clear_line
    out = out.replace("\r\x1b[K", "") if isatty_fixture else out.replace("\r", "")

    assert isinstance(out, str | bytes)
    assert out[-1] == "\n"
    if text:
        assert out[:-1] == text

    sp.show()

    # ensure that hidden spinner flag was cleared
    assert not sp._hide_spin.is_set()
    out, _ = capsys.readouterr()

    # ensure that text was cleared before resuming the spinner
    if isatty_fixture:
        assert out[:4] == "\r\033[K"
    else:
        assert out[:1] == "\r"


def test_spinner_write_race_condition(capsys):
    # test that spinner text does not overwrite write() contents
    # this generally happens when the spinner thread writes
    # between write()'s \r and the text it actually wants to write

    sp = yaspin(text="aaaa")
    sp.start()
    sp._interval = 0.0
    start_time = time.time()
    while time.time() - start_time < 3.0:
        sp.write("bbbb")
    sp.stop()

    out, _ = capsys.readouterr()
    assert "aaaa" in out  # spinner text is present
    assert "bbbb" in out  # write() text is present
    assert not re.search(r"aaaa[^\rb]*bbbb", out)


def test_spinner_hiding_with_context_manager(monkeypatch, capsys, isatty_fixture):
    HIDDEN_START = "hidden start"
    HIDDEN_END = "hidden end"
    monkeypatch.setattr(sys.stdout, "isatty", lambda: isatty_fixture)
    sp = yaspin(text="foo")
    sp.start()

    with sp.hidden():
        assert sp._hide_spin.is_set()
        sp.write(HIDDEN_START)

        # give the spinner some time to spin if it would not be hidden
        time.sleep(3 * sp._interval)

        sp.write(HIDDEN_END)

    assert not sp._hide_spin.is_set()
    sp.stop()

    # make sure no spinner text was printed while the spinner was hidden
    out, _ = capsys.readouterr()
    out = out.replace("\r\x1b[K", "") if isatty_fixture else out.replace("\r", "")
    assert f"{HIDDEN_START}\n{HIDDEN_END}" in out


def test_spinner_nested_hiding_with_context_manager(monkeypatch, capsys, isatty_fixture):
    HIDDEN_START = "hidden start"
    HIDDEN_END = "hidden end"
    monkeypatch.setattr(sys.stdout, "isatty", lambda: isatty_fixture)
    sp = yaspin(text="foo")
    sp.start()

    with sp.hidden():
        sp.write(HIDDEN_START)

        with sp.hidden():
            assert sp._hidden_level == 2
            with sp.hidden():
                assert sp._hidden_level == 3
                time.sleep(3 * sp._interval)

        assert sp._hidden_level == 1
        assert sp._hide_spin.is_set()
        sp.write(HIDDEN_END)

    assert not sp._hide_spin.is_set()
    sp.stop()

    # make sure no spinner text was printed while the spinner was hidden
    out, _ = capsys.readouterr()
    out = out.replace("\r\x1b[K", "") if isatty_fixture else out.replace("\r", "")
    assert f"{HIDDEN_START}\n{HIDDEN_END}" in out


def test_spinner_hiding_with_context_manager_and_exception():
    sp = yaspin(text="foo")
    sp.start()

    try:
        with sp.hidden():
            raise ValueError()
    except ValueError:
        pass
    else:
        raise AssertionError("Expected a ValueError, something has eaten the exception")

    # make sure spinner is unhidden again
    assert sp._hidden_level == 0
    assert not sp._hide_spin.is_set()

    sp.stop()


@pytest.mark.parametrize(
    "obj, obj_str",
    [
        ("foo", "foo"),
        ({"cat": "meow"}, "{'cat': 'meow'}"),
        (23, "23"),
        (["foo", "bar", "'", 23], """['foo', 'bar', "'", 23]"""),
    ],
)
def test_write_non_str_objects(monkeypatch, capsys, obj, obj_str, isatty_fixture):
    monkeypatch.setattr(sys.stdout, "isatty", lambda: isatty_fixture)
    sp = yaspin()
    capsys.readouterr()
    sp.write(obj)
    out, _ = capsys.readouterr()
    if isatty_fixture:
        assert out == f"\r\033[K{obj_str}\n"
    else:
        assert out == f"\r\r{obj_str}\n"
