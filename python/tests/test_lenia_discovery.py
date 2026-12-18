"""Cropped identity, selection ties and checkpoint validation."""

import hashlib
import struct
from concurrent.futures import CancelledError
from threading import Event

import numpy as np
import pytest

from heaton_life.lenia import (
    LeniaCatalog,
    LeniaSearch,
    LeniaSearchOptions,
    LeniaSearchRecipe,
    find_lenia_matches,
    find_lenia_near_tie,
    read_lenia_search,
    write_lenia_search,
)

ID = "chan-d6475252fc81b1c0"


def _run(size: int = 1, edit: bool = False) -> LeniaSearch:
    world = LeniaCatalog.builtin().get(ID).create_world((64, 64))
    a = np.roll(world.state, 1, axis=-1)
    if edit:
        a.flat[np.argmax(a > 0.5)] -= 0.01
    world.set_state(a)
    return LeniaSearch(
        LeniaSearchRecipe(world, size=size, horizon=8, warmup=0, options=LeniaSearchOptions())
    ).run()


def test_cropped_identity_and_scores() -> None:
    s = _run()
    first = s.results[0]
    (match,) = find_lenia_matches(first, s)
    assert match.id == ID and match.exact and match.near
    assert find_lenia_near_tie(first, s) is None
    edited = _run(edit=True).results[0]
    pair = find_lenia_matches(edited, s)
    assert [m.id for m in pair] == [ID, "candidate-0"]
    assert all(m.near and not m.exact and m.distance > 0 for m in pair)
    with pytest.raises(ValueError):
        find_lenia_near_tie(edited, s)
    stop = Event()
    stop.set()
    with pytest.raises(CancelledError):
        find_lenia_matches(first, s, cancel=stop)
    grid = _run(3)
    assert find_lenia_near_tie(grid.results[3], grid) is grid.results[5]


@pytest.mark.parametrize(("field", "value"), [(0, 2), (1, -1), (2, 0), (3, 33), (4, 2), (7, 1001)])
def test_reject_rehashed_bad_options(field: int, value: int) -> None:
    data = bytearray(write_lenia_search(_run()))
    offset = 16 + struct.unpack_from("<i", data, 12)[0]
    offset += 4 + struct.unpack_from("<i", data, offset)[0] + 8
    struct.pack_into("<i", data, offset + 4 * field, value)
    data[-32:] = hashlib.sha256(data[:-32]).digest()
    with pytest.raises(ValueError):
        read_lenia_search(bytes(data))
