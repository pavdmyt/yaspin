"""
tests.test_finalizers
~~~~~~~~~~~~~~~~~~~~~
"""

from io import BytesIO, TextIOWrapper

import pytest

from yaspin import yaspin


def test_freeze(final_text):
    sp = yaspin()
    sp._freeze(final_text)

    assert isinstance(sp._last_frame, str)
    assert sp._last_frame[-1] == "\n"


def test_ok(final_text):
    sp = yaspin()
    sp.ok(final_text)

    assert isinstance(sp._last_frame, str)
    assert sp._last_frame[-1] == "\n"


def test_ok_empty_case():
    sp = yaspin()
    sp.ok()
    assert "OK" in sp._last_frame


def test_fail(final_text):
    sp = yaspin()
    sp.fail(final_text)

    assert isinstance(sp._last_frame, str)
    assert sp._last_frame[-1] == "\n"


def test_fail_empty_case():
    sp = yaspin()
    sp.fail()
    assert "FAIL" in sp._last_frame


@pytest.mark.parametrize(("finalize", "label"), [("ok", "OK"), ("fail", "FAIL")])
@pytest.mark.parametrize("is_tty", [False, True])
def test_finalizers_flush_buffer(monkeypatch, finalize, label, is_tty):
    output = BytesIO()
    with TextIOWrapper(output, encoding="utf-8", newline="\n") as stream:
        monkeypatch.setattr(stream, "isatty", lambda: is_tty)
        sp = yaspin(text="finished", stream=stream)
        getattr(sp, finalize)()
        assert output.getvalue().endswith(f"{label} finished\n".encode())
