import pytest

from ascl.audio import tashkeel


def test_diacritize_returns_string():
    out = tashkeel.diacritize("مرحبا بالعالم")
    assert isinstance(out, str)


def test_diacritize_on_empty_returns_empty():
    assert tashkeel.diacritize("") == ""
    assert tashkeel.diacritize("   ") == "   "


def test_is_available_is_bool():
    assert isinstance(tashkeel.is_available(), bool)


def test_diacritize_noop_when_unavailable(monkeypatch):
    # Force unavailable path and confirm it returns text unchanged.
    monkeypatch.setattr(tashkeel, "_AVAILABLE", False)
    assert tashkeel.diacritize("مرحبا") == "مرحبا"
