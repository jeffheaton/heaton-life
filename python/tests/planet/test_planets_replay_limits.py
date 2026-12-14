"""Playable import and export bounds shared with Unity and .NET."""

import gzip
import io
import json
from pathlib import Path

import pytest

from heaton_life.planet import PlanetsSession, load_world, loads_world

CASE = json.loads(
    (Path(__file__).resolve().parents[3] / "vectors/planets/replay-limits/params.json").read_text()
)


class ShortReads(io.BytesIO):
    """A pipe-like source. The importer cannot assume reads are full or seek back."""

    def read(self, size=-1):
        assert 0 <= size <= 256 * 1024
        return super().read(min(size, 3))

    def seek(self, *args):
        raise io.UnsupportedOperation("Nonseekable")


def recipe():
    session = PlanetsSession.create(CASE["starter"], CASE["seed"])
    session.advance_to(CASE["age_years"])
    output = io.BytesIO()
    session.save(output)
    return output.getvalue()


@pytest.mark.parametrize("compressed", [False, True])
def test_replay_handles_short_reads_and_leaves_source_open(compressed):
    data = b"\xef\xbb\xbf" + recipe()
    stream = ShortReads(gzip.compress(data) if compressed else data)

    class CustomSession(PlanetsSession):
        pass

    result = CustomSession.load(stream)
    assert isinstance(result, CustomSession)
    assert result.age_years == CASE["age_years"]
    assert result.seed == CASE["seed"]
    assert not stream.closed


def test_decoded_limit_applies_in_bytes_and_before_replay(tmp_path):
    limit = CASE["max_decoded_bytes"]
    assert PlanetsSession.MAX_REPLAY_BYTES == limit
    text = recipe().decode().replace("solar-earth", "café")
    full = text.encode().ljust(limit)
    assert loads_world(full).age_years == CASE["age_years"]
    oversized = full + b" "
    assert len(oversized.decode()) == limit
    with pytest.raises(ValueError, match="16 MiB"):
        loads_world(oversized.decode())
    source = io.BytesIO(oversized + b" " * 1024)
    with pytest.raises(ValueError, match="16 MiB"):
        PlanetsSession.load(source)
    assert source.tell() == limit + 1
    target = tmp_path / "sample.json.gz"
    target.write_bytes(gzip.compress(oversized))
    for loader in (load_world, PlanetsSession.load):
        with pytest.raises(ValueError, match="16 MiB"):
            loader(target)


def test_json_depth_counts_arrays_and_objects_outside_escaped_strings():
    limit = CASE["max_container_depth"]
    assert PlanetsSession.MAX_REPLAY_DEPTH == limit
    name = 'a\\"[{' * limit
    world = json.loads(recipe())
    world["starter_id"] = name
    assert loads_world(json.dumps(world)).starter_id == name
    # An unsupported field at the depth boundary reaches ordinary schema validation.
    boundary = '{"extra":' + "[" * (limit - 1) + "]" * (limit - 1) + "}"
    with pytest.raises(ValueError, match="fields"):
        loads_world(boundary)
    with pytest.raises(ValueError, match="64 levels"):
        PlanetsSession.load(io.BytesIO(('{"extra":' + boundary + "}").encode()))


def test_failed_save_keeps_previous_checkpoint(tmp_path, monkeypatch):
    target = tmp_path / "existing.json.gz"
    target.write_bytes(gzip.compress(recipe()))
    previous = target.read_bytes()
    session = load_world(target)
    monkeypatch.setattr(PlanetsSession, "MAX_REPLAY_BYTES", 32)
    with pytest.raises(ValueError, match="16 MiB"):
        session.save(target)
    assert target.read_bytes() == previous
    assert list(tmp_path.iterdir()) == [target]
