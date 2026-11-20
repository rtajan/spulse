"""The text written in the blocks of constants and slicers (spulse/annotations.py)."""
import numpy as np
import pytest

from spulse.annotations import const_text, slice_text, _from_indices


@pytest.mark.parametrize("key, text", [
    (slice(1, 8, 2), "x[1:8:2]"), (slice(None, 4), "x[:4]"), (slice(2, None), "x[2:]"),
    (slice(None), "x[:]"), (slice(None, None, -1), "x[::-1]"), (slice(0, 5, 1), "x[0:5]"), (3, "x[3]"), (np.int64(7), "x[7]"),
])
def test_slice_text(key, text):
    assert slice_text(key) == text


def test_slice_text_of_something_else_is_unknown():
    assert slice_text([1, 3]) is None


def test_slice_read_back_from_its_indices():
    assert _from_indices(np.arange(1, 8, 2)) == "x[1:8:2]"
    assert _from_indices(np.array([4])) == "x[4]"
    assert _from_indices(np.array([0, 3, 4])) == "x[…]"


def test_const_text():
    assert const_text(np.array([5.0])) == "5"
    assert const_text(np.array([1, 2, 3], dtype=np.int16)) == "[1, 2, 3]"
    assert const_text(np.array([0.5, 2.0])) == "[0.5, 2]"
    assert const_text(np.arange(500)).endswith("…")
