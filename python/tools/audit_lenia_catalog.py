"""Compare an upstream animals.json with the pinned inventory without assigning or changing IDs."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from importlib.resources import files
from pathlib import Path

from heaton_life.lenia import LeniaCatalog
from heaton_life.lenia.catalog import _MAX_BYTES, _MAX_RECORDS, _read_json, _record

CLASSES = {"class: Exokernel", "class: Mesokernel", "class: Endokernel"}


def audit(data: bytes) -> list[str]:
    """Match by crop first, then flag possible corrections by code and name for review."""
    rows = _read_json(data)
    if not isinstance(rows, list) or len(rows) > _MAX_RECORDS:
        raise ValueError("expected a bounded array of catalog rows")
    catalog = LeniaCatalog.builtin()
    manifest = json.loads(files("heaton_life.lenia").joinpath("data/manifest.json").read_bytes())
    rules = {entry["id"]: entry["rule_sha256"] for entry in manifest["entries"]}
    by_crop: dict[str, list[str]] = defaultdict(list)
    by_name: dict[tuple[str, str], list[str]] = defaultdict(list)
    for old in catalog.entries:
        assert old.id and old.cells_sha256
        by_crop[old.cells_sha256].append(old.id)
        by_name[old.code, old.name].append(old.id)

    changes: list[str] = []
    levels: list[str] = []
    matched: Counter[str] = Counter()
    for i, row in enumerate(rows):
        if row["code"].startswith(">"):
            level = int(row["code"][1:])
            if level < 1 or level > len(levels) + 1:
                raise ValueError(f"invalid heading at row {i}")
            levels = levels[: level - 1] + [row["name"]]
            continue
        if not levels or levels[0] not in CLASSES:
            continue
        try:
            item = _record(row)
            digest = hashlib.sha256(item.decode()).hexdigest()
        except ValueError as exc:
            raise ValueError(f"row {i}: {exc}") from exc
        ids = by_crop.get(digest) or by_name.get((item.code, item.name), [])
        if not ids:
            changes.append(f"row {i} added {item.code} {item.name}")
            continue
        if len(ids) != 1:
            changes.append(f"row {i} ambiguous match {ids}")
            continue
        key = ids[0]
        old = catalog.get(key)
        matched[key] += 1
        if matched[key] > 1:
            changes.append(f"row {i} duplicate match {key}")
        params = json.dumps(row["params"], sort_keys=True, separators=(",", ":")).encode()
        checks = {
            "cells": (digest, item.width, item.height) != (old.cells_sha256, old.width, old.height),
            "rule": hashlib.sha256(params).hexdigest() != rules[key],
            "metadata": (item.code, item.name, item.cname) != (old.code, old.name, old.cname),
            "taxonomy": tuple(levels) != old.taxonomy,
            "index": i != old.source_index,
        }
        changed = [name for name, differs in checks.items() if differs]
        if changed:
            changes.append(f"row {i} {key} changed {', '.join(changed)}")
    changes.extend(f"removed or unmatched {key}" for key in rules if not matched[key])
    if hashlib.sha256(data).hexdigest() != catalog.sha256:
        changes.append("source digest changed")
    return changes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "candidate", nargs="?", type=Path, help="defaults to the pinned animals.json"
    )
    path = parser.parse_args().candidate or files("heaton_life.lenia").joinpath("data/animals.json")
    with path.open("rb") as stream:
        data = stream.read(_MAX_BYTES + 1)
    changes = audit(data)
    for change in changes:
        print(change)
    print(f"{len(LeniaCatalog.builtin().entries)} pinned IDs, {len(changes)} findings")
    return int(bool(changes))


if __name__ == "__main__":
    raise SystemExit(main())
