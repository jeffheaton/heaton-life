#!/usr/bin/env python3
"""Regenerate the golden conformance vectors in ../../vectors/.

Run only when a spec change justifies it; vectors are the cross-language contract.
(vectors/mergelife-upstream/ is NOT generated here — it tracks the upstream repo.)
Usage: .venv/bin/python tools/gen_vectors.py
"""

from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import math
import struct
import sys
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from heaton_life.boids import BoidsParams
from heaton_life.ca import LifeLike, Wireworld, wireworld_from_text
from heaton_life.ca.rulestring import compile_rule, try_compile_rule
from heaton_life.conformance import CODECS, TIERS, build_sim
from heaton_life.core import decimal_text
from heaton_life.core.bignum import reference_orbit, reference_orbit_x, working_bits
from heaton_life.core.protocols import Field, Simulation
from heaton_life.core.viewport import Viewport
from heaton_life.fractal import BurningShip, Julia, Mandelbrot, Newton, pan, pixel_delta, zoom_at
from heaton_life.fractal.engine import orbit_zoom
from heaton_life.init import place, rle_decode

SPEC_VERSION = "0.2.0"  # what existing cases were written under; new fractal cases pass theirs
REPO_ROOT = Path(__file__).resolve().parents[2]
VECTOR_ROOT = REPO_ROOT / "vectors"

GLIDER_RLE = "x = 3, y = 3, rule = B3/S23\nbob$2bo$3o!"

# Dinkydau's "11 Dimensions", 256 decimal places.
ELEVEN_DIMENSIONS_RE = (
    "-1.789169018604823106674468341188838763817361836815907015582201739718100615627027"
    "574914236924582039605440639575567531218327153412892304947143409769022231541920271"
    "538326405015913194702917367739501587876736286253331090293821032099999999999999999"
    "9999999999999998"
)
ELEVEN_DIMENSIONS_IM = (
    "-0.000000339368515767182566028230266146812728348218894593856901397469694238873656"
    "911013614721917617426684297223646854879514198904612245023079025046965906353413282"
    "632411984659927807440363593913324582126454730659527320203070323299999999999999999"
    "9999999999999998"
)


def _vector_params(family: str, params: dict[str, Any]) -> dict[str, Any]:
    """Spell ``params`` the way the committed vectors do (the frozen wire format)."""
    if family == "mergelife":
        # spec/mergelife.md: the JSON key "genome" is frozen; the API calls it the rule.
        # conformance.py's _Rgb.build maps it back.
        return {("genome" if k == "rule" else k): v for k, v in params.items()}
    if family == "boids":
        # 2D vectors predate the d-dimensional change and carry neither key; the
        # Python and C# runners default dimensions=2, depth=256 when they are absent.
        defaults = {f.name: f.default for f in dataclasses.fields(BoidsParams)}
        if all(params[k] == defaults[k] for k in ("dimensions", "depth")):
            return {k: v for k, v in params.items() if k not in ("dimensions", "depth")}
    if family.startswith("lenia-"):
        # Legacy vectors predate optional Classic rule metadata.
        defaults = {"weights": [1.0], "kernel_id": 2, "growth_id": 2}
        return {k: v for k, v in params.items() if k not in defaults or v != defaults[k]}
    if family in ("lifelike", "wireworld", "generations"):
        # Grid runs from before topologies (spec/topology.md) carry neither key; the runners
        # read an absent shift as 0 and an absent axis as "x", so each is left out there.
        unset = {"shift": 0, "axis": "x"}
        return {k: v for k, v in params.items() if k not in unset or v != unset[k]}
    return params


def write_case(
    family: str, name: str, sim: Simulation, steps: list[int], *, spec_version: str = SPEC_VERSION
) -> None:
    codec = CODECS[family]
    tier, epsilon = TIERS[family]
    case_dir = VECTOR_ROOT / family / name
    case_dir.mkdir(parents=True, exist_ok=True)
    checkpoints: list[dict[str, Any]] = []
    current = 0
    for step in steps:
        sim.step(step - current)
        current = step
        state = np.asarray(sim.state)
        file = f"state_{step:05d}.{codec.ext}"
        (case_dir / file).write_bytes(codec.encode(state))
        entry: dict[str, Any] = {"step": step, "file": file}
        if codec.ext == "f64":
            entry["shape"] = list(state.shape)
        checkpoints.append(entry)
    meta: dict[str, Any] = {
        "spec_version": spec_version,
        "family": family,
        "tier": tier,
        "params": _vector_params(family, sim.params.to_dict()),  # type: ignore[attr-defined]
        "checkpoints": checkpoints,
    }
    if epsilon is not None:
        meta["epsilon"] = epsilon
    (case_dir / "params.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n", newline="\n"
    )
    print(f"wrote {case_dir.relative_to(REPO_ROOT)} (steps {steps})")


def gen_mergelife_decode() -> None:
    """spec/mergelife.md "Decoded rule table" — display-ready rows, bit-exact."""
    from heaton_life.ca.mergelife import decode_rule

    cases = [
        ("red-world", "e542-5f79-9341-f31e-6c6b-7f08-8773-7068"),
        ("promoted-and-negative", "ff40-00c0-8020-407f-2081-6001-a0ff-e080"),
        ("tied-limits", "1010-1020-1030-1040-1050-1060-1070-1080"),
    ]
    for name, rule in cases:
        rows = []
        for row in decode_rule(rule):
            entry = dataclasses.asdict(row)
            entry["target_rgb"] = list(entry["target_rgb"])
            rows.append(entry)
        case_dir = VECTOR_ROOT / "mergelife-decode" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        meta = {
            "family": "mergelife-decode",
            "case": name,
            "tier": "bit-exact",
            "rule": rule,
            "expected_rows": rows,
        }
        (case_dir / "params.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {case_dir.relative_to(REPO_ROOT)}")


RULES_SPEC_VERSION = "0.16.0"


def write_rule_cases() -> None:
    """Life-like rules (spec/rules.md), new in spec 0.16.0: rule text to canonical string
    and table (vectors/rules/), every rule class run on a grid (vectors/lifelike/) and on
    HashLife (vectors/hashlife/), and the dialect a rule header gives an RLE file
    (vectors/patterns/)."""
    import io

    from PIL import Image

    from heaton_life.ca.hashlife import HashLife
    from heaton_life.ca.rulestring import compile_rule
    from heaton_life.core.rng import Pcg32
    from heaton_life.init import rle_encode

    def table_hex(table: bytes) -> str:  # spec/rules.md "Vector encoding"
        return int("".join(map(str, table)), 2).to_bytes(64, "big").hex()

    def payload(entries: list[int]) -> str:  # a MAP payload, six bits a character
        bits = "".join(map(str, entries)).ljust(-(-len(entries) // 6) * 6, "0")
        b64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
        return "".join(b64[int(bits[i : i + 6], 2)] for i in range(0, len(bits), 6))

    def entries(rule: str, cells: int) -> list[int]:
        """A rule's own-neighborhood MAP entries: its table at the index whose missing
        cells are dead (Moore 9 cells, hexagonal 7, von Neumann 5)."""
        weights = {9: (256, 128, 64, 32, 16, 8, 4, 2, 1), 7: (256, 128, 32, 16, 8, 2, 1)}
        weights[5] = (128, 32, 16, 8, 2)
        table = compile_rule(rule).table
        out = []
        for i in range(1 << cells):
            index = sum(w for b, w in enumerate(weights[cells]) if i >> (cells - 1 - b) & 1)
            out.append(table[index])
        return out

    life = entries("B3/S23", 9)
    aniso = life.copy()
    aniso[128 | 64] = 1  # Life, plus birth on N and NE alone: one orientation of 2a
    hexagonal = entries("B2/S34H", 7)
    hexagonal[64 | 32] = 0  # B2/S34H without birth on NW and N alone
    vonneumann = entries("B2/S013V", 5)
    vonneumann[16 | 1] = 0  # B2/S013V without birth on N and S alone
    rng = Pcg32(20261121, 0)
    noise = [rng.next_u32() >> 31 for _ in range(512)]
    map_life, map_aniso = "MAP" + payload(life), "MAP" + payload(aniso)
    map_hex, map_vn = "MAP" + payload(hexagonal), "MAP" + payload(vonneumann)
    map_noise = "MAP" + payload(noise)
    snowflakes = "B2ci3ai4c8/S02ae3eijkq4iz5ar6i7e"

    # -- rules: text -> canonical string, neighborhood, table; or an error -------------
    def rules(name: str, valid: list[str], invalid: list[str]) -> None:
        cases: list[dict[str, Any]] = []
        for text in valid:
            rule = compile_rule(text, presets=False)
            cases.append(
                {
                    "input": text,
                    "canonical": rule.canonical,
                    "neighborhood": rule.neighborhood,
                    "table": table_hex(rule.table),
                }
            )
            assert compile_rule(rule.canonical).canonical == rule.canonical, text
        for text in invalid:
            try:
                compile_rule(text, presets=False)
            except ValueError:
                cases.append({"input": text, "error": True})
            else:
                raise AssertionError(f"{text!r} should be an error")
        d = VECTOR_ROOT / "rules" / name
        d.mkdir(parents=True, exist_ok=True)
        meta = {
            "spec_version": RULES_SPEC_VERSION,
            "family": "rules",
            "tier": "bit-exact",
            "cases": cases,
        }
        (d / "params.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {d.relative_to(REPO_ROOT)} ({len(cases)} rules)")

    rules(
        "totalistic",
        [
            "B3/S23",
            "b3/s23",
            " B3 / S23 ",
            "\tB36/S23\r\n",
            "\u00a0B3/S23\u3000",
            "B32/S32",
            "B33/S233",
            "B2/S",
            "B/S23",
            "B/S",
            "B3678/S34678",
            "B1357/S1357",
            "B3/S12345",
            "B35678/S5678",
            "B012345678/S012345678",
            "B0123478/S01234678",
            "B03/S23",
        ],
        ["\u200bB3/S23", "\x1cB3/S23", "B3/S23\x00", "life"],
    )
    rules(
        "isotropic",
        [
            "B3/S2-i34q",
            "B2-a/S12",
            snowflakes,
            "b2cekin/s12",
            "B2CEKIN/S12",
            "B4-eijryz/S",
            "B4acknqtw/S",
            "B4eijryz/S",
            "B2a2c/S",
            "B3a2c/S",
            "B2-a2a/S",
            "B2n2-a/S",
            "B2-cekain/S",
            "B2cekain/S",
            "B1c/S",
            "B1-c/S",
            "B3-cekainyqj/S",
            "B3cekainyq/S",
            "B5-q6-i7c/S8",
            "B3/S2-ak34aikqtwz5inqy",
            "B2c3aj4nrt5i6c78/S1c23enr4aet5-iq67",
            "B1e2cn3acjkr4cny5einqy6ei7c/S01e2-ei3acjkr4-ejr5einqy6-cn7c8",
            "B2-an3acqry4cnw5-cj6cei78/S1c2n3-nqy4acknqtw5-ijkr6ei78",
        ],
        [],
    )
    # Each letter class alone, on each side: the tables pin every class's arrangements.
    singles = [f"B{n}/S" for n in range(9)] + [f"B/S{n}" for n in range(9)]
    for n in range(1, 8):
        for letter in "cekainyqjrtwz":
            try:
                compile_rule(f"B{n}{letter}/S")
            except ValueError:
                continue  # not a class of n
            singles += [f"B{n}{letter}/S", f"B/S{n}{letter}"]
    rules("isotropic-classes", singles, [])
    rules(
        "map",
        [
            map_life,
            map_life + "==",
            "map" + map_life[3:],
            map_life[:-1] + "P",  # the last character's four unused bits set
            map_aniso,
            map_noise,
            " " + map_noise + "== ",
            "MAP" + "A" * 86,
            "MAPg" + "A" * 85,  # entry 0 set: B0
            map_hex,
            map_hex + "==",
            map_hex[:-1] + "B",
            map_vn,
            map_vn + "==",
            "MAP" + payload(noise[:128]),
            "MAP" + payload(noise[:32]),
        ],
        [
            "MAP",
            "MAP" + "A" * 85,
            "MAP" + "A" * 87,
            map_life + "=",
            map_life + "===",
            "MAP" + "A" * 84 + "==",
            map_life[:-1] + "!",
            map_life + "==x",
            "MA P" + map_life[3:],
            map_hex + "H",
            map_vn + "V",
            "MAP=" + map_life[3:],
        ],
    )
    rules(
        "hexagonal",
        ["B2/S34H", "b2/s34h", "B246/S0123456H", "B/SH", "B0/SH", "B66/S43H"],
        ["B7/S2H", "B2/S7H", "B2a/S2H", "B2/S2-cH", "B2/S34 H", "B2/S34HH", "B2/S34HV"],
    )
    rules(
        "von-neumann",
        ["B1/SV", "B2/S013V", "b1/s12v", "B01234/S01234V", "B/SV", "B44/S1V"],
        ["B5/S1V", "B1/S5V", "B1e/S1V", "B1/S1VH", "B1/S1 V"],
    )
    rules(
        "errors",
        [],
        [
            "",
            "   ",
            "garbage",
            "B9/S23",
            "23/3",
            "B3S23",
            "B3/S23/C4",
            "S23/B3",
            "B2x/S",
            "B1a/S",
            "B0c/S",
            "B8c/S",
            "B2-/S",
            "B2--a/S",
            "B-2a/S",
            "B 3/S23",
            "B3/S 23",
            "B3/S2 3",
            "B3/S23 H",
            "B3//S23",
            "B3/S23-",
            "B\u0663/S23",
            "\uff223/S23",
            "B2\u212a/S",
        ],
    )

    # -- grids: every rule class on the dense engine (spec/lifelike.md) -----------------
    grid_cases: list[tuple[str, dict[str, Any]]] = [
        ("isotropic-tlife-64-torus", {"rule": "B3/S2-i34q", "density": 0.35, "seed": 21}),
        (
            "isotropic-minus-64-dead",
            {"rule": "B2-a/S12", "density": 0.3, "seed": 22, "boundary": "dead"},
        ),
        ("isotropic-letters-64-torus", {"rule": snowflakes, "density": 0.4, "seed": 23}),
        ("map-moore-64-torus", {"rule": map_aniso, "density": 0.35, "seed": 24}),
        ("map-hexagonal-64-torus", {"rule": map_hex, "density": 0.35, "seed": 25}),
        (
            "map-vonneumann-64-dead",
            {"rule": map_vn, "density": 0.35, "seed": 26, "boundary": "dead"},
        ),
        ("hexagonal-64-torus", {"rule": "B2/S34H", "density": 0.35, "seed": 27}),
        (
            "vonneumann-64-dead",
            {"rule": "B2/S013V", "density": 0.35, "seed": 28, "boundary": "dead"},
        ),
        ("b0-negative-life-64-torus", {"rule": "B0123478/S01234678", "seed": 29}),
        ("b0-64-dead", {"rule": "B03/S23", "density": 0.35, "seed": 30, "boundary": "dead"}),
    ]
    for name, overrides in grid_cases:
        params = {"width": 64, "height": 64, **overrides}
        write_case(
            "lifelike",
            name,
            build_sim("lifelike", params),
            [0, 1, 10, 100],
            spec_version=RULES_SPEC_VERSION,
        )

    # -- HashLife: every rule class without B0 on the unbounded plane (spec/hashlife.md) -
    root = VECTOR_ROOT / "hashlife"

    def save(d: Path, meta: dict[str, Any]) -> None:
        full = {"spec_version": RULES_SPEC_VERSION, "family": "hashlife", "tier": "bit-exact"}
        full.update(meta)
        (d / "params.json").write_text(
            json.dumps(full, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {d.relative_to(REPO_ROOT)}")

    def state(d: Path, u: HashLife, label: str) -> dict[str, Any]:
        text = u.to_macrocell()
        box = u.bounding_box()
        entry: dict[str, Any] = {
            "generation": str(u.generation),
            "population": str(u.population),
            "bounding_box": None if box is None else [str(v) for v in box],
        }
        if len(text) <= _HASHLIFE_INLINE_BYTES:
            (d / f"{label}.mc").write_text(text, newline="\n")
            entry["state"] = f"{label}.mc"
        else:
            entry["state_sha256"] = hashlib.sha256(text.encode("ascii")).hexdigest()
            entry["state_lines"] = text.count("\n")
        return entry

    def evolve(name: str, rule: str, seed: int, generations: list[int]) -> None:
        d = root / f"evolve-{name}"
        d.mkdir(parents=True, exist_ok=True)
        start = HashLife(rule)
        start.fill_random(-16, -16, 15, 15, density=0.35, seed=seed)
        (d / "input.rle").write_text(start.to_rle(), newline="\n")
        u = HashLife.from_file(d / "input.rle")
        checkpoints = []
        for i, gen in enumerate(generations):
            u.step(gen - u.generation)
            checkpoints.append(state(d, u, f"state-{i}"))
        save(d, {"kind": "evolve", "input": "input.rle", "checkpoints": checkpoints})

    evolve("isotropic-tlife", "B3/S2-i34q", 31, [0, 1, 100, 1000])
    evolve("isotropic-just-friends", "B2-a/S12", 32, [0, 1, 100, 1000])
    evolve("isotropic-snowflakes", snowflakes, 33, [0, 1, 100, 2**40])
    evolve("map-moore", map_aniso, 34, [0, 1, 100, 500])
    evolve("map-hexagonal", map_hex, 35, [0, 1, 100, 10**18])
    evolve("map-vonneumann", map_vn, 36, [0, 1, 100, 10**18])
    evolve("hexagonal", "B2/S34H", 37, [0, 1, 100, 2**64 + 1])
    evolve("vonneumann", "B2/S013V", 38, [0, 1, 100, 2**64 + 1])

    def macrocell(name: str, text: str) -> None:
        d = root / f"macrocell-{name}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "input.mc").write_text(text, newline="\n")
        try:
            u = HashLife.from_macrocell(text)
        except ValueError:
            save(d, {"kind": "macrocell", "input": "input.mc", "error": True})
            return
        meta: dict[str, Any] = {"kind": "macrocell", "input": "input.mc", "rle": "canonical.rle"}
        meta.update(state(d, u, "canonical"))
        (d / "canonical.rle").write_text(u.to_rle(), newline="\n")
        save(d, meta)

    macrocell("isotropic-rule", "[M2] (example 1.0)\n#R b2cekin/s12\n.*$*.*$.**$\n")
    macrocell("map-rule", f"[M2] (example 1.0)\n#R map{map_hex[3:-1]}B==\n**$**$\n")

    def rle(name: str, text: str) -> None:
        d = root / f"rle-{name}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "input.rle").write_text(text, newline="\n")
        u = HashLife.from_rle(text)
        meta: dict[str, Any] = {"kind": "rle", "input": "input.rle", "rle": "canonical.rle"}
        meta.update(state(d, u, "canonical"))
        (d / "canonical.rle").write_text(u.to_rle(), newline="\n")
        save(d, meta)

    # Uppercase B and O are dead and alive in a two-state file; a header naming any
    # Life-like rule makes the file two-state (spec/patterns.md "Dialect detection").
    rle("isotropic-rule-is-two-state", "x = 3, y = 3, rule = B3/S2-i34q\nBOB$BBO$OOO!\n")
    rle("map-rule-is-two-state", f"#CXRLE Pos=-1,-1\nx = 2, y = 2, rule = {map_vn}==\nOO$OB!\n")

    # -- patterns: the same dialect rule for grids, and the encoder's canonical header -----
    def grid_rle(name: str, text: str) -> None:
        d = VECTOR_ROOT / "patterns" / name
        d.mkdir(parents=True, exist_ok=True)
        grid, header_rule = rle_decode(text)
        assert header_rule is not None and grid.max() == 1
        (d / "input.rle").write_text(text, newline="\n")
        buf = io.BytesIO()
        Image.fromarray(grid.astype(np.uint8), mode="L").save(buf, format="PNG")
        (d / "grid.png").write_bytes(buf.getvalue())
        (d / "canonical.rle").write_text(rle_encode(grid, rule=header_rule), newline="\n")
        meta = {
            "spec_version": RULES_SPEC_VERSION,
            "family": "patterns",
            "tier": "bit-exact",
            "kind": "rle",
            "rule": header_rule,
            "input": "input.rle",
            "grid": {"file": "grid.png", "shape": list(grid.shape)},
            "canonical": "canonical.rle",
        }
        text_out = json.dumps(meta, indent=2, sort_keys=True) + "\n"
        (d / "params.json").write_text(text_out, newline="\n")
        print(f"wrote {d.relative_to(REPO_ROOT)}")

    grid_rle("rle-isotropic-uppercase-two-state", "x = 2, y = 2, rule = B2-a/S12\nOB$BO!\n")
    # Decoding keeps the header's spelling; the encoder writes the rule's canonical form
    # (spec/patterns.md "Encoding"): letters to the minus form, and a MAP string without
    # padding and with its unused bits zero.
    grid_rle("rle-rule-written-canonically", "x = 3, y = 3, rule = b2cekin/s12\nbo$2bo$3o!\n")
    grid_rle(
        "rle-map-rule-written-canonically",
        "x = 3, y = 3, rule = mapFgFoF2gXgH5oF4B+AH4A6B==\nbo$2bo$3o!\n",
    )


def main() -> None:
    from gen_planets_vector import (
        write_planets_adjustments,
        write_planets_caldera,
        write_planets_case,
        write_planets_civilization_clock,
        write_planets_climate_case,
        write_planets_crater,
        write_planets_crossings,
        write_planets_demographics,
        write_planets_disaster_settings,
        write_planets_megadrought,
        write_planets_orbits,
        write_planets_population_census,
        write_planets_satellite_coordination,
        write_planets_seed_dispersal,
        write_planets_settlement_migration,
        write_planets_sheltered_prey,
        write_planets_shore_industry,
        write_planets_snowball_climate,
        write_planets_solar_storm,
        write_planets_surface_light,
        write_planets_territory,
        write_planets_tsunami,
        write_planets_wartime_services,
        write_planets_water_delivery,
    )

    write_planets_case(VECTOR_ROOT)
    write_planets_civilization_clock(VECTOR_ROOT)
    write_planets_water_delivery(VECTOR_ROOT)
    write_planets_seed_dispersal(VECTOR_ROOT)
    write_planets_demographics(VECTOR_ROOT)
    write_planets_orbits(VECTOR_ROOT)
    write_planets_satellite_coordination(VECTOR_ROOT)
    write_planets_population_census(VECTOR_ROOT)
    write_planets_climate_case(VECTOR_ROOT)
    write_planets_snowball_climate(VECTOR_ROOT)
    write_planets_crater(VECTOR_ROOT)
    write_planets_caldera(VECTOR_ROOT)
    write_planets_tsunami(VECTOR_ROOT)
    write_planets_megadrought(VECTOR_ROOT)
    write_planets_solar_storm(VECTOR_ROOT)
    write_planets_surface_light(VECTOR_ROOT)
    write_planets_wartime_services(VECTOR_ROOT)
    write_planets_disaster_settings(VECTOR_ROOT)
    write_planets_adjustments(VECTOR_ROOT)
    write_planets_crossings(VECTOR_ROOT)
    write_planets_territory(VECTOR_ROOT)
    write_planets_settlement_migration(VECTOR_ROOT)
    write_planets_sheltered_prey(VECTOR_ROOT)
    write_planets_shore_industry(VECTOR_ROOT)

    # -- lifelike ------------------------------------------------------------------
    pattern, _ = rle_decode(GLIDER_RLE)
    glider = LifeLike("B3/S23", size=(16, 16), init=place(pattern, (16, 16), at=(0, 0)))
    write_case("lifelike", "glider-16-torus", glider, [0, 32, 64])

    lifelike_cases: list[tuple[str, dict[str, Any]]] = [
        ("soup-64-torus", {"rule": "B3/S23", "density": 0.35, "seed": 42}),
        ("soup-64-dead", {"rule": "B3/S23", "density": 0.35, "seed": 7, "boundary": "dead"}),
        ("highlife-64-torus", {"rule": "B36/S23", "density": 0.4, "seed": 11}),
        # `single` and `blob` close the init-coverage hole: until these, only
        # `soup` and `array` were vectored for this family, so the .NET port could
        # ship WITHOUT the spec's `single` strategy and no suite noticed. The
        # replicator is used for `single` so the case exercises real evolution out
        # of one cell rather than a lone cell dying on step 1 under B3/S23.
        ("replicator-single-64", {"rule": "B1357/S1357", "init": "single"}),
        ("blob-64-torus", {"rule": "B3/S23", "init": "blob", "density": 0.35, "seed": 5}),
    ]
    for name, overrides in lifelike_cases:
        params = {"width": 64, "height": 64, **overrides}
        write_case("lifelike", name, build_sim("lifelike", params), [0, 1, 10, 100])

    # -- elementary ----------------------------------------------------------------
    write_case(
        "elementary",
        "rule30-single-128",
        build_sim("elementary", {"rule": 30, "width": 128, "height": 64, "init": "single"}),
        [0, 1, 64, 127],
    )
    write_case(
        "elementary",
        "rule110-soup-128",
        build_sim(
            "elementary",
            {"rule": 110, "width": 128, "height": 64, "init": "soup", "seed": 42},
        ),
        [0, 1, 64, 127],
    )
    write_case(
        "elementary",
        "rule90-dead-128",
        build_sim(
            "elementary",
            {"rule": 90, "width": 128, "height": 64, "init": "single", "boundary": "dead"},
        ),
        [0, 1, 64, 127],
    )

    # -- cyclic --------------------------------------------------------------------
    write_case(
        "cyclic",
        "demons-64",
        build_sim("cyclic", {"states": 14, "width": 64, "height": 64, "seed": 42}),
        [0, 1, 10, 50],
    )
    write_case(
        "cyclic",
        "r2t5-vonneumann-64",
        build_sim(
            "cyclic",
            {
                "states": 6,
                "threshold": 2,
                "reach": 2,
                "neighborhood": "vonneumann",
                "width": 64,
                "height": 64,
                "seed": 9,
            },
        ),
        [0, 1, 10, 50],
    )

    # -- wireworld -----------------------------------------------------------------
    write_case(
        "wireworld",
        "clock-16",
        build_sim("wireworld", {"width": 16, "height": 16, "init": "clock"}),
        [0, 1, 10, 40],
    )
    # Two parallel wires converging on one cell: exercises the 1-or-2-heads rule.
    junction = wireworld_from_text("TH########.\n..........#\nTH########.\n")
    grid = place(junction, (16, 8), at=(1, 2))
    write_case("wireworld", "junction-16", Wireworld(size=(16, 8), init=grid), [0, 1, 5, 20])

    gen_mergelife_decode()

    # -- mergelife -----------------------------------------------------------------
    write_case(
        "mergelife",
        "redworld-48",
        build_sim(
            "mergelife",
            {
                "genome": "e542-5f79-9341-f31e-6c6b-7f08-8773-7068",
                "width": 48,
                "height": 48,
                "seed": 5,
            },
        ),
        [0, 1, 10, 50],
    )

    # -- grayscott -----------------------------------------------------------------
    write_case(
        "grayscott",
        "mitosis-center-64",
        build_sim(
            "grayscott",
            {"feed": 0.0367, "kill": 0.0649, "width": 64, "height": 64, "init": "center"},
        ),
        [0, 1, 100, 500],
    )
    write_case(
        "grayscott",
        "coral-spots-64",
        build_sim(
            "grayscott",
            {"feed": 0.0545, "kill": 0.062, "width": 64, "height": 64, "seed": 3},
        ),
        [0, 1, 100, 500],
    )

    # -- lenia ---------------------------------------------------------------------
    write_case(
        "lenia-classic",
        "blobs-64",
        build_sim("lenia-classic", {"width": 64, "height": 64, "seed": 7}),
        [0, 1, 10, 50],
    )
    write_case(
        "lenia-asymptotic",
        "blobs-64",
        build_sim("lenia-asymptotic", {"width": 64, "height": 64, "seed": 7}),
        [0, 1, 10, 50],
    )
    write_case(
        "lenia-flow",
        "blobs-64",
        build_sim("lenia-flow", {"width": 64, "height": 64, "seed": 7, "init": "blobs"}),
        [0, 1, 10, 50],
    )
    # Flow's real default. Until 2026-08-21 FlowLeniaParams inherited the base
    # class's `blobs`, so the params path (which this generator uses) disagreed
    # with the constructor and the case named "soup-64" was recorded from BLOBS.
    # The default is fixed in lenia/flow.py; the original bytes keep their true
    # name above, and the soup path is vectored here for the first time.
    write_case(
        "lenia-flow",
        "soup-64",
        build_sim("lenia-flow", {"width": 64, "height": 64, "seed": 7}),
        [0, 1, 10, 50],
    )

    # -- boids ---------------------------------------------------------------------
    write_case(
        "boids",
        "flock-64",
        build_sim("boids", {"count": 40, "width": 64, "height": 64, "seed": 3}),
        [0, 1, 10, 50],
    )
    write_case(
        "boids",
        "flock3d-64",
        build_sim(
            "boids",
            {
                "count": 40,
                "dimensions": 3,
                "width": 64,
                "height": 64,
                "depth": 64,
                "seed": 3,
            },
        ),
        [0, 1, 10, 50],
    )

    # -- fractals (one-shot renders: params + viewport + int32 outputs) --------------
    write_fractal_case(
        "mandelbrot",
        "home-64",
        Mandelbrot(max_iter=500),
        {"max_iter": 500, "escape_radius": 1000.0},
        Viewport("-0.5", "0.0", 0.0),
        (64, 64),
    )
    write_fractal_case(
        "mandelbrot",
        "deep-zoom14-48",
        Mandelbrot(max_iter=5000),
        {"max_iter": 5000, "escape_radius": 1000.0},
        Viewport(
            "-0.743643887037158704752191506114774",
            "0.131825904205311970493132056385139",
            14.0,
        ),
        (48, 48),
        orbit_kind="mandelbrot",
    )
    # T0 with a 33-place center, non-square: the float64 projection of the center must
    # be the one correctly rounded double on every platform (the C# port computes it
    # from the digits; double.Parse is only guaranteed on .NET Core), and a 48x32
    # frame pins width-based framing -- every earlier vector was square.
    write_fractal_case(
        "mandelbrot",
        "seahorse-zoom6-48x32",
        Mandelbrot(max_iter=2000),
        {"max_iter": 2000, "escape_radius": 1000.0},
        Viewport(
            "-0.743643887037158704752191506114774",
            "0.131825904205311970493132056385139",
            6.0,
        ),
        (48, 32),
        spec_version="0.3.0",
    )
    # Past zoom ~268.8 the working precision exceeds 1022 fractional bits; the C#
    # fixed point -> float64 conversion threw on any orbit component below ~1e-292,
    # which a center this close to the real axis produces from Z1 on. The frame is
    # the antenna tip c = -2 (orbit 0, -2, 2, 2, ... with the imaginary part growing
    # 4x per step); every pixel matches a 1200-bit direct iteration.
    write_fractal_case(
        "mandelbrot",
        "deep-zoom280-tinyim-32",
        Mandelbrot(max_iter=1000),
        {"max_iter": 1000, "escape_radius": 1000.0},
        Viewport("-2", "1e-295", 280.0),
        (32, 32),
        orbit_kind="mandelbrot",
        spec_version="0.3.0",
    )
    # A 256-place center at F = 915 bits (the digit term; zoom 20 alone would ask for
    # 194). It pins the fixed-point orbit arithmetic the two ports share, which the old
    # floating-point Python orbit fails; its 4,001 samples do not reach the depth where
    # the digit term itself changes a sample -- the zoom-160 orbit digest in both test
    # suites and the working-bits asserts pin that. Every pixel matches a 1200-bit
    # direct iteration.
    write_fractal_case(
        "mandelbrot",
        "deep-zoom20-11dim-32",
        Mandelbrot(max_iter=4000),
        {"max_iter": 4000, "escape_radius": 1000.0},
        Viewport(ELEVEN_DIMENSIONS_RE, ELEVEN_DIMENSIONS_IM, 20.0),
        (32, 32),
        orbit_kind="mandelbrot",
        source='Dinkydau, "11 Dimensions" (Kalles Fraktaler location; center only)',
        spec_version="0.3.0",
    )
    write_fractal_case(
        "julia",
        "classic-64",
        Julia(max_iter=500),
        {"c_re": -0.7269, "c_im": 0.1889, "max_iter": 500, "escape_radius": 1000.0},
        Viewport("0.0", "0.0", 0.0),
        (64, 64),
    )
    # Deep Julia at the rabbit's repelling fixed point beta = (1 + sqrt(1 - 4c)) / 2,
    # which lies on the Julia set: pixels separate from the reference within ~30
    # iterations, pass closer to 0 than to it, and rebase — onto the critical
    # orbit, the case this vector exists to pin. Every pixel matches a 300-bit
    # direct iteration (tests/test_fractal.py).
    write_fractal_case(
        "julia",
        "deep-zoom13-32",
        Julia(c=complex(-0.123, 0.745), max_iter=600),
        {"c_re": -0.123, "c_im": 0.745, "max_iter": 600, "escape_radius": 1000.0},
        Viewport(
            "1.27658194945592591790467276337476",
            "-0.47966605489732779175475867397901",
            13.0,
        ),
        (32, 32),
        orbit_kind="julia",
        spec_version="0.3.0",
    )
    write_fractal_case(
        "burning-ship",
        "home-64",
        BurningShip(max_iter=500),
        {"max_iter": 500, "escape_radius": 1000.0},
        Viewport("-0.5", "-0.5", -0.2),
        (64, 64),
    )
    # The first Burning Ship T1 case: a main-body boundary frame whose pixels rebase and
    # take every diffabs sign case. Every pixel matches a 400-bit direct iteration.
    write_fractal_case(
        "burning-ship",
        "deep-zoom13-32",
        BurningShip(max_iter=1000),
        {"max_iter": 1000, "escape_radius": 1000.0},
        Viewport("0.403269293475576420989278613990", "-0.595275727121703516488710194270", 13.0),
        (32, 32),
        orbit_kind="burning_ship",
        spec_version="0.3.0",
    )

    # -- off-center references (spec/deep-zoom.md "Off-center reference") ------------
    # Each deep frame above again, iterating a reference a fraction of a frame from the
    # center, so every pixel's delta is round64(center - reference) + its offset. They
    # match direct iteration of each pixel's exact coordinate as well as the centered
    # frames do: Julia and the Burning Ship on every pixel, the Seahorse on 2298 of 2304
    # (the centered frame: 2299; the rest are chaotic boundary pixels). Being well
    # conditioned, the Julia and Burning Ship counts equal their centered frames', so
    # test_off_center_reference.py's shared delta table and orbit-selection test (and
    # their C# twins) cover the rounding and orbit choice these two cannot see.
    write_fractal_case(
        "mandelbrot",
        "deep-zoom14-offref-48",
        Mandelbrot(max_iter=5000),
        {"max_iter": 5000, "escape_radius": 1000.0},
        Viewport(
            "-0.743643887037158704752191506114774",
            "0.131825904205311970493132056385139",
            14.0,
            reference_re="-0.743643887037146704752191506114774",  # (+0.3, -0.2) frames
            reference_im="0.131825904205303970493132056385139",
        ),
        (48, 48),
        orbit_kind="mandelbrot",
        spec_version="0.4.0",
    )
    write_fractal_case(
        "julia",
        "deep-zoom13-offref-32",
        Julia(c=complex(-0.123, 0.745), max_iter=600),
        {"c_re": -0.123, "c_im": 0.745, "max_iter": 600, "escape_radius": 1000.0},
        Viewport(
            "1.27658194945592591790467276337476",
            "-0.47966605489732779175475867397901",
            13.0,
            reference_re="1.27658194945578591790467276337476",  # (-0.35, +0.25) frames
            reference_im="-0.47966605489722779175475867397901",
        ),
        (32, 32),
        orbit_kind="julia",
        spec_version="0.4.0",
    )
    write_fractal_case(
        "burning-ship",
        "deep-zoom13-offref-32",
        BurningShip(max_iter=1000),
        {"max_iter": 1000, "escape_radius": 1000.0},
        Viewport(
            "0.403269293475576420989278613990",
            "-0.595275727121703516488710194270",
            13.0,
            reference_re="0.403269293475696420989278613990",  # (+0.3, +0.3) frames
            reference_im="-0.595275727121583516488710194270",
        ),
        (32, 32),
        orbit_kind="burning_ship",
        spec_version="0.4.0",
    )
    write_fractal_case(
        "newton",
        "z3-64",
        Newton(degree=3, max_iter=60),
        {"degree": 3, "max_iter": 60},
        Viewport("0.0", "0.0", -0.1),
        (64, 64),
    )

    # -- status (spec/fractals.md "Interior shortcuts", "Status") ---------------------
    # T0 frames with every way a count is decided: escaped, exhausted, inside the
    # cardioid or the period-2 bulb (Mandelbrot), and an exact float64 cycle. The
    # counts are what they always were; the status output says which were proved.
    write_fractal_case(
        "mandelbrot",
        "status-home-64",
        Mandelbrot(max_iter=500),
        {"max_iter": 500, "escape_radius": 1000.0},
        Viewport("-0.5", "0.0", 0.0),
        (64, 64),
        spec_version="0.6.0",
        status=True,
    )
    write_fractal_case(
        "mandelbrot",
        "status-minibrot-48x32",
        Mandelbrot(max_iter=3000),
        {"max_iter": 3000, "escape_radius": 1000.0},
        Viewport("-1.7549", "0.0", 2.0),
        (48, 32),
        spec_version="0.6.0",
        status=True,
    )
    write_fractal_case(
        "julia",
        "status-rabbit-64",
        Julia(c=complex(-0.123, 0.745), max_iter=1000),
        {"c_re": -0.123, "c_im": 0.745, "max_iter": 1000, "escape_radius": 1000.0},
        Viewport("0.0", "0.0", 0.0),
        (64, 64),
        spec_version="0.6.0",
        status=True,
    )
    # max_iter inside the detection window: which rabbit pixels are proved by iteration 40
    # depends on the exact save schedule (n = 1, 2, 4, ...); a schedule shifted by one,
    # saving at 2^k - 1, every iteration, or only at n = 1 each proves a different set.
    write_fractal_case(
        "julia",
        "status-rabbit-it40-64",
        Julia(c=complex(-0.123, 0.745), max_iter=40),
        {"c_re": -0.123, "c_im": 0.745, "max_iter": 40, "escape_radius": 1000.0},
        Viewport("0.0", "0.0", 0.0),
        (64, 64),
        spec_version="0.6.0",
        status=True,
    )
    write_fractal_case(
        "burning-ship",
        "status-home-64",
        BurningShip(max_iter=1000),
        {"max_iter": 1000, "escape_radius": 1000.0},
        Viewport("-0.5", "-0.5", -0.2),
        (64, 64),
        spec_version="0.6.0",
        status=True,
    )
    write_distance_cases()
    write_bla_cases()

    # -- iteration policy (spec/fractals.md "Iteration policy") -----------------------
    write_policy_cases()

    # -- render (colormap LUTs + frame indexing, spec/render.md) ---------------------
    write_render_cases()
    write_frame_cases()
    write_color_cases()

    # -- evolve (objective stats, GA operators, seeded mini-run, spec/evolve.md) -----
    write_evolve_cases()

    # -- patterns (RLE dialects, transforms, stamp semantics, spec/patterns.md) ------
    write_pattern_cases()

    # -- navigation (exact viewport arithmetic, spec/navigation.md) -------------------
    write_navigation_cases()

    # -- locations (framing conventions and importers, spec/locations.md) ------------
    write_location_cases()

    # -- discovery (box period, Newton's nucleus, atom size, spec/nucleus.md) ---------
    write_nucleus_cases()

    # -- T2: perturbation past 1e290 (spec/deep-zoom.md "T2") -------------------------
    write_floatexp_cases()
    write_t2_step_cases()
    write_t2_cases()
    write_t2_bla_cases()
    write_turns_cases()
    write_detmath_cases()
    write_zoom_cases()

    # -- HashLife: the unbounded universe (spec/hashlife.md, macrocell.md) ------------
    write_hashlife_cases()

    # -- Editing primitives: paste modes, region editing, HashLife's rectangle tools --
    write_editing_cases()

    # -- Pattern files: every format, metadata, timelines (spec/formats.md) -------------
    write_formats_cases()

    # -- Life-like rules: tables, canonical strings, every rule class run (spec/rules.md)
    write_rule_cases()

    # -- Measuring a pattern file, turned rectangles, the reasons rules are refused --------
    write_measure_cases()
    write_turned_rect_cases()
    write_reason_cases()

    # -- A file names its rule, never a preset (spec/formats.md, spec/macrocell.md) -------
    write_preset_rule_cases()

    # -- Snapshots: what they hold, releasing them, a file read into a universe that exists;
    #    a timeline's frames from the reader by content (spec/hashlife.md, spec/formats.md)
    write_snapshot_cases()
    write_universe_timeline_cases()

    # -- Rules with B0 on the unbounded plane (spec/hashlife.md "Rules with B0") ----------
    write_b0_cases()

    # -- Grid topologies: where a point past an edge lands, the halo, the bounded-grid
    #    suffix, grid runs on every topology, bounded RLE files (spec/topology.md)
    write_topology_cases()

    # -- Multi-state HashLife: Wireworld on the unbounded plane (spec/hashlife-multistate.md)
    write_multistate_cases()

    # -- History rules: seven states over any Life-like rule (spec/history.md) ----------------
    write_history_cases()

    # -- Generations: grids, rule texts, RLE's two-letter tags, the unbounded plane ----------
    write_generations_cases()

    # -- Super rules: 26 states over any Life-like rule (spec/super.md) -----------------------
    write_super_cases()

    # -- Larger than Life: grid runs, rule texts, neighborhoods, files (spec/ltl.md) ---------
    write_ltl_cases()

    # -- State palettes, the shade, and windows of grids (spec/render.md) ---------------------
    write_palette_cases()

    # -- Rule tables: rule files run on grids and the plane (spec/ruletable.md) -------------
    write_ruletable_cases()
    write_ruletable_palette_cases()

    # -- Larger than Life's default palettes (spec/render.md "Default palettes") ------------
    write_ltl_palette_cases()

    # -- MCell files: Life, Generations and Larger than Life (spec/formats.md "MCell") ------
    write_mcell_cases()

    # -- State-rule names and their reasons (spec/hashlife-multistate.md "Names") ----------
    write_state_rule_name_cases()

    # -- Live cells and measuring for the multi-state universe (spec/hashlife-multistate.md) -
    write_live_and_measure_cases()

    # -- Macrocell files carrying their rule; converting between the engines ---------------
    write_rule_file_and_convert_cases()

    # -- One text for a carried rule, whichever file carries it (spec/ruletable.md "Files") -
    write_carried_rule_cases()

    print("done")


def write_fractal_case(
    family: str,
    name: str,
    field: Any,
    params: dict[str, Any],
    viewport: Viewport,
    size: tuple[int, int],
    orbit_kind: str | None = None,
    source: str | None = None,
    spec_version: str = SPEC_VERSION,
    status: bool = False,
    distance: bool = False,
    bla: bool = False,
    bla_table: bool = False,
    small_orbits: bool = False,
    bla_table_x: bool = False,
) -> None:
    case_dir = VECTOR_ROOT / family / name
    case_dir.mkdir(parents=True, exist_ok=True)
    outputs: list[dict[str, Any]] = []
    grids = dict(field.outputs(size, viewport))
    if status:  # spec/fractals.md "Status": how each count was decided
        grids["status"] = field.counts_and_status(size, viewport)[1]
    for kind, grid in grids.items():
        file = f"{kind}.i32"
        (case_dir / file).write_bytes(np.ascontiguousarray(grid, dtype="<i4").tobytes())
        outputs.append({"kind": kind, "file": file, "shape": list(grid.shape)})
    if bla:  # spec/deep-zoom.md "BLA": each pixel's skips, which must happen
        applied = field.fields(size, viewport, bla_applications=True).bla_applications
        assert int(applied.sum()) > 0, f"{family}/{name}: BLA never engaged"
        (case_dir / "bla_applications.i32").write_bytes(
            np.ascontiguousarray(applied, dtype="<i4").tobytes()
        )
        outputs.append(
            {
                "kind": "bla_applications",
                "file": "bla_applications.i32",
                "shape": list(applied.shape),
            }
        )
    if bla_table_x:  # the T2 table, bit for bit: coefficients and floatexp radii
        from heaton_life.fractal.bla import build_table_t2, frame_dc_bound_exponent, table_words_x
        from heaton_life.fractal.engine import pixel_deltas_x

        orbit_x = reference_orbit_x(
            "mandelbrot", *viewport.orbit_center, viewport.zoom_log10, params["max_iter"]
        )
        samples = orbit_x.samples[: params["max_iter"] + 1]
        small = np.zeros(samples.size, dtype=bool)
        small[orbit_x.small.index[orbit_x.small.index < samples.size]] = True
        deltas = pixel_deltas_x(size, viewport)
        k = frame_dc_bound_exponent(deltas.rm, deltas.re, deltas.im, deltas.ie)
        table_x = build_table_t2(samples, small, params["escape_radius"], k)
        words = np.where(
            np.isnan(table_words_x(table_x)), np.nan, table_words_x(table_x)
        )  # one NaN
        (case_dir / "bla_table_x.f64").write_bytes(
            np.ascontiguousarray(words, dtype="<f8").tobytes()
        )
        outputs.append(
            {
                "kind": "bla_table_x",
                "file": "bla_table_x.f64",
                "shape": [int(words.size)],
                "entries": [int(level.rm.size) for level in table_x.levels],
            }
        )
    if bla_table:  # the table itself, bit for bit, from this case's orbit and frame
        from heaton_life.fractal.bla import build_table, frame_dc_bound, table_words
        from heaton_life.fractal.engine import pixel_deltas

        orbit = reference_orbit(
            "mandelbrot", *viewport.orbit_center, viewport.zoom_log10, params["max_iter"]
        )
        table = build_table(
            orbit, params["escape_radius"], frame_dc_bound(pixel_deltas(size, viewport))
        )
        words = table_words(table)
        words = np.where(np.isnan(words), np.nan, words)  # one canonical NaN
        (case_dir / "bla_table.f64").write_bytes(np.ascontiguousarray(words, dtype="<f8").tobytes())
        outputs.append(
            {
                "kind": "bla_table",
                "file": "bla_table.f64",
                "shape": [int(words.size)],
                "entries": [int(level.r.size) for level in table.levels],
            }
        )
    if distance:  # spec/fractals.md "Distance estimate": relative epsilon
        fields = field.fields(size, viewport, distance=True)
        assert np.array_equal(fields.counts, grids["iterations"]), "the distance loop's counts"
        de = fields.distance
        (case_dir / "distance.f64").write_bytes(np.ascontiguousarray(de, dtype="<f8").tobytes())
        outputs.append(
            {
                "kind": "distance",
                "file": "distance.f64",
                "shape": list(de.shape),
                "relative_epsilon": 1e-12,
            }
        )
    meta: dict[str, Any] = {
        "spec_version": spec_version,
        "family": family,
        "tier": "bit-exact",
        "params": params,
        "viewport": viewport.to_dict(),
        "size": list(size),
        "outputs": outputs,
    }
    if source is not None:
        meta["source"] = source  # attribution for a third-party location
    if params.get("bla") and viewport.zoom_log10 > 290.0:
        # BLA at T2: the frame's dc bound 2^k (null: every delta zero), which no output can
        # show past zoom ~300 (spec/deep-zoom.md "BLA at T2").
        from heaton_life.fractal.bla import frame_dc_bound_exponent
        from heaton_life.fractal.engine import pixel_deltas_x

        deltas = pixel_deltas_x(size, viewport)
        meta["dc_bound_exponent"] = frame_dc_bound_exponent(
            deltas.rm, deltas.re, deltas.im, deltas.ie
        )
    if small_orbits:  # T2 (spec/deep-zoom.md "T2"): the orbits' length and small samples
        c_re = params.get("c_re", 0.0)
        c_im = params.get("c_im", 0.0)
        kind = "julia" if family == "julia" else "mandelbrot"
        pins = [("reference_small", viewport.orbit_center)]
        if family == "julia":
            pins.append(("critical_small", ("0", "0")))
        for key, (re_text, im_text) in pins:
            orbit_x = reference_orbit_x(
                kind,
                re_text,
                im_text,
                orbit_zoom(kind, viewport.zoom_log10),
                params["max_iter"],
                c_re=c_re,
                c_im=c_im,
            )
            small = orbit_x.small
            samples = np.ascontiguousarray(orbit_x.samples, dtype="<c16").tobytes()
            meta[key] = {
                "length": len(orbit_x.samples),
                "sha256": hashlib.sha256(samples).hexdigest(),
                "rows": [
                    [int(i), _bits(float(rm)), int(re), _bits(float(im)), int(ie)]
                    for i, rm, re, im, ie in zip(
                        small.index, small.re_m, small.re_e, small.im_m, small.im_e, strict=True
                    )
                ],
            }
    if orbit_kind is not None:
        c_re = params.get("c_re", 0.0)
        c_im = params.get("c_im", 0.0)
        orbit = reference_orbit(
            orbit_kind,
            *viewport.orbit_center,
            orbit_zoom(orbit_kind, viewport.zoom_log10),
            params["max_iter"],
            c_re=c_re,
            c_im=c_im,
        )
        (case_dir / "orbit.c128").write_bytes(np.ascontiguousarray(orbit, dtype="<c16").tobytes())
        meta["reference_orbit"] = {"file": "orbit.c128", "length": len(orbit)}
        if orbit_kind == "julia":
            # A Julia reference starts at the center; rebased pixels restart on the
            # critical orbit (z0 = 0, same c), which the vector pins too so a port
            # with no bignum stack can replay the case (spec/deep-zoom.md "Rebasing").
            critical = reference_orbit(
                "julia",
                "0",
                "0",
                orbit_zoom("julia", viewport.zoom_log10),
                params["max_iter"],
                c_re=c_re,
                c_im=c_im,
            )
            (case_dir / "critical.c128").write_bytes(
                np.ascontiguousarray(critical, dtype="<c16").tobytes()
            )
            meta["critical_orbit"] = {"file": "critical.c128", "length": len(critical)}
    (case_dir / "params.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n", newline="\n"
    )
    print(f"wrote {case_dir.relative_to(REPO_ROOT)}")


def write_distance_cases() -> None:
    """Distance estimate (spec/fractals.md, 0.7.0): counts bit-exact, DE relative 1e-12."""
    seahorse = (
        "-0.743643887037158704752191506114774",
        "0.131825904205311970493132056385139",
    )
    rabbit = {"c_re": -0.123, "c_im": 0.745}
    write_fractal_case(
        "mandelbrot",
        "distance-home-64",
        Mandelbrot(max_iter=500),
        {"max_iter": 500, "escape_radius": 1000.0},
        Viewport("-0.5", "0.0", 0.0),
        (64, 64),
        spec_version="0.7.0",
        status=True,
        distance=True,
    )
    write_fractal_case(
        "mandelbrot",
        "distance-seahorse-zoom6-48x32",
        Mandelbrot(max_iter=2000),
        {"max_iter": 2000, "escape_radius": 1000.0},
        Viewport(*seahorse, 6.0),
        (48, 32),
        spec_version="0.7.0",
        distance=True,
    )
    write_fractal_case(
        "julia",
        "distance-rabbit-64",
        Julia(c=complex(-0.123, 0.745), max_iter=1000),
        {**rabbit, "max_iter": 1000, "escape_radius": 1000.0},
        Viewport("0.0", "0.0", 0.0),
        (64, 64),
        spec_version="0.7.0",
        distance=True,
    )
    # c outside the Mandelbrot set: every pixel escapes, and on an odd frame the center
    # pixel is z0 = 0 exactly, a critical point whose derivative stays 0 -- DE = +inf.
    write_fractal_case(
        "julia",
        "distance-dust-65",
        Julia(c=complex(0.3, 0.0), max_iter=200),
        {"c_re": 0.3, "c_im": 0.0, "max_iter": 200, "escape_radius": 1000.0},
        Viewport("0.0", "0.0", 0.0),
        (65, 65),
        spec_version="0.7.0",
        distance=True,
    )
    write_fractal_case(
        "mandelbrot",
        "distance-deep-zoom14-48",
        Mandelbrot(max_iter=5000),
        {"max_iter": 5000, "escape_radius": 1000.0},
        Viewport(*seahorse, 14.0),
        (48, 48),
        orbit_kind="mandelbrot",
        spec_version="0.7.0",
        distance=True,
    )
    write_fractal_case(
        "mandelbrot",
        "distance-offref-48",
        Mandelbrot(max_iter=5000),
        {"max_iter": 5000, "escape_radius": 1000.0},
        Viewport(
            *seahorse,
            14.0,
            reference_re="-0.743643887037146704752191506114774",
            reference_im="0.131825904205303970493132056385139",
        ),
        (48, 48),
        orbit_kind="mandelbrot",
        spec_version="0.7.0",
        distance=True,
    )
    # Rebased pixels: the derivative rides through every rebase onto the critical orbit.
    write_fractal_case(
        "julia",
        "distance-deep-zoom13-32",
        Julia(c=complex(-0.123, 0.745), max_iter=600),
        {**rabbit, "max_iter": 600, "escape_radius": 1000.0},
        Viewport(
            "1.27658194945592591790467276337476",
            "-0.47966605489732779175475867397901",
            13.0,
        ),
        (32, 32),
        orbit_kind="julia",
        spec_version="0.7.0",
        distance=True,
    )
    # The reference on Julia's critical point (Z0 = 0): the first pre-square z is
    # fl(Z0 + delta0) = delta0 itself -- dropping delta0 would leave d = 0 for good.
    write_fractal_case(
        "julia",
        "distance-critical-zoom13-32",
        Julia(c=complex(0.0, 1.0), max_iter=600),
        {"c_re": 0.0, "c_im": 1.0, "max_iter": 600, "escape_radius": 1000.0},
        Viewport("0.0", "0.0", 13.0),
        (32, 32),
        orbit_kind="julia",
        spec_version="0.7.0",
        distance=True,
    )
    # Far from the set at depth: |d| ends near 1.4e-163, where plain squares flush to 0
    # and would read DE = +inf (a false critical point); the scaled magnitude reads 2.25e167.
    write_fractal_case(
        "mandelbrot",
        "distance-far-zoom170-16",
        Mandelbrot(max_iter=2000),
        {"max_iter": 2000, "escape_radius": 1000.0},
        Viewport("-0.75", "0.1", 170.0),
        (16, 16),
        orbit_kind="mandelbrot",
        spec_version="0.7.0",
        distance=True,
    )
    write_fractal_case(
        "julia",
        "distance-far-zoom200-16",
        Julia(c=complex(0.3, 0.0), max_iter=2000),
        {"c_re": 0.3, "c_im": 0.0, "max_iter": 2000, "escape_radius": 1000.0},
        Viewport("0.001", "0.0", 200.0),
        (16, 16),
        orbit_kind="julia",
        spec_version="0.7.0",
        distance=True,
    )


# A period-24 nucleus on the real axis (|Z_24| < 4e-112).
NUCLEUS_P24 = ("-1.999969992922335067120936262876770995801628743210648088242038", "0")
# A period-16 nucleus (the reference passes within 5e-120 of 0 at Z_16, Z_32, ...).
NUCLEUS_P16 = (
    "-0.15290632811969396953419706326289366549612424542171",
    "1.03966209947138144375000734681034193201188490626331",
)
NUCLEUS_P1959 = (
    (
        "-0.74179270142920012328415486246133486546597975955966921338142290897793331586511"
        "46245001356794980988932282797"
    ),
    (
        "0.123977941724695971711689620339223320892796574416415373390553636985046660821372"
        "5129489699597506805010116194"
    ),
)


def _shifted(center: tuple[str, str], zoom: float, fx: float, fy: float) -> tuple[str, str]:
    """The center moved (fx, fy) frame widths, exactly in decimal (4 x 10^-zoom wide)."""
    import decimal

    with decimal.localcontext() as ctx:
        ctx.prec = 120
        span = decimal.Decimal(4) * decimal.Decimal(10) ** decimal.Decimal(repr(-zoom))
        return (
            str(decimal.Decimal(center[0]) + span * decimal.Decimal(repr(fx))),
            str(decimal.Decimal(center[1]) + span * decimal.Decimal(repr(fy))),
        )


def write_bla_cases() -> None:
    """BLA (spec/deep-zoom.md "BLA"): counts and per-pixel skips, bit-exact. Written at
    0.11.0, when the coefficients moved to double-double (0.8.0 computed them in float64)."""

    def case(
        name: str, max_iter: int, viewport: Viewport, size: tuple[int, int], **kw: Any
    ) -> None:
        write_fractal_case(
            "mandelbrot",
            name,
            Mandelbrot(max_iter=max_iter, bla=True),
            {"max_iter": max_iter, "escape_radius": 1000.0, "bla": True},
            viewport,
            size,
            orbit_kind="mandelbrot",
            spec_version="0.11.0",
            bla=True,
            **kw,
        )

    eleven = (ELEVEN_DIMENSIONS_RE, ELEVEN_DIMENSIONS_IM)
    # Multi-level skips on a non-escaping reference: 10 levels, 39 skips on some pixels.
    case("bla-11dim-zoom30-32", 8000, Viewport(*eleven, 30.0), (32, 32))
    # The same with an off-center reference: the dc bound includes the offset.
    case(
        "bla-11dim-offref-zoom30-24",
        8000,
        Viewport(*eleven, 30.0).with_reference(*_shifted(eleven, 30.0, 0.2, -0.1)),
        (24, 24),
        bla_table=True,
    )
    # A reference that escapes, pixels that rebase between skips (the oracle frame).
    case(
        "bla-p1959-zoom30-16",
        20000,
        Viewport(*_shifted(NUCLEUS_P1959, 30.0, 0.7, 0.0), 30.0),
        (16, 16),
        bla_table=True,
    )
    # Deltas near 1e-295: the dc bound and |dz| far below 1e-154, exponent-scaled.
    case("bla-tinyim-zoom280-32", 1000, Viewport("-2", "1e-295", 280.0), (32, 32))
    # The distance estimate through skips: d' = A d + B ps.
    case("bla-far-zoom170-16", 2000, Viewport("-0.75", "0.1", 170.0), (16, 16), distance=True)
    # Skips that land on a rebase: the reference passes near 0 at every multiple of 16.
    case(
        "bla-landing-rebase-12",
        3000,
        Viewport(*_shifted(NUCLEUS_P16, 25.0, 0.3, 0.1), 25.0),
        (12, 12),
    )
    # Skips that land on an escape: the reference escapes at Z_32, a multiple of the stride.
    case("bla-landing-escape-8", 2000, Viewport("-0.75", "0.10999", 30.0), (8, 8))
    # Skips cut short by max_iter: after rebases n > m, and near 2003 the longest live span
    # would overrun it (0.37 pixel off a period-24 nucleus).
    case(
        "bla-blocked-8",
        2003,
        Viewport(*_shifted(NUCLEUS_P24, 30.0, 0.37 / 8, 0.0), 30.0),
        (8, 8),
    )


def _bits(value: float) -> str:
    """A double as its IEEE-754 bit pattern, "0x" and 16 hex digits."""
    return f"0x{struct.unpack('<Q', struct.pack('<d', value))[0]:016X}"


def write_color_cases() -> None:
    """Fractal color (spec/fractal-color.md) and the phase lookup (spec/render.md), 0.7.0:
    explicit inputs -- real fields computed here -- and bit-exact outputs."""
    import io

    from PIL import Image

    from heaton_life.fractal.coloring import (
        PhaseParams,
        ShadeParams,
        apply_stretch,
        color_scale,
        depth_phase,
        measure_frequency,
        measure_stretch,
        shade_distance,
    )
    from heaton_life.render import apply_phase, get_colormap, list_cyclic_colormaps

    version = "0.7.0"

    def png_bytes(rgb: np.ndarray) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(np.ascontiguousarray(rgb), mode="RGB").save(buf, format="PNG")
        return buf.getvalue()

    def f64(case_dir: Path, name: str, array: np.ndarray) -> dict[str, Any]:
        (case_dir / name).write_bytes(np.ascontiguousarray(array, dtype="<f8").tobytes())
        return {"file": name, "shape": list(array.shape)}

    def i32(case_dir: Path, name: str, array: np.ndarray) -> dict[str, Any]:
        (case_dir / name).write_bytes(np.ascontiguousarray(array, dtype="<i4").tobytes())
        return {"file": name, "shape": list(array.shape)}

    def png(case_dir: Path, name: str, rgb: np.ndarray) -> dict[str, Any]:
        (case_dir / name).write_bytes(png_bytes(rgb))
        return {"file": name, "shape": list(rgb.shape)}

    def start(name: str) -> Path:
        case_dir = VECTOR_ROOT / "render" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        return case_dir

    def finish(case_dir: Path, meta: dict[str, Any]) -> None:
        meta = {"spec_version": version, "family": "render", "tier": "bit-exact", **meta}
        (case_dir / "params.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {case_dir.relative_to(REPO_ROOT)}")

    for name in list_cyclic_colormaps():
        case_dir = start(f"lut-{name}")
        (case_dir / "lut.png").write_bytes(png_bytes(get_colormap(name).reshape(1, 256, 3)))
        finish(
            case_dir,
            {"kind": "lut", "cmap": name, "output": {"file": "lut.png", "shape": [256, 3]}},
        )

    seahorse = ("-0.743643887037158704752191506114774", "0.131825904205311970493132056385139")
    home = Mandelbrot(max_iter=500).fields(
        (64, 64), Viewport("-0.5", "0.0", 0.0), smooth=True, distance=True
    )
    sea = Mandelbrot(max_iter=1600).fields(
        (96, 64), Viewport(*seahorse, 4.0), smooth=True, distance=True
    )
    deep = Mandelbrot(max_iter=3000).fields(
        (64, 48), Viewport(*seahorse, 7.0), smooth=True, distance=True
    )
    rabbit = Julia(c=complex(-0.123, 0.745), max_iter=1000).fields(
        (64, 64), Viewport("0.0", "0.0", 0.0), smooth=True, distance=True
    )
    assert home.smooth is not None and sea.smooth is not None and deep.smooth is not None
    assert rabbit.smooth is not None and home.distance is not None and sea.distance is not None

    # -- stretch: measured, applied from another frame (frozen), nothing escaped ------
    measured = measure_stretch(home.smooth)
    assert measured is not None
    for name, mu, given in [
        ("stretch-home", home.smooth, None),
        ("stretch-frozen", sea.smooth, measured),
        ("stretch-interior", np.zeros((8, 8)), None),
    ]:
        case_dir = start(name)
        meta: dict[str, Any] = {"kind": "stretch", "input": f64(case_dir, "mu.f64", mu)}
        if given is None:
            got = measure_stretch(mu)
            meta["measured"] = None if got is None else {"lo": _bits(got.lo), "hi": _bits(got.hi)}
            render = np.zeros(mu.shape) if got is None else apply_stretch(mu, got)
        else:
            meta["stretch"] = {"lo": _bits(given.lo), "hi": _bits(given.hi)}
            render = apply_stretch(mu, given)
        meta["output"] = f64(case_dir, "render.f64", render)
        finish(case_dir, meta)

    # -- depth phase -------------------------------------------------------------------
    flow = PhaseParams(
        cycles_per_iteration=0.02, cycles_per_octave=0.25, phase_offset=0.3, anchor=37.0
    )
    phases = {
        "phase-home": (home.smooth, 0.0, PhaseParams()),
        "phase-flow": (sea.smooth, 4.0, flow),
    }
    for name, (mu, zoom, params) in phases.items():
        case_dir = start(name)
        finish(
            case_dir,
            {
                "kind": "phase",
                "input": f64(case_dir, "mu.f64", mu),
                "zoom_log10": _bits(zoom),
                "phase": {k: _bits(v) for k, v in dataclasses.asdict(params).items()},
                "output": f64(case_dir, "t.f64", depth_phase(mu, zoom, params)),
            },
        )

    # -- frequency: capped, uncapped (a large maximum), too few steps ------------------
    sparse_counts = np.full((6, 6), -1, dtype=np.int32)
    sparse_counts[:, 0] = 5
    sparse_mu = np.where(sparse_counts > 0, 5.5, 0.0)

    def ramp(height: int, width: int) -> tuple[np.ndarray, np.ndarray]:
        counts = np.arange(1, height * width + 1, dtype=np.int32).reshape(height, width)
        return counts, 5.0 + 0.01 * np.arange(height * width, dtype=np.float64).reshape(
            height, width
        )

    # Exactly 64 steps, a median step under 1 (the clamp), an even count of positive
    # counts whose middle two differ (the upper median); and 63 steps (none).
    ramp64, ramp63 = ramp(2, 22), ramp(1, 64)
    frequencies = [
        ("frequency-home", home.counts, home.smooth, 0.03, 0.01),
        ("frequency-deep", deep.counts, deep.smooth, 0.03, 1.0),
        ("frequency-sparse", sparse_counts, sparse_mu, 0.03, 0.01),
        ("frequency-ramp-64", *ramp64, 0.03, 100.0),
        ("frequency-ramp-63", *ramp63, 0.03, 100.0),
    ]
    for name, counts, mu, target, cap in frequencies:
        case_dir = start(name)
        fit = measure_frequency(
            counts, mu, target_cycles_per_step=target, max_cycles_per_iteration=cap
        )
        finish(
            case_dir,
            {
                "kind": "frequency",
                "counts": i32(case_dir, "counts.i32", counts),
                "input": f64(case_dir, "mu.f64", mu),
                "target_cycles_per_step": _bits(target),
                "max_cycles_per_iteration": _bits(cap),
                "expected": None
                if fit is None
                else {
                    "cycles_per_iteration": _bits(fit.cycles_per_iteration),
                    "anchor": _bits(fit.anchor),
                },
            },
        )

    # -- the phase lookup: palettes, wraps, antialias, dither, interior, edge values ---
    edge = np.array(
        [
            np.nan,
            np.inf,
            -np.inf,
            1e300,
            -1e300,
            2.0**45,
            -(2.0**45),
            0.0,
            -0.0,
            1.0,
            -1.0,
            0.5 / 256,
            1.5 / 256,
            255.5 / 256,
            -0.3,
            1e-300,
            -1e-300,
            0.999999999999,
            3.25,
            -7.75,
            511.5 / 510,
            254.5 / 510,
            255.5 / 510,
            12345.678,
        ]
    ).reshape(4, 6)
    plain = np.concatenate([edge, (-4.0 + (np.arange(48) + 0.5) / 48.0).reshape(8, 6)])
    edge = np.tile(edge, (2, 2))
    t_home = depth_phase(home.smooth, 0.0, PhaseParams(cycles_per_iteration=0.05))
    t_sea = depth_phase(sea.smooth, 4.0, flow)
    t_rabbit = depth_phase(rabbit.smooth, 0.0, PhaseParams(cycles_per_iteration=0.03))
    lookups: list[tuple[str, np.ndarray, str, dict[str, Any]]] = [
        ("phase-apply-deep", t_home, "deep", {}),
        (
            "phase-apply-mirror-fire",
            t_sea,
            "fire",
            {"wrap": "mirror", "antialias": False, "dither": 0.0},
        ),
        (
            "phase-apply-classic-frame7",
            t_rabbit,
            "classic",
            {"interior": (20, 30, 40), "dither": 0.5, "frame_index": 7},
        ),
        ("phase-apply-edges-cyclic", edge, "glacier", {"frame_index": 4294967295}),
        ("phase-apply-edges-mirror", edge, "embers", {"wrap": "mirror", "dither": 2.0}),
        # The edge values straight through the lookup (no antialias to blend them to the
        # mean), with a fractional negative ramp: floor, not truncation, and the mod.
        ("phase-apply-plain-cyclic", plain, "glacier", {"antialias": False, "dither": 0.0}),
        (
            "phase-apply-plain-mirror",
            plain,
            "embers",
            {"wrap": "mirror", "antialias": False, "dither": 0.0},
        ),
        # A ramp whose rows each span 7/12 cycle: only a lookup that wraps its
        # neighbors across rows would antialias it.
        ("phase-apply-row-seam", np.tile(np.arange(8) / 12.0, (4, 1)), "deep", {}),
        # Every pixel halfway between two entries: the half-even rounding.
        (
            "phase-apply-halfway",
            ((np.arange(256) + 0.5) / 256.0).reshape(16, 16),
            "deep",
            {"antialias": False, "dither": 0.0},
        ),
    ]
    for name, t, cmap, options in lookups:
        case_dir = start(name)
        style = {
            "wrap": "cyclic",
            "interior": (0, 0, 0),
            "antialias": True,
            "dither": 1.0,
            "frame_index": 0,
            **options,
        }
        rgb = apply_phase(t, cmap, **style)
        finish(
            case_dir,
            {
                "kind": "phase-apply",
                "cmap": cmap,
                "wrap": style["wrap"],
                "interior": list(style["interior"]),
                "antialias": style["antialias"],
                "dither": _bits(style["dither"]),
                "frame_index": style["frame_index"],
                "input": f64(case_dir, "t.f64", t),
                "output": png(case_dir, "rgb.png", rgb),
            },
        )

    # -- distance shading ----------------------------------------------------------------
    edge_de = np.array([np.nan, 0.0, np.inf, 1e-300, 0.1, 0.25, 0.5, 1.0, 2.0, 1e300, 0.37, 0.0])
    edge_de = np.tile(edge_de, 20).reshape(12, 20)
    edge_de[5:8, 6:14] = 0.05  # a dense patch: nothing in reach clears a stroke width
    edge_rgb = (np.arange(12 * 20 * 3, dtype=np.int64) * 37 % 256).astype(np.uint8)
    halfway_de = np.full((8, 10), 1000.0)
    halfway_de[3:6, 3:7] = 0.0
    halfway_de[0, :3] = np.nan
    halfway_rgb = (np.arange(8 * 10 * 3, dtype=np.int64) * 2 + 1).astype(np.uint8).reshape(8, 10, 3)
    halfway_width = 1.6 / color_scale(10, 8)  # 1.6 pixels on this small frame
    shades = [
        ("shade-home", apply_phase(t_home, "deep"), home.distance, ShadeParams()),
        (
            "shade-seahorse-params",
            apply_phase(t_sea, "fire", wrap="mirror"),
            sea.distance,
            ShadeParams(width=3.0, strength=0.5, dense_release=0.25),
        ),
        ("shade-edges", edge_rgb.reshape(12, 20, 3), edge_de, ShadeParams()),
        # strength 0.75: g = sqrt(0.25) = 0.5 exactly, so odd bytes land on ties.
        ("shade-halfway", halfway_rgb, halfway_de, ShadeParams(width=halfway_width, strength=0.75)),
    ]
    for name, rgb, de, params in shades:
        case_dir = start(name)
        finish(
            case_dir,
            {
                "kind": "shade",
                "rgb": png(case_dir, "input.png", rgb),
                "input": f64(case_dir, "distance.f64", de),
                "shade": {k: _bits(v) for k, v in dataclasses.asdict(params).items()},
                "output": png(case_dir, "rgb.png", shade_distance(rgb, de, params)),
            },
        )


def write_render_cases() -> None:
    """Colormap conformance: every LUT byte-for-byte, plus float-frame indexing."""
    import io

    from PIL import Image

    from heaton_life.render import apply_colormap, get_colormap, list_colormaps

    def png_bytes(rgb: np.ndarray) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(rgb, mode="RGB").save(buf, format="PNG")
        return buf.getvalue()

    for name in list_colormaps():
        case_dir = VECTOR_ROOT / "render" / f"lut-{name}"
        case_dir.mkdir(parents=True, exist_ok=True)
        lut = get_colormap(name)
        (case_dir / "lut.png").write_bytes(png_bytes(lut.reshape(1, 256, 3)))
        meta: dict[str, Any] = {
            "spec_version": SPEC_VERSION,
            "family": "render",
            "tier": "bit-exact",
            "kind": "lut",
            "cmap": name,
            "output": {"file": "lut.png", "shape": [256, 3]},
        }
        (case_dir / "params.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {case_dir.relative_to(REPO_ROOT)}")

    apply_cases = [
        # (name, cmap, height, width, denominator): frame[i] = i / denom, row-major.
        ("apply-ramp-fire", "fire", 16, 16, 255.0),
        # i/512 lands exact .5 index products: pins half-even rounding cross-language.
        ("apply-half-rainbow", "rainbow", 16, 32, 512.0),
    ]
    for case_name, cmap, height, width, denom in apply_cases:
        case_dir = VECTOR_ROOT / "render" / case_name
        case_dir.mkdir(parents=True, exist_ok=True)
        frame = (np.arange(height * width, dtype=np.float64) / denom).reshape(height, width)
        (case_dir / "frame.f64").write_bytes(np.ascontiguousarray(frame, dtype="<f8").tobytes())
        (case_dir / "rgb.png").write_bytes(png_bytes(apply_colormap(frame, cmap)))
        meta = {
            "spec_version": SPEC_VERSION,
            "family": "render",
            "tier": "bit-exact",
            "kind": "apply",
            "cmap": cmap,
            "input": {"file": "frame.f64", "shape": [height, width]},
            "output": {"file": "rgb.png", "shape": [height, width, 3]},
        }
        (case_dir / "params.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {case_dir.relative_to(REPO_ROOT)}")


def write_frame_cases() -> None:
    """Frame conformance (spec/render.md): explicit input state -> expected frame,
    plus ε-tier fractal renders rebuilt from params + viewport."""
    import io

    from PIL import Image

    from heaton_life.boids import Boids
    from heaton_life.ca import Cyclic, LifeLike
    from heaton_life.rd import GrayScott

    def gray_png(arr: np.ndarray) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(arr.astype(np.uint8), mode="L").save(buf, format="PNG")
        return buf.getvalue()

    def write_meta(case_dir: Path, meta: dict[str, Any]) -> None:
        (case_dir / "params.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {case_dir.relative_to(REPO_ROOT)}")

    def frame_case(
        name: str,
        sim_family: str,
        params: dict[str, Any],
        sim: Any,
        float_frame: bool,
    ) -> None:
        case_dir = VECTOR_ROOT / "render" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        state = np.asarray(sim.state)
        frame = np.asarray(sim.frame())
        meta: dict[str, Any] = {
            "spec_version": SPEC_VERSION,
            "family": "render",
            "tier": "bit-exact",
            "kind": "frame",
            "sim_family": sim_family,
            "params": params,
        }
        input_bytes = CODECS[sim_family].encode(state)
        ext = CODECS[sim_family].ext
        (case_dir / f"state.{ext}").write_bytes(input_bytes)
        meta["input"] = {"file": f"state.{ext}"}
        if ext == "f64":
            meta["input"]["shape"] = list(state.shape)
        if float_frame:
            (case_dir / "frame.f64").write_bytes(np.ascontiguousarray(frame, dtype="<f8").tobytes())
            meta["output"] = {"file": "frame.f64", "shape": list(frame.shape)}
        else:
            (case_dir / "frame.png").write_bytes(gray_png(frame))
            meta["output"] = {"file": "frame.png", "shape": list(frame.shape)}
        write_meta(case_dir, meta)

    lifelike = LifeLike("B3/S23", size=(32, 32), seed=3)
    lifelike.step(5)
    frame_case(
        "frame-lifelike",
        "lifelike",
        {"rule": "B3/S23", "width": 32, "height": 32, "boundary": "torus"},
        lifelike,
        float_frame=False,
    )

    cyclic = Cyclic(14, size=(32, 32), seed=42)
    cyclic.step(3)
    frame_case(
        "frame-cyclic",
        "cyclic",
        {
            "states": 14,
            "threshold": 1,
            "reach": 1,
            "neighborhood": "moore",
            "width": 32,
            "height": 32,
        },
        cyclic,
        float_frame=False,
    )

    wireworld = build_sim("wireworld", {"width": 16, "height": 16, "init": "clock"})
    wireworld.step(7)
    frame_case(
        "frame-wireworld",
        "wireworld",
        {"width": 16, "height": 16, "boundary": "dead"},
        wireworld,
        float_frame=False,
    )

    grayscott = GrayScott(size=(48, 48), feed=0.0367, kill=0.0649, init="center")
    grayscott.step(150)
    frame_case(
        "frame-grayscott",
        "grayscott",
        {
            "du": 0.16,
            "dv": 0.08,
            "feed": 0.0367,
            "kill": 0.0649,
            "dt": 1.0,
            "width": 48,
            "height": 48,
        },
        grayscott,
        float_frame=True,
    )

    # Handcrafted boid positions: corners, wrap edges, and an overlapping pair
    # that exercises accumulation + the clip.
    boid_state = np.array(
        [
            [0.0, 0.0, 1.0, 0.0],
            [15.9, 11.2, -1.0, 0.5],
            [7.5, 6.25, 0.0, 1.0],
            [8.2, 6.9, 0.5, -0.5],
            [0.4, 11.9, 2.0, 2.0],
        ],
        dtype=np.float64,
    )
    boids = Boids(5, size=(16, 12), init=boid_state)
    frame_case(
        "frame-boids",
        "boids",
        {
            "count": 5,
            "width": 16,
            "height": 12,
            "perception": 12.0,
            "separation_radius": 6.0,
            "w_separation": 1.5,
            "w_alignment": 1.0,
            "w_cohesion": 1.0,
            "max_speed": 3.0,
            "min_speed": 1.0,
            "max_force": 0.08,
            "boundary": "wrap",
        },
        boids,
        float_frame=True,
    )

    # 3D projection: handcrafted z values spanning the depth cue (z=0 full
    # brightness → z near depth dimmest), same overlap/wrap coverage.
    boid3d_state = np.array(
        [
            [0.0, 0.0, 0.0, 1.0, 0.0, 0.0],
            [15.9, 11.2, 47.0, -1.0, 0.5, 0.2],
            [7.5, 6.25, 24.0, 0.0, 1.0, -0.3],
            [8.2, 6.9, 12.0, 0.5, -0.5, 0.7],
            [0.4, 11.9, 36.0, 2.0, 2.0, 1.0],
        ],
        dtype=np.float64,
    )
    boids3d = Boids(5, dimensions=3, size=(16, 12), depth=48, init=boid3d_state)
    frame_case(
        "frame-boids3d",
        "boids",
        {
            "count": 5,
            "dimensions": 3,
            "width": 16,
            "height": 12,
            "depth": 48,
            "perception": 12.0,
            "separation_radius": 6.0,
            "w_separation": 1.5,
            "w_alignment": 1.0,
            "w_cohesion": 1.0,
            "max_speed": 3.0,
            "min_speed": 1.0,
            "max_force": 0.08,
            "boundary": "wrap",
        },
        boids3d,
        float_frame=True,
    )

    fractal_cases: list[tuple[str, str, Field, dict[str, Any], Viewport]] = [
        (
            "fractal-render-mandelbrot-home",
            "mandelbrot",
            Mandelbrot(max_iter=500),
            {"max_iter": 500, "escape_radius": 1000.0},
            Viewport("-0.5", "0.0", 0.0),
        ),
        (
            "fractal-render-newton-z3",
            "newton",
            Newton(degree=3, max_iter=60),
            {"degree": 3, "max_iter": 60},
            Viewport("0.0", "0.0", -0.1),
        ),
        # Deep Julia centered on sqrt(-c), a preimage of 0 (c = i): pixels rebase onto
        # the critical orbit W0 = 0, whose next step squares delta ~ 1e-158 -- a
        # subnormal product. C#'s software fma was inexact there before its exact slow
        # path; the counts still agreed, but final z and so this smooth render did not
        # (up to 4.5e-4 relative). spec/deep-zoom.md "Float-determinism gotchas".
        (
            "fractal-render-julia-deep157",
            "julia",
            Julia(c=1j, max_iter=2000),
            {"c_re": 0.0, "c_im": 1.0, "max_iter": 2000, "escape_radius": 1000.0},
            Viewport(
                "0.70710678118654752440084436210484903928483593768847403658833986899536623923105351942519376716382078636750692311545614851246241802792536860632206074854996791570661133296375279637789997525057639103028574",
                "-0.70710678118654752440084436210484903928483593768847403658833986899536623923105351942519376716382078636750692311545614851246241802792536860632206074854996791570661133296375279637789997525057639103028574",
                157.5,
            ),
        ),
    ]
    for name, family, field, params, viewport in fractal_cases:
        case_dir = VECTOR_ROOT / "render" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        render = field.render((64, 64), viewport)
        (case_dir / "render.f64").write_bytes(np.ascontiguousarray(render, dtype="<f8").tobytes())
        write_meta(
            case_dir,
            {
                "spec_version": "0.3.0" if family == "julia" else SPEC_VERSION,
                "family": "render",
                "tier": "epsilon",
                "epsilon": 1e-9,
                "kind": "fractal-render",
                "sim_family": family,
                "params": params,
                "viewport": viewport.to_dict(),
                "size": [64, 64],
                "output": {"file": "render.f64", "shape": [64, 64]},
            },
        )


def write_pattern_cases() -> None:
    """Pattern conformance (spec/patterns.md): RLE decoding in both dialects with
    canonical re-encodes, transform results, and stamp semantics — all bit-exact."""
    import io

    from PIL import Image

    from heaton_life.init import extract, flip_h, flip_v, rle_decode, rle_encode, rotate90, stamp

    def gray_png(arr: np.ndarray) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(arr.astype(np.uint8), mode="L").save(buf, format="PNG")
        return buf.getvalue()

    def write_meta(case_dir: Path, meta: dict[str, Any]) -> None:
        case_dir.mkdir(parents=True, exist_ok=True)
        (case_dir / "params.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {case_dir.relative_to(REPO_ROOT)}")

    # RLE decode + canonical encode cases. Grids are stored raw-value grayscale.
    rle_cases = [
        (
            "rle-glider",
            ("#C the classic glider, comments and all\nx = 3, y = 3, rule = B3/S23\nbob$2bo$3o!\n"),
        ),
        (
            "rle-lwss-headerless",
            "b3o$o2bo$3bo$o2bo!\n",  # no header: size from extents
        ),
        (
            "rle-uppercase-two-state",
            (
                "x = 2, y = 2, rule = B3/S23\nOB$BO!\n"
            ),  # uppercase B/O with a Life-like rule: two-state dialect
        ),
        (
            "rle-wireworld-diode",
            (
                "x = 4, y = 3, rule = WireWorld\n.2C$AC.C$.2CB!\n"
            ),  # extended: B is state 2 here, not 'dead'
        ),
        (
            "rle-cyclic-bands",
            ("x = 5, y = 2, rule = cyclic-6\nABCDE$EDCBA!\n"),
        ),
    ]
    for name, text in rle_cases:
        case_dir = VECTOR_ROOT / "patterns" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        grid, rule = rle_decode(text)
        canonical = rle_encode(grid, rule=rule if rule is not None else "B3/S23")
        (case_dir / "input.rle").write_text(text, newline="\n")
        (case_dir / "grid.png").write_bytes(gray_png(grid))
        (case_dir / "canonical.rle").write_text(canonical, newline="\n")
        write_meta(
            case_dir,
            {
                "spec_version": SPEC_VERSION,
                "family": "patterns",
                "tier": "bit-exact",
                "kind": "rle",
                "rule": rule,
                "input": "input.rle",
                "grid": {"file": "grid.png", "shape": list(grid.shape)},
                "canonical": "canonical.rle",
            },
        )

    # Transforms on an asymmetric multi-state grid (raw-value grayscale).
    base = np.array([[1, 2, 3, 0], [0, 4, 0, 5], [6, 0, 7, 8]], dtype=np.uint8)
    case_dir = VECTOR_ROOT / "patterns" / "transforms"
    case_dir.mkdir(parents=True, exist_ok=True)
    (case_dir / "grid.png").write_bytes(gray_png(base))
    (case_dir / "rotate90.png").write_bytes(gray_png(rotate90(base)))
    (case_dir / "flip_h.png").write_bytes(gray_png(flip_h(base)))
    (case_dir / "flip_v.png").write_bytes(gray_png(flip_v(base)))
    write_meta(
        case_dir,
        {
            "spec_version": SPEC_VERSION,
            "family": "patterns",
            "tier": "bit-exact",
            "kind": "transform",
            "grid": {"file": "grid.png", "shape": list(base.shape)},
            "outputs": {
                "rotate90": "rotate90.png",
                "flip_h": "flip_h.png",
                "flip_v": "flip_v.png",
            },
        },
    )

    # Stamp semantics: wrap, clip, and transparency over a nonzero background.
    pattern = np.array([[0, 9, 0], [0, 0, 9], [9, 9, 9]], dtype=np.uint8)
    stamp_cases = [
        ("stamp-torus-wrap", 6, 5, 4, 3, True, False, 0),
        ("stamp-dead-clip", 6, 5, 4, 3, False, False, 0),
        ("stamp-transparent", 6, 5, 1, 1, True, True, 7),
        ("stamp-opaque", 6, 5, 1, 1, True, False, 7),
    ]
    for name, gw, gh, x, y, torus, transparent, background in stamp_cases:
        case_dir = VECTOR_ROOT / "patterns" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        grid = np.full((gh, gw), background, dtype=np.uint8)
        stamp(grid, pattern, x, y, torus=torus, transparent=transparent)
        (case_dir / "pattern.png").write_bytes(gray_png(pattern))
        (case_dir / "expected.png").write_bytes(gray_png(grid))
        write_meta(
            case_dir,
            {
                "spec_version": SPEC_VERSION,
                "family": "patterns",
                "tier": "bit-exact",
                "kind": "stamp",
                "pattern": {"file": "pattern.png", "shape": list(pattern.shape)},
                "grid_width": gw,
                "grid_height": gh,
                "background": background,
                "x": x,
                "y": y,
                "torus": torus,
                "transparent": transparent,
                "expected": {"file": "expected.png", "shape": [gh, gw]},
            },
        )

    # Extract semantics: the same wrap/zero-fill contract, round-tripped.
    grid16 = np.arange(16, dtype=np.uint8).reshape(4, 4)
    for name, torus in (("extract-torus", True), ("extract-dead", False)):
        case_dir = VECTOR_ROOT / "patterns" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        region = extract(grid16, 3, 3, 2, 2, torus=torus)
        (case_dir / "grid.png").write_bytes(gray_png(grid16))
        (case_dir / "expected.png").write_bytes(gray_png(region))
        write_meta(
            case_dir,
            {
                "spec_version": SPEC_VERSION,
                "family": "patterns",
                "tier": "bit-exact",
                "kind": "extract",
                "grid": {"file": "grid.png", "shape": [4, 4]},
                "x": 3,
                "y": 3,
                "width": 2,
                "height": 2,
                "torus": torus,
                "expected": {"file": "expected.png", "shape": [2, 2]},
            },
        )

    # Extent, the decode limit, and trimmed decoding (spec 0.15.0): files no decoder could
    # hold are measured, refused, or trimmed to their live cells. The extent's numbers
    # are decimal strings, since some pass 2^64.
    from heaton_life.init import rle_measure

    glider = "bo$2bo$3o!\n"
    giant_header = "x = 1000000000, y = 1000000000, rule = B3/S23\n" + glider
    dead_run_giant = "o999999999b$2b3o!\n"
    wireworld = "x = 4, y = 3, rule = WireWorld\n.2C$AC.C$.2CB!\n"
    all_dead = "x = 3, y = 2\n3b$3b!\n"
    far = "123456789012345678901234567890"

    def new_case(name: str, text: str, meta: dict[str, Any]) -> Path:
        case_dir = VECTOR_ROOT / "patterns" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        (case_dir / "input.rle").write_text(text, newline="\n")
        write_meta(
            case_dir,
            {
                "spec_version": "0.15.0",
                "family": "patterns",
                "tier": "bit-exact",
                "input": "input.rle",
                **meta,
            },
        )
        return case_dir

    extent_cases = [
        (
            "extent-glider-comments",
            "#C the classic glider, comments and all\nx = 3, y = 3, rule = B3/S23\nbob$2bo$3o!\n",
        ),
        ("extent-declared-larger", "x = 10, y = 6, rule = B36/S23\n2bo$o!\n"),
        ("extent-dead-run-giant", dead_run_giant),
        ("extent-declared-giant", giant_header),
        ("extent-empty-rows-giant", "o1000000000$o!\n"),
        ("extent-past-64-bits", f"{far}bo$o{far}$2o!\n"),
        ("extent-all-dead", all_dead),
        ("extent-wireworld", wireworld),
        ("extent-trailing-row-end", "3o$!\n"),  # the row end before ! opens a second row
    ]
    for name, text in extent_cases:
        extent = rle_measure(text)
        new_case(
            name,
            text,
            {
                "kind": "rle-extent",
                "extent": {
                    "width": str(extent.width),
                    "height": str(extent.height),
                    "live": None if extent.live is None else [str(v) for v in extent.live],
                    "population": str(extent.population),
                    "rule": extent.rule,
                    "extended": extent.extended,
                },
            },
        )

    # "limit": "default" (2^26 cells), a number, or null (lifted). A refusal is an error;
    # a decode is pinned by its shape and population (the grids here are mostly empty).
    limit_cases: list[tuple[str, str, Any]] = [
        ("limit-default-declared-giant", giant_header, "default"),
        ("limit-default-dead-run-giant", dead_run_giant, "default"),
        ("limit-default-exactly", "x = 8192, y = 8192, rule = B3/S23\n" + glider, "default"),
        ("limit-default-one-row-past", "x = 8192, y = 8193, rule = B3/S23\n" + glider, "default"),
        ("limit-given-exactly", glider, 9),
        ("limit-given-one-short", glider, 8),
        ("limit-lifted", "x = 9000, y = 9000, rule = B3/S23\n" + glider, None),
    ]
    for name, text, limit in limit_cases:
        meta: dict[str, Any] = {"kind": "rle-limit", "limit": limit}
        try:
            grid, _ = rle_decode(text) if limit == "default" else rle_decode(text, max_cells=limit)
        except ValueError:
            meta["error"] = True
        else:
            meta["shape"] = list(grid.shape)
            meta["population"] = int(np.count_nonzero(grid))
        new_case(name, text, meta)

    trim_cases: list[tuple[str, str, Any]] = [
        ("trim-declared-giant", giant_header, "default"),
        ("trim-dead-margins", "x = 9, y = 7, rule = B36/S23\n3$3b2o$4bo3b!\n", "default"),
        ("trim-far-out", f"{far}b2o${far}bo!\n", "default"),
        ("trim-keeps-states", "x = 6, y = 3, rule = WireWorld\n6.$.AC.B.$6.!\n", "default"),
        ("trim-limit-is-the-boxs", giant_header, 9),
        ("trim-limit-one-short", glider, 8),
        ("trim-error-all-dead", all_dead, "default"),
    ]
    for name, text, limit in trim_cases:
        meta = {"kind": "rle-trim", "limit": limit}
        try:
            if limit == "default":
                grid, rule = rle_decode(text, trim=True)
            else:
                grid, rule = rle_decode(text, trim=True, max_cells=limit)
        except ValueError:
            meta["error"] = True
            new_case(name, text, meta)
        else:
            meta["rule"] = rule
            meta["grid"] = {"file": "grid.png", "shape": list(grid.shape)}
            (new_case(name, text, meta) / "grid.png").write_bytes(gray_png(grid))


def write_evolve_cases() -> None:
    """Evolve conformance: per-run objective stats, GA operator replays, one mini run.

    Everything is integer-driven or plain-double arithmetic, so all outputs are
    bit-exact; floats are stored raw (.f64), strings/ints in params.json.
    """
    from heaton_life.core.rng import Pcg32
    from heaton_life.evolve import Evolver, crossover, mutate, tournament_select
    from heaton_life.evolve.objective import PAPER_OBJECTIVE, _run_once, _score_stats

    redworld = "e542-5f79-9341-f31e-6c6b-7f08-8773-7068"

    def write_meta(case_dir: Path, meta: dict[str, Any]) -> None:
        case_dir.mkdir(parents=True, exist_ok=True)
        (case_dir / "params.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {case_dir.relative_to(REPO_ROOT)}")

    # Objective scoring: per-run stats + score for each cycle, then the max.
    objective_cases = [
        ("objective-redworld-48", redworld, 48, 48, 3, 11, 500),
        ("objective-a07f-48", "a07f-c000-0000-0000-0000-0000-ff80-807f", 48, 48, 3, 21, 500),
    ]
    for name, genome, width, height, cycles, seed, max_steps in objective_cases:
        case_dir = VECTOR_ROOT / "evolve" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        runs = np.empty((cycles, 6), dtype=np.float64)
        for i in range(cycles):
            stats = _run_once(genome, (width, height), seed + i, max_steps)
            runs[i] = [
                stats["steps"],
                stats["foreground"],
                stats["active"],
                stats["rect"],
                stats["mage"],
                _score_stats(stats, PAPER_OBJECTIVE),
            ]
        (case_dir / "runs.f64").write_bytes(np.ascontiguousarray(runs, dtype="<f8").tobytes())
        summary = np.array([runs[:, 5].max(), runs[:, 0].sum()], dtype=np.float64)
        (case_dir / "score.f64").write_bytes(np.ascontiguousarray(summary, dtype="<f8").tobytes())
        write_meta(
            case_dir,
            {
                "spec_version": SPEC_VERSION,
                "family": "evolve",
                "tier": "bit-exact",
                "kind": "objective",
                "params": {
                    "genome": genome,
                    "width": width,
                    "height": height,
                    "cycles": cycles,
                    "seed": seed,
                    "max_steps": max_steps,
                    "objective": "paper",
                },
                "outputs": {
                    "runs": {
                        "file": "runs.f64",
                        "shape": [cycles, 6],
                        "columns": ["steps", "foreground", "active", "rect", "mage", "score"],
                    },
                    "score": {
                        "file": "score.f64",
                        "shape": [2],
                        "columns": ["max_score", "total_steps"],
                    },
                },
            },
        )

    # GA operators: successive seeded applications, strings/ints only.
    rng = Pcg32(5)
    genome = redworld
    mutations = []
    for _ in range(8):
        genome = mutate(genome, rng)
        mutations.append(genome)
    rng = Pcg32(6)
    parent2 = "a07f-c000-0000-0000-0000-0000-ff80-807f"
    crossovers = [crossover(redworld, parent2, rng) for _ in range(4)]
    rng = Pcg32(7)
    scores = [0.5, -1.0, 2.25, 2.25, 0.0, 3.5, -0.25, 1.0]
    winners_best = [tournament_select(scores, 3, rng) for _ in range(8)]
    winners_worst = [tournament_select(scores, 3, rng, worst=True) for _ in range(8)]
    write_meta(
        VECTOR_ROOT / "evolve" / "operators-seeded",
        {
            "spec_version": SPEC_VERSION,
            "family": "evolve",
            "tier": "bit-exact",
            "kind": "operators",
            "params": {
                "genome": redworld,
                "parent2": parent2,
                "mutate_seed": 5,
                "crossover_seed": 6,
                "tournament_seed": 7,
                "tournament_rounds": 3,
                "tournament_scores": scores,
            },
            "expected": {
                "mutations": mutations,
                "crossovers": crossovers,
                "winners_best": winners_best,
                "winners_worst": winners_worst,
            },
        },
    )

    # Mini evolution run: the integration pin — deterministic end to end.
    evolver = Evolver(
        size=(24, 24),
        population_size=8,
        tournament_rounds=3,
        eval_cycles=1,
        patience=1000,
        max_steps=120,
        seed=123,
    )
    best = evolver.run(max_evals=20)
    case_dir = VECTOR_ROOT / "evolve" / "mini-run-24"
    case_dir.mkdir(parents=True, exist_ok=True)
    (case_dir / "best.f64").write_bytes(np.array([best.score], dtype="<f8").tobytes())
    write_meta(
        case_dir,
        {
            "spec_version": SPEC_VERSION,
            "family": "evolve",
            "tier": "bit-exact",
            "kind": "run",
            "params": {
                "width": 24,
                "height": 24,
                "population_size": 8,
                "crossover_rate": 0.75,
                "tournament_rounds": 3,
                "eval_cycles": 1,
                "patience": 1000,
                "max_steps": 120,
                "seed": 123,
                "max_evals": 20,
                "objective": "paper",
            },
            "expected": {
                "best_genome": best.genome,
                "evals": evolver.evals,
                "population": [c.genome for c in evolver.population],
                "best_score": {"file": "best.f64", "shape": [1]},
            },
        },
    )

    # The restart search (spec 0.15.0): run seeds, then the first runs of a small search,
    # each bred until its patience runs out. Seeds are 64-bit: decimal strings.
    from heaton_life.evolve import RestartSeeds

    search_seeds = [0, 123, 2**32, 2**64 - 1]
    write_meta(
        VECTOR_ROOT / "evolve" / "restart-seeds",
        {
            "spec_version": "0.15.0",
            "family": "evolve",
            "tier": "bit-exact",
            "kind": "restart-seeds",
            "params": {"seeds": [str(s) for s in search_seeds], "runs": 8},
            "expected": {
                "run_seeds": [
                    [str(RestartSeeds.for_run(s, run)) for run in range(1, 9)] for s in search_seeds
                ]
            },
        },
    )

    restart = {
        "width": 24,
        "height": 24,
        "population_size": 8,
        "crossover_rate": 0.75,
        "tournament_rounds": 3,
        "eval_cycles": 1,
        "patience": 20,  # past the population, so every run breeds before it stalls
        "max_steps": 120,
        "seed": 123,
        "runs": 3,
        "max_evals": 10_000,  # far past where any of these runs converges
        "objective": "paper",
    }
    case_dir = VECTOR_ROOT / "evolve" / "restart-mini-24"
    case_dir.mkdir(parents=True, exist_ok=True)
    seeds = RestartSeeds(restart["seed"])
    runs: list[dict[str, Any]] = []
    scores: list[float] = []
    for _ in range(restart["runs"]):
        run_seed = seeds.next()
        evolver = Evolver(
            size=(restart["width"], restart["height"]),
            population_size=restart["population_size"],
            crossover_rate=restart["crossover_rate"],
            tournament_rounds=restart["tournament_rounds"],
            eval_cycles=restart["eval_cycles"],
            patience=restart["patience"],
            max_steps=restart["max_steps"],
            seed=run_seed,
        )
        best = evolver.run(max_evals=restart["max_evals"])
        assert evolver.converged, "the case pins runs that end by patience"
        assert evolver.evals > restart["population_size"], "and that bred first"
        runs.append({"seed": str(run_seed), "best_genome": best.genome, "evals": evolver.evals})
        scores.append(best.score)
    (case_dir / "best.f64").write_bytes(np.array(scores, dtype="<f8").tobytes())
    write_meta(
        case_dir,
        {
            "spec_version": "0.15.0",
            "family": "evolve",
            "tier": "bit-exact",
            "kind": "restart",
            "params": restart,
            "expected": {
                "runs": runs,
                "best_scores": {"file": "best.f64", "shape": [len(scores)]},
            },
        },
    )


def write_policy_cases() -> None:
    """spec/fractals.md "Iteration policy" (policy version 1): the depth ramp at zooms
    that land on rounding ties and at the tiers' edges, and need/suggest for count sets
    (nearest-rank p99.9 in integers), including real frames' counts."""
    from heaton_life.fractal import auto_max_iter, need_from_counts, suggest_max_iter

    case_dir = VECTOR_ROOT / "iteration-policy" / "table"
    case_dir.mkdir(parents=True, exist_ok=True)
    zooms = [-3.0, -0.0, 0.0, 0.0025, 0.0075, 0.5, 1.0, 6.3, 12.0, 14.0, 20.5, 290.0]
    zooms += [1e7, 1.0737e7, 1.1e7, 1e300]  # the ramp saturates at the largest int32
    count_sets: list[tuple[float, list[int]]] = [
        (0.0, []),
        (0.0, [-1, -1, -1]),
        (0.0, [7]),
        (3.0, [-1, 5, 7, 7, 1000, -1, 3]),
        (1.5, list(range(1, 1001))),  # rank 999 of 1000
        (1.5, list(range(1, 1002))),  # rank 1000 of 1001
        (0.0, [2_000_000_000, 5]),  # the suggestion caps at the largest int32
    ]
    for size, zoom_log10, field in [
        ((64, 64), 0.0, Mandelbrot(max_iter=500)),
        ((48, 32), 6.0, Mandelbrot(max_iter=3000)),
    ]:
        vp = Viewport(
            "-0.743643887037158704752191506114774",
            "0.131825904205311970493132056385139",
            zoom_log10,
        )
        count_sets.append((zoom_log10, [int(v) for v in field.iterations(size, vp).ravel()]))
    meta = {
        "spec_version": "0.6.0",
        "family": "iteration-policy",
        "tier": "bit-exact",
        "policy_version": 1,
        "ramp": [{"zoom_log10": z, "max_iter": auto_max_iter(z)} for z in zooms],
        "frames": [
            {
                "zoom_log10": z,
                "counts": counts,
                "need": need_from_counts(np.array(counts, dtype=np.int64)),
                "suggest": suggest_max_iter(z, np.array(counts, dtype=np.int64)),
            }
            for z, counts in count_sets
        ],
    }
    (case_dir / "params.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    print("wrote vectors/iteration-policy/table")


def write_navigation_cases() -> None:
    """spec/navigation.md: pan, zoom_at, pixel_delta and positional, each case inputs plus
    the expected strings (or, for pixel_delta, the doubles' IEEE-754 bit patterns)."""
    root = VECTOR_ROOT / "navigation"

    def bits(value: float) -> str:
        return f"0x{int.from_bytes(np.float64(value).tobytes(), 'little'):016X}"

    def write(name: str, meta: dict[str, Any], spec_version: str = "0.5.0") -> None:
        case_dir = root / name
        case_dir.mkdir(parents=True, exist_ok=True)
        full = {
            "spec_version": spec_version,
            "family": "navigation",
            "tier": "bit-exact",
            **meta,
        }
        (case_dir / "params.json").write_text(json.dumps(full, indent=2, sort_keys=True) + "\n")
        print(f"wrote vectors/navigation/{name}")

    seahorse = Viewport(
        "-0.743643887037158704752191506114774", "0.131825904205311970493132056385139", 14.0
    )

    def pan_case(
        name: str,
        vp: Viewport,
        dx: float,
        dy: float,
        size: tuple[int, int],
        zoom: float | None = None,
        spec_version: str = "0.5.0",
    ) -> None:
        meta: dict[str, Any] = {
            "operation": "pan",
            "viewport": vp.to_dict(),
            "size": list(size),
            "dx": dx,
            "dy": dy,
        }
        if zoom is not None:
            meta["zoom_log10"] = zoom
        meta["expected"] = pan(vp, dx, dy, size, zoom).to_dict()
        write(name, meta, spec_version)

    def zoom_case(
        name: str,
        vp: Viewport,
        dx: float,
        dy: float,
        size: tuple[int, int],
        zoom: float,
        spec_version: str = "0.5.0",
    ) -> None:
        write(
            name,
            {
                "operation": "zoom_at",
                "viewport": vp.to_dict(),
                "size": list(size),
                "dx": dx,
                "dy": dy,
                "zoom_log10": zoom,
                "expected": zoom_at(vp, dx, dy, size, zoom).to_dict(),
            },
            spec_version,
        )

    def delta_case(
        name: str, frm: Viewport, to: Viewport, size: tuple[int, int], spec_version: str = "0.5.0"
    ) -> None:
        dx, dy = pixel_delta(frm, to, size)
        write(
            name,
            {
                "operation": "pixel_delta",
                "from": frm.to_dict(),
                "to": to.to_dict(),
                "size": list(size),
                "expected": {"dx_bits": bits(dx), "dy_bits": bits(dy)},
            },
            spec_version,
        )

    # A click on pixel (300, 17) of a 512x384 frame, and a fractional drag at a
    # fractional zoom (places use its ceiling).
    pan_case("pan-recenter-seahorse-512x384", seahorse, 300 + 0.5 - 256, 17 + 0.5 - 192, (512, 384))
    pan_case(
        "pan-drag-fractional-zoom6.3",
        dataclasses.replace(seahorse, zoom_log10=6.3),
        -3.75,
        12.125,
        (1920, 1080),
    )
    # A move of (0, 0) keeps the center strings, exponent notation and all; any other
    # move prints both components at the frame's places (1e-295 rounds to zero at 284).
    pan_case("pan-zero-keeps-strings", Viewport("-2", "1e-295", 280.0), 0.0, 0.0, (32, 32))
    pan_case("pan-horizontal-reprints-im", Viewport("-2", "1e-295", 280.0), 7.5, 0.0, (32, 32))
    # Portrait: the places come from the height's digits (1280 has four, 720 three).
    pan_case("pan-portrait-720x1280", seahorse, 10.5, -300.25, (720, 1280))
    # Recenter and zoom x4 in one step: offset at the old scale, places at the new zoom.
    pan_case("pan-and-zoom", seahorse, -100.5, 60.5, (640, 480), 14.60206)
    pan_case("pan-negative-zoom", Viewport("-0.5", "0.0", -1.5), 20.25, -8.0, (64, 48))
    # Rounding ties go away from zero: C + 0.25 = 0.0125 exactly at 3 places.
    pan_case("pan-tie-positive", Viewport("-0.2375", "0", 0.0), 0.0625, 0.0, (1, 1))
    pan_case("pan-tie-negative", Viewport("0.2375", "0", 0.0), -0.0625, 0.0, (1, 1))
    # A reference is carried over unchanged.
    pan_case(
        "pan-keeps-reference",
        seahorse.with_reference(
            "-0.743643887037146704752191506114774", "0.131825904205303970493132056385139"
        ),
        12.0,
        -3.0,
        (48, 48),
    )
    zoom_case("zoom-at-wheel-in", seahorse, 100.3, -50.2, (1920, 1080), 14.0375)
    zoom_case("zoom-at-pinch-out", seahorse, -255.5, 191.5, (512, 384), 13.2)
    zoom_case("zoom-at-vertical-anchor", seahorse, 0.0, 40.0, (512, 512), 20.0)
    zoom_case("zoom-at-deep", Viewport("-2", "1e-295", 280.0), 5.5, -2.25, (32, 32), 281.5)
    zoom_case("zoom-at-portrait-828x1792", seahorse, -200.25, 700.5, (828, 1792), 14.5)
    # Thirty decades in one step: fl(dx*ps0) - fl(dx*ps1) must be exact -- a difference
    # of doubles lands on the wrong grid point.
    zoom_case("zoom-at-big-jump", Viewport("-0.5", "0", 0.0), 100.0, -37.5, (512, 512), 30.0)
    # About the center: nothing moves, so the strings stay; only the zoom changes.
    zoom_case("zoom-at-about-center", seahorse, 0.0, 0.0, (512, 384), 16.0)
    zoom_case(
        "zoom-at-keeps-reference",
        seahorse.with_reference(
            "-0.743643887037146704752191506114774", "0.131825904205303970493132056385139"
        ),
        25.0,
        12.0,
        (48, 48),
        14.5,
    )
    delta_case("pixel-delta-pan", seahorse, pan(seahorse, 123.456, -78.9, (512, 384)), (512, 384))
    delta_case(
        "pixel-delta-equal-values",
        Viewport("0.1", "0", 3.0),
        Viewport("0.10", "0.0", 3.0),
        (64, 64),
    )
    delta_case(
        "pixel-delta-overflow",
        Viewport("0", "0", 280.0),
        Viewport("1e30", "-1e30", 280.0),
        (32, 32),
    )
    delta_case(
        "pixel-delta-other-zoom",
        seahorse,
        dataclasses.replace(pan(seahorse, 3.5, 4.5, (256, 256)), zoom_log10=20.0),
        (256, 256),
    )
    # T2 (0.10.0): past zoom 290 the offsets are pixels * ps rounded once to floatexp, the
    # render's own pixel deltas, and the strings print at the frame's places.
    deep = Viewport(P830_CENTER, "0", 996.5)
    pan_case("pan-t2-zoom996", deep, 7.25, -3.5, (64, 48), spec_version="0.10.0")
    pan_case("pan-t2-and-zoom", deep, -20.5, 11.0, (64, 48), 1200.25, spec_version="0.10.0")
    # Across the T1/T2 boundary: the old offset in doubles, the new one in floatexp.
    zoom_case(
        "zoom-at-t1-to-t2",
        Viewport("-2", "1e-295", 289.0),
        5.5,
        -2.25,
        (32, 32),
        291.5,
        spec_version="0.10.0",
    )
    zoom_case("zoom-at-t2-deep", deep, -13.0, 6.5, (64, 48), 4000.5, spec_version="0.10.0")
    delta_case(
        "pixel-delta-t2", deep, pan(deep, 123.25, -7.75, (64, 48)), (64, 48), spec_version="0.10.0"
    )
    positional_inputs = [
        "1e-5",
        "-1.2E-7",
        "2.5E1",
        "0.10",
        "-0.0",
        "007.50",
        ".5",
        "5.",
        "1.000e3",
        " +3.25e-2 ",
        "0e-10",
        "-123456789012345678901234567890.5e-40",
    ]
    write(
        "positional",
        {
            "operation": "positional",
            "inputs": positional_inputs,
            "expected": [decimal_text.positional(text) for text in positional_inputs],
        },
    )
    # Forty pans at zoom 40: every intermediate center pinned, and the orbit's working
    # bits never change (the places come from the frame, never from the center).
    vp = Viewport(
        "-0.743643887037158704752191506114774", "0.131825904205311970493132056385139", 40.0
    )
    steps: list[dict[str, Any]] = []
    expected: list[dict[str, Any]] = []
    for i in range(40):
        dx, dy = 3.25 - i * 0.375, -1.5 + i * 0.125
        vp = pan(vp, dx, dy, (1920, 1080))
        steps.append({"operation": "pan", "dx": dx, "dy": dy})
        expected.append(
            {**vp.to_dict(), "working_bits": working_bits(vp.center_re, vp.center_im, 40.0)}
        )
    write(
        "sequence-pans-zoom40",
        {
            "operation": "sequence",
            "size": [1920, 1080],
            "viewport": Viewport(
                "-0.743643887037158704752191506114774", "0.131825904205311970493132056385139", 40.0
            ).to_dict(),
            "steps": steps,
            "expected": expected,
        },
    )


# Heaton Fractal's hunt result for a period-998 nucleus (vectors/locations/hf-result).
NUCLEUS_P998 = (
    "-0.7436438870371588707780645434936425750476",
    "0.1318259042053122928210973548747672652630",
)
# Heaton Fractal's r7-a round-1 nucleus (period 6308, depth 106.17; hunts/r7-a.jsonl).
P6308_HF = (
    (
        "-0.74179270142920012328415486246133486822181337292254710214402418375004664084945569585"
        "246011078130725915411031437453364085735507047308210616986538010966660804513830391512170"
    ),
    (
        "0.123977941724695971711689620339223317838367247673535822857200096883849880494974599965"
        "16886304789610234791243018841746592856594306471080784322388395732723828262276304644199"
    ),
)


def write_nucleus_cases() -> None:
    """spec/nucleus.md (0.9.0): the box period, Newton's nucleus and a snap (the box, then
    Newton with its period and square), every field exact but the sizes (relative 1e-12)."""
    from heaton_life.fractal.nucleus import (
        MAX_ESCALATIONS,
        MAX_EVALUATIONS,
        MAX_STEPS,
        Nucleus,
        box_period,
        find_nucleus,
    )

    root = VECTOR_ROOT / "nucleus"

    def radius_bits(radius: float | None) -> str | None:
        return None if radius is None else _bits(radius)

    def nucleus_record(n: Nucleus) -> tuple[dict[str, Any], dict[str, Any] | None]:
        record = dataclasses.asdict(n)
        record["size_log10"] = _bits(n.size_log10)
        if not n.found:
            return record, None
        loc = n.location()
        assert loc.half_height_log10 is not None
        return record, {
            "half_height_log10": _bits(loc.half_height_log10),
            "max_iter": loc.max_iter,
        }

    def write(name: str, operation: str, inputs: dict[str, Any], expected: dict[str, Any]) -> None:
        meta = {
            "spec_version": "0.9.0",
            "family": "nucleus",
            "tier": "bit-exact",
            "relative_epsilon": 1e-12,
            "operation": operation,
            "input": inputs,
            "expected": expected,
        }
        case_dir = root / name
        case_dir.mkdir(parents=True, exist_ok=True)
        (case_dir / "params.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
        print(f"wrote vectors/nucleus/{name}")

    def snap(
        name: str,
        center: tuple[str, str],
        zoom: float,
        max_period: int,
        radius: float | None = None,
        *,
        box_only: bool = False,
    ) -> None:
        box = box_period(center[0], center[1], zoom, max_period, radius)
        expected: dict[str, Any] = {
            "box": {
                "period": box.period,
                "reason": box.reason,
                "halvings": box.halvings,
                "radius": _bits(box.radius),
            }
        }
        inputs = {
            "center_re": center[0],
            "center_im": center[1],
            "zoom_log10": zoom,
            "radius": radius_bits(radius),
            "max_period": max_period,
        }
        if box_only:
            write(name, "box", inputs, expected)
            return
        expected["nucleus"] = expected["location"] = None
        if box.period is not None:
            n = find_nucleus(center[0], center[1], box.period, zoom, box.radius)
            expected["nucleus"], expected["location"] = nucleus_record(n)
        write(name, "snap", inputs, expected)

    def find(
        name: str,
        center: tuple[str, str],
        zoom: float,
        period: int,
        radius: float | None = None,
        max_steps: int = MAX_STEPS,
        max_evaluations: int = MAX_EVALUATIONS,
        max_escalations: int = MAX_ESCALATIONS,
    ) -> None:
        n = find_nucleus(
            center[0],
            center[1],
            period,
            zoom,
            radius,
            max_steps=max_steps,
            max_evaluations=max_evaluations,
            max_escalations=max_escalations,
        )
        record, location = nucleus_record(n)
        inputs = {
            "center_re": center[0],
            "center_im": center[1],
            "zoom_log10": zoom,
            "radius": radius_bits(radius),
            "period": period,
            "max_steps": max_steps,
            "max_evaluations": max_evaluations,
            "max_escalations": max_escalations,
        }
        write(name, "find", inputs, {"nucleus": record, "location": location})

    # Snaps. The textbook squares: a period-4 bulb's, and mandelbrot-numerics' period 48.
    snap("snap-p4", ("-0.158", "1.033"), 0.0, 100, 0.015)
    snap("snap-p48", ("-0.8691524744", "0.2556487868"), 0.0, 1000, 1.25e-5)
    # A frame's own square (half its width): the period-3 minibrot; the home view's p = 1.
    snap("snap-p3", ("-1.75", "0.001"), 1.0, 100)
    snap("snap-home-p1", ("-0.5", "0.0"), 0.0, 1000)
    # Shifted deep frames find the nucleus they were built around, printed at the view's
    # places when those are finer than the size's.
    snap("snap-p16-shifted", _shifted(NUCLEUS_P16, 25.0, 0.3, 0.1), 25.0, 1000)
    snap("snap-p24-shifted", _shifted(NUCLEUS_P24, 30.0, 0.04625, 0.0), 30.0, 1000)
    snap("snap-p1959", _shifted(NUCLEUS_P1959, 23.0, 0.2, 0.1), 23.0, 5000)
    # From the zoom-5 frame the box sees period 11, the square's lowest, and Newton finds
    # that nucleus.
    snap("snap-p24-zoom5", _shifted(NUCLEUS_P24, 5.0, 0.04625, 0.0), 5.0, 1000)
    # Halvings: the first square's corners escape just before the period.
    snap("snap-p998-halved", _shifted(NUCLEUS_P998, 8.5, 0.13, -0.21), 8.5, 5000)
    snap("snap-p1959-halved", _shifted(NUCLEUS_P1959, 22.0, 0.2, 0.1), 22.0, 5000)
    # A period whose nucleus Newton cannot reach from the center: the walk leaves the view.
    snap("snap-p1959-zoom21", NUCLEUS_P1959, 21.0, 5000)
    # The crossing rule's ties: a corner on the real axis (half-open), a corner at 0.
    snap("snap-tie-axis", ("-1.3", "0.015625"), 0.0, 500, 0.015625)
    snap("snap-tie-p18", ("-1.75", "0.00390625"), 0.0, 500, 2.0**-8)
    snap("snap-corner-at-origin", ("0.25", "0.25"), 0.0, 500, 0.25)
    # The surround and a corner's escape at the same n: the surround wins; the center's
    # own orbit then escapes before the period.
    snap("snap-surround-at-escape", ("0.1971666508", "-0.9661096566"), 1.0, 300)
    # Boxes with no period: every square escapes; the budget runs out; an interior square.
    snap("box-escaped", ("-1.8361778519", "-1.1683968203"), 2.0, 300, box_only=True)
    snap("box-escaped-exterior", ("1", "1"), 2.0, 1000, box_only=True)
    snap("box-budget", ("-0.8691524744", "0.2556487868"), 0.0, 40, 1.25e-5, box_only=True)
    snap("box-interior", ("-0.1", "0"), 3.0, 2000, box_only=True)
    # Finds. Newton on 24 from the zoom-5 frame lands on another period-24 nucleus.
    find("find-p24-zoom5", _shifted(NUCLEUS_P24, 5.0, 0.04625, 0.0), 5.0, 24)
    # Lower periods: 4 from beside the period-2 nucleus -1; 30 reaching a period-3 nucleus.
    find("find-lower-p2", ("-1.001", "0.0003"), 2.0, 4)
    find("find-lower-p3", ("-0.051864297299", "0.712433553581"), 1.0, 30)
    # Precision escalation: once (141 -> 149 bits), after a window reset (141 -> 184), and
    # from Heaton Fractal's p6308 cut to 60 places (264 -> 484), where the first F's
    # verdict would fail; with no escalation allowed.
    find("find-escalate-p53", ("-0.730396817344", "0.209723589240"), 2.0, 53)
    find("find-escalate-p379", ("-0.61692945555572", "0.44575892537665"), 2.0, 379)
    find("find-escalate-p6308", (P6308_HF[0][:63], P6308_HF[1][:62]), 20.0, 6308)
    find(
        "find-no-escalation", ("-0.61692945555572", "0.44575892537665"), 2.0, 379, max_escalations=0
    )
    # The other stops: zero derivative (c = -1/2 is z_2's critical point), an escaped
    # start, a walk out of the view, a walk that stagnates, and the two budgets.
    find("find-zero-derivative", ("-0.5", "0"), 1.0, 2)
    find("find-start-escaped", ("0.5", "0.5"), 0.0, 5)
    find("find-left-view", ("-0.869051116225", "0.143453726593"), 4.0, 30)
    find("find-stagnated", ("-1.260923117193", "0.051828001608"), 2.0, 28)
    find("find-max-evaluations", _shifted(NUCLEUS_P16, 3.0, 0.3, 0.1), 3.0, 16, max_evaluations=3)
    find("find-max-steps", _shifted(NUCLEUS_P16, 3.0, 0.3, 0.1), 3.0, 16, max_steps=2)

    # Cases that pin one rule each: a port that changes the rule named fails the case.
    # The box: its escape bound 2^(F+16) (not 15, not 17), per component (not |z|), and the
    # crossing test's strict > 0 (an edge through 0 does not cross).
    snap("box-escape-bound-not-15", ("-1.474862400191", "0.464302265200"), 1.0, 400, box_only=True)
    snap("box-escape-bound-not-17", ("-0.374787416731", "0.979283882032"), 1.0, 400, box_only=True)
    snap("box-escape-bound-halved", ("-1.835612984996", "0.441294964135"), 1.0, 300, box_only=True)
    snap("box-escape-per-component", ("0.463752545985", "0.384819085923"), 4.0, 400, box_only=True)
    snap("box-crossing-strict", ("0.25", "0"), 0.0, 10, 0.25, box_only=True)
    snap("snap-edge-through-origin", ("0.5", "0.5"), 0.0, 500, 0.5)
    # Evaluation: a component past 2 escapes (exactly 2 does not; |z| > 2 alone does not).
    find("find-escape-boundary", ("-2", "0"), 0.0, 3)
    find("find-escape-per-component", ("-0.319504188240", "0.663541825182"), 2.0, 13)
    # The line search: 25 halvings, failing far from a root (no-improvement), also on a
    # run's first pass with a cap of 1 (26 evaluations); strictly smaller only; two
    # roundings, clamp then halving; rshift's and rdiv's ties away from zero.
    find("find-no-improvement", ("-0.5", "0.00000001"), 0.0, 2)
    find("find-no-improvement-after-steps", ("-1.92595622146355", "0.00000000000020"), 1.0, 22)
    find(
        "find-no-improvement-cap-1",
        ("-1.91720887071420", "-0.00000000000047"),
        2.0,
        35,
        max_evaluations=1,
    )
    find("find-strictly-smaller", ("0.085874447262", "0.711017235052"), 0.0, 3)
    snap("snap-strictly-smaller", ("-0.755011260542", "0.418144241042"), 1.0, 400)
    find("find-rounded-twice", ("-0.552826135186", "0.584268606794"), 3.0, 23)
    # The clamp takes the least s with |step|^2 <= M^2 4^s: on period 1 the step is c
    # itself, so a start of 1/2 with a reach of 1/2 is the tie, taken whole.
    find("find-clamp-tie", ("0.5", "0"), 0.0, 1, 0.5)
    find("find-rshift-tie", ("-1.1503693135", "0.2135525983"), 4.0, 125)
    find("find-print-tie", ("0.5", "-0.001953125"), 0.0, 5)
    # The stagnation window: opens at step 1, 13, ...; the factor is 4.
    find("find-stagnated-factor", ("-0.6261115", "0.3935821"), 1.0, 56)
    find("find-stagnated-window-start", ("-1.0240235", "0.2517738"), 1.0, 56)
    find("find-not-stagnated", ("-0.517476061", "0.521148583"), 3.0, 153)
    # Escalation only after floor; each run with fresh budgets.
    find(
        "find-escalate-after-floor-only",
        ("0.349002577268", "0.431654293468"),
        0.0,
        22,
        max_evaluations=20,
    )
    find(
        "find-escalate-fresh-evaluations",
        ("-0.61692945555572", "0.44575892537665"),
        2.0,
        379,
        max_evaluations=99,
    )
    find(
        "find-escalate-fresh-steps",
        ("-0.61692945555572", "0.44575892537665"),
        2.0,
        379,
        max_steps=23,
    )
    # The verdict: the bar K exactly (neither K - 1 nor K + 1), and the precision gate: a
    # coarse F that does not place the atom is not converged (64 bits exactly).
    find("find-verdict-bar-k", ("-1.366370191192", "0.025274663134"), 1.0, 17, max_evaluations=20)
    find("find-verdict-not-k-minus-1", ("-1.579504579480", "0"), 2.0, 60, max_steps=5)
    find("find-verdict-not-k-plus-1", ("-1.899828024626", "0"), 3.0, 14, max_evaluations=6)
    find("find-coarse-precision", ("-2", "0"), 0.0, 42, max_escalations=0)
    find("find-coarse-precision-cut-short", ("-2", "0"), 0.0, 42, max_evaluations=6)
    find("find-resolve-not-56", ("-1.575722063958", "0"), 1.0, 65, max_escalations=0)
    find("find-resolve-not-72", ("-1.661640627101", "0.00000000000047"), 1.0, 55, max_escalations=0)
    # Printing: the view's places round the zoom up (ceil 0.5 = 1, ceil 5.5 = 6).
    find("find-view-places-failed", ("0.5", "0.5"), 0.5, 5)
    find("find-view-places-found", ("-1.75", "0.001"), 5.5, 3)


# Heaton Fractal's r7-a round-3 nucleus (period 135,310, atom depth 492.45;
# hunts/record-1e3800.jsonl line 4): at zoom 320 its frame needs T2 -- forcing T1's float64
# deltas there gets 40 of 60 stable pixels wrong (s7 fixtures, direct 1975-bit truth).
P135310_HF = (
    (
        "-0.741792701429200123284154862461334868221813372922547102144024183750046640849455695852"
        "4601107813072590503748891436212127479577047464648763773999979858719418329443348430068544"
        "9058507595536148294552732379756707780794222699765000849087600291978563682324493986718595"
        "0074262322834978538067718665583985329749868156199699220173492198401425704925527587600208"
        "6883505827441015045268093972948991086466072275902613945125569416888156206984766914435686"
        "1582557546076637830583086887713413883459538211440585525230757674650009424890308208066547"
        "43050976796919895706207901632403"
    ),
    (
        "0.1239779417246959717116896203392233178383672476735358228572000968838498804949745999651"
        "6886304789610236795892717050828606930965765482956408260227797393176255870494542347749814"
        "2851959359089382284463586348828584693644975471780448665825186148091004452908781981837840"
        "3581322809742899646252889654253178873102561988119958128682003235153307346440858028796081"
        "2841874729036553371370952360251901067221660828905627588552213162681623605300692082473681"
        "8462669846804509549922600511114219000705289709923573886959595161901670687125581755625183"
        "2292000295911024905860049683006"
    ),
)


# A period-830 real-axis nucleus near -2 (atom size 10^-997.65; Newton in 7560-bit gmpy2):
# every 830th reference sample passes near 2^-1790, so a T2 frame steps through floatexp
# there, and its pixels rebase there.
P830_CENTER = (
    "-1.9999999999999999999999999999999999999999999999999999999999999999999999999999999999999"
    "9999999999999999999999999999999999999999999999999999999999999999999999999999999999999999"
    "9999999999999999999999999999999999999999999999999999999999999999999999999999999999999999"
    "9999999999999999999999999999999999999999999999999999999999999999999999999999999999999999"
    "9999999999999999999999999999999999999999999999999999999999999999999999999999999999999999"
    "9999999999999999999999999999999999999999999999999999999999999711199326143338396279551682"
    "0158352667668421775474495910794967943422662000692646445990640234832212261092547632171691"
    "1321206646008861351575233246246034974193051472401988983501593597640242041012955178343453"
    "6108675383869370370816883089118385843279993102003044858160092623636776683936518329990836"
    "1962232240358567462087526404957637856826585234454529238776330196863889881090912330481327"
    "1126938382212835731785632066962134412208534377012860249416663023130075352372483535146902"
    "706382978665946410862147292130810713557667285759648870726772730621622048"
)
# The golden ratio (the basilica's beta fixed point), 400 places.
GOLDEN_RATIO = (
    "1.61803398874989484820458683436563811772030917980576286213544862270526046281890244970720"
    "7204189391137484754088075386891752126633862223536931793180060766726354433389086595939582"
    "9056383226613199282902678806752087668925017116962070322210432162695486262963136144381497"
    "5870122034080588795445474924618569536486444924104432077134494704956584678850987433944221"
    "2544877066478091588460749988712400765217057517978"
)
# Julia c = i: sqrt(-i) (a preimage of 0) plus 3e-322, 405 places.
JULIA_I_PREIMAGE = (
    (
        "0.7071067811865475244008443621048490392848359376884740365883398689953662392310535194"
        "251937671638207863675069231154561485124624180279253686063220607485499679157066113329"
        "637527963778999752505763910302857350547799858029851372672984310073642587093204445993"
        "047761646152421543571607254198813018139976257039948436266982731659044151203103076291"
        "7619752737287514387998086491778761016876592850567718730170424942358019"
    ),
    (
        "-0.707106781186547524400844362104849039284835937688474036588339868995366239231053519"
        "425193767163820786367506923115456148512462418027925368606322060748549967915706611332"
        "963752796377899975250576391030285735054779985802985137267298431007364258709320444599"
        "304776164615242154357160725419881301813997625703994843626698273165904414820310307629"
        "17619752737287514387998086491778761016876592850567718730170424942358019"
    ),
)


def write_floatexp_cases() -> None:
    """spec/floatexp.md (0.10.0): each operation at its boundaries; values as [mantissa
    bits, exponent], doubles as bits, fixed-point integers as decimal strings."""
    from heaton_life.core import floatexp as fx

    def x(value: tuple[float, int]) -> list[Any]:
        return [_bits(value[0]), int(value[1])]

    cases: list[dict[str, Any]] = []

    def add(a: tuple[float, int], b: tuple[float, int], note: str) -> None:
        cases.append({"op": "add", "a": x(a), "b": x(b), "expected": x(fx.add(a, b)), "note": note})

    def mul(a: tuple[float, int], b: tuple[float, int], note: str) -> None:
        cases.append({"op": "mul", "a": x(a), "b": x(b), "expected": x(fx.mul(a, b)), "note": note})

    def to_double(a: tuple[float, int], note: str) -> None:
        cases.append(
            {"op": "to_double", "a": x(a), "expected": _bits(fx.to_double(a)), "note": note}
        )

    def from_fixed(value: int, bits: int, note: str) -> None:
        cases.append(
            {
                "op": "from_fixed",
                "value": str(value),
                "bits": bits,
                "expected": x(fx.from_fixed(value, bits)),
                "note": note,
            }
        )

    def normalize(value: float, exponent: int, note: str) -> None:
        cases.append(
            {
                "op": "normalize",
                "value": _bits(value),
                "exponent": exponent,
                "expected": x(fx.normalize(value, exponent)),
                "note": note,
            }
        )

    division: list[dict[str, Any]] = []  # its own case: operations was shipped without it

    def div(a: tuple[float, int], b: tuple[float, int], note: str) -> None:
        division.append(
            {"op": "div", "a": x(a), "b": x(b), "expected": x(fx.div(a, b)), "note": note}
        )

    def compare(a: tuple[float, int], b: tuple[float, int], note: str) -> None:
        cases.append(
            {"op": "compare", "a": x(a), "b": x(b), "expected": fx.compare(a, b), "note": note}
        )

    one = (1.0, 0)
    add(one, (1.0, -63), "gap 63: below half an ulp, rounds to a")
    add(one, (1.0, -64), "gap 64: still aligned exactly, rounds to a")
    add(one, (1.0, -65), "gap 65: a, by the drop rule")
    add(one, (1.0, -53), "exactly half an ulp: ties to even, down")
    add((1.0000000000000002, 0), (1.0, -53), "exactly half an ulp: ties to even, up")
    add(one, (1.5, -53), "just over half an ulp: up")
    add((1.5, 3), (-1.5, 3), "cancellation to zero")
    add(one, (-1.9999999999999998, -1), "cancellation to 2^-53")
    add((1.75, -1000), (1.25, -1001), "a carry into the next binade")
    add((-1.5, 7), (1.5, 5), "mixed signs, renormalized down")
    add(fx.ZERO, (1.25, -5000), "zero plus b is b")
    mul((1.5, 1), (1.5, 1), "exact: 2.25 * 4 = 9")
    mul((1.0000000000000002, -3000), (1.9999999999999998, -4000), "one rounding")
    mul((1.0, -(2**30)), (1.0, -(2**30)), "exponent exactly -2^31: kept")
    mul((1.0, -(2**30)), (1.0, -(2**30) - 1), "below -2^31: zero (the floor)")
    mul((-1.25, 12), fx.ZERO, "times zero")
    to_double((1.0, -1022), "the smallest normal")
    to_double((1.5, -1023), "a subnormal, exact")
    to_double((1.0, -1074), "the smallest subnormal")
    to_double((1.0, -1075), "half the smallest subnormal: ties to even, zero")
    to_double((1.5, -1075), "over half: the smallest subnormal")
    to_double((-1.9999999999999998, -1060), "a subnormal, rounded once")
    to_double((1.0, -2044), "the two-step path's floor: zero")
    to_double((-1.0, -2045), "below it: a signed zero")
    to_double((1.9999999999999998, 1023), "the largest finite")
    to_double((1.0, 1024), "past the top: infinity")
    from_fixed((1 << 60) + 3, 7, "rounded to 53 bits")
    from_fixed((1 << 54) - 1, 0, "rounding carries into a new binade")
    from_fixed(-((1 << 53) + 1), 100, "a tie, to even (down), negative")
    from_fixed((1 << 53) + 3, 100, "a tie, to even (up)")
    from_fixed(3 << 1500, 1024, "far past the double range")
    from_fixed(1, 3000, "far below it")
    normalize(5e-324, 0, "the smallest subnormal, exact")
    normalize(-3.0, -(2**31) + 1, "exponent -2^31 + 2: kept")
    normalize(1.5, -(2**31) - 1, "below the floor: zero")
    compare((1.5, 3), (1.25, 3), "same exponent: by mantissa")
    compare((1.0, 11), (1.9999999999999998, 10), "the exponent first")
    compare((-1.0, 11), (-1.9999999999999998, 10), "negatives: the order reversed")
    compare((-1.0, 900), (1.0, -900), "the sign first")
    compare((1.0, -5000), fx.ZERO, "positive over zero")
    compare((-1.0, 5000), fx.ZERO, "negative under zero")
    compare(fx.ZERO, fx.ZERO, "zero equals zero")
    compare((-1.75, 10), (-1.75, 10), "equal values")
    div(one, (1.5, 0), "2/3: one rounding, renormalized up a binade")
    div((1.5, 3000), (1.25, -3000), "exponents subtract: no range limit")
    div((-1.9999999999999998, -5), (1.0000000000000002, 7), "mixed signs")
    div((1.25, 0), (1.25, 9), "an exact quotient")
    div(fx.ZERO, (1.5, -9000), "zero over b is zero")

    for name, ops in (("operations", cases), ("division", division)):
        case_dir = VECTOR_ROOT / "floatexp" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        meta = {"spec_version": "0.10.0", "family": "floatexp", "tier": "bit-exact", "cases": ops}
        (case_dir / "params.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
        print(f"wrote vectors/floatexp/{name}")


def write_turns_cases() -> None:
    """spec/turns.md (0.12.0): cis_turns(k, n) known answers, each component's IEEE-754
    bit pattern."""
    from heaton_life.core.turns import cis_turns

    pairs = [
        (0, 1),
        (5, 1),
        (1, 2),
        (1, 4),
        (2, 4),
        (3, 4),
        (-1, 4),
        (1, 3),
        (2, 3),
        (1, 6),
        (5, 6),
        (1, 5),
        (2, 7),
        (1, 8),
        (3, 8),
        (1, 12),
        (7, 16),
        (1, 360),
        (123, 1000),
        (-7, 1000),
        (2501, 1000),
        (6899, 13800),
        (13799, 13800),
        (1, 1 << 20),
        ((1 << 20) - 1, (1 << 20) + 1),
        (987654321, 10**12 + 39),
        (-(10**15), 3 * 10**15 + 1),
        (1, 1 << 61),
    ]
    cases = []
    for k, n in pairs:
        re, im = cis_turns(k, n)
        cases.append({"k": k, "n": n, "expected": [_bits(re), _bits(im)]})
    case_dir = VECTOR_ROOT / "turns" / "known-answers"
    case_dir.mkdir(parents=True, exist_ok=True)
    meta = {"spec_version": "0.12.0", "family": "turns", "tier": "bit-exact", "cases": cases}
    (case_dir / "params.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    print("wrote vectors/turns/known-answers")


def write_detmath_cases() -> None:
    """spec/detmath.md (0.17.0): each function's argument and result as IEEE-754 bit
    patterns, or the error it raises ("domain" or "range"). Arguments: the edges the page
    names, then seeded random draws over each function's working range."""
    import random

    from heaton_life.core import detmath

    tiny = 5e-324
    inf = float("inf")
    nan = float("nan")
    functions = {
        "exp": detmath.exp,
        "expm1": detmath.expm1,
        "log": detmath.log,
        "log2": detmath.log2,
        "log10": detmath.log10,
        "pow": detmath.pow,
        "sin": detmath.sin,
        "cos": detmath.cos,
        "atan2": detmath.atan2,
        "asin": detmath.asin,
        "acos": detmath.acos,
        "tanh": detmath.tanh,
    }
    # fmt: off
    edges: dict[str, list[tuple[float, ...]]] = {
        "exp": [(0.0,), (-0.0,), (1.0,), (-1.0,), (detmath.EXP_MAX,), (710.0,), (inf,), (-inf,),
                (nan,), (-745.25,), (-745.3,), (-740.0,), (-708.5,), (-708.39,), (1e-300,),
                (0.34657359027997264,), (-0.34657359027997264,), (-250000.0,)],
        "expm1": [(0.0,), (-0.0,), (1e-310,), (0.34657359027997264,), (0.3466,), (-0.3466,),
                  (36.0,), (36.5,), (-40.0,), (-41.0,), (710.0,), (nan,)],
        "log": [(1.0,), (2.0,), (0.5,), (tiny,), (2.2250738585072014e-308,), (1.7976931348623157e308,),
                (0.7071067811865476,), (0.7071067811865475,), (1.0000000000000002,),
                (0.9999999999999999,), (0.0,), (-1.0,), (inf,), (nan,)],
        "log2": [(1.0,), (8.0,), (0.1,), (3.0,), (1e300,)],
        "log10": [(1.0,), (10.0,), (1000.0,), (2.0,), (1e-300,)],
        "pow": [(2.0, 0.0), (nan, 0.0), (1.0, nan), (0.3, 1.0), (0.3, 2.0), (2.0, 0.5),
                (-2.0, 3.0), (-2.0, 2.0), (-2.0, 0.5), (0.0, 3.0), (-0.0, 3.0), (0.0, -1.0),
                (inf, 2.0), (inf, -2.0), (-inf, 3.0), (0.5, inf), (2.0, inf), (0.5, -inf),
                (-1.0, inf), (nan, 1.0), (0.08, 840.0), (1.2, 840.0), (10.0, 400.0),
                (0.75, 13.0), (0.96, 104.0), (1.37, 0.35), (2.0, -1074.0), (2.0, -1075.0),
                (10.0, 308.0), (10.0, 309.0), (1e-300, 1e-300), (3.0, 1.0 / 3.0),
                (0.5, 1e308), (2.0, -1e308), (2.0, 1e308), (0.5, -1e308), (-1.0, 1e308),
                (0.9999999999999999, 2.0**63), (1.0000000000000002, 2.0**63),
                (0.9999999999999999, 2.0**62), (2.0, 1023.9999999999999), (2.0, 1024.0),
                (1e308, 2.0), (-1e308, 2.0)],
        "sin": [(0.0,), (-0.0,), (1e-300,), (1.5707963267948966,), (3.141592653589793,),
                (0.7853981633974483,), (0.7853981633974484,), (-2.829,), (1048576.0,),
                (1048577.0,), (inf,), (nan,)],
        "cos": [(0.0,), (-0.0,), (1.5707963267948966,), (3.141592653589793,),
                (0.7853981633974483,), (-5.85436,), (9.17764,), (-1048576.0,), (-inf,)],
        "atan2": [(0.0, 0.0), (-0.0, 0.0), (0.0, -0.0), (-0.0, -0.0), (1.0, 0.0), (-1.0, -0.0),
                  (0.0, -1.0), (-0.0, -1.0), (1.0, 1.0), (1.0, -1.0), (-1.0, -1.0),
                  (inf, inf), (inf, -inf), (-inf, inf), (1.0, inf), (-1.0, inf), (1.0, -inf),
                  (-1.0, -inf), (inf, 1.0), (-inf, -1.0), (nan, 1.0), (1.0, nan),
                  (1e-300, 1e300), (1e300, 1e-300)],
        "asin": [(0.0,), (-0.0,), (1.0,), (-1.0,), (0.5,), (1.0000000000000002,), (nan,)],
        "acos": [(0.0,), (1.0,), (-1.0,), (0.5,), (-1.0000000000000002,), (nan,)],
        "tanh": [(0.0,), (-0.0,), (1e-300,), (22.0,), (22.5,), (-30.0,), (0.17,), (nan,)],
    }
    # fmt: on
    rng = random.Random(20261211)
    draws: dict[str, list[tuple[float, ...]]] = {
        "exp": [(rng.uniform(-745.0, 709.0),) for _ in range(24)]
        + [(rng.uniform(-1.0, 1.5),) for _ in range(24)],
        "expm1": [(rng.uniform(-2.0, 2.0),) for _ in range(32)],
        "log": [(math.exp(rng.uniform(-700.0, 700.0)),) for _ in range(24)]
        + [(rng.uniform(0.002, 310.0),) for _ in range(24)],
        "log2": [(rng.uniform(0.001, 1000.0),) for _ in range(8)],
        "log10": [(rng.uniform(0.001, 1000.0),) for _ in range(8)],
        "pow": [(rng.uniform(0.05, 1.3), float(rng.randint(3, 900))) for _ in range(24)]
        + [(rng.uniform(0.01, 2.0), rng.uniform(-40.0, 40.0)) for _ in range(24)],
        "sin": [(rng.uniform(-10.0, 10.0),) for _ in range(32)]
        + [(rng.uniform(-1e6, 1e6),) for _ in range(8)],
        "cos": [(rng.uniform(-10.0, 10.0),) for _ in range(32)]
        + [(rng.uniform(-1e6, 1e6),) for _ in range(8)],
        "atan2": [(rng.uniform(-5.0, 5.0), rng.uniform(-5.0, 5.0)) for _ in range(32)],
        "asin": [(rng.uniform(-1.0, 1.0),) for _ in range(24)],
        "acos": [(rng.uniform(-1.0, 1.0),) for _ in range(24)],
        "tanh": [(rng.uniform(-3.0, 3.0),) for _ in range(24)],
    }
    cases: list[dict[str, object]] = []
    for name, fn in functions.items():
        for args in edges[name] + draws[name]:
            case: dict[str, object] = {"function": name, "args": [_bits(a) for a in args]}
            try:
                case["expected"] = _bits(fn(*args))
            except ValueError:
                case["error"] = "domain"
            except OverflowError:
                case["error"] = "range"
            cases.append(case)
    case_dir = VECTOR_ROOT / "detmath" / "known-answers"
    case_dir.mkdir(parents=True, exist_ok=True)
    meta = {"spec_version": "0.17.0", "family": "detmath", "tier": "bit-exact", "cases": cases}
    (case_dir / "params.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    print(f"wrote vectors/detmath/known-answers ({len(cases)} cases)")


def write_t2_bla_cases() -> None:
    """BLA at T2 (spec/deep-zoom.md "BLA at T2", 0.10.0): Mandelbrot(bla=True) past zoom
    290. Each frame was added for a rule a port could get wrong and was checked to fail
    under a one-rule change of the reference; the table itself on four frames, every
    frame's dc bound exponent. The table rules no natural frame reaches (the dc term, each
    dead-rule cap, radii below the double range, the merge's branch order) are pinned by
    the crafted t2-steps/bla-* cases."""

    def bla(name: str, viewport: Viewport, size: tuple[int, int], max_iter: int, **kw: Any) -> None:
        write_fractal_case(
            "mandelbrot",
            name,
            Mandelbrot(max_iter=max_iter, escape_radius=1000.0, bla=True),
            {"max_iter": max_iter, "escape_radius": 1000.0, "bla": True},
            viewport,
            size,
            spec_version="0.10.0",
            small_orbits=True,
            bla=True,
            **kw,
        )

    offaxis = Viewport(P830_CENTER, "3e-997", 996.5)
    # The p830 minibrot at 1e996.5, off its axis: skips of hundreds of steps between the small
    # returns every 830 (one small sample is normal as a float64: its spans are dead), and
    # the distance estimate carried through each skip.
    bla("t2-bla-p830-offaxis-zoom996-16", offaxis, (16, 16), 11620, distance=True, bla_table_x=True)
    # One column (every dc.re is 0) stopped at 1000 iterations: skips near the end must fit;
    # at 997 a cap one too loose takes a skip too many.
    bla("t2-bla-p830-cap1000-1x16", offaxis, (1, 16), 1000)
    bla("t2-bla-p830-cap997-1x16", offaxis, (1, 16), 997)
    # Just past T1, 9x9: the reference escapes at 504 = 63 * 8, so the center pixel (delta
    # and dc both 0) skips onto the escape; the zero column and row skip with a zero part.
    bla(
        "t2-bla-p830-escape-zoom300-9",
        Viewport(P830_CENTER, "3e-301", 300.0),
        (9, 9),
        11620,
        bla_table_x=True,
    )
    # The same place with a reference that escapes at 503 = 7 mod 8: the table stops at k*,
    # not at the orbit's end (507), or the center pixel skips over the escape.
    bla(
        "t2-bla-p830-escape7-zoom300-9",
        Viewport(P830_CENTER, "1e-300", 300.0),
        (9, 9),
        11620,
        bla_table_x=True,
    )
    # A reference that shrinks toward 0: A underflows to 0 on the spans that start there.
    bla("t2-bla-a0-zoom300-4", Viewport("1e-90", "0", 300.5), (4, 4), 250, bla_table_x=True)
    # A center 1e-812 from the p830 nucleus: Z_830 is small and subnormal as a float64.
    bla(
        "t2-bla-p830-subnormal-zoom835-8",
        Viewport(_decimal_sum(P830_CENTER, "1e-812"), "0", 835.0),
        (8, 8),
        6000,
    )
    # The needle's tip at 1e1000: spans whose |A|, |B| pass 2^960 are dead.
    bla("t2-bla-tip-zoom1000-8", Viewport(_decimal_sum("-2", "1e-600"), "0", 1000.0), (8, 8), 6000)
    # A 1x1 frame on the nucleus: every delta is 0, so there is no dc bound at all.
    bla("t2-bla-p830-1x1", Viewport(P830_CENTER, "0", 996.5), (1, 1), 11620)
    # An off-center reference whose offset lifts the bound an octave (2^-3307, not 2^-3308).
    bla(
        "t2-bla-offref-p830-zoom996-8",
        Viewport(
            _decimal_sum(P830_CENTER, "6e-997"),
            "-6e-997",
            996.5,
            reference_re=P830_CENTER,
            reference_im="0",
        ),
        (8, 8),
        11620,
    )
    # Heaton Fractal's p135310 nucleus at 1e320: 200,000 iterations, fifteen levels; and the
    # same frame about a truncated center, whose complex reference pins each skip's order of
    # operations (the frames above are near the real axis).
    bla("t2-bla-hf-p135310-zoom320-8", Viewport(*P135310_HF, 320.0), (8, 8), 200000)
    bla(
        "t2-bla-hf-p135310-complex-zoom320-8",
        Viewport(P135310_HF[0][:333], P135310_HF[1][:332], 320.0),
        (8, 8),
        200000,
    )


def write_t2_step_cases() -> None:
    """T2's rare branches on crafted orbits and pixels (spec/deep-zoom.md "T2", 0.10.0):
    the internal loop (perturbation_t2.perturb_t2 / PerturbationT2.Perturb) run on a
    stated orbit and small table, every output bit for bit -- the paths no natural frame
    reaches (the 960-binade gap guards, a sample past 2^900)."""
    from heaton_life.core import floatexp as fx
    from heaton_life.core.bignum import OrbitX, SmallSamples
    from heaton_life.fractal.bla import build_table_t2, table_words_x
    from heaton_life.fractal.perturbation_t2 import XPair, perturb_t2

    def x(value: tuple[float, int]) -> list[Any]:
        return [_bits(value[0]), int(value[1])]

    def orbit(
        samples: list[complex], small: list[tuple[int, tuple[float, int], tuple[float, int]]]
    ) -> OrbitX:
        return OrbitX(
            np.array(samples, dtype=np.complex128),
            SmallSamples(
                np.array([row[0] for row in small], dtype=np.int64),
                np.array([row[1][0] for row in small], dtype=np.float64),
                np.array([row[1][1] for row in small], dtype=np.int64),
                np.array([row[2][0] for row in small], dtype=np.float64),
                np.array([row[2][1] for row in small], dtype=np.int64),
            ),
        )

    def orbit_json(o: OrbitX) -> dict[str, Any]:
        return {
            "samples": [[_bits(z.real), _bits(z.imag)] for z in o.samples],
            "small": [
                [int(i), _bits(float(rm)), int(re), _bits(float(im)), int(ie)]
                for i, rm, re, im, ie in zip(
                    o.small.index,
                    o.small.re_m,
                    o.small.re_e,
                    o.small.im_m,
                    o.small.im_e,
                    strict=True,
                )
            ],
        }

    def pair(p: tuple[tuple[float, int], tuple[float, int]] | None) -> XPair | None:
        if p is None:
            return None
        return XPair(
            np.array([p[0][0]]),
            np.array([p[0][1]], dtype=np.int64),
            np.array([p[1][0]]),
            np.array([p[1][1]], dtype=np.int64),
        )

    def case(
        name: str,
        ref: OrbitX,
        rebase: OrbitX | None,
        delta0: tuple[tuple[float, int], tuple[float, int]] | None,
        delta_c: tuple[tuple[float, int], tuple[float, int]] | None,
        max_iter: int,
        radius: float,
        derivative: tuple[tuple[tuple[float, int], tuple[float, int]], tuple[float, int] | None]
        | None = None,
        expect_paths: tuple[str, ...] = (),
        bla_dc: int | None | bool = False,  # False: no table; else the dc bound exponent
    ) -> None:
        stats: dict[str, int] = {}
        der = None if derivative is None else (pair(derivative[0]), derivative[1])
        table = None
        if bla_dc is not False:
            samples = ref.samples[: max_iter + 1]
            small = np.zeros(samples.size, dtype=bool)
            small[ref.small.index[ref.small.index < samples.size]] = True
            table = build_table_t2(samples, small, radius, None if bla_dc is None else int(bla_dc))
        result = perturb_t2(
            ref,
            pair(delta0),
            pair(delta_c),
            max_iter,
            radius,
            rebase_orbit=rebase,
            derivative=der,
            stats=stats,  # type: ignore[arg-type]
            table=table,
        )
        for path in expect_paths:
            assert stats.get(path, 0) > 0, f"t2-steps/{name}: {path} never ran"
        meta = {
            "spec_version": "0.10.0",
            "family": "t2-steps",
            "tier": "bit-exact",
            "orbit": orbit_json(ref),
            "rebase_orbit": None if rebase is None else orbit_json(rebase),
            "delta0": None if delta0 is None else [x(delta0[0]), x(delta0[1])],
            "delta_c": None if delta_c is None else [x(delta_c[0]), x(delta_c[1])],
            "derivative": None
            if derivative is None
            else {
                "d0": [x(derivative[0][0]), x(derivative[0][1])],
                "add": None if derivative[1] is None else x(derivative[1]),
            },
            "max_iter": max_iter,
            "escape_radius": radius,
            "paths": list(expect_paths),
            "expected": {
                "count": int(result.counts[0]),
                "final": [_bits(float(result.final[0].real)), _bits(float(result.final[0].imag))],
                "derivative": [
                    _bits(float(result.dr[0])),
                    _bits(float(result.di[0])),
                    int(result.d_exponent[0]),
                ],
            },
        }
        if table is not None:
            # BLA at T2: the table (T1's layout plus the radii's exponents) and the skips.
            meta["bla"] = {"dc_exponent": None if bla_dc is None else int(bla_dc)}
            meta["expected"]["applications"] = int(result.applications[0])
            words = table_words_x(table)  # every NaN written as the one canonical quiet NaN
            meta["expected"]["table"] = [
                _bits(float(w)) for w in np.where(np.isnan(words), np.nan, words)
            ]
        case_dir = VECTOR_ROOT / "t2-steps" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        (case_dir / "params.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
        print(f"wrote vectors/t2-steps/{name}")

    zero = (0.0, 0)

    def fx_double(value: tuple[float, int]) -> float:
        return fx.to_double(value)

    # Samples near 2^40 under an escape radius of 2^60: a delta grows ~41 binades a step,
    # so a pixel started thousands of binades down escapes within a few dozen iterations
    # and its final z and derivative carry every step's bits. The rebase orbit starts at an
    # exact zero (a small index, as Mandelbrot's does).
    grow = [
        complex(3, 4) * 2.0**38,
        complex(-5, 12) * 2.0**36,
        complex(8, -15) * 2.0**36,
        complex(-7, -24) * 2.0**35,
        complex(20, 21) * 2.0**35,
    ] * 8
    ref = orbit(grow, [])
    rebase = orbit([0j, *grow], [(0, zero, zero)])
    radius = 2.0**60
    # A delta 2000 binades below its delta_c: a fast step would need delta_c / 2^E ~ 2^2000,
    # so the step runs in floatexp (the guard against dcS overflowing).
    case(
        "delta-gap",
        ref,
        rebase,
        ((1.0, -3000), (1.5, -3001)),
        ((1.0, -1000), (1.25, -1000)),
        60,
        radius,
        expect_paths=("slow_gap",),
    )
    # A derivative 3000 binades below the ps it adds: its update runs in floatexp.
    case(
        "derivative-gap",
        ref,
        rebase,
        ((1.0, -800), (-1.75, -801)),
        None,
        60,
        radius,
        derivative=(((1.0, -4000), zero), (1.0, -1000)),
        expect_paths=("d_slow_gap",),
    )
    # A sample past 2^900 (a huge Julia center) goes through the table like a small one:
    # the step, the derivative update, and the escape test there run in floatexp, which
    # cannot overflow. The huge sample at index 0 multiplies the delta up from 2^-1000.
    huge = orbit(
        [0j, *grow],
        [(0, (1.5, 950), (1.25, 949))],
    )
    case(
        "huge-sample",
        huge,
        rebase,
        ((1.0, -1000), (1.0, -1001)),
        None,
        60,
        radius,
        derivative=(((1.0, -1000), zero), (1.0, -1000)),
        expect_paths=("slow_small", "d_slow_small"),
    )
    # The final z is to_double of each component: a landing on a huge sample escapes with
    # an infinite part beside a part that underflows to -0.0, and both keep their bits.
    for name, re_x, im_x in (
        ("final-inf-imaginary", (-1.0, -2000), (1.25, 1100)),
        ("final-inf-real", (1.5, 1100), (-1.0, -2000)),
    ):
        landing = orbit(
            [complex(0.5, 0.5), complex(fx_double(re_x), fx_double(im_x))],
            [(1, re_x, im_x)],
        )
        case(
            name,
            landing,
            rebase,
            ((1.0, -3000), (1.0, -3001)),  # below the tiny part, which underflows to -0.0
            None,
            5,
            radius,
            derivative=(((1.0, -1000), zero), None),
            expect_paths=("escape_small",),
        )

    # BLA at T2 on crafted tables (spec/deep-zoom.md "BLA at T2"). Samples of 0.5 make every
    # A = 1 and B = the step count, so with dc bound 2^-60 the level radii are exactly 57,
    # 49, 33 and 1 (x 2^-60), then 0. A pixel starting at |delta| = 57 x 2^-60, level 0's
    # radius itself, must take no skip: the radius test is strict.
    tie = orbit([complex(0.5, 0.0)] * 128 + [complex(1e10, 0.0)], [])
    case(
        "bla-radius-tie",
        tie,
        None,
        ((1.78125, -55), zero),  # 57 x 2^-60
        ((1.0, -2000), zero),
        200,
        1000.0,
        bla_dc=-60,
    )
    # A complex orbit turning at |Z| = 0.6: skips with complex A and B, the distance
    # derivative through each (started at a nonzero d), then the 2^40 samples to an escape.
    # Every regrouping of a skip's delta' or d' sums changes the final z or (dw, dE) here.
    turning = [  # |Z| = 0.6 as decimal literals (no libm), around the circle
        complex(0.36, 0.48),
        complex(-0.48, 0.36),
        complex(0.6, 0.0),
        complex(-0.36, -0.48),
        complex(0.0, 0.6),
        complex(0.48, -0.36),
        complex(-0.6, 0.0),
        complex(0.0, -0.6),
    ] * 12
    case(
        "bla-complex-skip",
        orbit(turning + grow, []),
        None,
        None,
        ((1.25, -3000), (-1.5, -3001)),
        400,
        radius,
        derivative=(((1.5, -3000), (-1.25, -3001)), (1.5, -3000)),
        expect_paths=("bla_skip",),
        bla_dc=-2999,
    )
    # Each case below was checked to fail under a one-rule change of the reference.
    tiny = (1.0, -3000)
    # Radii below the double range: a span after 64 steps of |2Z| = 2^14 has radius near
    # eps 2^-399 / 2^927; float64 radii, or |delta| rounded to a double, take other skips.
    case(
        "bla-deep-radius",
        orbit(
            [2.0**13 + 0j] * 64
            + [1.0 + 0j] * 31
            + [2.0**-399 + 0j]
            + [1.0 + 0j] * 32
            + [1e30 + 0j],
            [],
        ),
        None,
        ((1.0, -1200), zero),
        (tiny, zero),
        200,
        radius,
        bla_dc=-3000,
    )
    # A small index (an exact 0) where |A_x| = 0 meets num <= 0: the merge tests num > 0
    # before |A_x| = 0, so no span crosses the small index.
    case(
        "bla-branch-order",
        orbit(
            [2.0**-300 + 0j] * 8 + [0j] + [2.0**-300 + 0j] * 7 + [1.0 + 0j] * 16 + [1e30 + 0j],
            [(8, zero, zero)],
        ),
        None,
        (tiny, zero),
        (tiny, zero),
        200,
        1000.0,
        bla_dc=None,
    )
    # The dead rule entry by entry: |A| exactly 2^960 (dead), |A| = 2^968 alone past the cap,
    # |A| = 2^952 (live), and |B| near 2^987 alone past it.
    case(
        "bla-dead-rules",
        orbit(
            [2.0**119 + 0j] * 8
            + [2.0**120 + 0j] * 8
            + [2.0**118 + 0j] * 8
            + [2.0**-399 + 0j]
            + [2.0**140 + 0j] * 7
            + [2.0**300 + 0j],
            [],
        ),
        None,
        (tiny, zero),
        (tiny, zero),
        100,
        2.0**200,
        bla_dc=None,
    )
    # A parent reads its children's radii after the dead rule.
    case(
        "bla-dead-before-merge",
        orbit([1.1 * 2.0**14 + 0j] * 64 + [2.0**-10 + 0j] * 64 + [1e30 + 0j], []),
        None,
        (tiny, zero),
        (tiny, zero),
        200,
        radius,
        bla_dc=-3000,
    )
    # The dc term is |B_x| 2^k with B_x the left child's: siblings here differ.
    case(
        "bla-dc-left-child",
        orbit(([0.5 + 0j] * 8 + [0.25 + 0j] * 8) * 8 + [1e10 + 0j], []),
        None,
        (tiny, zero),
        ((1.0, -2000), zero),
        200,
        1000.0,
        bla_dc=-60,
    )
    # A pixel that would escape at max_iter + 1 counts -1, with and without a table.
    ends = orbit([0.5 + 0j] * 128 + [1e30 + 0j], [])
    case("loop-end", ends, None, (tiny, zero), (tiny, zero), 127, 1000.0)
    case("bla-loop-end", ends, None, (tiny, zero), (tiny, zero), 127, 1000.0, bla_dc=-3000)
    # A skip from a gap-guard state (delta 2000 binades below delta_c, parts 2000 apart):
    # in floatexp, then (w, E) split afresh from delta'.
    case(
        "bla-dc-bad",
        orbit([4.0 + 0j] * 1100, []),
        None,
        ((1.0, -5000), zero),
        ((1.0, -5000), tiny),
        1060,
        1000.0,
        bla_dc=-3000,
    )


def write_t2_cases() -> None:
    """T2 (spec/deep-zoom.md "T2", 0.10.0): counts, statuses and distances past zoom 290,
    with the orbits' lengths and small samples pinned."""

    def mandelbrot(
        name: str, viewport: Viewport, size: tuple[int, int], max_iter: int, **kw: Any
    ) -> None:
        write_fractal_case(
            "mandelbrot",
            name,
            Mandelbrot(max_iter=max_iter, escape_radius=1000.0),
            {"max_iter": max_iter, "escape_radius": 1000.0},
            viewport,
            size,
            spec_version="0.10.0",
            small_orbits=True,
            **kw,
        )

    def julia(
        name: str, c: complex, viewport: Viewport, size: tuple[int, int], max_iter: int, **kw: Any
    ) -> None:
        write_fractal_case(
            "julia",
            name,
            Julia(c=c, max_iter=max_iter, escape_radius=1000.0),
            {"c_re": c.real, "c_im": c.imag, "max_iter": max_iter, "escape_radius": 1000.0},
            viewport,
            size,
            spec_version="0.10.0",
            small_orbits=True,
            **kw,
        )

    # HF's p135310 nucleus at zoom 320, where T1's float64 deltas fail.
    mandelbrot("t2-hf-p135310-zoom320-8", Viewport(*P135310_HF, 320.0), (8, 8), 200000, status=True)
    # A period-830 nucleus near -2 at zoom 996.5: floatexp steps and tests every 830
    # iterations, rebases there; on the axis, off it, and with the distance estimate.
    mandelbrot("t2-p830-zoom996-16", Viewport(P830_CENTER, "0", 996.5), (16, 16), 11620)
    mandelbrot(
        "t2-p830-offaxis-zoom996-16",
        Viewport(P830_CENTER, "3e-997", 996.5),
        (16, 16),
        11620,
        distance=True,
    )
    # An off-center reference at T2: the p830 nucleus iterates, the center sits a few
    # pixels away (the exact decimal difference, rounded once to floatexp).
    mandelbrot(
        "t2-offref-p830-zoom996-8",
        Viewport(
            _decimal_sum(P830_CENTER, "1.12e-997"),
            "-7.1e-998",
            996.5,
            reference_re=P830_CENTER,
            reference_im="0",
        ),
        (8, 8),
        11620,
    )
    # Julia c = i near a preimage of 0 (sqrt(-i) + 3e-322): the reference passes 1e-321
    # of 0 at index 1, the pixels' deltas square to 1e-642 and rebase onto the critical
    # orbit there -- T1's Julia limit, which T2 lifts.
    julia(
        "t2-julia-i-preimage-zoom320-16",
        1j,
        Viewport(*JULIA_I_PREIMAGE, 320.0),
        (16, 16),
        4000,
        distance=True,
    )
    # The basilica (c = -1), whose critical orbit is exactly 0 at every other index: inside,
    # a delta squares past 2^-(2^31) and meets the floor (every pixel interior, as direct
    # iteration says); on its boundary at the golden ratio (its beta fixed point), pixels
    # escape while landing on those exact zeros.
    julia(
        "t2-julia-basilica-interior-zoom300-4", -1 + 0j, Viewport("0.1", "0", 300.0), (4, 4), 3000
    )
    julia(
        "t2-julia-basilica-phi-zoom320-16",
        -1 + 0j,
        Viewport(GOLDEN_RATIO, "0", 320.0),
        (16, 16),
        3000,
        distance=True,
    )
    # Julia c = i at zoom 400, 2.3 and -1.7 pixels off a preimage of 0: pixel differences
    # square to ~ps^2 there, so the orbits run at twice the frame's precision (at the
    # frame's own precision 45 of these 144 counts come out wrong); and a frame centered at
    # 0 itself, with the distance estimate starting from a small index 0.
    julia(
        "t2-julia-i-precision-zoom400-12", 1j, Viewport(*_julia_i_offset(400.0, 12)), (12, 12), 5000
    )
    # The same rule at T1 (0.10.0 moved T1 Julia orbits to twice the zoom as well): at
    # zoom 100 the frame's own precision gets 51 of these 144 counts wrong. The orbits
    # ship with the case, as every T1 case's do.
    write_fractal_case(
        "julia",
        "t1-julia-i-precision-zoom100-12",
        Julia(c=1j, max_iter=5000, escape_radius=1000.0),
        {"c_re": 0.0, "c_im": 1.0, "max_iter": 5000, "escape_radius": 1000.0},
        Viewport(*_julia_i_offset(100.0, 12)),
        (12, 12),
        orbit_kind="julia",
        spec_version="0.10.0",
    )
    julia(
        "t2-julia-i-center0-zoom400-12",
        1j,
        Viewport("0", "0", 400.0),
        (12, 12),
        5000,
        distance=True,
    )
    # An odd frame: its center column's delta has a zero real part, which must not force
    # the slow step (only nonzero components meet the 960-binade gap rule).
    mandelbrot("t2-p830-offaxis-zoom996-9", Viewport(P830_CENTER, "3e-997", 996.5), (9, 9), 11620)


def _julia_i_offset(zoom: float, width: int) -> tuple[str, str, float]:
    """sqrt(-i) moved (2.3, -1.7) pixels of a ``width``-wide frame at ``zoom``, to zoom + 60
    places (decimal arithmetic, correctly rounded, the same everywhere)."""
    import decimal

    with decimal.localcontext() as ctx:
        ctx.prec = int(zoom) + 200
        half = decimal.Decimal(2).sqrt() / 2
        ps = decimal.Decimal(4) / width * decimal.Decimal(10) ** decimal.Decimal(repr(-zoom))
        re_text = str(half + decimal.Decimal("2.3") * ps)
        im_text = str(-half - decimal.Decimal("1.7") * ps)
    places = int(zoom) + 60
    return (
        re_text[: re_text.index(".") + 1 + places],
        im_text[: im_text.index(".") + 1 + places],
        zoom,
    )


def _decimal_sum(a: str, b: str) -> str:
    import decimal

    with decimal.localcontext() as ctx:
        ctx.prec = 2000
        return str(decimal.Decimal(a) + decimal.Decimal(b))


def write_location_cases() -> None:
    """spec/locations.md: one input file per case beside params.json, which holds the
    expected record (centers, budgets, references, formats and warnings exact;
    half_height_log10 within the relative epsilon) and the viewports of three frames --
    or ``"error": true`` for a file the importer must refuse."""
    from heaton_life.fractal import locations

    root = VECTOR_ROOT / "locations"
    parsers = {
        "kfr": locations.parse_kfr,
        "f3": locations.parse_fraktaler3,
        "hf-preset": locations.parse_hf_preset,
        "hf-result": locations.parse_hf_result,
        "hf-journal": locations.parse_hf_journal,
    }
    frames = [(512, 512), (1920, 1080), (1080, 1920)]

    def write(name: str, fmt: str, filename: str, text: str) -> None:
        case_dir = root / name
        case_dir.mkdir(parents=True, exist_ok=True)
        (case_dir / filename).write_bytes(text.encode("utf-8"))
        meta: dict[str, Any] = {
            "spec_version": "0.5.0",
            "family": "locations",
            "tier": "epsilon",
            "epsilon": 1e-12,
            "format": fmt,
            "input": filename,
        }
        try:
            loc = parsers[fmt](text)
        except ValueError:
            meta["error"] = True
        else:
            meta["expected"] = {
                "center_re": loc.center_re,
                "center_im": loc.center_im,
                "half_height_log10": loc.half_height_log10,
                "format": loc.format,
                "max_iter": loc.max_iter,
                "reference": list(loc.reference) if loc.reference else None,
                "warnings": list(loc.warnings),
            }
            meta["viewports"] = (
                []
                if loc.half_height_log10 is None
                else [
                    {"size": list(size), "zoom_log10": loc.viewport(size).zoom_log10}
                    for size in frames
                ]
            )
        (case_dir / "params.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
        print(f"wrote vectors/locations/{name}")

    crlf = "\r\n"
    write(
        "kfr-as-kf-writes",
        "kfr",
        "input.kfr",
        crlf.join(
            [
                "Re: -0.743643887037158704752191506114774",
                "Im: 0.131825904205311970493132056385139",
                "Zoom: 1.59738E15",
                "Iterations: 23832",
                "IterDiv: 0.010000",
                "SmoothMethod: 0",
                "ColorMethod: 7",
                "Differences: 3",
                "ColorOffset: 0",
                "RotateAngle: 0",
                "StretchAngle: 0",
                "StretchAmount: 0",
                "ImagPointsUp: 1",
                "Version: 2.15.5.2",
                "",
            ]
        ),
    )
    # A byte-order mark before the first key; '=' as well as ':'; a later duplicate
    # wins; no ImagPointsUp, so KF's axis points down and the view is mirrored here.
    write(
        "kfr-hand-edited",
        "kfr",
        "input.kfr",
        "﻿Re: -0.9\n; a hand-edited location\n# another comment\n\n"
        "  IM:  2.0E-2   \nre = -7.5e-1\nzoom: 2.5e6\niterations: 1e6\n"
        "Rotate: 0\nRatio: 360.0\nno separator here\n",
    )
    write(
        "kfr-transforms",
        "kfr",
        "input.kfr",
        "Re: -1.256640726\nIm: 0.382386261\nZoom: 2.5e6\nRotateAngle: 30\n"
        "StretchAmount: 0.5\nImagPointsUp: 0\n",
    )
    write(
        "kfr-legacy-rotate",
        "kfr",
        "input.kfr",
        "Re: 0.25\nIm: 0\nZoom: 100\nRotate: 12.5\nRatio: 360\nImagPointsUp: 1\n",
    )
    write(
        "kfr-legacy-ratio",
        "kfr",
        "input.kfr",
        "Re: 0.25\nIm: 0\nZoom: 100\nRotate: 0\nRatio: 177\nImagPointsUp: 1\n",
    )
    write("kfr-no-zoom", "kfr", "input.kfr", "Re: 0.25\rIm: -0.5\r")
    write("kfr-missing-im", "kfr", "input.kfr", "Re: 0.25\nZoom: 100\n")
    write("kfr-zero-zoom", "kfr", "input.kfr", "Re: 0.25\nIm: 0\nZoom: 0\n")
    write("kfr-fractional-iterations", "kfr", "input.kfr", "Re: 0.25\nIm: 0\nIterations: 12.5\n")
    write("kfr-iterations-too-large", "kfr", "input.kfr", "Re: 0.25\nIm: 0\nIterations: 1e19\n")

    # Fraktaler-3 1.x-3.0 as it saves: default-valued keys left out (location.imag = 0
    # here, and the reference's imaginary part, equal to the location's), and every
    # string of 68 or more characters streamed as toml11 v3 wraps it at F3's setw(70): a
    # triple quote, 69-character chunks each ending in a line-ending backslash, the last
    # (shorter) chunk, then a backslash line-end and the closer. F3 3.1 writes one line.
    def toml11(key: str, value: str) -> str:
        width = 70
        if len(value) + 2 < width:
            return f'{key} = "{value}"\n'
        chunks = []
        rest = value
        while rest:
            if len(rest) < width:
                chunks.append(rest)
                rest = ""
            else:
                take = width - 2 if rest[width - 2] == "\\" else width - 1
                chunks.append(rest[:take] + "\\\n")
                rest = rest[take:]
        return f'{key} = """\n' + "".join(chunks) + '\\\n"""\n'

    deep_real = (
        "-1.74729959900110572326271032446002389901129253352095659370780511065"
        "03972284717236823618219405542157081921765913744437023107"
    )
    write(
        "f3-as-f3-writes",
        "f3",
        "input.f3.toml",
        'program = "fraktaler-3"\nversion = "3"\n'
        + toml11("location.real", deep_real)
        + toml11("location.zoom", "2.15e2836")
        + toml11("reference.real", deep_real[:-3] + "123")
        + "bailout.iterations = 16777216\nbailout.escape_radius = 625.0\n",
    )
    write(
        "f3-3.1-single-line",
        "f3",
        "input.f3.toml",
        f'program = "fraktaler-3"\nversion = "3.1"\nlocation.real = "{deep_real}"\n'
        'location.imag = "-0.0000000000000000000001"\nlocation.zoom = "2.15e2836"\n',
    )
    # An escaped quote run inside a multi-line string in a skipped array table: the
    # string does not end there, so its "[location] real = 9" lines are text, not keys.
    write(
        "f3-escaped-quotes",
        "f3",
        "input.f3.toml",
        'program = "fraktaler-3"\nlocation.real = "-0.75"\n\n[[formula]]\n'
        'note = """see \\"""\n[location]\nreal = "9"\n"""\n',
    )
    write(
        "f3-sections",
        "f3",
        "input.f3.toml",
        '# a hand-written file\n[location]\nreal = "-7.5e-1"  # the neck, "quoted"\n'
        "imag = '0.1'\nzoom = 1_000.5\n[transform]\nreflect = true\nrotate = 15\n"
        "stretch_amount = 0.5\nexponential_map = true\n"
        '[[history]]\nreal = "9"\nnote = """\nreal = 5\n"""\n[image]\nwidth = 1920\ncolors = [1, 2]\n',
    )
    write("f3-defaults", "f3", "input.f3.toml", 'program = "fraktaler-3"\nlocation.imag = "0.5"\n')
    write("f3-not-a-location", "f3", "input.f3.toml", "[image]\nwidth = 1920\n")

    write(
        "hf-preset-envelope",
        "hf-preset",
        "input.json",
        json.dumps(
            {
                "formatVersion": 1,
                "id": "B2E1D0C9-8A76-4F54-B321-0E9D8C7B6A55",
                "name": "Seahorse Valley",
                "settings": {
                    "location": {
                        "baseHalfHeight": "1.0",
                        "centerImag": "1.31825904205311970493132056385139E-1",
                        "centerReal": "-0.743643887037158704752191506114774",
                        "name": "Seahorse Valley",
                    },
                    "quality": {"height": 1080, "maxIterationsOverride": 60000, "width": 1920},
                    "zoom": {"startDepthLog10": 0, "targetDepthLog10": 30},
                },
            },
            indent=2,
            sort_keys=True,
        ),
    )
    # A bare settings object with no zoom group: no scale (HF would use its app default).
    write(
        "hf-settings-bare",
        "hf-preset",
        "input.json",
        json.dumps(
            {
                "location": {"baseHalfHeight": "1.25", "centerImag": "0.0", "centerReal": "-0.5"},
                "quality": {},
            }
        ),
    )
    write(
        "hf-preset-no-half-height",
        "hf-preset",
        "input.json",
        json.dumps({"location": {"centerImag": "0.0", "centerReal": "-0.5"}}),
    )
    write(
        "hf-result",
        "hf-result",
        "input.txt",
        "# Heaton Fractal DeepZoomSearch result\n# period 998 minibrot nucleus, depth 1e15.2\n"
        "# verified: does not escape in 4,000 iterations at 2 limbs\n\n"
        "re = -7.436438870371588707780645434936425750476e-1\n"
        "im\t=\t0.1318259042053122928210973548747672652630",
    )
    write("hf-result-no-depth", "hf-result", "input.txt", "re = 0.25\r\nim = -0.5\r\n")
    # The deepest seed wins, the latest among equals -- not the last line; lines that are
    # not seeds (a numeric real, NaN, a torn write) are skipped.
    write(
        "hf-journal",
        "hf-journal",
        "input.jsonl",
        '{"depthLog10": 3.5, "elapsedSeconds": 1, "imaginary": "0.1", "period": 3, '
        '"real": "-0.1", "round": 0}\n'
        '{"depthLog10": 12.25, "elapsedSeconds": 9, "imaginary": "0.13182", "period": 58, '
        '"real": "-0.74364", "round": 1}\n'
        '{"depthLog10": 12.25, "elapsedSeconds": 11, "imaginary": "1.31825e-1", '
        '"navDepthLog10": 12.3, "period": 58, "real": "-0.743643", "round": 2}\n'
        '{"depthLog10": 11.0, "elapsedSeconds": 12, "imaginary": "0.2", "period": 7, '
        '"real": "-0.5", "round": 3}\n'
        '{"depthLog10": 99.0, "imaginary": "0.3", "real": -0.5}\n'
        '{"depthLog10": NaN, "imaginary": "0.3", "real": "-0.5"}\n'
        '{"depthLog10": 13.0, "imag',
    )


def write_png_io_cases() -> None:
    """PNG grid I/O (spec/png-io.md): decode pins. PNG bytes are per-encoder;
    the decoded grids are the cross-language contract — additive, run alone."""
    import io

    from PIL import Image

    from heaton_life.init import mergelife_to_png

    def rgb_png(arr: np.ndarray) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
        return buf.getvalue()

    values = (np.arange(4 * 5 * 3, dtype=np.uint32) * 7 + 3) % 256
    grid = values.astype(np.uint8).reshape(4, 5, 3)

    def write(name: str, input_png: bytes, scale: int) -> None:
        case_dir = VECTOR_ROOT / "png-io" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        (case_dir / "input.png").write_bytes(input_png)
        (case_dir / "grid.png").write_bytes(rgb_png(grid))
        meta: dict[str, Any] = {
            "spec_version": SPEC_VERSION,
            "family": "png-io",
            "tier": "bit-exact",
            "kind": "decode",
            "scale": scale,
            "input": "input.png",
            "grid": {"file": "grid.png", "shape": [4, 5, 3]},
        }
        (case_dir / "params.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {case_dir.relative_to(REPO_ROOT)}")

    write("decode-scale1", mergelife_to_png(grid, 1), 1)
    write("decode-scale3", mergelife_to_png(grid, 3), 3)
    alpha = ((np.arange(4 * 5, dtype=np.uint32) * 13 + 1) % 256).astype(np.uint8)
    rgba = np.concatenate([grid, alpha.reshape(4, 5, 1)], axis=2)
    rgba_buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(rgba_buf, format="PNG")
    write("decode-rgba-dropped", rgba_buf.getvalue(), 1)


class _RecordingMandelbrot:
    """A Mandelbrot field that records each probe's (zoom, budget) for the zoom vectors."""

    def __init__(self, budget: int, asked: list[tuple[float, int]]) -> None:
        from heaton_life.fractal import Mandelbrot

        self._field = Mandelbrot(max_iter=budget)
        self._asked = asked
        self.budget = budget
        self.max_zoom_log10 = self._field.max_zoom_log10
        self.supports_distance = self._field.supports_distance

    def fields(self, size: tuple[int, int], viewport: object, **options: bool) -> object:
        self._asked.append((viewport.zoom_log10, self.budget))  # type: ignore[attr-defined]
        return self._field.fields(size, viewport, **options)  # type: ignore[arg-type]


def write_zoom_cases() -> None:
    """spec/zoom.md (0.13.0): the schedule, the plan's frame progress, zooms and speeds,
    the movie budgets, the survey's stations, its patience rule on synthetic probes, and
    whole surveys with real Mandelbrot probes (192 x 108). Floats as IEEE-754 bit
    patterns."""
    from heaton_life.fractal.engine import CARDIOID_OR_BULB, ESCAPED, EXHAUSTED
    from heaton_life.fractal.escape_fields import EscapeFields
    from heaton_life.fractal.movie import (
        UNIFORM,
        ZoomPlan,
        ZoomSchedule,
        probe_station,
        survey_stations,
    )
    from heaton_life.fractal.policy import measured_max_iter, movie_max_iter, need_at

    root = VECTOR_ROOT / "zoom"
    nan, inf = float("nan"), float("inf")

    def save(name: str, payload: dict[str, object]) -> None:
        case_dir = root / name
        case_dir.mkdir(parents=True, exist_ok=True)
        meta = {"spec_version": "0.13.0", "family": "zoom", "tier": "bit-exact", **payload}
        (case_dir / "params.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
        print(f"wrote vectors/zoom/{name}")

    # Schedules: resolved segments, then progress and speed at sampled times.
    schedule_rows = [
        ((3.0, 5.0, 5.0, 5.0), 30.0),
        ((3.0, 5.0, 5.0, 5.0), 10.0),
        ((3.0, 5.0, 5.0, 5.0), 119 / 24),
        ((0.0, 0.0, 0.0, 0.0), 10 / 24),
        ((0.0, 5.0, 0.0, 0.0), 20.0),
        ((1.0, 0.0, 0.0, 1.0), 2.0),
        ((5.0, 2.0, 0.5, 0.0), 363 / 60),
        ((5.0, 3.0, 0.5, 0.0), 57 / 50),
        ((1.1, 2.3, 3.7, 1.3), 7.3),
        ((nan, -1.0, inf, 0.25), 3.0),
        ((3.0, 5.0, 5.0, 5.0), 0.0),
        ((3.0, 5.0, 5.0, 5.0), -1.0),
        ((3.0, 5.0, 5.0, 5.0), nan),
        ((3.0, 5.0, 5.0, 5.0), inf),
        # Heaton Fractal's ease-out branch gives 1 + 2^-52 at the closing hold's start
        # (t = 2743/120 < D): the clamp.
        ((1.4, 0.6, 2.2, 1.2), 2887 / 120),
    ]
    schedules = []
    for segments, duration in schedule_rows:
        resolved = ZoomSchedule(*segments).resolved(duration)
        span = resolved.duration
        times = [-1.0, 0.0, span, span + 1.0]
        times += [span * k / 16 for k in range(1, 16)]
        times += [resolved.hold_start, resolved.hold_start + resolved.ease_in]
        times += [span - resolved.hold_end, span - resolved.hold_end - resolved.ease_out]
        samples = [
            {
                "t": _bits(t),
                "progress": _bits(resolved.progress(t)),
                "speed_fraction": _bits(resolved.speed_fraction(t)),
            }
            for t in times
        ]
        schedules.append(
            {
                "segments": [_bits(v) for v in segments],
                "duration": _bits(duration),
                "resolved": [
                    _bits(v)
                    for v in (
                        resolved.duration,
                        resolved.hold_start,
                        resolved.ease_in,
                        resolved.ease_out,
                        resolved.hold_end,
                        resolved.cruise,
                        resolved.effective_seconds,
                        resolved.peak_over_average,
                    )
                ],
                "samples": samples,
            }
        )
    save("schedules", {"schedules": schedules})

    # Plans: every frame's zoom and speed. The first three are the design review's
    # known answers (a closing hold an ulp short, and two overshoots past the end).
    plan_rows = [
        (0.0, 290.0, 120, 24, ZoomSchedule()),
        (0.0, 9000.0, 364, 60, ZoomSchedule(5.0, 2.0, 0.5, 0.0)),
        (0.0, 290.0, 58, 50, ZoomSchedule(5.0, 3.0, 0.5, 0.0)),
        (0.0, 4.0, 90, 30, UNIFORM),
        (0.0, 219.1498368433709, 601, 60, ZoomSchedule()),
        (-0.0, 12.5, 2, 1, UNIFORM),
        (30.0, 0.0, 97, 24, ZoomSchedule(1.0, 2.0, 1.0, 0.5)),
        (1.25, 1.25, 5, 30, ZoomSchedule()),
        (-3.0, 17.0, 250, 25, ZoomSchedule(1.1, 2.3, 3.7, 1.3)),
        (0.0, 50.0, 300, 60, ZoomSchedule(0.0, 5.0, 0.0, 0.0)),
        (0.0, 100.0, 2888, 120, ZoomSchedule(1.4, 0.6, 2.2, 1.2)),
    ]
    plans = []
    for start, end, frames, fps, schedule in plan_rows:
        plan = ZoomPlan(start, end, frames, fps, schedule)
        plans.append(
            {
                "start_zoom": _bits(start),
                "end_zoom": _bits(end),
                "frames": frames,
                "fps": fps,
                "schedule": [
                    _bits(v)
                    for v in (
                        schedule.hold_start,
                        schedule.ease_in,
                        schedule.ease_out,
                        schedule.hold_end,
                    )
                ],
                "progress": [_bits(plan.progress(f)) for f in range(frames)],
                "zooms": [_bits(z) for z in plan.zooms()],
                "speeds": [_bits(plan.speed(f)) for f in range(frames)],
            }
        )
    save("plans", {"plans": plans})

    # Budgets: movie_max_iter with and without a limit; need_at and measured_max_iter.
    eleven = 219.1498368433709  # Heaton Fractal's 11 Dimensions preset, limit 1,100,000
    ramp_rows = [(z, eleven, 1_100_000) for z in (0.0, 1.0, 30.0, 100.0, 200.0, eleven, 250.0)]
    ramp_rows += [(z, eleven, None) for z in (0.0, 30.0, eleven)]
    ramp_rows += [(z, 100.0, 1000) for z in (0.0, 2.0, 3.0, 50.0, 100.0)]
    ramp_rows += [(z, 9000.0, 2**31 - 1) for z in (0.0, 4500.0, 9000.0)]
    ramp_rows += [(z, 12.0, 1) for z in (0.0, 12.0)]
    ramp_rows += [(-2.0, 5.0, 7777)]
    budgets = [
        {
            "zoom": _bits(z),
            "target": _bits(t),
            "user_limit": u,
            "max_iter": movie_max_iter(z, t, u),
        }
        for z, t, u in ramp_rows
    ]
    knot_sets = [
        [],
        [(10.0, 5000)],
        [(0.0, 120), (5.0, 3000), (10.0, 900), (15.0, 60000)],
        [(0.0, 2**31 - 1), (1.0, 7)],
    ]
    measured = []
    for knots in knot_sets:
        zooms = [-1.0, 0.0, 2.5, 5.0, 7.5, 10.0, 12.5, 15.0, 20.0]
        measured.append(
            {
                "knots": [[_bits(z), n] for z, n in knots],
                "rows": [
                    {
                        "zoom": _bits(z),
                        "need": need_at(z, knots),
                        "max_iter": measured_max_iter(z, knots),
                    }
                    for z in zooms
                ],
            }
        )
    save("budgets", {"ramps": budgets, "measured": measured})

    # Stations: the survey's depths for a range of plans and spacings.
    station_rows = [
        (0.0, eleven, 64),
        (0.0, 3.0, 64),
        (0.0, 0.2, 64),
        (5.0, 5.0, 64),
        (300.0, 0.0, 64),
        (-4.0, 60.0, 8),
        (0.0, 9000.0, 64),
        (100.0, 110.0, 1),
        # The approach 6 octaves short of 2.0 lies within an octave past the shallow end:
        # dropped (Heaton Fractal's filter, past magnification 1, would keep it).
        (0.0, 2.0, 64),
    ]
    stations = []
    for start, end, spacing in station_rows:
        plan = ZoomPlan(start, end, 2, 1)
        stations.append(
            {
                "start_zoom": _bits(start),
                "end_zoom": _bits(end),
                "spacing_octaves": spacing,
                "stations": [_bits(z) for z in survey_stations(plan, spacing)],
            }
        )
    save("stations", {"stations": stations})

    # The patience rule on synthetic probes: each point escapes at its count once the
    # budget reaches it; -1 never escapes (exhausted), -2 is proven interior.
    populations = [
        ("escapes-early", [3, 5, 8, 13, 21] * 20, 0.0, 10**6, True, None),
        ("tail", [25, 40, 70, 150, 290, 590, 1100] * 3 + [-1] * 5, 0.0, 10**6, True, None),
        ("interior-proven", [-2] * 50 + [7, 9, 11], 0.0, 10**6, True, None),
        ("nothing-escapes", [-1] * 40, 1.0, 5000, True, None),
        ("late-band", [-1] * 10 + [4_000_000] * 30, 10.0, 2**31 - 1, True, None),
        ("capped", [300, 700, 1500, 3100, 6300, -1], 0.0, 5000, True, None),
        ("impatient", [300, 700, 1500, 3100, 6300, -1], 0.0, 5000, False, 1500),
        ("gap-past-double", [10] * 900 + [5000] * 99 + [300000], 0.0, 10**6, True, None),
        ("budget-given", [700, 900, 5000, -1], 0.0, 10**6, True, 600),
        ("budget-over-cap", [50, -1], 0.0, 300, True, 1000),
        # The budget lands exactly on twice the latest escape: b >= 2L stops (b > 2L would not).
        ("at-twice-latest", [200] * 10 + [-1], 0.0, 10**6, True, None),
    ]
    probes = []
    for name, points, zoom, cap, patient, budget in populations:
        values = np.array(points, dtype=np.int64)
        asked: list[int] = []

        def probe(b: int, values: object = values, asked: list[int] = asked) -> EscapeFields:
            asked.append(b)
            v = np.asarray(values)
            escaped = (v > 0) & (v <= b)
            counts = np.where(escaped, v, -1).astype(np.int32)
            status = np.where(escaped, ESCAPED, np.where(v == -2, CARDIOID_OR_BULB, EXHAUSTED))
            return EscapeFields(counts=counts[None, :], status=status.astype(np.int8)[None, :])

        station, _ = probe_station(probe, zoom, cap=cap, patient=patient, budget=budget)
        probes.append(
            {
                "name": name,
                "points": points,
                "zoom": _bits(zoom),
                "cap": cap,
                "patient": patient,
                "budget": budget,
                "expected": {
                    "budgets": asked,
                    "budget": station.budget,
                    "need": station.need,
                    "escaped": station.escaped,
                    "unresolved": station.unresolved,
                    "samples": station.samples,
                },
            }
        )
    save("probes", {"probes": probes})

    # Real surveys: Mandelbrot probes at the pinned 192 x 108, every budget each station
    # asked for, the knots' stations, and every frame's budget.
    from heaton_life.core.viewport import Viewport
    from heaton_life.fractal.movie import survey_movie

    survey_rows = [
        ("seahorse-measured", "-0.743643887037151", "0.13182590420533", None),
        ("seahorse-limited", "-0.743643887037151", "0.13182590420533", 5000),
        ("cardioid-measured", "-0.5", "0.0", None),
    ]
    surveys = []
    for name, center_re, center_im, limit in survey_rows:
        plan = ZoomPlan(0.0, 3.0, 16, 5)
        asked: list[tuple[float, int]] = []

        def field_for(budget: int, asked: list[tuple[float, int]] = asked) -> Mandelbrot:
            return _RecordingMandelbrot(budget, asked)

        survey = survey_movie(field_for, Viewport(center_re, center_im), plan, user_limit=limit)
        stations_out = []
        for station in survey.stations:
            budgets = [b for z, b in asked if z == station.zoom_log10]
            stations_out.append(
                {
                    "zoom": _bits(station.zoom_log10),
                    "budgets": budgets,
                    "budget": station.budget,
                    "need": station.need,
                    "escaped": station.escaped,
                    "unresolved": station.unresolved,
                    "samples": station.samples,
                }
            )
        surveys.append(
            {
                "name": name,
                "family": "mandelbrot",
                "center_re": center_re,
                "center_im": center_im,
                "plan": {
                    "start_zoom": _bits(plan.start_zoom),
                    "end_zoom": _bits(plan.end_zoom),
                    "frames": plan.frames,
                    "fps": plan.fps,
                },
                "user_limit": limit,
                "expected": {
                    "stations": stations_out,
                    "max_iter": [survey.max_iter(z) for z in plan.zooms()],
                },
            }
        )
    save("surveys", {"probe_size": [192, 108], "surveys": surveys})


HASHLIFE_SPEC_VERSION = "0.14.0"
_HASHLIFE_INLINE_BYTES = 4096  # larger states are pinned by SHA-256 instead of a file


def write_hashlife_cases() -> None:
    """HashLife conformance (spec/hashlife.md, spec/macrocell.md, spec/patterns.md "RLE in
    the unbounded universe"): evolve, Macrocell, RLE, and edit cases. Every state is pinned
    by its canonical Macrocell text, so a case checks cells, generation, and rule at once.
    All cases live under vectors/hashlife/ — other families' runners auto-discover their
    own directories, and a port without HashLife must not trip on these."""
    from heaton_life.ca.hashlife import HashLife
    from heaton_life.init import BUILTIN_PATTERNS

    root = VECTOR_ROOT / "hashlife"

    def builtin(name: str) -> np.ndarray:
        return next(p for p in BUILTIN_PATTERNS if p.name == name).cells()

    def case(name: str) -> Path:
        d = root / name
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save(d: Path, meta: dict[str, Any]) -> None:
        full = {"spec_version": HASHLIFE_SPEC_VERSION, "family": "hashlife", "tier": "bit-exact"}
        full.update(meta)
        (d / "params.json").write_text(
            json.dumps(full, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {d.relative_to(REPO_ROOT)}")

    def state(d: Path, u: HashLife, label: str) -> dict[str, Any]:
        text = u.to_macrocell()
        box = u.bounding_box()
        entry: dict[str, Any] = {
            "generation": str(u.generation),
            "population": str(u.population),
            "bounding_box": None if box is None else [str(v) for v in box],
        }
        if len(text) <= _HASHLIFE_INLINE_BYTES:
            (d / f"{label}.mc").write_text(text, newline="\n")
            entry["state"] = f"{label}.mc"
        else:
            entry["state_sha256"] = hashlib.sha256(text.encode("ascii")).hexdigest()
            entry["state_lines"] = text.count("\n")
        return entry

    def placed(rule: str, x: int, y: int, cells: np.ndarray) -> str:
        u = HashLife(rule)
        u.set_rect(x, y, cells)
        return u.to_rle()

    # -- evolve: an input file, then (generation, population, box, state) checkpoints ----
    def evolve(name: str, input_name: str, text: str, generations: list[int]) -> None:
        d = case(f"evolve-{name}")
        (d / input_name).write_text(text, newline="\n")
        u = HashLife.from_file(d / input_name)
        checkpoints = []
        for i, gen in enumerate(generations):
            u.step(gen - u.generation)
            checkpoints.append(state(d, u, f"state-{i}"))
        save(d, {"kind": "evolve", "input": input_name, "checkpoints": checkpoints})

    evolve(
        "glider",
        "input.rle",
        "#CXRLE Pos=0,0\nx = 3, y = 3, rule = B3/S23\nbo$2bo$3o!\n",
        [0, 4, 1024, 2**64 + 3],
    )
    evolve(
        "r-pentomino",
        "input.rle",
        placed("B3/S23", -1, -1, builtin("R-pentomino")),
        [0, 1, 100, 1103, 2**20],
    )
    evolve("acorn", "input.rle", placed("B3/S23", -3, -1, builtin("Acorn")), [0, 5206])
    evolve(
        "gosper-gun",
        "input.rle",
        placed("B3/S23", -18, -4, builtin("Gosper glider gun")),
        [0, 2**10, 10**18, 2**200, 10**100],
    )
    soup64 = HashLife()
    soup64.fill_random(-32, -32, 31, 31, density=0.35, seed=3)
    evolve("soup-64", "input.rle", soup64.to_rle(), [0, 1, 10, 100, 1000, 30000])
    evolve(
        "highlife-replicator",
        "input.rle",
        placed("B36/S23", -2, -2, builtin("Replicator (HighLife)")),
        [0, 12, 96, 1024],
    )
    evolve("seeds", "input.rle", "x = 3, y = 2, rule = B2/S\n2o$bo!\n", [0, 1, 10, 50])
    daynight = HashLife("B3678/S34678")
    daynight.fill_random(0, 0, 31, 31, density=0.5, seed=5)
    evolve("daynight", "input.rle", daynight.to_rle(), [0, 1, 100, 1000])
    gun = HashLife()
    gun.set_rect(-18, -4, builtin("Gosper glider gun"))
    gun.step(1000)
    saved_gun = gun.to_macrocell().replace(
        "[M2] (heaton-life)\n", "[M2] (example 1.0)\n#C A Gosper gun at generation 1000.\n"
    )
    evolve("from-macrocell", "input.mc", saved_gun, [1000, 1100, 2**30])

    # -- macrocell: third-party input -> canonical text, or an error ----------------------
    def macrocell(name: str, text: str, *, rle: bool = True) -> None:
        d = case(f"macrocell-{name}")
        (d / "input.mc").write_text(text, newline="\n")
        try:
            u = HashLife.from_macrocell(text)
        except ValueError:
            save(d, {"kind": "macrocell", "input": "input.mc", "error": True})
            return
        meta: dict[str, Any] = {"kind": "macrocell", "input": "input.mc"}
        meta.update(state(d, u, "canonical"))
        try:
            (d / "canonical.rle").write_text(u.to_rle(), newline="\n")
            meta["rle"] = "canonical.rle"
        except ValueError:
            meta["rle_error"] = True
        save(d, meta)

    macrocell(
        "non-minimal-root",
        "[M2] (example 1.0)\n#C A block under a non-minimal level-7 root.\n#R B3/S23\n"
        "$$$$....**$....**$\n4 0 0 0 1\n5 0 0 0 2\n6 0 0 0 3\n7 4 0 0 0\n",
    )
    macrocell(
        "multistate-syntax",
        "[M2] (example 1.0)\n#R B3/S23\n1 0 1 0 0\n1 1 1 1 1\n2 1 0 0 2\n3 0 0 0 3\n4 3 0 0 4\n",
    )
    macrocell(
        "generation-and-timeline",
        "[M2] (example 1.0)\n#R B36/S23\n#G 123456789012345678901234567890\n#FRAMES 2 0 2^3\n"
        "*$.*$\n.**\n4 1 2 0 0\n#FRAME 1 3\n",
    )
    macrocell("leaf-root", "[M2] (example 1.0)\n#R B3/S23\n**$**$\n")
    macrocell("two-by-two-root", "[M2]\n1 1 0 0 1\n")
    far = "[M2] (example 1.0)\n#R B3/S23\n*$\n4 0 0 0 1\n" + "".join(
        f"{k} 0 0 0 {k - 3}\n" for k in range(5, 71)
    )
    macrocell("far-beyond-the-box", far)
    macrocell("error-no-header", "x = 3, y = 3, rule = B3/S23\nbo$2bo$3o!\n")
    macrocell("error-forward-reference", "[M2]\n4 0 0 0 2\n**$\n")
    macrocell("error-wrong-level", "[M2]\n**$\n5 0 0 0 1\n")
    macrocell("error-state-2", "[M2]\n1 0 2 0 0\n")
    macrocell("error-wide-row", "[M2]\n*********$\n")
    macrocell("error-no-nodes", "[M2] (example 1.0)\n#R B3/S23\n")
    macrocell("error-negative-generation", "[M2]\n#G -1\n**$\n")

    def chain(top: int) -> str:  # one cell in the far corner of a level-`top` tree
        return "[M2]\n*$\n4 0 0 0 1\n" + "".join(f"{k} 0 0 0 {k - 3}\n" for k in range(5, top + 1))

    macrocell("deepest-tree", chain(512))
    macrocell("error-past-the-deepest-tree", chain(513))

    # -- rle: input -> canonical Macrocell and canonical RLE, or an error -----------------
    def rle(name: str, text: str) -> None:
        d = case(f"rle-{name}")
        (d / "input.rle").write_text(text, newline="\n")
        try:
            u = HashLife.from_rle(text)
        except ValueError:
            save(d, {"kind": "rle", "input": "input.rle", "error": True})
            return
        meta: dict[str, Any] = {"kind": "rle", "input": "input.rle", "rle": "canonical.rle"}
        meta.update(state(d, u, "canonical"))
        (d / "canonical.rle").write_text(u.to_rle(), newline="\n")
        save(d, meta)

    rle("cxrle-position", "#CXRLE Pos=-17,23 Gen=99\nx = 3, y = 3, rule = B3/S23\nbo$2bo$3o!\n")
    rle(
        "comments-and-rows",
        "#N Two gliders\n#C rows skipped with counts, runs split across lines\n"
        "x = 12, y = 9, rule = B36/S23\nbo$2bo$3o5$\n9bo$10b\nbo$9b3o!\n",
    )
    rle("cxrle-later-line-is-a-comment", "#C first\n#CXRLE Pos=5,5\nx = 2, y = 2\n2o$2o!\n")
    rle("empty", "x = 0, y = 0, rule = B3/S23\n!\n")
    rle("error-extended", "x = 2, y = 1, rule = B3/S23\n.A!\n")
    rle("error-outside-the-box", "#CXRLE Pos=999999999,0\nx = 3, y = 1\n3o!\n")
    rle("error-negative-generation", "#CXRLE Pos=0,0 Gen=-1\nx = 2, y = 1, rule = B3/S23\n2o!\n")
    rle(
        "tall-and-sparse",
        "#CXRLE Pos=-3,-1000000000\nx = 5, y = 2000000001, rule = B3/S23\n"
        "2o$2o1999999998$3b2o$3b2o!\n",
    )

    # -- edit: operations in order -> final canonical text; errors change nothing ---------
    def edit(name: str, rule: str, ops: list[dict[str, Any]]) -> None:
        d = case(f"edit-{name}")
        u = HashLife(rule)
        for op in ops:
            kind = op["op"]
            try:
                if kind == "set_cell":
                    u.set_cell(op["x"], op["y"], op["alive"])
                elif kind == "set_rect":
                    cells = np.array([[c == "*" for c in row] for row in op["cells"]], np.uint8)
                    u.set_rect(op["x"], op["y"], cells, op["mode"])
                elif kind == "clear_rect":
                    u.clear_rect(op["x0"], op["y0"], op["x1"], op["y1"])
                elif kind == "fill_random":
                    u.fill_random(op["x0"], op["y0"], op["x1"], op["y1"], op["density"], op["seed"])
                elif kind == "step":
                    u.step(int(op["n"]))
                elif kind == "clear":
                    u.clear()
                else:
                    raise AssertionError(kind)
            except ValueError:
                assert op.get("error"), op
            else:
                assert not op.get("error"), op
        meta: dict[str, Any] = {"kind": "edit", "rule": rule, "ops": ops}
        meta.update(state(d, u, "final"))
        save(d, meta)

    edit(
        "cells-and-rects",
        "B3/S23",
        [
            {"op": "set_cell", "x": 5, "y": -9, "alive": True},
            {"op": "set_cell", "x": -1_000_000, "y": 777_777, "alive": True},
            {
                "op": "set_rect",
                "x": -3,
                "y": 2,
                "mode": "copy",
                "cells": [".**..*", "*..*.*", "..***.", "*....*"],
            },
            {"op": "set_rect", "x": -1, "y": 3, "mode": "or", "cells": ["****", "*..*"]},
            {
                "op": "set_rect",
                "x": -4,
                "y": 1,
                "mode": "xor",
                "cells": ["*.*.*.*.", ".*.*.*.*", "********"],
            },
            {"op": "clear_rect", "x0": -2, "y0": 3, "x1": 0, "y1": 4},
            {"op": "set_cell", "x": 5, "y": -9, "alive": False},
            {"op": "step", "n": "37"},
        ],
    )
    edit(
        "fill-random-and-clear",
        "B36/S23",
        [
            {
                "op": "fill_random",
                "x0": -20,
                "y0": -10,
                "x1": 19,
                "y1": 9,
                "density": 0.4,
                "seed": 7,
            },
            {"op": "clear_rect", "x0": -5, "y0": -5, "x1": 4, "y1": 4},
            {"op": "step", "n": "100"},
            {
                "op": "fill_random",
                "x0": 30,
                "y0": 30,
                "x1": 45,
                "y1": 37,
                "density": 0.25,
                "seed": 1,
            },
        ],
    )
    # -- view: the exact navigation arithmetic ------------------------------------------
    from heaton_life.ca.hashlife import LifeView, cell_at, center_cell, centered, fit, pan, zoom_at

    def v(view: LifeView) -> list[Any]:
        return [str(view.x), str(view.y), view.mag]

    big = 3**60  # past 64 bits, odd, so every floor matters
    views = [
        LifeView(-7, 13, 0),
        LifeView(-1001, -3, 3),
        LifeView(big, -big, -17),
        LifeView(5, 5, 5),
    ]
    ops: list[dict[str, Any]] = []
    for view in views:
        ops.append(
            {"op": "pan", "view": v(view), "dx": 37, "dy": -11, "expect": v(pan(view, 37, -11))}
        )
        for i, j, steps in ((0, 0, 1), (17, 9, 3), (-5, 640, -2), (311, 7, -9), (2, 3, 7)):
            ops.append(
                {
                    "op": "zoom_at",
                    "view": v(view),
                    "i": i,
                    "j": j,
                    "steps": steps,
                    "expect": v(zoom_at(view, i, j, steps)),
                }
            )
        for i, j in ((0, 0), (13, 101), (639, 479)):
            cx, cy = cell_at(view, i, j)
            ops.append(
                {"op": "cell_at", "view": v(view), "i": i, "j": j, "expect": [str(cx), str(cy)]}
            )
        cx, cy = center_cell(view, (640, 480))
        ops.append(
            {"op": "center_cell", "view": v(view), "size": [640, 480], "expect": [str(cx), str(cy)]}
        )
    for cell, mag, size in (
        ((0, 0), 0, (640, 480)),
        ((-17, 23), 4, (101, 77)),
        ((big, -big), -30, (512, 384)),
        ((-5, -5), -1, (3, 3)),
    ):
        ops.append(
            {
                "op": "centered",
                "cell": [str(cell[0]), str(cell[1])],
                "mag": mag,
                "size": list(size),
                "expect": v(centered(cell[0], cell[1], mag, size)),
            }
        )
    for box, size in (
        ((0, 0, 2, 2), (640, 480)),
        ((-1000, -20, 1000, 20), (640, 480)),
        ((-big, 7, big, 3**40), (512, 384)),
        (None, (64, 64)),
        ((5, -9, 5, -9), (1, 1)),
        ((-3, -3, 60, 40), (64, 44)),
    ):
        ops.append(
            {
                "op": "fit",
                "box": None if box is None else [str(c) for c in box],
                "size": list(size),
                "expect": v(fit(box, size)),
            }
        )
    d = case("view-arithmetic")
    save(d, {"kind": "view", "operations": ops})

    fits: list[dict[str, Any]] = []
    for box, size in (
        ((-5, 3, 7, 9), (1, 50)),  # straddles x = 0, one pixel wide: no aligned block holds it
        ((3, -5, 9, 7), (50, 1)),  # straddles tree row 0, one pixel high
        ((-big, 1, big, 1), (1, 10)),
        ((3, 5, 9, 7), (0, 5)),  # nothing fits a frame 0 pixels across
        ((3, 5, 9, 7), (1, 1)),
        ((-5, 3, 7, 9), (2, 2)),
        ((-big, -big, -big, -big), (1, 1)),
    ):
        op: dict[str, Any] = {"op": "fit", "box": [str(c) for c in box], "size": list(size)}
        try:
            op["expect"] = v(fit(box, size))
        except ValueError:
            op["error"] = True
        fits.append(op)
    d = case("view-fit-impossible")
    save(d, {"kind": "view", "operations": fits})

    # Resizing and the frame map (spec 0.15.0): where one view's frame lies in another.
    from heaton_life.ca.hashlife import frame_map, resized

    moves: list[dict[str, Any]] = []
    for view in views:
        for old, new in (((640, 480), (641, 479)), ((1, 1), (1024, 768)), ((511, 0), (0, 511))):
            moves.append(
                {
                    "op": "resized",
                    "view": v(view),
                    "old": list(old),
                    "new": list(new),
                    "expect": v(resized(view, old, new)),
                }
            )
        others = [
            view,
            pan(view, 37, -11),
            zoom_at(view, 17, 9, 1),
            zoom_at(view, 17, 9, 3),
            zoom_at(view, 311, 7, -1),
            zoom_at(view, 311, 7, -9),
            LifeView(-big, 3**40, -40),
            LifeView(0, 0, 5),
        ]
        for other in others:
            steps, dx, dy = frame_map(view, other)
            moves.append(
                {
                    "op": "frame_map",
                    "frame": v(view),
                    "view": v(other),
                    "expect": [steps, str(dx), str(dy)],
                }
            )
    d = case("view-frame-map")
    save(d, {"spec_version": "0.15.0", "kind": "view", "operations": moves})

    # -- render: frames of a state at several views and both modes -------------------------
    import io

    from PIL import Image

    def render_case(
        name: str,
        input_name: str,
        text: str,
        generation: int,
        frames: list[tuple[LifeView, tuple[int, int], str]],
    ) -> None:
        d = case(f"render-{name}")
        (d / input_name).write_text(text, newline="\n")
        u = HashLife.from_file(d / input_name)
        u.step(generation - u.generation)
        entries = []
        for i, (view, size, mode) in enumerate(frames):
            frame = u.render(view, size, mode)  # type: ignore[arg-type]
            buf = io.BytesIO()
            Image.fromarray(frame, mode="L").save(buf, format="PNG")
            (d / f"frame-{i}.png").write_bytes(buf.getvalue())
            entries.append(
                {"view": v(view), "size": list(size), "mode": mode, "file": f"frame-{i}.png"}
            )
        save(
            d,
            {
                "kind": "render",
                "input": input_name,
                "generation": str(generation),
                "frames": entries,
            },
        )

    glider_rle = "#CXRLE Pos=0,0\nx = 3, y = 3, rule = B3/S23\nbo$2bo$3o!\n"
    render_case(
        "glider-zoomed-in",
        "input.rle",
        glider_rle,
        6,
        [
            (centered(2, 2, 2, (64, 48)), (64, 48), "any"),
            (centered(2, 3, 5, (160, 120)), (160, 120), "any"),
            (LifeView(-3, -2, 1), (13, 9), "density"),
        ],
    )
    render_case(
        "soup-scales",
        "input.rle",
        soup64.to_rle(),
        100,
        [
            (LifeView(-50, -49, 0), (101, 97), "any"),
            (LifeView(-25, -25, -1), (51, 49), "any"),
            (LifeView(-25, -25, -1), (51, 49), "density"),
            (LifeView(-13, -13, -2), (27, 25), "density"),
            (LifeView(-7, 5, -3), (9, 11), "density"),
        ],
    )
    gun_rle = placed("B3/S23", -18, -4, builtin("Gosper glider gun"))
    gun_box = (-18, -4, 2**48 // 4 + 40, 2**48 // 4 + 40)
    render_case(
        "gun-stream-far-out",
        "input.rle",
        gun_rle,
        2**48,
        [
            (fit(gun_box, (128, 96)), (128, 96), "any"),
            (fit(gun_box, (128, 96)), (128, 96), "density"),
            (centered(2**45, 2**45, -20, (96, 64)), (96, 64), "density"),
            (centered(-(10**9), 10**9, 0, (32, 32)), (32, 32), "any"),
        ],
    )
    render_case(
        "far-beyond-the-box",
        "input.mc",
        far,
        0,
        [
            (centered(2**69 - 8, 2**69 - 7, 0, (24, 24)), (24, 24), "any"),
            (centered(2**69, 2**69, -60, (16, 16)), (16, 16), "density"),
            (LifeView(0, 0, -75), (4, 4), "any"),
        ],
    )

    far_out = HashLife()
    far_out.set_rect(-1, 0, np.ones((2, 2), np.uint8))  # one cell in each quarter of the root
    far_out.set_rect(5, -40, builtin("Glider"))
    far_out.set_rect(-90, 70, builtin("Glider"))
    render_case(
        "far-past-the-root",
        "input.rle",
        far_out.to_rle(),
        0,
        [
            (LifeView(-3, -3, -6), (6, 6), "density"),
            (LifeView(-3, -3, -10), (6, 6), "any"),
            (LifeView(-3, -3, -10), (6, 6), "density"),
            (LifeView(-3, -3, -600), (6, 6), "density"),
            (LifeView(-3, -3, -5000), (6, 6), "any"),
            (LifeView(-3, -3, -5000), (6, 6), "density"),
        ],
    )

    deepest = str(2**509)  # the largest sub-step: a level-512 root
    edit(
        "deepest-tree",
        "B3/S23",
        [
            {"op": "set_rect", "x": 0, "y": 0, "mode": "copy", "cells": [".*.", "..*", "***"]},
            {"op": "step", "n": str(2**510), "error": True},
            {"op": "step", "n": deepest},
            {"op": "step", "n": deepest},
            {"op": "step", "n": deepest},
            {"op": "step", "n": deepest},
            {"op": "step", "n": deepest, "error": True},  # spread past what level 512 steps
            {"op": "step", "n": "1", "error": True},
        ],
    )

    edit(
        "box-limits",
        "B3/S23",
        [
            {"op": "set_cell", "x": 1_000_000_000, "y": -1_000_000_000, "alive": True},
            {"op": "set_cell", "x": -1_000_000_000, "y": 1_000_000_000, "alive": True},
            {"op": "set_rect", "x": 999_999_998, "y": 0, "mode": "copy", "cells": ["***"]},
            {"op": "set_cell", "x": 1_000_000_001, "y": 0, "alive": True, "error": True},
            {
                "op": "set_rect",
                "x": 1_000_000_000,
                "y": 5,
                "mode": "or",
                "cells": ["**"],
                "error": True,
            },
            {"op": "clear_rect", "x0": 0, "y0": -1_000_000_001, "x1": 1, "y1": 0, "error": True},
            {
                "op": "fill_random",
                "x0": -1_000_000_001,
                "y0": 0,
                "x1": 0,
                "y1": 0,
                "density": 0.5,
                "seed": 1,
                "error": True,
            },
            {"op": "step", "n": "2"},
        ],
    )


EDITING_SPEC_VERSION = "0.16.0"


def write_editing_cases() -> None:
    """Editing primitives (spec 0.16.0; spec/patterns.md "Extract and stamp" and "Editing a
    region", spec/hashlife.md "Editing"). Grids, under vectors/patterns/: the counter-
    clockwise turn, stamp modes, random fill, and Advance Selection / Advance Outside on
    life-like, wireworld, and cyclic worlds. HashLife, under vectors/hashlife/edit-*: paste
    and, Clear Outside, rectangle turns and flips, the generation setter, Advance Selection /
    Advance Outside, and bounding_box_in. Every case is new; nothing existing changes."""
    import io

    from PIL import Image

    from heaton_life.ca import Cyclic, clock_loop
    from heaton_life.ca.hashlife import HashLife
    from heaton_life.init import (
        BUILTIN_PATTERNS,
        fill_random,
        flip_h,
        flip_v,
        rotate90,
        rotate90_ccw,
        soup,
        stamp,
    )

    def gray_png(arr: np.ndarray) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(np.asarray(arr).astype(np.uint8), mode="L").save(buf, format="PNG")
        return buf.getvalue()

    def picture(file: str, arr: np.ndarray) -> dict[str, Any]:
        return {"file": file, "shape": list(np.asarray(arr).shape)}

    def save(family: str, name: str, meta: dict[str, Any], files: dict[str, np.ndarray]) -> None:
        d = VECTOR_ROOT / family / name
        d.mkdir(parents=True, exist_ok=True)
        for file, arr in files.items():
            (d / file).write_bytes(gray_png(arr))
        full = {"spec_version": EDITING_SPEC_VERSION, "family": family, "tier": "bit-exact"}
        full.update(meta)
        (d / "params.json").write_text(
            json.dumps(full, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {d.relative_to(REPO_ROOT)}")

    def builtin(name: str) -> np.ndarray:
        return next(p for p in BUILTIN_PATTERNS if p.name == name).cells()

    # -- grids: the counter-clockwise turn ---------------------------------------------------
    base = np.array([[1, 2, 3, 0], [0, 4, 0, 5], [6, 0, 7, 8]], dtype=np.uint8)
    outputs = {
        "rotate90": rotate90(base),
        "rotate90_ccw": rotate90_ccw(base),
        "flip_h": flip_h(base),
        "flip_v": flip_v(base),
    }
    save(
        "patterns",
        "transform-ccw",
        {
            "kind": "transform",
            "grid": picture("grid.png", base),
            "outputs": {k: f"{k}.png" for k in outputs},
        },
        {"grid.png": base, **{f"{k}.png": v for k, v in outputs.items()}},
    )

    # -- grids: stamp modes ------------------------------------------------------------------
    two_state = soup((7, 5), density=0.5, seed=3)
    piece = np.array([[1, 1, 0], [0, 1, 1], [1, 0, 1], [0, 0, 1]], dtype=np.uint8)
    states = np.array([[2, 0, 1, 3], [0, 3, 3, 0], [1, 2, 0, 1]], dtype=np.uint8)
    ghost = np.array([[0, 1], [2, 0]], dtype=np.uint8)
    with_two = two_state.copy()
    with_two[4, 6] = 2  # lies under the pattern only when it wraps from (5, 3)
    stamp_cases: list[tuple[str, np.ndarray, np.ndarray, int, int, bool, str]] = [
        ("stamp-mode-xor-torus", two_state, piece, 5, 3, True, "xor"),
        ("stamp-mode-and-torus", two_state, piece, 5, 3, True, "and"),
        ("stamp-mode-and-clip", two_state, piece, 5, 3, False, "and"),
        ("stamp-mode-or-clip", two_state, piece, -1, -2, False, "or"),
        ("stamp-mode-copy-clip", two_state, piece, -1, -2, False, "copy"),
        (
            "stamp-mode-xor-overlap",
            two_state[:3, :3],
            soup((4, 5), density=0.5, seed=4),
            1,
            2,
            True,
            "xor",
        ),
        ("stamp-mode-or-multistate", states, ghost, 3, 2, True, "or"),
        ("stamp-mode-xor-error-target", with_two, piece, 5, 3, True, "xor"),
        ("stamp-mode-and-ok-target-clipped", with_two, piece, 5, 3, False, "and"),
        ("stamp-mode-and-error-pattern", two_state, piece * 2, 0, 0, False, "and"),
        ("stamp-mode-xor-error-multistate", states, ghost, 0, 0, False, "xor"),
    ]
    for name, grid, pat, x, y, torus, mode in stamp_cases:
        meta: dict[str, Any] = {
            "kind": "stamp",
            "pattern": picture("pattern.png", pat),
            "grid": picture("grid.png", grid),
            "x": x,
            "y": y,
            "torus": torus,
            "mode": mode,
        }
        files = {"pattern.png": pat, "grid.png": grid}
        target = grid.copy()
        try:
            stamp(target, pat, x, y, torus=torus, mode=mode)  # type: ignore[arg-type]
        except ValueError:
            meta["error"] = True
            assert np.array_equal(target, grid)
        else:
            meta["expected"] = picture("expected.png", target)
            files["expected.png"] = target
        save("patterns", name, meta, files)

    # -- grids: random fill ------------------------------------------------------------------
    background = soup((24, 16), density=0.3, seed=21)
    fill_cases = [
        ("fill-random-region", (3, 2, 17, 11), 0.45, 12345),
        ("fill-random-whole-grid", (0, 0, 23, 15), 0.3, 21),  # the grid's own soup again
        ("fill-random-one-cell", (23, 15, 23, 15), 0.5, 7),
        ("fill-random-full-density", (10, 0, 13, 15), 1.0, 2),
        ("fill-random-error-outside", (20, 10, 24, 15), 0.5, 1),
        ("fill-random-error-density", (0, 0, 3, 3), 1.5, 1),
    ]
    for name, region, density, seed in fill_cases:
        meta = {
            "kind": "fill-random",
            "grid": picture("grid.png", background),
            "region": list(region),
            "density": density,
            "seed": seed,
        }
        files = {"grid.png": background}
        target = background.copy()
        try:
            fill_random(target, *region, density=density, seed=seed)
        except ValueError:
            meta["error"] = True
            assert np.array_equal(target, background)
        else:
            meta["expected"] = picture("expected.png", target)
            files["expected.png"] = target
        save("patterns", name, meta, files)

    # -- grids: Advance Selection and Advance Outside ----------------------------------------
    def world(desc: dict[str, Any], grid: np.ndarray) -> Any:
        size = (grid.shape[1], grid.shape[0])
        if desc["family"] == "lifelike":
            return LifeLike(desc["rule"], size=size, init=grid, boundary=desc["boundary"])
        if desc["family"] == "wireworld":
            return Wireworld(size=size, init=grid, boundary=desc["boundary"])
        return Cyclic(
            desc["states"],
            size=size,
            threshold=desc["threshold"],
            reach=desc["reach"],
            neighborhood=desc["neighborhood"],
            init=grid,
        )

    def advance(
        name: str,
        desc: dict[str, Any],
        grid: np.ndarray,
        region: tuple[int, int, int, int],
        n: int,
        outside: bool,
    ) -> None:
        w = world(desc, grid)
        meta: dict[str, Any] = {
            "kind": "advance",
            "world": desc,
            "grid": picture("grid.png", grid),
            "region": list(region),
            "n": n,
            "outside": outside,
        }
        files = {"grid.png": grid}
        try:
            (w.advance_outside if outside else w.advance_selection)(*region, n)
        except ValueError:
            meta["error"] = True
            assert np.array_equal(w.state, grid)
        else:
            assert w.generation == 0
            meta["expected"] = picture("expected.png", w.state)
            files["expected.png"] = np.asarray(w.state)
        save("patterns", name, meta, files)

    life_torus = {"family": "lifelike", "rule": "B3/S23", "boundary": "torus"}
    lone = np.zeros((8, 8), np.uint8)
    lone[0:3, 0:3] = builtin("Glider")
    advance("advance-selection-life-wraps-back", life_torus, lone, (0, 0, 3, 3), 32, False)
    lane = np.zeros((10, 12), np.uint8)
    lane[2:6, 0:5] = builtin("Lightweight spaceship")
    lane[8, 3:6] = 1  # a blinker below the band, outside it
    advance("advance-selection-life-full-width", life_torus, lane, (0, 1, 11, 6), 24, False)
    advance("advance-outside-life-full-width", life_torus, lane, (0, 1, 11, 6), 3, True)
    soup_dead = soup((20, 16), density=0.4, seed=31)
    life_dead = {"family": "lifelike", "rule": "B3/S23", "boundary": "dead"}
    advance("advance-outside-life-dead", life_dead, soup_dead, (6, 4, 13, 10), 17, True)
    advance("advance-selection-life-dead-edge", life_dead, soup_dead, (0, 9, 7, 15), 11, False)
    life_b0 = {"family": "lifelike", "rule": "B0123478/S01234678", "boundary": "torus"}
    b0 = soup((14, 10), density=0.5, seed=32)
    advance("advance-selection-life-b0", life_b0, b0, (2, 3, 9, 7), 3, False)
    advance("advance-outside-life-b0", life_b0, b0, (2, 3, 9, 7), 4, True)
    highlife = {"family": "lifelike", "rule": "B36/S23", "boundary": "torus"}
    advance(
        "advance-selection-life-whole-grid",
        highlife,
        soup((10, 10), density=0.4, seed=33),
        (0, 0, 9, 9),
        5,
        False,
    )
    advance(
        "advance-outside-life-whole-grid",
        highlife,
        soup((10, 10), density=0.4, seed=33),
        (0, 0, 9, 9),
        5,
        True,
    )
    advance(
        "advance-selection-life-zero",
        highlife,
        soup((10, 10), density=0.4, seed=34),
        (1, 1, 6, 6),
        0,
        False,
    )
    advance(
        "advance-error-past-the-edge",
        highlife,
        soup((10, 10), density=0.4, seed=35),
        (3, 3, 10, 9),
        2,
        False,
    )
    advance(
        "advance-error-backward",
        highlife,
        soup((10, 10), density=0.4, seed=36),
        (3, 3, 8, 8),
        -1,
        True,
    )
    circuit = clock_loop((20, 12), margin=1)
    circuit[6, 4:16] = 3  # a crossbar the clock's electron reaches
    wire_dead = {"family": "wireworld", "boundary": "dead"}
    wire_torus = {"family": "wireworld", "boundary": "torus"}
    advance("advance-selection-wireworld", wire_dead, circuit, (0, 0, 9, 11), 9, False)
    advance("advance-outside-wireworld-torus", wire_torus, circuit, (5, 0, 14, 4), 13, True)
    cyc = Cyclic(5, size=(18, 14), threshold=2, reach=2, neighborhood="vonneumann", seed=37)
    cyclic_vn = {
        "family": "cyclic",
        "states": 5,
        "threshold": 2,
        "reach": 2,
        "neighborhood": "vonneumann",
    }
    advance("advance-selection-cyclic", cyclic_vn, cyc.state.copy(), (4, 3, 12, 9), 6, False)
    cyc4 = Cyclic(4, size=(18, 14), seed=38)
    cyclic_moore = {
        "family": "cyclic",
        "states": 4,
        "threshold": 1,
        "reach": 1,
        "neighborhood": "moore",
    }
    advance("advance-outside-cyclic", cyclic_moore, cyc4.state.copy(), (0, 0, 17, 2), 5, True)

    # -- HashLife: paste and, rectangle tools, generation, advances, bounding_box_in ---------
    root = VECTOR_ROOT / "hashlife"

    def rows(arr: np.ndarray) -> list[str]:
        return ["".join("*" if v else "." for v in row) for row in np.asarray(arr)]

    def hashlife_state(d: Path, u: HashLife) -> dict[str, Any]:
        text = u.to_macrocell()
        box = u.bounding_box()
        entry: dict[str, Any] = {
            "generation": str(u.generation),
            "population": str(u.population),
            "bounding_box": None if box is None else [str(v) for v in box],
        }
        if len(text) <= _HASHLIFE_INLINE_BYTES:
            (d / "final.mc").write_text(text, newline="\n")
            entry["state"] = "final.mc"
        else:
            entry["state_sha256"] = hashlib.sha256(text.encode("ascii")).hexdigest()
            entry["state_lines"] = text.count("\n")
        return entry

    def edit(name: str, rule: str, ops: list[dict[str, Any]]) -> None:
        d = root / f"edit-{name}"
        d.mkdir(parents=True, exist_ok=True)
        u = HashLife(rule)
        for op in ops:
            kind = op["op"]
            before = (u.to_macrocell(), u.generation)
            try:
                if kind == "set_cell":
                    u.set_cell(op["x"], op["y"], op["alive"])
                elif kind == "set_rect":
                    cells = np.array([[c == "*" for c in row] for row in op["cells"]], np.uint8)
                    u.set_rect(op["x"], op["y"], cells, op["mode"])
                elif kind == "fill_random":
                    u.fill_random(op["x0"], op["y0"], op["x1"], op["y1"], op["density"], op["seed"])
                elif kind == "step":
                    u.step(int(op["n"]))
                elif kind == "clear_outside":
                    u.clear_outside(op["x0"], op["y0"], op["x1"], op["y1"])
                elif kind == "rotate_rect":
                    got = u.rotate_rect(
                        op["x0"], op["y0"], op["x1"], op["y1"], clockwise=op["clockwise"]
                    )
                    op["expect"] = list(got)
                elif kind == "flip_rect":
                    u.flip_rect(op["x0"], op["y0"], op["x1"], op["y1"], horizontal=op["horizontal"])
                elif kind == "advance_selection":
                    u.advance_selection(op["x0"], op["y0"], op["x1"], op["y1"], int(op["n"]))
                elif kind == "advance_outside":
                    u.advance_outside(op["x0"], op["y0"], op["x1"], op["y1"], int(op["n"]))
                elif kind == "set_generation":
                    u.set_generation(int(op["n"]))
                elif kind == "bounding_box_in":
                    box = u.bounding_box_in(*(int(op[k]) for k in ("x0", "y0", "x1", "y1")))
                    op["expect"] = None if box is None else [str(v) for v in box]
                else:
                    raise AssertionError(kind)
            except ValueError:
                assert op.get("error"), op
                assert (u.to_macrocell(), u.generation) == before, op
            else:
                assert not op.get("error"), op
        meta: dict[str, Any] = {"kind": "edit", "rule": rule, "ops": ops}
        meta.update(hashlife_state(d, u))
        full = {"spec_version": EDITING_SPEC_VERSION, "family": "hashlife", "tier": "bit-exact"}
        full.update(meta)
        (d / "params.json").write_text(
            json.dumps(full, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {d.relative_to(REPO_ROOT)}")

    edge = 1_000_000_000
    edit(
        "paste-and",
        "B3/S23",
        [
            {
                "op": "fill_random",
                "x0": -12,
                "y0": -9,
                "x1": 13,
                "y1": 10,
                "density": 0.6,
                "seed": 5,
            },
            {
                "op": "set_rect",
                "x": -15,
                "y": -4,
                "mode": "and",
                "cells": rows(soup((9, 6), density=0.5, seed=6)),
            },
            {
                "op": "set_rect",
                "x": 2,
                "y": 3,
                "mode": "and",
                "cells": rows(soup((12, 11), density=0.7, seed=7)),
            },
            {"op": "set_rect", "x": 9, "y": -12, "mode": "and", "cells": ["......"] * 5},
            {
                "op": "set_rect",
                "x": edge - 1,
                "y": 0,
                "mode": "and",
                "cells": ["***"],
                "error": True,
            },
            {"op": "step", "n": "11"},
        ],
    )
    edit(
        "clear-outside",
        "B3/S23",
        [
            {
                "op": "fill_random",
                "x0": -30,
                "y0": -20,
                "x1": 29,
                "y1": 19,
                "density": 0.4,
                "seed": 8,
            },
            {"op": "set_cell", "x": edge, "y": -edge, "alive": True},
            {"op": "set_cell", "x": -edge + 1, "y": edge - 1, "alive": True},
            {"op": "clear_outside", "x0": -9, "y0": -13, "x1": 17, "y1": 6},
            {"op": "clear_outside", "x0": 5, "y0": 5, "x1": 4, "y1": 5, "error": True},
            {"op": "clear_outside", "x0": 0, "y0": 0, "x1": edge + 1, "y1": 0, "error": True},
            {"op": "step", "n": "25"},
        ],
    )
    m = edge - 1  # a glider moves (m, m) in 4m generations, half of it then past the box
    edit(
        "clear-outside-beyond-the-box",
        "B3/S23",
        [
            {"op": "set_rect", "x": 0, "y": 0, "mode": "copy", "cells": [".*.", "..*", "***"]},
            {"op": "step", "n": str(4 * m)},
            {"op": "set_rect", "x": -5, "y": -5, "mode": "copy", "cells": ["**", "**"]},
            {
                "op": "bounding_box_in",
                "x0": str(-edge),
                "y0": str(-edge),
                "x1": str(edge),
                "y1": str(edge),
            },
            {"op": "clear_outside", "x0": -edge, "y0": -edge, "x1": edge, "y1": edge},
            {"op": "step", "n": "1"},
        ],
    )
    turns: list[dict[str, Any]] = [
        {"op": "fill_random", "x0": -40, "y0": -30, "x1": 39, "y1": 29, "density": 0.5, "seed": 77},
    ]
    for (x0, y0, x1, y1), clockwise in (
        ((0, 0, 6, 3), True),  # X even, Y odd
        ((-17, -11, -9, -2), False),  # X even, Y odd, negative
        ((3, -20, 7, -12), True),  # both even: about a cell corner
        ((-30, 5, -25, 11), False),  # X odd, Y even
        ((-31, 5, -26, 11), True),  # X odd, Y even, the other parity of x + y
        ((10, 10, 14, 14), True),  # square
        ((20, -5, 20, 9), False),  # one column
        ((-2, -1, 2, 1), True),  # both odd: about the center cell
    ):
        turns.append(
            {"op": "rotate_rect", "x0": x0, "y0": y0, "x1": x1, "y1": y1, "clockwise": clockwise}
        )
    turns += [
        {"op": "flip_rect", "x0": -35, "y0": -25, "x1": -10, "y1": -3, "horizontal": True},
        {"op": "flip_rect", "x0": 0, "y0": -28, "x1": 33, "y1": 2, "horizontal": False},
        {
            "op": "rotate_rect",
            "x0": edge - 10,
            "y0": 0,
            "x1": edge,
            "y1": 100,
            "clockwise": True,
            "error": True,
        },
        {"op": "flip_rect", "x0": 4, "y0": 4, "x1": 3, "y1": 4, "horizontal": True, "error": True},
        {"op": "step", "n": "9"},
    ]
    edit("rotate-and-flip", "B36/S23", turns)
    gun = rows(builtin("Gosper glider gun"))
    edit(
        "turns-at-the-box",
        "B3/S23",
        [
            *(
                {"op": "set_rect", "x": x, "y": y, "mode": "or", "cells": gun}
                for x, y in (
                    (-999_999_000, -999_999_000),
                    (999_990_000, 3),
                    (5, 999_999_000),
                    (-7, -7),
                )
            ),
            {
                "op": "rotate_rect",
                "x0": -edge,
                "y0": -edge,
                "x1": edge,
                "y1": edge - 1,
                "clockwise": True,
            },
            {
                "op": "rotate_rect",
                "x0": -edge + 1,
                "y0": -edge,
                "x1": edge,
                "y1": edge,
                "clockwise": False,
            },
            {
                "op": "flip_rect",
                "x0": -edge,
                "y0": -edge,
                "x1": edge,
                "y1": edge,
                "horizontal": False,
            },
            {
                "op": "flip_rect",
                "x0": -edge,
                "y0": -edge,
                "x1": edge,
                "y1": edge,
                "horizontal": True,
            },
            {"op": "step", "n": "64"},
        ],
    )
    edit(
        "set-generation",
        "B3/S23",
        [
            {"op": "set_rect", "x": 0, "y": 0, "mode": "copy", "cells": [".*.", "..*", "***"]},
            {"op": "step", "n": "10"},
            {"op": "set_generation", "n": "123456789012345678901234567890"},
            {"op": "step", "n": "5"},
            {"op": "set_generation", "n": "-1", "error": True},
            {"op": "set_generation", "n": "0"},
            {"op": "step", "n": "3"},
        ],
    )
    big = 2**70
    queries: list[dict[str, Any]] = [
        {"op": "fill_random", "x0": -20, "y0": -15, "x1": 19, "y1": 14, "density": 0.3, "seed": 4},
        {"op": "set_rect", "x": 40, "y": 40, "mode": "copy", "cells": [".*.", "..*", "***"]},
        {"op": "set_cell", "x": 999_999_999, "y": -999_999_999, "alive": True},
    ]
    for box in (
        (-20, -15, 19, 14),
        (-5, -5, 5, 5),
        (-100, -100, -21, 100),
        (5, 5, 4, 5),
        (-(10**21), -(10**21), 10**21, 10**21),
        (0, -(10**9), 10**9, 0),
        (17, -3, 60, 2),
    ):
        queries.append(
            {"op": "bounding_box_in", **dict(zip(("x0", "y0", "x1", "y1"), map(str, box)))}
        )
    queries.append({"op": "step", "n": str(4 * big)})
    for box in (
        (big, big, big + 100, big + 100),
        (big + 41, big + 40, big + 42, big + 42),
        (-big, -big, big, big),
        (big + 43, big, big + 1000, big + 1000),
    ):
        queries.append(
            {"op": "bounding_box_in", **dict(zip(("x0", "y0", "x1", "y1"), map(str, box)))}
        )
    edit("bounding-box-in", "B3/S23", queries)
    edit(
        "advance-selection",
        "B3/S23",
        [
            {"op": "set_rect", "x": 0, "y": 0, "mode": "copy", "cells": gun},
            {"op": "set_rect", "x": 500, "y": 500, "mode": "copy", "cells": ["**", "**"]},
            {
                "op": "fill_random",
                "x0": -60,
                "y0": 40,
                "x1": -20,
                "y1": 70,
                "density": 0.4,
                "seed": 9,
            },
            {"op": "advance_selection", "x0": -5, "y0": -5, "x1": 40, "y1": 15, "n": str(2**40)},
            {"op": "advance_selection", "x0": -55, "y0": 45, "x1": -30, "y1": 60, "n": "37"},
            {"op": "advance_selection", "x0": 490, "y0": 490, "x1": 510, "y1": 510, "n": "1"},
            {"op": "advance_selection", "x0": -1, "y0": -1, "x1": 4, "y1": 4, "n": "0"},
            {
                "op": "advance_selection",
                "x0": 0,
                "y0": 0,
                "x1": 10,
                "y1": 10,
                "n": str(2**510),
                "error": True,
            },
            {
                "op": "advance_selection",
                "x0": 5,
                "y0": 5,
                "x1": 4,
                "y1": 5,
                "n": "1",
                "error": True,
            },
            {
                "op": "advance_selection",
                "x0": 0,
                "y0": 0,
                "x1": edge + 1,
                "y1": 3,
                "n": "1",
                "error": True,
            },
            {"op": "step", "n": "3"},
        ],
    )
    edit(
        "advance-outside",
        "B3/S23",
        [
            {"op": "set_rect", "x": 0, "y": 0, "mode": "copy", "cells": gun},
            {"op": "set_rect", "x": 100, "y": 100, "mode": "copy", "cells": ["**.*", "**.."]},
            {
                "op": "fill_random",
                "x0": 60,
                "y0": -40,
                "x1": 90,
                "y1": -20,
                "density": 0.4,
                "seed": 10,
            },
            {"op": "advance_outside", "x0": 99, "y0": 99, "x1": 104, "y1": 102, "n": "1000"},
            {"op": "advance_outside", "x0": -1000, "y0": -1000, "x1": 1000, "y1": 1000, "n": "64"},
            {"op": "advance_outside", "x0": 0, "y0": 0, "x1": 3, "y1": 3, "n": "-1", "error": True},
            {"op": "step", "n": "2"},
        ],
    )
    edit(
        "advance-highlife",
        "B36/S23",
        [
            {
                "op": "set_rect",
                "x": -2,
                "y": -2,
                "mode": "copy",
                "cells": rows(builtin("Replicator (HighLife)")),
            },
            {
                "op": "fill_random",
                "x0": 20,
                "y0": -10,
                "x1": 45,
                "y1": 10,
                "density": 0.35,
                "seed": 11,
            },
            {"op": "advance_selection", "x0": -12, "y0": -12, "x1": 12, "y1": 12, "n": "48"},
            {"op": "advance_outside", "x0": -12, "y0": -12, "x1": 12, "y1": 12, "n": "33"},
        ],
    )


# -- pattern files (spec/formats.md) -----------------------------------------------------------

FORMATS_SPEC_VERSION = "0.16.0"
_ADAM7 = (
    (0, 0, 8, 8),
    (4, 0, 8, 8),
    (0, 4, 4, 8),
    (2, 0, 4, 4),
    (0, 2, 2, 4),
    (1, 0, 2, 2),
    (0, 1, 1, 2),
)
_PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def _pack_samples(values: Any, depth: int) -> bytes:
    """Samples packed as PNG rows and BMP indices are: big-endian at 16 bits, high bits
    first below 8, the last byte padded with zeros."""
    flat = [int(v) for v in np.asarray(values).reshape(-1)]
    if depth == 16:
        return b"".join(v.to_bytes(2, "big") for v in flat)
    if depth == 8:
        return bytes(flat)
    out = bytearray()
    acc = bits = 0
    for v in flat:
        acc, bits = (acc << depth) | v, bits + depth
        if bits == 8:
            out.append(acc)
            acc = bits = 0
    if bits:
        out.append(acc << (8 - bits))
    return bytes(out)


def _png_filter(kind: int, raw: bytes, prior: bytes, bpp: int) -> bytes:
    out = bytearray([kind])
    for i, x in enumerate(raw):
        a = raw[i - bpp] if i >= bpp else 0
        b = prior[i]
        c = prior[i - bpp] if i >= bpp else 0
        if kind == 0:
            p = 0
        elif kind == 1:
            p = a
        elif kind == 2:
            p = b
        elif kind == 3:
            p = (a + b) // 2
        else:
            estimate = a + b - c
            pa, pb, pc = abs(estimate - a), abs(estimate - b), abs(estimate - c)
            p = a if pa <= pb and pa <= pc else b if pb <= pc else c
        out.append((x - p) & 0xFF)
    return bytes(out)


def _png_file(
    samples: Any,
    depth: int,
    color: int,
    *,
    palette: bytes | None = None,
    trns: bytes | None = None,
    filters: tuple[int, ...] = (0,),
    interlace: bool = False,
    split_idat: bool = False,
    ancillary: tuple[tuple[bytes, bytes], ...] = (),
) -> bytes:
    """A PNG written by hand, so that every color type, depth, filter and interlace a reader
    must handle can be pinned. ``samples`` is (height, width, channels) sample values."""
    import zlib

    samples = np.asarray(samples)
    if samples.ndim == 2:
        samples = samples[:, :, None]
    height, width, channels = samples.shape
    assert channels == _PNG_CHANNELS[color]
    bpp = max(1, channels * depth // 8)

    def scanlines(sub: Any) -> bytes:
        data = b""
        prior = None
        for r in range(sub.shape[0]):
            raw = _pack_samples(sub[r], depth)
            kind = filters[r % len(filters)]
            data += _png_filter(kind, raw, prior if prior is not None else bytes(len(raw)), bpp)
            prior = raw
        return data

    if interlace:
        stream = b"".join(
            scanlines(samples[y0::dy, x0::dx])
            for x0, y0, dx, dy in _ADAM7
            if x0 < width and y0 < height
        )
    else:
        stream = scanlines(samples)
    packed = zlib.compress(stream, 9)

    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(kind + body) & 0xFFFFFFFF
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)

    out = b"\x89PNG\r\n\x1a\n"
    out += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, depth, color, 0, 0, interlace))
    for kind, body in ancillary:
        out += chunk(kind, body)
    if palette is not None:
        out += chunk(b"PLTE", palette)
    if trns is not None:
        out += chunk(b"tRNS", trns)
    if split_idat:
        half = len(packed) // 2
        out += chunk(b"IDAT", packed[:half]) + chunk(b"IDAT", packed[half:])
    else:
        out += chunk(b"IDAT", packed)
    return out + chunk(b"IEND", b"")


def _bmp_file(
    width: int,
    height: int,
    bits: int,
    rows: list[bytes],
    *,
    palette: list[tuple[int, int, int]] | None = None,
    header: int = 40,
    compression: int = 0,
    masks: tuple[int, int, int] = (0, 0, 0),
    top_down: bool = False,
    colors: int | None = None,
) -> bytes:
    """A BMP written by hand: ``rows`` top to bottom and unpadded, ``palette`` as (r, g, b)."""
    stride = (width * bits + 31) // 32 * 4
    padded = [row + bytes(stride - len(row)) for row in rows]
    pixels = b"".join(padded if top_down else padded[::-1])
    entries = palette or []
    if header == 12:
        info = struct.pack("<IHHHH", 12, width, height, 1, bits)
        table = b"".join(bytes((b, g, r)) for r, g, b in entries)
    else:
        count = len(entries) if colors is None else colors
        info = struct.pack(
            "<IiiHHIIiiII",
            header,
            width,
            -height if top_down else height,
            1,
            bits,
            compression,
            len(pixels),
            2835,
            2835,
            count,
            0,
        )
        if header >= 52:
            info += struct.pack("<III", *masks)
        info += bytes(header - len(info))
        if header == 40 and compression == 3:
            info += struct.pack("<III", *masks)
        table = b"".join(bytes((b, g, r, 0)) for r, g, b in entries)
    offset = 14 + len(info) + len(table)
    return b"BM" + struct.pack("<IHHI", offset + len(pixels), 0, 0, offset) + info + table + pixels


def _signed_text(value: int) -> str:
    return "-" + decimal_text.digits_of(-value) if value < 0 else decimal_text.digits_of(value)


def write_formats_cases() -> None:
    """Pattern files (spec/formats.md; spec/macrocell.md "Metadata" and "Timelines"): what
    every format reads as, detection, gzip, metadata read and written, and Macrocell
    timelines, all under vectors/formats/."""
    import gzip
    import io

    from PIL import Image

    from heaton_life.ca.hashlife import HashLife, read_timeline, read_universe, write_timeline
    from heaton_life.init import PatternMetadata, detect_format, read_pattern, rle_encode

    root = VECTOR_ROOT / "formats"

    def case(name: str) -> Path:
        d = root / name
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save(d: Path, meta: dict[str, Any]) -> None:
        full = {"spec_version": FORMATS_SPEC_VERSION, "family": "formats", "tier": "bit-exact"}
        full.update(meta)
        (d / "params.json").write_text(
            json.dumps(full, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(f"wrote {d.relative_to(REPO_ROOT)}")

    def gray_png(arr: Any) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(np.asarray(arr).astype(np.uint8), mode="L").save(buf, format="PNG")
        return buf.getvalue()

    def notes(m: PatternMetadata) -> dict[str, Any]:
        return {"name": m.name, "author": m.author, "comments": list(m.comments)}

    def state(d: Path, u: HashLife, label: str) -> dict[str, Any]:
        text = u.to_macrocell()
        box = u.bounding_box()
        entry: dict[str, Any] = {
            "generation": decimal_text.digits_of(u.generation),
            "population": decimal_text.digits_of(u.population),
            "bounding_box": None if box is None else [_signed_text(v) for v in box],
        }
        if len(text) <= _HASHLIFE_INLINE_BYTES:
            (d / f"{label}.mc").write_text(text, newline="\n")
            entry["state"] = f"{label}.mc"
        else:
            entry["state_sha256"] = hashlib.sha256(text.encode("ascii")).hexdigest()
            entry["state_lines"] = text.count("\n")
        return entry

    # -- read: a file of any format into a grid ---------------------------------------
    def read(
        name: str,
        data: bytes,
        ext: str,
        *,
        trim: bool = False,
        limit: Any = "default",
        expect: Any = None,
        error: bool = False,
    ) -> None:
        d = case(f"read-{name}")
        (d / f"input.{ext}").write_bytes(data)
        meta: dict[str, Any] = {
            "kind": "read",
            "input": f"input.{ext}",
            "trim": trim,
            "limit": limit,
        }
        try:
            if limit == "default":
                f = read_pattern(data, trim=trim)
            else:
                f = read_pattern(data, trim=trim, max_cells=limit)
        except ValueError:
            assert error, f"read-{name} was meant to read"
            meta["error"] = True
            save(d, meta)
            return
        assert not error, f"read-{name} was meant to be refused"
        if expect is not None:
            assert np.array_equal(f.cells, np.asarray(expect, dtype=np.uint8)), name
        (d / "grid.png").write_bytes(gray_png(f.cells))
        canonical = rle_encode(f.cells, f.rule or "B3/S23", metadata=f.metadata)
        (d / "canonical.rle").write_text(canonical, encoding="utf-8", newline="\n")
        meta.update(
            {
                "format": f.format,
                "x": _signed_text(f.x),
                "y": _signed_text(f.y),
                "rule": f.rule,
                "generation": decimal_text.digits_of(f.generation),
                "metadata": notes(f.metadata),
                "grid": {"file": "grid.png", "shape": list(f.cells.shape)},
                "canonical": "canonical.rle",
            }
        )
        save(d, meta)

    gun = (
        "24bo$22bobo$12b2o6b2o12b2o$11bo3bo4b2o12b2o$2o8bo5bo3b2o$2o8bo3bob2o4bobo$"
        "10bo5bo7bo$11bo3bo$12b2o!"
    )
    glider = np.array([[0, 1, 0], [0, 0, 1], [1, 1, 1]], dtype=np.uint8)

    # RLE: metadata, the #CXRLE position, trimming, text encodings, line ends, gzip.
    gun_rle = (
        "#N Gosper glider gun\n#O Bill Gosper\n#C The first gun found, in 1970.\n"
        "#c A lowercase tag is a comment too.\n#C\n#P 0 0\n#r 23/3\n"
        f"x = 36, y = 9, rule = B3/S23\n{gun}\n#C A comment after the end counts.\n"
    )
    read("rle-metadata", gun_rle.encode(), "rle")
    read(
        "rle-cxrle",
        b"#CXRLE Pos=-3,4 Gen=7\n#N Glider\n#O   spaced author   \n#N A second name\n"
        b"x = 3, y = 3, rule = B3/S23\nbo$2bo$3o!\n",
        "rle",
        expect=glider,
    )
    read(
        "rle-trim",
        b"#CXRLE Pos=10,20\n#C dead margins on every side\nx = 9, y = 7, rule = B36/S23\n"
        b"3$3b2o$4bo3b!\n",
        "rle",
        trim=True,
    )
    read(
        "rle-wireworld",
        b"#N Diode\n#C Electrons pass to the right only.\nx = 7, y = 3, rule = WireWorld\n"
        b"3.2C$4C.3C$3.2C!\n",
        "rle",
    )
    utf8 = (
        "\ufeff#N Café glider\n#O Ångström\n#C ą, Å and — keep a 0x85 byte inside one line.\n"
        "x = 3, y = 3, rule = B3/S23\nbo$2bo$3o!\n"
    )
    read("rle-utf8", utf8.encode("utf-8"), "rle", expect=glider)
    read(
        "rle-latin1",
        "#N Café in Latin-1\nx = 3, y = 3\nbo$2bo$3o!\n".encode("latin-1"),
        "rle",
        expect=glider,
    )
    read(
        "rle-cr-line-ends",
        b"#N Glider\r#C old line ends\rx = 3, y = 3, rule = B3/S23\rbo$2bo$\r3o!\r",
        "rle",
        expect=glider,
    )
    read("rle-gzip", gzip.compress(gun_rle.encode(), mtime=0), "rle.gz")

    # Plaintext.
    read(
        "plaintext-glider",
        b"!Name: Glider\n!Author: Richard K. Guy\n!The smallest spaceship.\n!\n.O\n..O\nOOO\n",
        "cells",
        expect=glider,
    )
    read(
        "plaintext-rows",
        b"!Name: Rows\n\n*.*\n\n.O   \nOOOO.\n  !  indented comment\n..O\n\n\n",
        "cells",
        expect=[
            [0, 0, 0, 0, 0],
            [1, 0, 1, 0, 0],
            [0, 0, 0, 0, 0],
            [0, 1, 0, 0, 0],
            [1, 1, 1, 1, 0],
            [0, 0, 1, 0, 0],
        ],
    )
    read("plaintext-bare", b"OO\r\nOO\r\n", "cells", expect=[[1, 1], [1, 1]])
    read("plaintext-trim", b"!Name: Block\n....\n.OO.\n.OO.\n....\n", "cells", trim=True)

    # Life 1.05 and 1.06.
    read(
        "life105-blocks",
        b"#Life 1.05\n#D Two blocks of rows,\n#D placed by #P.\n#N\n#P -1 -1\n.*.\n..*\n***\n"
        b"#P 4 -3\n**\n\n*O\n",
        "lif",
    )
    read(
        "life105-rule",
        b"\n#Life 1.05\n#R 32/63\n**\n#P 2 2\n.*\n#X an unknown line\n",
        "lif",
    )
    read("life105-bs-rule", b"#Life 1.05\n#R B36/S23\n#P 0 0\n***\n", "lif")
    read(
        "life106-glider",
        b"#Life 1.06\n#D a glider, one cell a line\n0 -1\n1 0\n\n-1 1\n0 1\n1 1\n1 1\n",
        "lif",
        expect=glider,
    )
    far = 10**30
    read(
        "life106-far",
        f"#Life 1.06\n{far} {-far}\n{far + 2} {-far + 1}\n".encode(),
        "lif",
        expect=[[1, 0, 0], [0, 0, 1]],
    )

    # PNG: every color type and depth, the filters, interlacing, and what isn't read.
    rgb = np.full((4, 5, 3), 255, dtype=np.uint16)
    rgb[0, 1] = (254, 255, 255)  # near white is alive
    rgb[1, 2] = (0, 0, 0)
    rgb[2, 3] = (255, 0, 255)
    rgb[3, 0] = (12, 34, 56)
    rgb_live = [[0, 1, 0, 0, 0], [0, 0, 1, 0, 0], [0, 0, 0, 1, 0], [1, 0, 0, 0, 0]]
    read(
        "png-rgb8",
        _png_file(
            rgb,
            8,
            2,
            filters=(0, 1, 2, 3, 4),
            split_idat=True,
            ancillary=((b"gAMA", struct.pack(">I", 45455)),),
        ),
        "png",
        expect=rgb_live,
    )
    read("png-rgb8-paeth", _png_file(rgb, 8, 2, filters=(4,)), "png", expect=rgb_live)
    rgba = np.zeros((2, 3, 4), dtype=np.uint16)
    rgba[0, 0] = (255, 255, 255, 255)
    rgba[0, 1] = (255, 255, 255, 0)  # transparent white: dead
    rgba[0, 2] = (0, 0, 0, 0)  # transparent black: alive
    rgba[1] = (255, 255, 255, 128)
    rgba[1, 1] = (255, 255, 254, 255)
    read("png-rgba8", _png_file(rgba, 8, 6, filters=(1, 3)), "png", expect=[[0, 0, 1], [0, 1, 0]])
    gray1 = np.array([[1] * 10, [1, 0, 1, 0, 1, 1, 1, 1, 1, 0], [0] * 10])
    read("png-gray1", _png_file(gray1, 1, 0, filters=(2,)), "png", expect=1 - gray1)
    gray4 = np.array([[15, 14, 0, 7, 15], [15, 15, 15, 15, 1]])
    read(
        "png-gray4",
        _png_file(gray4, 4, 0, filters=(4,)),
        "png",
        expect=[[0, 1, 1, 1, 0], [0, 0, 0, 0, 1]],
    )
    gray16 = np.array([[65535, 65280, 65279, 0], [65535, 300, 65535, 65534]])
    read(
        "png-gray16",
        _png_file(gray16, 16, 0, filters=(1,)),
        "png",
        expect=[[0, 0, 1, 1], [0, 1, 0, 0]],
    )
    rgb16 = np.full((2, 3, 3), 65535)
    rgb16[0, 1] = (65535, 65280, 65535)  # high bytes all 255: white
    rgb16[0, 2] = (65535, 65279, 65535)
    rgb16[1, 0] = (0, 65535, 65535)
    read("png-rgb16", _png_file(rgb16, 16, 2, filters=(3,)), "png", expect=[[0, 0, 1], [1, 0, 0]])
    graya16 = np.array([[[65535, 0], [65280, 65535], [1234, 0]]])
    read("png-graya16", _png_file(graya16, 16, 4), "png", expect=[[0, 0, 1]])
    pal = bytes([255, 255, 255, 0, 0, 0, 255, 255, 254, 255, 255, 255])
    pal2 = np.array([[0, 1, 2, 3, 0], [3, 3, 1, 0, 2]])
    read(
        "png-palette2",
        _png_file(pal2, 2, 3, palette=pal),
        "png",
        expect=[[0, 1, 1, 0, 0], [0, 0, 1, 0, 1]],
    )
    pal8 = np.array([[0, 1, 2], [2, 1, 0]])
    read(
        "png-palette8-trns",
        _png_file(
            pal8,
            8,
            3,
            palette=bytes([255, 255, 255, 9, 9, 9, 255, 255, 255]),
            trns=bytes([0, 255, 0]),
        ),
        "png",
        expect=[[0, 1, 0], [0, 1, 0]],
    )
    rng = np.random.default_rng(16)
    noisy = rng.integers(0, 256, size=(7, 11, 3))
    noisy[rng.random((7, 11)) < 0.5] = 255
    noisy_live = ~(noisy == 255).all(axis=2)
    read(
        "png-interlaced",
        _png_file(noisy, 8, 2, filters=(0, 4, 1), interlace=True),
        "png",
        expect=noisy_live,
    )
    read(
        "png-interlaced-tiny",
        _png_file(np.array([[0, 1, 0]]), 1, 0, interlace=True),
        "png",
        expect=[[1, 0, 1]],
    )
    read("png-trim", _png_file(gray1, 1, 0), "png", trim=True)

    # BMP: the header forms, bit counts, bit fields, row order and padding.
    def bgr(colors: Any) -> bytes:
        return b"".join(bytes((b, g, r)) for r, g, b in colors)

    rows24 = [bgr(row) for row in rgb.astype(int).tolist()]
    read("bmp-24", _bmp_file(5, 4, 24, rows24), "bmp", expect=rgb_live)
    words32 = [[0xAB000000 | r << 16 | g << 8 | b for r, g, b in row] for row in rgb.tolist()]
    rows32 = [b"".join(struct.pack("<I", w) for w in row) for row in words32]
    read("bmp-32-top-down", _bmp_file(5, 4, 32, rows32, top_down=True), "bmp", expect=rgb_live)
    idx8 = np.array([[0, 1, 2, 2], [2, 0, 1, 2]])
    palette8 = [(255, 255, 255), (0, 0, 0), (255, 255, 255)]
    read(
        "bmp-8",
        _bmp_file(4, 2, 8, [bytes(row) for row in idx8.tolist()], palette=palette8),
        "bmp",
        expect=[[0, 1, 0, 0], [0, 0, 1, 0]],
    )
    idx4 = np.array([[0, 3, 15, 1, 0], [1, 1, 0, 15, 3]])
    palette16 = [(255, 255, 255)] + [(i * 16, i * 16, i * 16) for i in range(1, 16)]
    palette16[15] = (255, 255, 255)
    read(
        "bmp-4",
        _bmp_file(5, 2, 4, [_pack_samples(row, 4) for row in idx4.tolist()], palette=palette16),
        "bmp",
        expect=[[0, 1, 0, 1, 0], [1, 1, 0, 0, 1]],
    )
    idx1 = np.array([[1] * 13, [0, 1] * 6 + [0], [1] * 12 + [0]])
    read(
        "bmp-1",
        _bmp_file(
            13,
            3,
            1,
            [_pack_samples(row, 1) for row in idx1.tolist()],
            palette=[(0, 0, 0), (255, 255, 255)],
        ),
        "bmp",
        expect=1 - idx1,
    )
    w555 = [[0x7FFF, 0xFFFF, 0x7FFE, 0x7BFF], [0x0000, 0x7FFF, 0x7FEF, 0xFFFF]]
    rows555 = [b"".join(struct.pack("<H", w) for w in row) for row in w555]
    read("bmp-16", _bmp_file(4, 2, 16, rows555), "bmp", expect=[[0, 0, 1, 1], [1, 0, 1, 0]])
    w565 = [[0xFFFF, 0xFFDF, 0xF7FF], [0x0000, 0xFFFF, 0xFFFE]]
    rows565 = [b"".join(struct.pack("<H", w) for w in row) for row in w565]
    read(
        "bmp-16-565",
        _bmp_file(3, 2, 16, rows565, header=124, compression=3, masks=(0xF800, 0x07E0, 0x001F)),
        "bmp",
        expect=[[0, 1, 1], [1, 0, 1]],
    )
    wfields = [[0x00FFFFFF, 0xFFFFFF00, 0x00FFFF00], [0xFF000000, 0x12FFFFFF, 0x00FFFFFE]]
    rowsf = [b"".join(struct.pack("<I", w) for w in row) for row in wfields]
    read(
        "bmp-32-fields",
        _bmp_file(3, 2, 32, rowsf, compression=3, masks=(0x000000FF, 0x0000FF00, 0x00FF0000)),
        "bmp",
        expect=[[0, 1, 1], [1, 0, 1]],
    )
    full_palette = palette8 + [(0, 0, 0)] * (256 - len(palette8))  # a core header's is 2^bits
    read(
        "bmp-core",
        _bmp_file(4, 2, 8, [bytes(row) for row in idx8.tolist()], palette=full_palette, header=12),
        "bmp",
        expect=[[0, 1, 0, 0], [0, 0, 1, 0]],
    )
    read(
        "bmp-v4-palette-count",
        _bmp_file(
            4, 2, 8, [bytes(row) for row in idx8.tolist()], palette=palette8, header=108, colors=3
        ),
        "bmp",
        expect=[[0, 1, 0, 0], [0, 0, 1, 0]],
    )

    # Macrocell, gzip around anything.
    mc = (
        "[M2] (example 1.0)\n#R b36 / S23\n#G 41\n#N Two blocks far apart\n#O Someone\n"
        "#C Macrocell comments,\n#c in order.\n$$$$....**$....**$\n4 0 0 0 1\n5 0 0 0 2\n"
        "6 0 0 0 3\n7 4 0 0 4\n"
    )
    read("macrocell-metadata", mc.encode(), "mc")
    read("macrocell-gzip", gzip.compress(mc.encode(), mtime=0), "mc.gz")
    read("png-gzip", gzip.compress(_png_file(gray1, 1, 0), mtime=0), "png.gz", expect=1 - gray1)
    packed = gzip.compress(gun_rle.encode(), mtime=0)
    read("error-gzip-cut-short", packed[:-8], "rle.gz", error=True)
    read("error-gzip-cut-in-the-data", packed[: len(packed) // 2], "rle.gz", error=True)
    read("error-gzip-two-members", packed + packed, "rle.gz", error=True)
    read("error-gzip-trailing-bytes", packed + b"\n", "rle.gz", error=True)
    damaged = bytearray(packed)
    damaged[-8] ^= 0x01  # the CRC-32
    read("error-gzip-damaged-crc", bytes(damaged), "rle.gz", error=True)

    # The decode limit and trimming.
    read("limit-plaintext-exactly", b"OO...\n.....\n..O.O\n", "cells", limit=15)
    read("limit-plaintext-one-short", b"OO...\n.....\n..O.O\n", "cells", limit=14, error=True)
    read("limit-image", _png_file(gray4, 4, 0), "png", limit=9, error=True)
    read("limit-image-trimmed", _png_file(gray4, 4, 0), "png", limit=9, trim=True, error=True)
    read("limit-life106-box", b"#Life 1.06\n0 0\n3 2\n", "lif", limit=11, error=True)

    # Errors.
    read("error-plaintext-character", b"!Name: x\n.O\nOx\n", "cells", error=True)
    read("error-life106-line", b"#Life 1.06\n1 2 3\n", "lif", error=True)
    read("error-life106-plus-sign", b"#Life 1.06\n+1 2\n", "lif", error=True)
    read("error-life105-position", b"#Life 1.05\n#P 1\n*\n", "lif", error=True)
    read("error-life105-character", b"#Life 1.05\n#P 0 0\n*o*\n", "lif", error=True)
    read("error-life106-no-cells", b"#Life 1.06\n#D nothing but a comment\n", "lif", error=True)
    read("error-empty", b" \n\t\n", "rle", error=True)
    read("error-binary", b"GIF89a\x01\x00\x01\x00\x00\x00\x00", "gif", error=True)
    read(
        "error-bmp-run-length",
        _bmp_file(4, 2, 8, [bytes(row) for row in idx8.tolist()], palette=palette8, compression=1),
        "bmp",
        error=True,
    )
    read(
        "error-bmp-masks",
        _bmp_file(3, 2, 16, rows565, compression=3, masks=(0xF800, 0x07E0, 0x003F)),
        "bmp",
        error=True,
    )
    read(
        "error-bmp-index",
        _bmp_file(4, 2, 8, [bytes(row) for row in idx8.tolist()], palette=palette8[:2]),
        "bmp",
        error=True,
    )
    read("error-bmp-truncated", _bmp_file(5, 4, 24, rows24)[:-3], "bmp", error=True)
    read("error-png-index", _png_file(pal2, 2, 3, palette=pal[:9]), "png", error=True)
    read("error-png-no-palette", _png_file(pal2, 2, 3), "png", error=True)
    truncated = _png_file(noisy, 8, 2)
    read("error-png-truncated", truncated[: len(truncated) // 2], "png", error=True)
    read(
        "error-trim-all-white", _png_file(np.full((2, 2), 255), 8, 0), "png", trim=True, error=True
    )
    read("error-cxrle-position", b"#CXRLE Pos=a,0\nx = 1, y = 1\no!\n", "rle", error=True)

    # -- universe: a file of any two-state format into HashLife --------------------------
    def universe(name: str, data: bytes, ext: str, *, error: bool = False) -> None:
        d = case(f"universe-{name}")
        (d / f"input.{ext}").write_bytes(data)
        meta: dict[str, Any] = {"kind": "universe", "input": f"input.{ext}"}
        try:
            found = read_universe(data)
        except ValueError:
            assert error, f"universe-{name} was meant to read"
            meta["error"] = True
            save(d, meta)
            return
        assert not error, f"universe-{name} was meant to be refused"
        u = found.universe
        meta["format"] = found.format
        meta["metadata"] = notes(found.metadata)
        meta.update(state(d, u, "state"))
        (d / "with-metadata.mc").write_text(
            u.to_macrocell(found.metadata), encoding="utf-8", newline="\n"
        )
        meta["with_metadata"] = "with-metadata.mc"
        try:
            text = u.to_rle(found.metadata)
        except ValueError:
            meta["rle_error"] = True
        else:
            (d / "with-metadata.rle").write_text(text, encoding="utf-8", newline="\n")
            meta["rle"] = "with-metadata.rle"
        save(d, meta)

    universe("rle-metadata", ("#CXRLE Pos=-18,-4 Gen=5\n" + gun_rle).encode(), "rle")
    universe("macrocell-metadata", mc.encode(), "mc")
    far_mc = "[M2] (example 1.0)\n#N Far out\n*$\n4 0 0 0 1\n" + "".join(
        f"{k} 0 0 0 {k - 3}\n" for k in range(5, 71)
    )
    universe("macrocell-gzip-far", gzip.compress(far_mc.encode(), mtime=0), "mc.gz")
    universe("plaintext", b"!Name: Glider\n!In a world at last.\n.O\n..O\nOOO\n", "cells")
    universe(
        "life105",
        b"#Life 1.05\n#D blocks at their own places\n#R 23/36\n#P -1 -1\n.*.\n..*\n***\n"
        b"#P 1000 -2000\n**\n**\n",
        "lif",
    )
    universe(
        "life106-edges",
        b"#Life 1.06\n1000000000 -1000000000\n-1000000000 1000000000\n0 0\n",
        "lif",
    )
    universe("life106-empty", b"#Life 1.06\n", "lif")
    universe("png", _png_file(noisy, 8, 2), "png")
    universe(
        "bmp",
        _bmp_file(
            13,
            3,
            1,
            [_pack_samples(row, 1) for row in idx1.tolist()],
            palette=[(0, 0, 0), (255, 255, 255)],
        ),
        "bmp",
    )
    universe("error-life106-outside", b"#Life 1.06\n1000000001 0\n", "lif", error=True)
    universe("life105-b0-rule", b"#Life 1.05\n#R 23/03\n#P 0 0\n**\n", "lif")
    universe("error-rule-text", b"#Life 1.05\n#R WireWorld\n*\n", "lif", error=True)
    universe(
        "error-extended-rle",
        b"x = 2, y = 1, rule = WireWorld\nAC!\n",
        "rle",
        error=True,
    )

    # -- detect: content alone names the format --------------------------------------------
    inputs = [
        b"x = 3, y = 3\nbo$2bo$3o!\n",
        b"#N name\n#C comment\nx = 1, y = 1, rule = B3/S23\no!\n",
        b"bo$2bo$3o!\n",
        b"#C comments before a headerless body\nbo$o!\n",
        b"\n  [M2] (example 1.0)\n$\n",
        b"\xef\xbb\xbf[M2]\n$\n",
        b"#Life 1.05\n*\n",
        b"#Life 1.06\n0 0\n",
        b"!Name: x\n",
        b"  !comment first\n.O\n",
        b".O\nOO\n",
        b"OOO\n",
        b"*.*\n",
        b"O$O\n",
        b"#C x\n.O\n",
        b"\x89PNG\r\n\x1a\n",
        b"BM" + bytes(12) + struct.pack("<I", 40),
        b"BM" + bytes(12) + struct.pack("<I", 41),
        b"BMx",
        gzip.compress(b"!Name: gzip\n.O\n", mtime=0),
        gzip.compress(gzip.compress(b"OO\n", mtime=0), mtime=0),
        b"",
        b"  \r\n\t",
        b"x\x00",
    ]
    entries: list[dict[str, Any]] = []
    for data in inputs:
        try:
            entries.append({"input": data.hex(), "format": detect_format(data)})
        except ValueError:
            entries.append({"input": data.hex(), "error": True})
    save(case("detect-table"), {"kind": "detect", "inputs": entries})

    # -- timelines: frames of one universe in one Macrocell file -----------------------------
    def timeline_read(name: str, text: str, *, error: bool = False) -> None:
        d = case(f"timeline-read-{name}")
        (d / "input.mc").write_text(text, newline="\n")
        meta: dict[str, Any] = {"kind": "timeline-read", "input": "input.mc"}
        try:
            t = read_timeline(text)
        except ValueError:
            assert error, f"timeline-read-{name} was meant to read"
            meta["error"] = True
            save(d, meta)
            return
        assert not error, f"timeline-read-{name} was meant to be refused"
        meta.update(
            {
                "count": len(t.frames),
                "first": decimal_text.digits_of(t.frames[0].generation),
                "step": decimal_text.digits_of(t.step),
                "metadata": notes(t.metadata),
                "universe": state(d, t.universe, "universe"),
            }
        )
        frames = []
        for i, frame in enumerate(t.frames):
            t.universe.restore(frame)
            frames.append(state(d, t.universe, f"frame-{i}"))
        meta["frames"] = frames
        save(d, meta)

    def recorded(rle: str, generations: list[int]) -> tuple[HashLife, list[Any]]:
        u = read_universe(rle).universe
        snapshots = []
        for g in generations:
            u.step(g - u.generation)
            snapshots.append(u.snapshot())
        return u, snapshots

    u, frames = recorded("#CXRLE Pos=-1,-1\nx = 3, y = 3\nbo$2bo$3o!\n", [0, 4, 8])
    written = write_timeline(
        u, frames, metadata=PatternMetadata("Glider", None, ("Three frames.",))
    )
    lines = written.splitlines()
    nodes = [ln for ln in lines if not ln.startswith(("#", "["))]
    refs = [ln for ln in lines if ln.startswith("#FRAME ")]
    shuffled = (
        [
            "[M2] (example 1.0)",
            "#R B3/S23",
            "#G 8",
            refs[2],
            "#FRAMES 3 0 2^2",
            "#N Glider",
            "#C Frame lines anywhere, in any order.",
        ]
        + nodes
        + [refs[1], "#C a comment between frame lines", refs[0]]
    )
    timeline_read("glider", "\n".join(shuffled) + "\n")
    timeline_read(
        "decimal-step-shared-root",
        "[M2] (example 1.0)\n#R B3/S23\n#FRAMES 4 100 5\n**$**$\n#FRAME 0 1\n#FRAME 1 1\n"
        "#FRAME 2 1\n#FRAME 3 1\n",
    )
    timeline_read(
        "small-roots",
        "[M2]\n#FRAMES 3 7 3^2\n1 1 0 0 1\n2 1 0 0 1\n$.*$\n#FRAME 0 1\n#FRAME 1 2\n#FRAME 2 3\n",
    )
    timeline_read("big-step", "[M2]\n#FRAMES 2 0 3^2000\n**$**$\n#FRAME 0 1\n#FRAME 1 1\n")
    timeline_read("largest-step", "[M2]\n#FRAMES 2 1 2^4095\n*$\n#FRAME 0 1\n#FRAME 1 1\n")
    timeline_read("zero-power", "[M2]\n#FRAMES 2 9 0^0\n*$\n#FRAME 0 1\n#FRAME 1 1\n")
    timeline_bad = {
        "missing-frame": "#FRAMES 3 0 1\n*$\n#FRAME 0 1\n#FRAME 2 1\n",
        "frame-twice": "#FRAMES 2 0 1\n*$\n#FRAME 0 1\n#FRAME 0 1\n#FRAME 1 1\n",
        "index-past-count": "#FRAMES 1 0 1\n*$\n#FRAME 0 1\n#FRAME 1 1\n",
        "node-past-the-last": "#FRAMES 1 0 1\n*$\n#FRAME 0 2\n",
        "node-zero": "#FRAMES 1 0 1\n*$\n#FRAME 0 0\n",
        "no-frames-line": "*$\n#FRAME 0 1\n",
        "two-frames-lines": "#FRAMES 1 0 1\n#FRAMES 1 0 1\n*$\n#FRAME 0 1\n",
        "count-zero": "#FRAMES 0 0 1\n*$\n",
        "step-zero": "#FRAMES 1 0 0\n*$\n#FRAME 0 1\n",
        "step-power-zero": "#FRAMES 1 0 0^5\n*$\n#FRAME 0 1\n",
        "step-past-the-limit": "#FRAMES 1 0 2^4096\n*$\n#FRAME 0 1\n",
        "step-computed-past-the-limit": "#FRAMES 1 0 3^2585\n*$\n#FRAME 0 1\n",
        "step-text": "#FRAMES 1 0 2^x\n*$\n#FRAME 0 1\n",
        "negative-first": "#FRAMES 1 -4 1\n*$\n#FRAME 0 1\n",
        "frame-fields": "#FRAMES 1 0 1\n*$\n#FRAME 0\n",
    }
    for name, body in timeline_bad.items():
        timeline_read(f"error-{name}", "[M2]\n" + body, error=True)

    def timeline_write(
        name: str, rle: str, generations: list[int], metadata: PatternMetadata
    ) -> None:
        d = case(f"timeline-write-{name}")
        (d / "input.rle").write_text(rle, newline="\n")
        u, snapshots = recorded(rle, generations)
        text = write_timeline(u, snapshots, metadata=metadata)
        (d / "timeline.mc").write_text(text, encoding="utf-8", newline="\n")
        t = read_timeline(text)
        assert [f.generation for f in t.frames] == generations
        states = []
        for i, frame in enumerate(t.frames):
            t.universe.restore(frame)
            states.append(state(d, t.universe, f"frame-{i}"))
        save(
            d,
            {
                "kind": "timeline-write",
                "input": "input.rle",
                "generations": [decimal_text.digits_of(g) for g in generations],
                "metadata": notes(metadata),
                "timeline": "timeline.mc",
                "frames": states,
            },
        )

    timeline_write(
        "glider",
        "#CXRLE Pos=-1,-1\nx = 3, y = 3, rule = B3/S23\nbo$2bo$3o!\n",
        [0, 4, 8, 12],
        PatternMetadata("Glider", "Richard K. Guy", ("Four frames, four generations apart.",)),
    )
    timeline_write(
        "blinker",
        "#CXRLE Pos=-1,0\nx = 3, y = 1, rule = B3/S23\n3o!\n",
        [0, 1, 2],
        PatternMetadata(),
    )
    timeline_write(
        "gun",
        f"#CXRLE Pos=-18,-4\nx = 36, y = 9, rule = B3/S23\n{gun}\n",
        [0, 30, 60, 90],
        PatternMetadata("Gosper glider gun", None, ("Period 30.", "")),
    )
    timeline_write("single", "x = 2, y = 2, rule = B3/S23\n2o$2o!\n", [5], PatternMetadata())
    timeline_write(
        "step-12",
        "x = 3, y = 3, rule = B36/S23\nbo$2bo$3o!\n",
        [3, 15, 27],
        PatternMetadata(None, None, ("Step 12 is written 12^1.",)),
    )
    timeline_write(
        "step-36-dies",
        "x = 2, y = 1, rule = B3/S23\n2o!\n",
        [0, 36],
        PatternMetadata(None, "nobody"),
    )
    timeline_write(  # B0 without Smax: the frames' cells alternate in what they stand for
        "b0-alternating",
        "#CXRLE Pos=-2,-2\nx = 5, y = 5, rule = B0124/S01H\nbo2bo$2obo$bobo$3b2o$o3bo!\n",
        [1, 4, 7, 10],
        PatternMetadata("Both parities", None, ("Odd frames hold the plane's dead cells.",)),
    )


# -- measuring files, turned rectangles, rule reasons (spec 0.16.0) ----------------------------

GAPS_SPEC_VERSION = "0.16.0"


def _gap_save(d: Path, meta: dict[str, Any]) -> None:
    (d / "params.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"wrote {d.relative_to(REPO_ROOT)}")


def _png_header_only(width: int, height: int, depth: int, color: int) -> bytes:
    """A PNG whose chunks are whole but whose one IDAT holds far too little for its IHDR: its
    header can be measured, its pixels never read."""
    import zlib

    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(kind + body) & 0xFFFFFFFF
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", width, height, depth, color, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"\x00\x00", 9))
        + chunk(b"IEND", b"")
    )


def write_measure_cases() -> None:
    """Measuring a pattern file without making its grid (spec/formats.md "Measuring"), under
    vectors/formats/measure-*: every format and gzip, sizes past any grid, empty patterns,
    pictures whose pixels are never decoded, and the files measuring refuses."""
    import gzip

    from heaton_life.init import measure_pattern, read_pattern

    root = VECTOR_ROOT / "formats"

    def measure(name: str, data: bytes, ext: str, *, error: bool = False) -> None:
        d = root / f"measure-{name}"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"input.{ext}").write_bytes(data)
        meta: dict[str, Any] = {
            "spec_version": GAPS_SPEC_VERSION,
            "family": "formats",
            "tier": "bit-exact",
            "kind": "measure",
            "input": f"input.{ext}",
        }
        try:
            e = measure_pattern(data)
        except ValueError:
            assert error, f"measure-{name} was meant to measure"
            meta["error"] = True
            _gap_save(d, meta)
            return
        assert not error, f"measure-{name} was meant to be refused"
        if e.width * e.height <= 1 << 20:  # small enough to read: the read must agree
            try:
                f = read_pattern(data, max_cells=None)
            except ValueError:
                assert e.width * e.height == 0 or e.format in ("png", "bmp"), name
            else:
                assert (f.format, f.x, f.y, f.rule, f.generation) == (
                    e.format,
                    e.x,
                    e.y,
                    e.rule,
                    e.generation,
                ), name
                assert f.metadata == e.metadata and f.cells.shape == (e.height, e.width), name
        meta.update(
            {
                "format": e.format,
                "width": decimal_text.digits_of(e.width),
                "height": decimal_text.digits_of(e.height),
                "x": _signed_text(e.x),
                "y": _signed_text(e.y),
                "rule": e.rule,
                "generation": decimal_text.digits_of(e.generation),
                "metadata": {
                    "name": e.metadata.name,
                    "author": e.metadata.author,
                    "comments": list(e.metadata.comments),
                },
                "two_state": e.two_state,
            }
        )
        _gap_save(d, meta)

    gun = (
        "24bo$22bobo$12b2o6b2o12b2o$11bo3bo4b2o12b2o$2o8bo5bo3b2o$2o8bo3bob2o4bobo$"
        "10bo5bo7bo$11bo3bo$12b2o!"
    )
    gun_rle = (
        "#N Gosper glider gun\n#O Bill Gosper\n#C The first gun found, in 1970.\n"
        f"x = 36, y = 9, rule = B3/S23\n{gun}\n"
    )

    # RLE: the counted extent, its #CXRLE line, the dialect, gzip, and empty patterns.
    measure("rle-metadata", gun_rle.encode(), "rle")
    measure(
        "rle-cxrle",
        b"#CXRLE Pos=-3,4 Gen=7\n#N Glider\nx = 3, y = 3, rule = B3/S23\nbo$2bo$3o!\n",
        "rle",
    )
    measure(
        "rle-declared-giant",
        b"#N Declared giant\nx = 1000000000, y = 1000000000, rule = B3/S23\nbo$2bo$3o!\n",
        "rle",
    )
    measure(
        "rle-run-past-64-bits",
        b"#CXRLE Pos=-5,-6 Gen=123456789012345678901234567890\nx = 2, y = 1, rule = B36/S23\n"
        b"o36893488147419103232bo!\n",
        "rle",
    )
    measure(
        "rle-wireworld",
        b"#N Diode\nx = 7, y = 3, rule = WireWorld\n3.2C$4C.3C$3.2C!\n",
        "rle",
    )
    measure("rle-gzip", gzip.compress(gun_rle.encode(), mtime=0), "rle.gz")
    measure("rle-dead-declared", b"x = 4, y = 2, rule = B3/S23\n!\n", "rle")
    measure(
        "rle-empty", b"#CXRLE Pos=7,7\n#C nothing here\nx = 0, y = 0, rule = B3/S23\n!\n", "rle"
    )

    # Plaintext and Life 1.0x: rows and coordinates, no cell kept.
    measure(
        "plaintext-rows",
        b"!Name: Rows\n\n*.*\n\n.O   \nOOOO.\n  !  indented comment\n..O\n\n\n",
        "cells",
    )
    measure("plaintext-no-rows", b"!Name: Nothing\n!only comments\n\n\n", "cells")
    measure(
        "life105-blocks",
        b"#Life 1.05\n#D Two blocks of rows,\n#D placed by #P.\n#N\n#P -1 -1\n.*.\n..*\n***\n"
        b"#P 4 -3\n**\n\n*O\n",
        "lif",
    )
    far = 10**30
    measure("life106-far", f"#Life 1.06\n{far} {-far}\n{far + 2} {-far + 1}\n".encode(), "lif")
    measure(
        "life106-giant-box",
        b"#Life 1.06\n#D two cells far apart\n-1000000000000 0\n1000000000000 7\n",
        "lif",
    )
    measure("life106-no-cells", b"#Life 1.06\n#D nothing but a comment\n#R 23/3\n", "lif")

    # Macrocell: from its tree, roots of every small level, and a root of level 70.
    mc = (
        "[M2] (example 1.0)\n#R b36 / S23\n#G 41\n#N Two blocks far apart\n#O Someone\n"
        "#C Macrocell comments,\n#c in order.\n$$$$....**$....**$\n4 0 0 0 1\n5 0 0 0 2\n"
        "6 0 0 0 3\n7 4 0 0 4\n"
    )
    measure("macrocell-metadata", mc.encode(), "mc")
    far_mc = "[M2] (example 1.0)\n#N Far out\n*$\n4 0 0 0 1\n" + "".join(
        f"{k} 0 0 0 {k - 3}\n" for k in range(5, 71)
    )
    measure("macrocell-far-gzip", gzip.compress(far_mc.encode(), mtime=0), "mc.gz")
    measure("macrocell-root-level-1", b"[M2] (example 1.0)\n1 0 1 1 0\n", "mc")
    measure("macrocell-root-level-2", b"[M2] (example 1.0)\n1 0 0 0 1\n2 0 0 1 0\n", "mc")
    measure("macrocell-root-leaf", b"[M2] (example 1.0)\n#G 9\n.*$..*$***$\n", "mc")
    measure(
        "macrocell-multistate",
        b"[M2] (example 1.0)\n1 1 0 0 1\n2 1 0 0 1\n3 0 2 0 0\n4 0 3 0 0\n5 4 0 0 4\n",
        "mc",
    )
    measure("macrocell-empty", b"[M2] (example 1.0)\n#R B36/S23\n#N Empty\n$\n", "mc")

    # Pictures: the header's size, whatever the pixels hold.
    rgb = np.full((4, 5, 3), 255, dtype=np.uint16)
    rgb[1, 2] = (0, 0, 0)
    measure("png-rgb8", _png_file(rgb, 8, 2), "png")
    rng = np.random.default_rng(16)
    noisy = rng.integers(0, 256, size=(7, 11, 3))
    measure("png-interlaced", _png_file(noisy, 8, 2, filters=(0, 4, 1), interlace=True), "png")
    gray1 = np.array([[1] * 10, [1, 0, 1, 0, 1, 1, 1, 1, 1, 0], [0] * 10])
    measure("png-gzip", gzip.compress(_png_file(gray1, 1, 0), mtime=0), "png.gz")
    pal = bytes([255, 255, 255, 0, 0, 0, 255, 255, 254, 255, 255, 255])
    pal2 = np.array([[0, 1, 2, 3, 0], [3, 3, 1, 0, 2]])
    measure("png-pixels-unread", _png_file(pal2, 2, 3, palette=pal[:9]), "png")
    measure("png-header-giant", _png_header_only(100_000, 70_000, 1, 0), "png")
    rows24 = [b"".join(bytes((b, g, r)) for r, g, b in row) for row in rgb.astype(int).tolist()]
    measure("bmp-24", _bmp_file(5, 4, 24, rows24), "bmp")
    words32 = [[0xAB000000 | r << 16 | g << 8 | b for r, g, b in row] for row in rgb.tolist()]
    rows32 = [b"".join(struct.pack("<I", w) for w in row) for row in words32]
    measure("bmp-32-top-down", _bmp_file(5, 4, 32, rows32, top_down=True), "bmp")
    idx8 = [bytes(row) for row in [[0, 1, 2, 2], [2, 0, 1, 2]]]
    palette8 = [(255, 255, 255), (0, 0, 0), (255, 255, 255)]
    full_palette = palette8 + [(0, 0, 0)] * (256 - len(palette8))
    measure("bmp-core", _bmp_file(4, 2, 8, idx8, palette=full_palette, header=12), "bmp")
    measure("bmp-index-unread", _bmp_file(4, 2, 8, idx8, palette=palette8[:2]), "bmp")

    # What measuring refuses: what reading refuses before it would decode a cell.
    measure("error-empty", b" \n\t\n", "rle", error=True)
    measure("error-binary", b"GIF89a\x01\x00\x01\x00\x00\x00\x00", "gif", error=True)
    packed = gzip.compress(gun_rle.encode(), mtime=0)
    measure("error-gzip-cut-short", packed[:-8], "rle.gz", error=True)
    measure("error-rle-tag", b"x = 3, y = 3\nbo$2bo$3oZ!\n", "rle", error=True)
    measure("error-rle-cxrle", b"#CXRLE Pos=a,0\nx = 1, y = 1\no!\n", "rle", error=True)
    measure("error-plaintext-character", b"!Name: x\n.O\nOx\n", "cells", error=True)
    measure("error-life105-position", b"#Life 1.05\n#P 1\n*\n", "lif", error=True)
    measure("error-life106-line", b"#Life 1.06\n1 2 3\n", "lif", error=True)
    measure("error-macrocell-forward", b"[M2] (example 1.0)\n4 0 0 0 2\n$\n", "mc", error=True)
    measure("macrocell-b0", b"[M2] (example 1.0)\n#R B0/S8\n#G 3\n$.**$**$.*$\n", "mc")
    measure("error-macrocell-no-nodes", b"[M2] (example 1.0)\n#N nothing\n", "mc", error=True)
    truncated = _png_file(noisy, 8, 2)
    measure("error-png-truncated", truncated[: len(truncated) // 2], "png", error=True)
    measure("error-png-depth", _png_header_only(4, 4, 3, 0), "png", error=True)
    measure("error-bmp-truncated", _bmp_file(5, 4, 24, rows24)[:-3], "bmp", error=True)
    measure(
        "error-bmp-run-length",
        _bmp_file(4, 2, 8, idx8, palette=palette8, compression=1),
        "bmp",
        error=True,
    )


def write_turned_rect_cases() -> None:
    """Where a quarter turn sends a rectangle (spec/patterns.md "Editing a region"), under
    vectors/patterns/turned-rect/: every parity of x0, y0, x1 and y1, both ways round, lines
    and squares, coordinates past 2^64, the editing box's edge, and empty rectangles. Each
    turn is checked here against HashLife's rotate_rect, which the runners repeat."""
    from heaton_life.ca.hashlife import EDIT_LIMIT, HashLife
    from heaton_life.init import turned_rect

    def inside(rect: tuple[int, int, int, int]) -> bool:
        return all(abs(v) <= EDIT_LIMIT for v in rect)

    cases: list[dict[str, Any]] = []

    def add(rect: tuple[int, int, int, int]) -> None:
        for clockwise in (True, False):
            entry: dict[str, Any] = {
                "rect": [_signed_text(v) for v in rect],
                "clockwise": clockwise,
            }
            try:
                turned = turned_rect(*rect, clockwise=clockwise)
            except ValueError:
                entry["error"] = True
                cases.append(entry)
                continue
            back = turned_rect(*turned, clockwise=not clockwise)
            assert back == rect, (rect, clockwise)
            spun = rect
            for _ in range(4):
                spun = turned_rect(*spun, clockwise=clockwise)
            assert spun == rect, (rect, clockwise)
            if inside(rect) and inside(turned):
                assert HashLife().rotate_rect(*rect, clockwise=clockwise) == turned, rect
            entry["expect"] = [_signed_text(v) for v in turned]
            cases.append(entry)

    for x0 in (-3, 2):  # every parity class of (x0, y0, x1, y1)
        for y0 in (-2, 5):
            for width in (3, 4):
                for height in (1, 2):
                    add((x0, y0, x0 + width - 1, y0 + height - 1))
    add((0, 0, 0, 0))
    add((5, 5, 5, 5))
    add((-4, -4, 3, 3))
    add((0, 0, 9, 0))
    add((0, 0, 0, 9))
    big = 1 << 70
    add((-big - 1, 3 * 10**25, -big + 5, 3 * 10**25 + 3))
    add((10**30, -(10**30) + 1, 10**30 + 1, -(10**30) + 5))
    add((-(1 << 65), -(1 << 65), (1 << 65) - 1, (1 << 65) - 1))
    add((-EDIT_LIMIT, -EDIT_LIMIT, -EDIT_LIMIT + 3, -EDIT_LIMIT + 1))
    add((EDIT_LIMIT - 2, 0, EDIT_LIMIT, 9))  # its turn leaves the editing box
    add((0, 0, -1, 0))
    add((0, 5, 0, 4))
    d = VECTOR_ROOT / "patterns" / "turned-rect"
    d.mkdir(parents=True, exist_ok=True)
    _gap_save(
        d,
        {
            "spec_version": GAPS_SPEC_VERSION,
            "family": "patterns",
            "tier": "bit-exact",
            "kind": "turned-rect",
            "cases": cases,
        },
    )


def write_reason_cases() -> None:
    """Why a text is no rule (spec/rules.md "Reasons"), under vectors/rules/reasons/: every
    reason, the order in which problems are found, and text quoted as written."""
    from heaton_life.ca.rulestring import try_compile_rule

    payload = "A" * 86
    texts = [
        "",
        "   ",
        "garbage",
        "23/3",
        "S23/B3",
        "\u200bB3/S23",
        "MA P" + payload,
        "B9/S23",
        "B3S23",
        "B 3/S23",
        "B-2a/S",
        "B3x/S23",
        "B2-a-/S",
        "B\u0663/S23",
        "B2\u212a/S",
        "B3//S23",
        "B3/23",
        "B3/ 23",
        "B3/S23/C4",
        "B3/S23 H",
        "B3/S 23",
        "B3/S2 3",
        "  B3/S23 x  ",
        "B3/S23\x00",
        "B3/S23'",
        "B3/S2\u00e9",
        "B3/S23\u200b",
        "B2/S34HH",
        "B2/S34HV",
        "B1/S1VH",
        "B3/S23-",
        "B2-/S",
        "B2--a/S",
        "B1a/S",
        "B1kn/S",
        "B1nK/S",
        "B1K/S",
        "B0c/S",
        "B8c/S",
        "B7/S2H",
        "B2/S7H",
        "B5/S1V",
        "B1/S5V",
        "B2a/S2H",
        "B1e/S1V",
        "B7/S2aH",
        "B2a/S7H",
        "B1a/S23 x",
        "MAP",
        "MAP" + "A" * 85,
        "MAP" + "A" * 87,
        "MAP" + payload + "=",
        "MAP" + payload + "===",
        "MAP" + "A" * 85 + "!",
        "MAP" + payload + "==x",
        "MAP=" + payload,
    ]
    cases: list[dict[str, Any]] = []
    for text in texts:
        rule, reason = try_compile_rule(text, presets=False)
        assert rule is None and reason is not None, text
        cases.append({"input": text, "error": True, "reason": reason})
    d = VECTOR_ROOT / "rules" / "reasons"
    d.mkdir(parents=True, exist_ok=True)
    _gap_save(
        d,
        {
            "spec_version": GAPS_SPEC_VERSION,
            "family": "rules",
            "tier": "bit-exact",
            "cases": cases,
        },
    )


def write_preset_rule_cases() -> None:
    """A preset name (spec/rules.md "Preset names") is no rule in a file: Macrocell's ``#R``
    and Life 1.0x's ``#R`` read into the universe, and an RLE header, refuse one
    (spec/formats.md "Reading into the unbounded universe", spec/macrocell.md "Reading").
    Each file is checked here to read once its preset is replaced by the rule it stands for."""
    from heaton_life.ca.hashlife import read_universe
    from heaton_life.init import measure_pattern, read_pattern

    root = VECTOR_ROOT / "formats"

    def refused(name: str, kind: str, text: str, preset: str, rule: str, ext: str) -> None:
        data = text.encode()
        reader = {"read": read_pattern, "universe": read_universe, "measure": measure_pattern}[kind]
        reader(text.replace(preset, rule).encode())  # the same file with its rule reads
        try:
            reader(data)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{kind}-error-{name} was meant to be refused")
        d = root / f"{kind}-error-{name}"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"input.{ext}").write_bytes(data)
        meta: dict[str, Any] = {
            "spec_version": GAPS_SPEC_VERSION,
            "family": "formats",
            "tier": "bit-exact",
            "kind": kind,
            "input": f"input.{ext}",
            "error": True,
        }
        if kind == "read":
            meta.update({"trim": False, "limit": "default"})
        _gap_save(d, meta)

    macrocell = "[M2] (example 1.0)\n#R life\n#N Glider\n.*$..*$***$\n"
    for kind in ("read", "universe", "measure"):
        refused("macrocell-preset-rule", kind, macrocell, "#R life", "#R B3/S23", "mc")
    life106 = "#Life 1.06\n#R life\n0 -1\n1 0\n-1 1\n0 1\n1 1\n"
    refused("life106-preset-rule", "universe", life106, "#R life", "#R B3/S23", "lif")
    life105 = "#Life 1.05\n#R highlife\n#P 0 0\n.*.\n..*\n***\n"
    refused("life105-preset-rule", "universe", life105, "#R highlife", "#R 23/36", "lif")
    rle = "x = 3, y = 3, rule = life\nbo$2bo$3o!\n"
    refused("rle-preset-rule", "universe", rle, "rule = life", "rule = B3/S23", "rle")


# -- snapshots: what they hold, releasing them, files read into a universe that exists -------

SNAPSHOTS_SPEC_VERSION = "0.16.0"

_GUN_RLE = (
    "24bo$22bobo$12b2o6b2o12b2o$11bo3bo4b2o12b2o$2o8bo5bo3b2o$2o8bo3bob2o4bobo$"
    "10bo5bo7bo$11bo3bo$12b2o!"
)


def _rle_rows(body: str) -> list[str]:
    """A two-state RLE body as rows of '.' and '*', for a `set_rect` op."""
    cells, _ = rle_decode(f"x = 0, y = 0\n{body}\n")
    return ["".join("*" if v else "." for v in row) for row in np.asarray(cells)]


def _hashlife_entry(d: Path, u: Any, label: str) -> dict[str, Any]:
    """A universe's state pinned as spec/hashlife.md "Vector encoding" pins one."""
    text = u.to_macrocell()
    box = u.bounding_box()
    entry: dict[str, Any] = {
        "generation": decimal_text.digits_of(u.generation),
        "population": decimal_text.digits_of(u.population),
        "bounding_box": None if box is None else [_signed_text(v) for v in box],
    }
    if len(text) <= _HASHLIFE_INLINE_BYTES:
        (d / f"{label}.mc").write_text(text, encoding="utf-8", newline="\n")
        entry["state"] = f"{label}.mc"
    else:
        entry["state_sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
        entry["state_lines"] = text.count("\n")
    # From spec 0.16.0 a two-state rule with B0 gives its background (spec/hashlife.md
    # "Rules with B0"); the multi-state universe's rules (WireWorld, History, Generations)
    # give none.
    two_state, _ = try_compile_rule(u.rule)
    if two_state is not None and two_state.has_b0:
        entry["background"] = u.background
    return entry


def write_snapshot_cases() -> None:
    """Snapshots (spec/hashlife.md "Snapshots", "What snapshots hold"; spec/formats.md
    "Reading into a universe that exists"), under vectors/hashlife/snapshots-*: scripts of
    edits, steps, snapshots, releases, restores, files read into the universe and node counts.
    Every count is checked here against the nodes the canonical Macrocell texts write, keyed
    by level and cells across texts, so the counts rest on the spec's definition alone."""
    import gzip

    from heaton_life.ca.hashlife import HashLife, Snapshot, write_timeline
    from heaton_life.init import PatternMetadata

    root = VECTOR_ROOT / "hashlife"
    content_ids: dict[Any, int] = {}

    def node_ids(text: str) -> set[int]:
        """The nodes a canonical Macrocell text writes, each as an id for its level and
        cells, shared across texts; the empty universe's lone `$` is no node."""
        local: list[int] = []
        for line in text.splitlines()[1:]:
            if line.startswith("#"):
                continue
            if line[0] in ".*$":
                key: Any = ("leaf", line)
            else:
                level, *kids = (int(field) for field in line.split())
                key = (level, tuple(0 if k == 0 else local[k - 1] for k in kids))
            local.append(content_ids.setdefault(key, len(content_ids) + 1))
        ids = set(local)
        ids.discard(content_ids.get(("leaf", "$"), -1))
        return ids

    def text_of(u: HashLife, snapshot: Snapshot) -> str:
        saved = u.snapshot()
        u.restore(snapshot)
        text = u.to_macrocell()
        u.restore(saved)
        saved.release()
        return text

    def notes(m: PatternMetadata) -> dict[str, Any]:
        return {"name": m.name, "author": m.author, "comments": list(m.comments)}

    def edit(u: HashLife, op: dict[str, Any]) -> None:
        kind = op["op"]
        if kind == "set_cell":
            u.set_cell(op["x"], op["y"], op["alive"])
        elif kind == "set_rect":
            cells = np.array([[c == "*" for c in row] for row in op["cells"]], np.uint8)
            u.set_rect(op["x"], op["y"], cells, op["mode"])
        elif kind == "clear_rect":
            u.clear_rect(op["x0"], op["y0"], op["x1"], op["y1"])
        elif kind == "fill_random":
            u.fill_random(op["x0"], op["y0"], op["x1"], op["y1"], op["density"], op["seed"])
        elif kind == "step":
            u.step(int(op["n"]))
        elif kind == "clear":
            u.clear()
        elif kind == "set_generation":
            u.set_generation(int(op["n"]))
        elif kind == "set_rule":
            u.rule = op["rule"]
        else:
            raise AssertionError(kind)

    def script(name: str, rule: str, ops: list[dict[str, Any]], files: dict[str, bytes]) -> None:
        d = root / f"snapshots-{name}"
        d.mkdir(parents=True, exist_ok=True)
        for file_name, data in files.items():
            (d / file_name).write_bytes(data)
        u = HashLife(rule)
        named: dict[str, Snapshot] = {}
        for index, op in enumerate(ops):
            kind = op["op"]
            before = (u.to_macrocell(), u.generation, u.rule)
            try:
                if kind == "snapshot":
                    named[op["name"]] = u.snapshot()
                elif kind == "release":
                    named[op["name"]].release()
                elif kind == "restore":
                    u.restore(named[op["name"]])
                    op["expect"] = _hashlife_entry(d, u, f"restore-{index}")
                elif kind == "read":
                    found = u.read_snapshot((d / op["input"]).read_bytes())
                    assert (u.to_macrocell(), u.generation, u.rule) == before, op
                    assert len(found.frames) == len(op["frames"]), op
                    named[op["name"]] = found.snapshot
                    named.update(zip(op["frames"], found.frames, strict=True))
                    op["expect"] = {
                        "format": found.format,
                        "rule": found.rule,
                        "metadata": notes(found.metadata),
                        "step": None if found.step is None else str(found.step),
                    }
                elif kind == "measure":
                    listed = [named[n] for n in op["names"]]
                    footprint = u.measure_snapshots(listed)
                    seen = node_ids(u.to_macrocell())
                    assert footprint.universe_nodes == len(seen), op
                    for snapshot, count in zip(listed, footprint.added, strict=True):
                        ids = set() if snapshot.released else node_ids(text_of(u, snapshot))
                        assert count == len(ids - seen), op
                        seen |= ids
                    assert footprint.nodes == sum(footprint.added), op
                    op["expect"] = {
                        "universe_nodes": footprint.universe_nodes,
                        "added": list(footprint.added),
                        "nodes": footprint.nodes,
                    }
                else:
                    edit(u, op)
            except ValueError:
                assert op.get("error"), op
                assert (u.to_macrocell(), u.generation, u.rule) == before, op
            else:
                assert not op.get("error"), op
        meta: dict[str, Any] = {
            "spec_version": SNAPSHOTS_SPEC_VERSION,
            "family": "hashlife",
            "tier": "bit-exact",
            "kind": "snapshots",
            "rule": rule,
            "ops": ops,
        }
        meta.update(_hashlife_entry(d, u, "final"))
        _gap_save(d, meta)

    gun = _rle_rows(_GUN_RLE)
    glider = _rle_rows("bo$2bo$3o!")

    # A gun's history: the gun is the same every 30 generations and its stream only grows,
    # so later points add little; listed newest first, the counts add up from the oldest.
    script(
        "gun-history",
        "B3/S23",
        [
            {"op": "set_rect", "x": -18, "y": -4, "mode": "copy", "cells": gun},
            {"op": "snapshot", "name": "gen-0"},
            {"op": "step", "n": "30"},
            {"op": "snapshot", "name": "gen-30"},
            {"op": "step", "n": "30"},
            {"op": "snapshot", "name": "gen-60"},
            {"op": "step", "n": "30"},
            {"op": "snapshot", "name": "gen-90"},
            {"op": "measure", "names": []},
            {"op": "measure", "names": ["gen-90", "gen-60", "gen-30", "gen-0"]},
            {"op": "measure", "names": ["gen-0", "gen-30", "gen-60", "gen-90"]},
            {"op": "measure", "names": ["gen-60", "gen-60"]},
            {"op": "release", "name": "gen-0"},
            {"op": "release", "name": "gen-0"},
            {"op": "measure", "names": ["gen-90", "gen-60", "gen-30", "gen-0"]},
            {"op": "restore", "name": "gen-0", "error": True},
            {"op": "restore", "name": "gen-30"},
            {"op": "measure", "names": ["gen-90", "gen-60"]},
            {"op": "step", "n": "1000"},
            {"op": "measure", "names": ["gen-90", "gen-60", "gen-30"]},
        ],
        {},
    )

    # Edits change a few nodes of a soup: each point adds only the nodes on its edits' paths.
    script(
        "soup-edits",
        "B3/S23",
        [
            {
                "op": "fill_random",
                "x0": -40,
                "y0": -30,
                "x1": 39,
                "y1": 29,
                "density": 0.4,
                "seed": 9,
            },
            {"op": "snapshot", "name": "soup"},
            {"op": "set_cell", "x": 30, "y": 20, "alive": False},
            {"op": "set_cell", "x": 31, "y": 20, "alive": True},
            {"op": "snapshot", "name": "two-cells"},
            {"op": "clear_rect", "x0": -5, "y0": -5, "x1": 5, "y1": 5},
            {"op": "snapshot", "name": "hole"},
            {"op": "step", "n": "64"},
            {"op": "snapshot", "name": "later"},
            {"op": "set_generation", "n": "0"},
            {"op": "measure", "names": ["later", "hole", "two-cells", "soup"]},
            {"op": "measure", "names": ["soup", "two-cells", "hole", "later"]},
            {"op": "restore", "name": "two-cells"},
            {"op": "measure", "names": ["soup", "hole", "later"]},
        ],
        {},
    )

    # The empty universe has no nodes; one cell is a leaf under a level-4 root.
    script(
        "empty-and-released",
        "B36/S23",
        [
            {"op": "snapshot", "name": "empty"},
            {"op": "measure", "names": ["empty"]},
            {"op": "set_cell", "x": 5, "y": -7, "alive": True},
            {"op": "measure", "names": ["empty"]},
            {"op": "snapshot", "name": "one"},
            {"op": "clear"},
            {"op": "measure", "names": ["one", "empty", "one"]},
            {"op": "restore", "name": "one"},
            {"op": "release", "name": "empty"},
            {"op": "restore", "name": "empty", "error": True},
            {"op": "measure", "names": ["empty", "one"]},
        ],
        {},
    )

    # Files of every kind read into a universe that already has a history: the universe
    # stays put, a file equal to a snapshot adds nothing, a refused file changes nothing,
    # and every snapshot, the files' and the frames' among them, restores.
    gun_universe = HashLife("B36/S23")
    gun_universe.set_rect(-18, -4, np.array([[c == "*" for c in r] for r in gun], np.uint8))
    gun_universe.set_generation(5)
    gun_mc = gun_universe.to_macrocell(
        PatternMetadata("Gosper glider gun", None, ("Here in HighLife.",))
    )
    recorded = HashLife()
    recorded.set_rect(10, 10, np.array([[c == "*" for c in r] for r in glider], np.uint8))
    frames = []
    for generation in (0, 4, 8):
        recorded.step(generation - recorded.generation)
        frames.append(recorded.snapshot())
    timeline = write_timeline(recorded, frames, metadata=PatternMetadata("Three frames"))
    picture = np.full((3, 5), 255, dtype=np.uint8)
    picture[1, 1:4] = 0
    script(
        "read-files",
        "B3/S23",
        [
            {"op": "set_rect", "x": 0, "y": 0, "mode": "copy", "cells": glider},
            {"op": "snapshot", "name": "start"},
            {"op": "step", "n": "100"},
            {"op": "read", "input": "glider.rle", "name": "glider-file", "frames": []},
            {"op": "measure", "names": ["start", "glider-file"]},
            {"op": "read", "input": "gun.mc", "name": "gun-file", "frames": []},
            {
                "op": "read",
                "input": "timeline.mc.gz",
                "name": "timeline-file",
                "frames": ["frame-0", "frame-1", "frame-2"],
            },
            {"op": "measure", "names": ["timeline-file", "frame-2", "frame-1", "frame-0"]},
            {"op": "read", "input": "blinker.cells", "name": "blinker-file", "frames": []},
            {"op": "read", "input": "far.lif", "name": "far-file", "frames": []},
            {"op": "read", "input": "picture.png", "name": "picture-file", "frames": []},
            {"op": "read", "input": "b0.lif", "name": "b0-file", "frames": []},
            {"op": "read", "input": "extended.rle", "error": True},
            {"op": "read", "input": "broken-timeline.mc", "error": True},
            {
                "op": "measure",
                "names": [
                    "start",
                    "glider-file",
                    "gun-file",
                    "timeline-file",
                    "frame-0",
                    "frame-1",
                    "frame-2",
                    "blinker-file",
                    "far-file",
                    "picture-file",
                ],
            },
            {"op": "restore", "name": "gun-file"},
            {"op": "restore", "name": "frame-1"},
            {"op": "restore", "name": "far-file"},
            {"op": "restore", "name": "picture-file"},
            {"op": "restore", "name": "blinker-file"},
            {"op": "restore", "name": "glider-file"},
            {"op": "restore", "name": "start"},
        ],
        {
            "glider.rle": b"#N Glider\nx = 3, y = 3, rule = B3/S23\nbo$2bo$3o!\n",
            "gun.mc": gun_mc.encode(),
            "timeline.mc.gz": gzip.compress(timeline.encode(), mtime=0),
            "blinker.cells": b"!Name: Blinker\nOOO\n",
            "far.lif": b"#Life 1.06\n1000000000 0\n-1000000000 0\n0 1000000000\n",
            "picture.png": _png_file(picture, 8, 0),
            "b0.lif": b"#Life 1.05\n#R 23/03\n#P 0 0\n**\n",
            "extended.rle": b"x = 2, y = 1, rule = WireWorld\nAC!\n",
            "broken-timeline.mc": b"[M2]\n#FRAMES 3 0 1\n*$\n#FRAME 0 1\n#FRAME 2 1\n",
        },
    )

    # A rule with B0 whose phases alternate (spec/hashlife.md "Rules with B0"): snapshots at
    # both parities hold the universe's cells; under a new rule a snapshot stands for the
    # plane the new rule's background says. B01245/S0125 runs as Day & Night (both of its
    # phases are that self-complementary rule), so changing to it keeps the cells' future.
    script(
        "b0-history",
        "B01245/S0125",
        [
            {
                "op": "fill_random",
                "x0": -12,
                "y0": -12,
                "x1": 11,
                "y1": 11,
                "density": 0.5,
                "seed": 62,
            },
            {"op": "snapshot", "name": "gen-0"},
            {"op": "step", "n": "1"},
            {"op": "snapshot", "name": "gen-1"},
            {"op": "set_cell", "x": 20, "y": 20, "alive": True},
            {"op": "step", "n": "100"},
            {"op": "snapshot", "name": "gen-101"},
            {"op": "measure", "names": ["gen-101", "gen-1", "gen-0"]},
            {"op": "set_rule", "rule": "B3678/S34678"},
            {"op": "restore", "name": "gen-1"},
            {"op": "step", "n": "100"},
            {"op": "set_rule", "rule": "B01245/S0125"},
            {"op": "restore", "name": "gen-101"},
            {"op": "read", "input": "anti.rle", "name": "anti-file", "frames": []},
            {"op": "set_rule", "rule": "B0123478/S01234678"},
            {"op": "restore", "name": "anti-file"},
            {"op": "set_rule", "rule": "B9/S23", "error": True},
            {"op": "step", "n": "5"},
            {"op": "measure", "names": ["anti-file", "gen-101"]},
        ],
        {
            "anti.rle": b"#CXRLE Pos=-1,-1 Gen=6\nx = 3, y = 3, rule = B0123478/S01234678\nbo$2bo$3o!\n"
        },
    )


def write_universe_timeline_cases() -> None:
    """A Macrocell timeline read by content (spec/formats.md "Reading into the unbounded
    universe", "Timelines"), under vectors/formats/universe-*: the universe at the file's own
    root and #G, and every frame; a malformed timeline refused; #FRAME lines without a
    #FRAMES line skipped."""
    import gzip

    from heaton_life.ca.hashlife import read_timeline, read_universe, write_timeline
    from heaton_life.init import PatternMetadata

    root = VECTOR_ROOT / "formats"

    def notes(m: PatternMetadata) -> dict[str, Any]:
        return {"name": m.name, "author": m.author, "comments": list(m.comments)}

    def universe(name: str, data: bytes, ext: str, *, error: bool = False) -> None:
        d = root / f"universe-{name}"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"input.{ext}").write_bytes(data)
        meta: dict[str, Any] = {
            "spec_version": SNAPSHOTS_SPEC_VERSION,
            "family": "formats",
            "tier": "bit-exact",
            "kind": "universe",
            "input": f"input.{ext}",
        }
        try:
            found = read_universe(data)
        except ValueError:
            assert error, f"universe-{name} was meant to read"
            meta["error"] = True
            _gap_save(d, meta)
            return
        assert not error, f"universe-{name} was meant to be refused"
        u = found.universe
        meta["format"] = found.format
        meta["metadata"] = notes(found.metadata)
        meta.update(_hashlife_entry(d, u, "state"))
        (d / "with-metadata.mc").write_text(
            u.to_macrocell(found.metadata), encoding="utf-8", newline="\n"
        )
        meta["with_metadata"] = "with-metadata.mc"
        try:
            text = u.to_rle(found.metadata)
        except ValueError:
            meta["rle_error"] = True
        else:
            (d / "with-metadata.rle").write_text(text, encoding="utf-8", newline="\n")
            meta["rle"] = "with-metadata.rle"
        if found.frames:
            assert found.step is not None
            text = gzip.decompress(data).decode() if data[:2] == b"\x1f\x8b" else data.decode()
            timeline = read_timeline(text)  # the timeline reader gives the same frames
            assert [f.generation for f in timeline.frames] == [f.generation for f in found.frames]
            assert timeline.step == found.step
            meta["step"] = decimal_text.digits_of(found.step)
            states = []
            for i, frame in enumerate(found.frames):
                u.restore(frame)
                states.append(_hashlife_entry(d, u, f"frame-{i}"))
            meta["frames"] = states
        else:
            assert found.step is None
        _gap_save(d, meta)

    def recorded(rle: str, generations: list[int]) -> tuple[Any, list[Any]]:
        u = read_universe(rle).universe
        snapshots = []
        for g in generations:
            u.step(g - u.generation)
            snapshots.append(u.snapshot())
        return u, snapshots

    u, frames = recorded("#CXRLE Pos=-1,-1\nx = 3, y = 3\nbo$2bo$3o!\n", [0, 4, 8, 12])
    glider_timeline = write_timeline(
        u, frames, metadata=PatternMetadata("Glider", None, ("Four frames.",))
    )
    universe("timeline-glider", glider_timeline.encode(), "mc")
    u, frames = recorded(f"#CXRLE Pos=-18,-4\nx = 36, y = 9\n{_GUN_RLE}\n", [0, 30, 60])
    gun_timeline = write_timeline(u, frames, metadata=PatternMetadata("Gosper glider gun"))
    universe("timeline-gzip", gzip.compress(gun_timeline.encode(), mtime=0), "mc.gz")
    universe(
        "timeline-big-step",
        b"[M2]\n#R B3/S23\n#FRAMES 2 7 3^2000\n**$**$\n#FRAME 0 1\n#FRAME 1 1\n",
        "mc",
    )
    universe(
        "timeline-root-elsewhere",
        b"[M2] (example 1.0)\n#R B3/S23\n#G 99\n#N Three states\n#FRAMES 2 10 5\n"
        b".*$..*$***$\n$$$...***$\n**$**$\n#FRAME 0 1\n#FRAME 1 2\n",
        "mc",
    )
    universe("frame-lines-without-frames", b"[M2]\n*$\n#FRAME 0 1\n#FRAME 7 9\n", "mc")
    universe(
        "error-timeline-missing-frame",
        b"[M2]\n#FRAMES 3 0 1\n*$\n#FRAME 0 1\n#FRAME 2 1\n",
        "mc",
        error=True,
    )
    universe(
        "error-timeline-two-frames-lines",
        b"[M2]\n#FRAMES 1 0 1\n#FRAMES 1 0 1\n*$\n#FRAME 0 1\n",
        "mc",
        error=True,
    )
    universe(
        "error-timeline-node-past-the-last",
        b"[M2]\n#FRAMES 1 0 1\n*$\n#FRAME 0 2\n",
        "mc",
        error=True,
    )
    universe("error-timeline-step-zero", b"[M2]\n#FRAMES 1 0 0\n*$\n#FRAME 0 1\n", "mc", error=True)


# -- rules with B0 on the unbounded plane (spec 0.16.0) ----------------------------------------

B0_SPEC_VERSION = "0.16.0"
_B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def _map_rule(entries: list[int]) -> str:
    """A MAP rule from its own neighborhood's entries (spec/rules.md "MAP strings")."""
    bits = "".join(map(str, entries)).ljust(-(-len(entries) // 6) * 6, "0")
    return "MAP" + "".join(_B64[int(bits[i : i + 6], 2)] for i in range(0, len(bits), 6))


def write_b0_cases() -> None:
    """Rules with B0 on the unbounded plane (spec/hashlife.md "Rules with B0", spec/rules.md
    "B0 and the background"), under vectors/hashlife/*-b0-*: soups of rules with B0 and Smax,
    which run as their black/white reversals, and without Smax, whose phases alternate, in
    every notation and neighborhood, stepped from even and odd generations past 2^64; files
    of such rules read; edits and rule changes at both parities; and frames. Every state
    carries its background. Each reversal's run is checked here against the reversal's own
    run, and B01245/S0125's against Day & Night's (both of its phases are that rule)."""
    import io

    from PIL import Image

    from heaton_life.ca.hashlife import HashLife, LifeView

    root = VECTOR_ROOT / "hashlife"

    def case(name: str) -> Path:
        d = root / name
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save(d: Path, meta: dict[str, Any]) -> None:
        full = {"spec_version": B0_SPEC_VERSION, "family": "hashlife", "tier": "bit-exact"}
        full.update(meta)
        _gap_save(d, full)

    def nodes(u: HashLife) -> list[str]:
        return [line for line in u.to_macrocell().splitlines() if line[0] not in "[#"]

    def reversal(rule: str) -> list[int]:
        table = compile_rule(rule).table
        return [1 - table[511 - i] for i in range(512)]

    def soup_rle(rule: str, seed: int, size: int = 32, density: float = 0.35) -> str:
        u = HashLife(rule)
        half = size // 2
        u.fill_random(-half, -half, half - 1, half - 1, density=density, seed=seed)
        return u.to_rle()

    # -- evolve: soups, each checkpoint with its background ------------------------------
    def evolve(
        name: str, input_name: str, text: str, generations: list[int], twin: str | None = None
    ) -> None:
        """``twin``: a rule without B0 whose universe, from the same cells, must hold the
        same cells at every checkpoint (the reversal, or Day & Night)."""
        d = case(f"evolve-b0-{name}")
        (d / input_name).write_text(text, encoding="utf-8", newline="\n")
        u = HashLife.from_file(d / input_name)
        assert compile_rule(u.rule).has_b0, name
        other = None
        if twin is not None:
            other = HashLife.from_file(d / input_name)
            other.rule = twin
        checkpoints = []
        for i, generation in enumerate(generations):
            u.step(generation - u.generation)
            if other is not None:
                other.step(generation - other.generation)
                assert nodes(u) == nodes(other), (name, generation)
            checkpoints.append(_hashlife_entry(d, u, f"state-{i}"))
        save(d, {"kind": "evolve", "input": input_name, "checkpoints": checkpoints})

    tlife_reversal = "B01234-w6i78/S01234678"
    assert compile_rule(tlife_reversal).table == bytes(reversal("B3/S2-i34q"))
    aniso = list(compile_rule("B3/S23").table)
    aniso[128 | 64] = 1  # vectors/hashlife/evolve-map-moore's rule: Life plus one 2a birth
    map_aniso, map_aniso_reversal = _map_rule(aniso), _map_rule(reversal(_map_rule(aniso)))
    hex_cells = (256, 128, 32, 16, 8, 2, 1)  # spec/rules.md: the hexagonal MAP's cells
    strobe_hex = compile_rule("B0124/S01H").table
    map_strobe_hex = _map_rule(
        [
            strobe_hex[sum(w for b, w in enumerate(hex_cells) if i >> (6 - b) & 1)]
            for i in range(128)
        ]
    )
    assert compile_rule(map_strobe_hex).table == strobe_hex

    evolve(
        "smax-anti-life",
        "input.rle",
        soup_rle("B0123478/S01234678", 41),
        [0, 1, 2, 3, 100, 1001, 2**40 + 1],
        "B3/S23",
    )
    evolve(
        "smax-isotropic",
        "input.rle",
        soup_rle(tlife_reversal, 42),
        [0, 1, 2, 101, 1000, 2**40 + 1],
        "B3/S2-i34q",
    )
    evolve(
        "smax-hexagonal",
        "input.rle",
        soup_rle("B01456/S012356H", 43),
        [0, 1, 2, 101, 2**64 + 1],
        "B2/S34H",
    )
    evolve(
        "smax-vonneumann",
        "input.rle",
        soup_rle("B02/S0134V", 44),
        [0, 1, 2, 101, 2**64 + 1],
        "B2/S013V",
    )
    evolve(
        "smax-map",
        "input.rle",
        soup_rle(map_aniso_reversal, 45),
        [0, 1, 2, 101, 500],
        map_aniso,
    )
    evolve(
        "strobe-day-and-night",
        "input.rle",
        soup_rle("B01245/S0125", 46, density=0.5),
        [0, 1, 2, 3, 100, 1001],
        "B3678/S34678",
    )
    evolve("strobe-chaotic", "input.rle", soup_rle("B03/S23", 47, 16), [0, 1, 2, 3, 64, 129])
    evolve(
        "strobe-isotropic",
        "input.rle",
        soup_rle("B02a/S12-a", 48),
        [0, 1, 2, 3, 100, 1001, 2**40 + 1],
    )
    evolve("strobe-hexagonal", "input.rle", soup_rle("B0/S2H", 49), [0, 1, 2, 3, 100, 2**64 + 1])
    evolve(
        "strobe-vonneumann", "input.rle", soup_rle("B012/S01V", 50), [0, 1, 2, 3, 100, 2**64 + 1]
    )
    evolve(
        "strobe-map-hexagonal",
        "input.rle",
        soup_rle(map_strobe_hex, 51),
        [0, 1, 2, 3, 101, 2**40],
    )
    odd = HashLife.from_rle(soup_rle("B02a/S12-a", 53))
    odd.step(7)
    odd_text = odd.to_macrocell().replace(
        "[M2] (heaton-life)\n", "[M2] (example 1.0)\n#C A soup at generation 7.\n"
    )
    evolve("strobe-from-odd-generation", "input.mc", odd_text, [7, 8, 10, 1001, 2**40 + 2])

    # -- macrocell and rle: files of rules with B0, at both parities ---------------------
    def read_case(kind: str, name: str, text: str) -> None:
        d = case(f"{kind}-{name}")
        input_name = "input.mc" if kind == "macrocell" else "input.rle"
        (d / input_name).write_text(text, encoding="utf-8", newline="\n")
        u = HashLife.from_macrocell(text) if kind == "macrocell" else HashLife.from_rle(text)
        assert compile_rule(u.rule).has_b0, name
        meta: dict[str, Any] = {"kind": kind, "input": input_name}
        meta.update(_hashlife_entry(d, u, "canonical"))
        (d / "canonical.rle").write_text(u.to_rle(), encoding="utf-8", newline="\n")
        meta["rle"] = "canonical.rle"
        save(d, meta)

    read_case("macrocell", "b0-rule", "[M2]\n#R B03/S23\n**$\n")
    read_case("macrocell", "b0-map-rule", "[M2] (example 1.0)\n#R MAPg" + "A" * 85 + "\n**$\n")
    read_case(
        "macrocell",
        "b0-odd-generation",
        "[M2] (example 1.0)\n#R b0124/s01h\n#G 12345678901234567890123456789\n"
        ".**$**$.*$\n4 0 0 1 0\n",
    )
    read_case(
        "macrocell",
        "b0-smax-rule",
        "[M2] (example 1.0)\n#R B0123478/S01234678\n#G 4\n$$$.....*$......*$....***$\n",
    )
    read_case(
        "rle",
        "b0-odd-generation",
        "#CXRLE Pos=-3,4 Gen=9\nx = 3, y = 3, rule = B0124/S01H\nbo$2bo$3o!\n",
    )
    read_case("rle", "b0-smax-rule", "x = 3, y = 3, rule = B0123478/S01234678\nbo$2bo$3o!\n")

    # -- edit: editing writes the universe's cells; a new rule keeps them ----------------
    def apply(u: HashLife, op: dict[str, Any]) -> None:
        kind = op["op"]
        rect = tuple(op[k] for k in ("x0", "y0", "x1", "y1") if k in op)
        if kind == "set_cell":
            u.set_cell(op["x"], op["y"], op["alive"])
        elif kind == "set_rect":
            cells = np.array([[c == "*" for c in row] for row in op["cells"]], np.uint8)
            u.set_rect(op["x"], op["y"], cells, op["mode"])
        elif kind == "clear_rect":
            u.clear_rect(*rect)
        elif kind == "fill_random":
            u.fill_random(*rect, op["density"], op["seed"])
        elif kind == "step":
            u.step(int(op["n"]))
        elif kind == "clear_outside":
            u.clear_outside(*rect)
        elif kind == "rotate_rect":
            op["expect"] = list(u.rotate_rect(*rect, clockwise=op["clockwise"]))
        elif kind == "flip_rect":
            u.flip_rect(*rect, horizontal=op["horizontal"])
        elif kind == "advance_selection":
            u.advance_selection(*rect, int(op["n"]))
        elif kind == "advance_outside":
            u.advance_outside(*rect, int(op["n"]))
        elif kind == "set_generation":
            u.set_generation(int(op["n"]))
        elif kind == "set_rule":
            u.rule = op["rule"]
        elif kind == "bounding_box_in":
            box = u.bounding_box_in(*(int(v) for v in rect))
            op["expect"] = None if box is None else [_signed_text(v) for v in box]
        else:
            raise AssertionError(kind)

    def edit(name: str, rule: str, ops: list[dict[str, Any]]) -> None:
        d = case(f"edit-{name}")
        u = HashLife(rule)
        for op in ops:
            before = (u.to_macrocell(), u.generation)
            try:
                apply(u, op)
            except ValueError:
                assert op.get("error"), op
                assert (u.to_macrocell(), u.generation) == before, op
            else:
                assert not op.get("error"), op
        meta: dict[str, Any] = {"kind": "edit", "rule": rule, "ops": ops}
        meta.update(_hashlife_entry(d, u, "final"))
        save(d, meta)

    edit(
        "b0-alternating-phases",
        "B02a/S12-a",
        [
            {"op": "set_rect", "x": -1, "y": -1, "mode": "copy", "cells": [".*.", "..*", "***"]},
            {
                "op": "fill_random",
                "x0": -20,
                "y0": -12,
                "x1": 19,
                "y1": 11,
                "density": 0.4,
                "seed": 61,
            },
            {"op": "step", "n": "3"},
            {"op": "set_cell", "x": 30, "y": 30, "alive": True},
            {"op": "set_rect", "x": 25, "y": -5, "mode": "xor", "cells": ["**..", ".**.", "..**"]},
            {"op": "step", "n": str(10**21 + 1)},
            {"op": "bounding_box_in", "x0": "-10", "y0": "-10", "x1": "10", "y1": "10"},
            {"op": "set_generation", "n": "4"},
            {"op": "clear_rect", "x0": -3, "y0": -3, "x1": 3, "y1": 3},
            {"op": "advance_selection", "x0": -15, "y0": -15, "x1": 14, "y1": 14, "n": "5"},
            {"op": "advance_outside", "x0": -15, "y0": -15, "x1": 14, "y1": 14, "n": "2"},
            {"op": "rotate_rect", "x0": -8, "y0": -6, "x1": 9, "y1": 7, "clockwise": True},
            {"op": "flip_rect", "x0": -5, "y0": -5, "x1": 6, "y1": 4, "horizontal": True},
            {"op": "clear_outside", "x0": -40, "y0": -40, "x1": 40, "y1": 40},
            {"op": "step", "n": "7"},
        ],
    )
    edit(
        "b0-rule-changes",
        "B3/S23",
        [
            {"op": "set_rect", "x": -1, "y": -1, "mode": "copy", "cells": [".**", "**.", ".*."]},
            {"op": "step", "n": "5"},
            {"op": "set_rule", "rule": "B0123478/S01234678"},
            {"op": "step", "n": "6"},
            {"op": "set_rule", "rule": "b02a / s12-a"},
            {"op": "step", "n": "2"},
            {"op": "set_rule", "rule": "B3/S23"},
            {"op": "step", "n": "100"},
            {"op": "set_rule", "rule": "B9/S23", "error": True},
            {"op": "set_rule", "rule": "B0/S"},
            {"op": "step", "n": "1"},
        ],
    )

    # -- render: frames show the universe's cells, the background alive or not -----------
    def render_case(
        name: str, text: str, generation: int, frames: list[tuple[LifeView, tuple[int, int], str]]
    ) -> None:
        d = case(f"render-{name}")
        (d / "input.rle").write_text(text, encoding="utf-8", newline="\n")
        u = HashLife.from_file(d / "input.rle")
        u.step(generation - u.generation)
        entries = []
        for i, (view, size, mode) in enumerate(frames):
            frame = u.render(view, size, mode)  # type: ignore[arg-type]
            buf = io.BytesIO()
            Image.fromarray(frame, mode="L").save(buf, format="PNG")
            (d / f"frame-{i}.png").write_bytes(buf.getvalue())
            entries.append(
                {
                    "view": [str(view.x), str(view.y), view.mag],
                    "size": list(size),
                    "mode": mode,
                    "file": f"frame-{i}.png",
                }
            )
        meta = {"kind": "render", "input": "input.rle", "generation": str(generation)}
        save(d, {**meta, "frames": entries})

    render_case(
        "b0-odd-generation",
        soup_rle("B0/S2H", 52),
        101,
        [
            (LifeView(-40, -41, 0), (81, 81), "any"),
            (LifeView(-20, -21, -1), (41, 41), "density"),
            (LifeView(-10, -11, -2), (21, 21), "any"),
            (LifeView(-90, -91, 1), (180, 180), "any"),
        ],
    )


TOPOLOGY_SPEC_VERSION = "0.16.0"


def write_topology_cases() -> None:
    """Grid topologies (spec/topology.md). vectors/topology/: the halo of each topology
    (where every point past an edge lands, and the errors), the bounded-grid suffix read
    and canonicalized (and the reasons it is refused), and a rule's text split at its
    suffix. Grid runs on every topology under vectors/lifelike/ and vectors/wireworld/;
    RLE headers whose rule carries a suffix and Advance Selection / Outside on other
    topologies under vectors/patterns/; bounded files read, measured, and refused by the
    universe under vectors/formats/. Every case is new; nothing existing changes."""
    import io

    from PIL import Image

    from heaton_life.ca.hashlife import read_universe
    from heaton_life.core.topology import (
        Halo,
        Topology,
        TopologyError,
        parse_bounded_grid,
        split_rule_suffix,
        try_parse_bounded_grid,
    )
    from heaton_life.init import PatternMetadata, measure_pattern, read_pattern, rle_encode, soup

    def save(family: str, name: str, meta: dict[str, Any]) -> Path:
        d = VECTOR_ROOT / family / name
        d.mkdir(parents=True, exist_ok=True)
        full = {"spec_version": TOPOLOGY_SPEC_VERSION, "family": family, "tier": "bit-exact"}
        full.update(meta)
        (d / "params.json").write_text(
            json.dumps(full, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(f"wrote {d.relative_to(REPO_ROOT)}")
        return d

    def case_dir(family: str, name: str) -> Path:
        d = VECTOR_ROOT / family / name
        d.mkdir(parents=True, exist_ok=True)
        return d

    def gray_png(arr: Any) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(np.asarray(arr).astype(np.uint8), mode="L").save(buf, format="PNG")
        return buf.getvalue()

    # -- the halo of each topology ---------------------------------------------------------
    halo_cases: list[dict[str, Any]] = []
    shifted_cases: list[dict[str, Any]] = []

    def halo(
        width: int,
        height: int,
        boundary: str,
        shift: int,
        axis: str,
        radius: int,
        *,
        error: bool = False,
    ) -> None:
        entry: dict[str, Any] = {
            "width": width,
            "height": height,
            "boundary": boundary,
            "shift": shift,
            "axis": axis,
            "radius": radius,
        }
        try:
            built = Halo(Topology(boundary, shift, axis), width, height, radius)  # type: ignore[arg-type]
        except TopologyError as refused:
            assert error, entry
            entry["error"] = True
            entry["reason"] = refused.reason
        else:
            assert not error, entry
            assert (built.topology.shift, built.topology.axis) == (shift, axis), entry
            entry["map"] = built.sources().tolist()
        # A shifted torus's or Klein bottle's map rests on how a shift reads (the senses in
        # heaton_life.core.topology): those maps go to halo-shifted, to be redone together.
        (shifted_cases if shift and not error else halo_cases).append(entry)

    halo(5, 4, "dead", 0, "x", 1)
    halo(5, 4, "dead", 0, "x", 2)
    halo(5, 4, "torus", 0, "x", 1)
    halo(5, 4, "torus", 0, "x", 3)
    halo(2, 3, "torus", 0, "x", 4)  # a halo deeper than the grid wraps around it again
    halo(1, 1, "torus", 0, "x", 2)
    halo(5, 4, "torus", 2, "x", 2)
    halo(5, 4, "torus", -3, "x", 1)
    halo(4, 5, "torus", 7, "x", 2)  # a shift past the width
    halo(5, 4, "torus", 1, "y", 2)
    halo(4, 5, "torus", -6, "y", 1)
    halo(5, 4, "klein", 0, "x", 1)
    halo(6, 4, "klein", 0, "x", 2)
    halo(5, 4, "klein", 0, "y", 2)
    halo(6, 4, "klein", 1, "x", 2)
    halo(6, 4, "klein", -1, "x", 1)
    halo(6, 4, "klein", 2, "x", 1)
    halo(5, 4, "klein", 3, "y", 2)
    halo(4, 6, "klein", 0, "x", 5)
    halo(5, 4, "cross", 0, "x", 1)
    halo(5, 4, "cross", 0, "x", 4)  # as deep as the grid's shorter side
    halo(1, 1, "cross", 0, "x", 1)
    halo(4, 4, "sphere", 0, "x", 1)
    halo(3, 3, "sphere", 0, "x", 3)
    halo(5, 5, "sphere", 0, "x", 2)
    halo(1, 1, "sphere", 0, "x", 1)
    halo(5, 4, "sphere", 0, "x", 1, error=True)
    halo(5, 4, "klein", 1, "x", 1, error=True)
    halo(4, 5, "klein", -1, "y", 1, error=True)
    halo(5, 4, "dead", 1, "x", 1, error=True)
    halo(5, 4, "cross", -2, "x", 1, error=True)
    halo(4, 4, "sphere", 3, "y", 1, error=True)
    halo(5, 4, "moebius", 0, "x", 1, error=True)
    halo(5, 4, "torus", 0, "z", 1, error=True)
    halo(0, 4, "torus", 0, "x", 1, error=True)
    halo(5, 4, "torus", 0, "x", 0, error=True)
    halo(5, 4, "cross", 0, "x", 5, error=True)
    halo(4, 4, "sphere", 0, "x", 5, error=True)
    save("topology", "halo", {"kind": "halo", "cases": halo_cases})
    save("topology", "halo-shifted", {"kind": "halo", "cases": shifted_cases})

    # -- the bounded-grid suffix ----------------------------------------------------------
    suffix_cases: list[dict[str, Any]] = []
    for text in [
        ":T30,20",
        ":t30+0,20",
        ":T30+5,20",
        ":T30,20-2",
        ":T30-35,20",
        ":T030,0020",
        ":P30,20",
        ":p7",
        ":K30*,20",
        ":K30,20*",
        ":K30*+1,20",
        ":K30,20*-4",
        ":k30*",
        ":K30*,20+0",
        ":C30,20",
        ":c1,1",
        ":S30",
        ":s30,30",
        ":T30+5",
        ":T2000000000,1-2000000000",
        "T30,20",
        "",
        ":",
        ":X30,20",
        ":ſ30",
        ":T",
        ":T,20",
        ":T30,",
        ":T30+,20",
        ":T30,20-",
        ":T٣٠,20",
        ":T30,20,10",
        ":T30 ,20",
        ":K30+1*,20",
        ":P30+1,20",
        ":C30*,20",
        ":S30-1",
        ":T30*,20",
        ":T30+5,20-2",
        ":K30,20",
        ":K30*,20*",
        ":K30*,20+1",
        ":T0,20",
        ":P30,0",
        ":T2000000001,20",
        ":T30+99999999999999999999,20",
        ":S30,20",
        ":K31*+1,20",
        ":K30,21*-1",
    ]:
        grid, reason = try_parse_bounded_grid(text)
        if grid is None:
            suffix_cases.append({"input": text, "error": True, "reason": reason})
            continue
        assert parse_bounded_grid(grid.suffix) == grid
        suffix_cases.append(
            {
                "input": text,
                "canonical": grid.suffix,
                "width": grid.width,
                "height": grid.height,
                "boundary": grid.topology.boundary,
                "shift": grid.topology.shift,
                "axis": grid.topology.axis,
            }
        )
    save("topology", "suffix", {"kind": "suffix", "cases": suffix_cases})

    # -- a rule's text split at its suffix ------------------------------------------------
    map_rule = "MAP" + "ARYXfhZofugWaH7oaIDogBZofuhogOiAaIDogIAAgAAWaH7oeIDogGiA6ICAAIAAAAAAAA"
    map_rule += "A" * (89 - len(map_rule))
    split_cases: list[dict[str, Any]] = []
    for text in [
        "B3/S23",
        "B3/S23:T30,20",
        " B3 / S23 :K8*,6 　",
        "B3/S23:T30,20\t",
        "WireWorld:P40,30",
        "LifeHistory:t30+7,20",
        map_rule + ":S10",
        ":T30,20",
        "B3/S23:",
        "B3/S23:T30,20:T20,20",
        "B3/S23: T30,20",
        "B3/S23:T0,64",
    ]:
        try:
            rule, bounded = split_rule_suffix(text)
        except TopologyError as refused:
            split_cases.append({"input": text, "error": True, "reason": refused.reason})
            continue
        split_cases.append(
            {"input": text, "rule": rule, "suffix": None if bounded is None else bounded.suffix}
        )
    save("topology", "split", {"kind": "split", "cases": split_cases})

    # -- grid runs on every topology --------------------------------------------------------
    # The runs with a shift rest on how a shift reads (the senses in heaton_life.core.topology),
    # like topology/halo-shifted: their names all hold "shift", to be redone together.
    shifted_runs: list[tuple[str, dict[str, Any]]] = [
        ("soup-48x40-torus-shift-x", {"width": 48, "height": 40, "seed": 41, "shift": 7}),
        (
            "soup-40x48-torus-shift-y",
            {"width": 40, "height": 48, "seed": 42, "shift": -5, "axis": "y"},
        ),
        (
            "soup-40x48-klein-y-shift",
            {"width": 40, "height": 48, "seed": 44, "boundary": "klein", "shift": 1, "axis": "y"},
        ),
    ]
    life_runs: list[tuple[str, dict[str, Any]]] = [
        ("soup-48x40-klein-x", {"width": 48, "height": 40, "seed": 43, "boundary": "klein"}),
        ("soup-48x40-cross", {"width": 48, "height": 40, "seed": 45, "boundary": "cross"}),
        ("soup-48-sphere", {"width": 48, "height": 48, "seed": 46, "boundary": "sphere"}),
        (
            "b0-negative-life-36-sphere",
            {
                "width": 36,
                "height": 36,
                "seed": 47,
                "boundary": "sphere",
                "rule": "B0123478/S01234678",
            },
        ),
        (
            "isotropic-40x32-klein-y",
            {
                "width": 40,
                "height": 32,
                "seed": 48,
                "boundary": "klein",
                "axis": "y",
                "rule": "B3/S2-i34q",
            },
        ),
    ]
    for name, overrides in shifted_runs + life_runs:
        params = {"rule": "B3/S23", "density": 0.35, "boundary": "torus", **overrides}
        write_case(
            "lifelike",
            name,
            build_sim("lifelike", params),
            [0, 1, 10, 100],
            spec_version=TOPOLOGY_SPEC_VERSION,
        )

    wire = np.zeros((12, 16), np.uint8)
    wire[:, 3] = wire[:, 12] = 3  # one loop through the twisted seam: column 3 meets 12
    wire[4, 3], wire[5, 3] = 2, 1  # an electron heading down
    write_case(
        "wireworld",
        "wire-16x12-klein-x",
        Wireworld(size=(16, 12), init=wire, boundary="klein"),
        [0, 1, 10, 40],
        spec_version=TOPOLOGY_SPEC_VERSION,
    )
    for name, (width, height), topology in [
        ("soup-24-sphere", (24, 24), {"boundary": "sphere"}),
        ("soup-24x20-cross", (24, 20), {"boundary": "cross"}),
        # Rests on how a shift reads, like the shifted runs above.
        ("soup-24x20-torus-shift-y", (24, 20), {"boundary": "torus", "shift": 3, "axis": "y"}),
    ]:
        mixed = soup((width, height), density=0.5, seed=width) + 2 * soup(
            (width, height), density=0.5, seed=height + 1
        )
        write_case(
            "wireworld",
            name,
            Wireworld(size=(width, height), init=mixed, **topology),  # type: ignore[arg-type]
            [0, 1, 10, 40],
            spec_version=TOPOLOGY_SPEC_VERSION,
        )

    # -- RLE headers with a suffix: the dialect and rule are the rule's -----------------------
    from heaton_life.init import rle_decode

    # A header's rule in survival/birth order is the B…/S… rule (spec/formats.md "Rules in
    # survival/birth order"), after any suffix comes off: the dialect is two-state.
    for name, text in [
        ("rle-bounded-two-state", "x = 3, y = 3, rule = B3/S23:T30,20\nBOB$2BO$3O!\n"),
        ("rle-bounded-extended", "x = 3, y = 1, rule = WireWorld:P10,4\nCBA!\n"),
        ("rle-survival-birth", "x = 3, y = 3, rule = 23/3\nBOB$2BO$3O!\n"),
        ("rle-survival-birth-seeds", "x = 4, y = 2, rule = /2\nO2BO$BOO!\n"),
        ("rle-survival-birth-bounded", "x = 3, y = 3, rule = 323/33:T30,20\nBOB$2BO$3O!\n"),
    ]:
        d = case_dir("patterns", name)
        (d / "input.rle").write_text(text, encoding="utf-8", newline="\n")
        cells, rule = rle_decode(text)
        (d / "grid.png").write_bytes(gray_png(cells))
        canonical = rle_encode(cells, rule or "B3/S23")
        (d / "canonical.rle").write_text(canonical, encoding="utf-8", newline="\n")
        save(
            "patterns",
            name,
            {
                "kind": "rle",
                "input": "input.rle",
                "rule": rule,
                "grid": {"file": "grid.png", "shape": list(cells.shape)},
                "canonical": "canonical.rle",
            },
        )

    from heaton_life.init import rle_measure

    sb_text = "x = 5, y = 2, rule = 245/368\n5O$O3BO!\n"
    d = case_dir("patterns", "extent-survival-birth")
    (d / "input.rle").write_text(sb_text, encoding="utf-8", newline="\n")
    sb_extent = rle_measure(sb_text)
    assert (sb_extent.rule, sb_extent.extended) == ("B368/S245", False)
    save(
        "patterns",
        "extent-survival-birth",
        {
            "kind": "rle-extent",
            "input": "input.rle",
            "extent": {
                "width": str(sb_extent.width),
                "height": str(sb_extent.height),
                "live": None if sb_extent.live is None else [str(v) for v in sb_extent.live],
                "population": str(sb_extent.population),
                "rule": sb_extent.rule,
                "extended": sb_extent.extended,
            },
        },
    )

    # -- Advance Selection / Outside on other topologies -------------------------------------
    def advance(
        name: str, desc: dict[str, Any], grid: Any, region: tuple[int, ...], n: int, outside: bool
    ) -> None:
        size = (grid.shape[1], grid.shape[0])
        topology = {k: desc[k] for k in ("boundary", "shift", "axis") if k in desc}
        if desc["family"] == "lifelike":
            w: Any = LifeLike(desc["rule"], size=size, init=grid, **topology)
        else:
            w = Wireworld(size=size, init=grid, **topology)
        (w.advance_outside if outside else w.advance_selection)(*region, n)
        assert w.generation == 0
        d = case_dir("patterns", name)
        (d / "grid.png").write_bytes(gray_png(grid))
        (d / "expected.png").write_bytes(gray_png(w.state))
        save(
            "patterns",
            name,
            {
                "kind": "advance",
                "world": desc,
                "grid": {"file": "grid.png", "shape": list(grid.shape)},
                "expected": {"file": "expected.png", "shape": list(np.asarray(w.state).shape)},
                "region": list(region),
                "n": n,
                "outside": outside,
            },
        )

    glider = np.array([[0, 1, 0], [0, 0, 1], [1, 1, 1]], dtype=np.uint8)
    edge = np.zeros((10, 12), np.uint8)
    edge[3:6, 7:10] = glider  # heading down and right, toward the twisted right edge
    edge[0, 0:3] = 1  # a blinker outside the region
    klein_y = {"family": "lifelike", "rule": "B3/S23", "boundary": "klein", "axis": "y"}
    advance("advance-selection-life-klein", klein_y, edge, (6, 2, 11, 7), 20, False)
    folded = soup((8, 8), density=0.5, seed=8) + 2 * soup((8, 8), density=0.5, seed=9)
    sphere = {"family": "wireworld", "boundary": "sphere"}
    advance("advance-outside-wireworld-sphere", sphere, folded, (2, 2, 5, 5), 5, True)

    # -- bounded files: read into their world, measured, refused by the universe -------------
    def notes(m: PatternMetadata) -> dict[str, Any]:
        return {"name": m.name, "author": m.author, "comments": list(m.comments)}

    def read(
        name: str, text: str, *, trim: bool = False, limit: Any = "default", error: bool = False
    ) -> None:
        d = case_dir("formats", f"read-{name}")
        data = text.encode("utf-8")
        (d / "input.rle").write_bytes(data)
        meta: dict[str, Any] = {"kind": "read", "input": "input.rle", "trim": trim, "limit": limit}
        try:
            f = (
                read_pattern(data, trim=trim)
                if limit == "default"
                else read_pattern(data, trim=trim, max_cells=limit)
            )
        except ValueError:
            assert error, f"read-{name} was meant to read"
            meta["error"] = True
            save("formats", f"read-{name}", meta)
            return
        assert not error, f"read-{name} was meant to be refused"
        assert (f.bounded_grid is not None) == name.startswith("bounded"), name
        (d / "grid.png").write_bytes(gray_png(f.cells))
        topology = None if trim or f.bounded_grid is None else f.bounded_grid.topology
        canonical = rle_encode(f.cells, f.rule or "B3/S23", metadata=f.metadata, topology=topology)
        (d / "canonical.rle").write_text(canonical, encoding="utf-8", newline="\n")
        meta.update(
            {
                "format": f.format,
                "x": _signed_text(f.x),
                "y": _signed_text(f.y),
                "rule": f.rule,
                "generation": decimal_text.digits_of(f.generation),
                "metadata": notes(f.metadata),
                "grid": {"file": "grid.png", "shape": list(f.cells.shape)},
                "canonical": "canonical.rle",
            }
        )
        if f.bounded_grid is not None:
            meta["bounded_grid"] = f.bounded_grid.suffix
        save("formats", f"read-{name}", meta)

    def measure(name: str, text: str, *, error: bool = False) -> None:
        d = case_dir("formats", f"measure-{name}")
        data = text.encode("utf-8")
        (d / "input.rle").write_bytes(data)
        meta: dict[str, Any] = {"kind": "measure", "input": "input.rle"}
        try:
            e = measure_pattern(data)
        except ValueError:
            assert error, f"measure-{name} was meant to measure"
            meta["error"] = True
            save("formats", f"measure-{name}", meta)
            return
        assert not error and (e.bounded_grid is not None) == name.startswith("bounded"), name
        if e.width * e.height <= 1 << 20:  # small enough to read: the read must agree
            f = read_pattern(data)
            assert (f.x, f.y, f.cells.shape, f.bounded_grid) == (
                e.x,
                e.y,
                (e.height, e.width),
                e.bounded_grid,
            ), name
        meta.update(
            {
                "format": e.format,
                "width": decimal_text.digits_of(e.width),
                "height": decimal_text.digits_of(e.height),
                "x": _signed_text(e.x),
                "y": _signed_text(e.y),
                "rule": e.rule,
                "generation": decimal_text.digits_of(e.generation),
                "metadata": notes(e.metadata),
                "two_state": e.two_state,
            }
        )
        if e.bounded_grid is not None:
            meta["bounded_grid"] = e.bounded_grid.suffix
        save("formats", f"measure-{name}", meta)

    def refused_by_the_universe(name: str, text: str) -> None:
        d = case_dir("formats", f"universe-{name}")
        data = text.encode("utf-8")
        (d / "input.rle").write_bytes(data)
        try:
            read_universe(data)
        except ValueError:
            save(
                "formats",
                f"universe-{name}",
                {"kind": "universe", "input": "input.rle", "error": True},
            )
            return
        raise AssertionError(f"universe-{name} was meant to be refused")

    glider_torus = "x = 3, y = 3, rule = B3/S23:T30,20\nbo$2bo$3o!\n"
    read("bounded-torus-centered", glider_torus)
    read("bounded-trimmed", glider_torus, trim=True)
    read(
        "bounded-klein-position",
        "#CXRLE Pos=-15,7 Gen=3\n#N Mirror glider\nx = 3, y = 3, rule = B3/S23:K30*+1,20\n"
        "bo$2bo$3o!\n",
    )
    read("bounded-odd-centering", "x = 4, y = 3, rule = B3/S23:C31,21\nb2o$2ob$bo!\n")
    whole = soup((12, 12), density=0.4, seed=12)
    read(
        "bounded-sphere-whole",
        rle_encode(
            whole, "B2-a/S12", metadata=PatternMetadata("Folded soup"), topology=Topology("sphere")
        ),
    )
    read("bounded-wireworld", "x = 4, y = 3, rule = WireWorld:P8,5\n.2C$AC.C$.2CB!\n")
    read("bounded-dead-margin", "x = 40, y = 3, rule = B3/S23:T30,20\n19b3o!\n")
    read("bounded-error-past", "#CXRLE Pos=-15,8\n" + glider_torus, error=True)
    read("bounded-error-tube", "x = 3, y = 3, rule = B3/S23:T0,20\nbo$2bo$3o!\n", error=True)
    read("bounded-error-limit", "x = 3, y = 3, rule = B3/S23:T9000,9000\nbo$2bo$3o!\n", error=True)
    read("bounded-limit-given", glider_torus, limit=600)
    read("bounded-error-limit-given", glider_torus, limit=599, error=True)
    measure("bounded-torus", glider_torus)
    measure("bounded-giant-sphere", "x = 3, y = 3, rule = B3/S23:S2000000000\nbo$2bo$3o!\n")
    measure("bounded-error-past", "#CXRLE Pos=-16,0\n" + glider_torus, error=True)
    # A header's rule in survival/birth order (spec/formats.md "Rules in survival/birth order").
    read("survival-birth", "x = 3, y = 3, rule = 23/36\nbo$2bo$3o!\n")
    read("bounded-survival-birth", "x = 3, y = 3, rule = 23/3:K10*,8\nBOB$2BO$3O!\n")
    measure("survival-birth", "#CXRLE Pos=-1,-1 Gen=7\nx = 3, y = 3, rule = 23/36\nbo$2bo$3o!\n")
    from heaton_life.ca.hashlife import HashLife

    def universe(name: str, text: str) -> None:
        d = case_dir("formats", f"universe-{name}")
        data = text.encode("utf-8")
        (d / "input.rle").write_bytes(data)
        found = read_universe(data)
        u: HashLife = found.universe
        (d / "state.mc").write_text(u.to_macrocell(), encoding="utf-8", newline="\n")
        with_metadata = u.to_macrocell(found.metadata)
        (d / "with-metadata.mc").write_text(with_metadata, encoding="utf-8", newline="\n")
        rle = u.to_rle(found.metadata)
        (d / "with-metadata.rle").write_text(rle, encoding="utf-8", newline="\n")
        box = u.bounding_box()
        save(
            "formats",
            f"universe-{name}",
            {
                "kind": "universe",
                "input": "input.rle",
                "format": found.format,
                "metadata": notes(found.metadata),
                "generation": decimal_text.digits_of(u.generation),
                "population": decimal_text.digits_of(u.population),
                "bounding_box": None if box is None else [_signed_text(v) for v in box],
                "state": "state.mc",
                "with_metadata": "with-metadata.mc",
                "rle": "with-metadata.rle",
            },
        )

    universe(
        "survival-birth",
        "#CXRLE Pos=-1,-1\n#N HighLife glider\nx = 3, y = 3, rule = 23/36\nbo$2bo$3o!\n",
    )
    refused_by_the_universe("error-bounded-torus", glider_torus)
    refused_by_the_universe(
        "error-bounded-plane", "#CXRLE Pos=0,0\nx = 3, y = 3, rule = B3/S23:P100,100\nbo$2bo$3o!\n"
    )


MULTISTATE_SPEC_VERSION = "0.16.0"


def _wire_soup(width: int, height: int, seed: int) -> NDArray[np.uint8]:
    """A Wireworld soup from PCG32 stream 0: about half conductor, one cell in twenty a head
    and one a tail (test input; the run itself has no randomness)."""
    from heaton_life.core.rng import Pcg32

    draws = Pcg32(seed).fill_u32(width * height) % np.uint32(20)
    cells = np.where(draws < 9, 3, 0).astype(np.uint8)
    cells[draws == 18] = 1
    cells[draws == 19] = 2
    return cells.reshape(height, width)


def write_multistate_cases() -> None:
    """Multi-state HashLife (spec/hashlife-multistate.md, spec/macrocell.md "Multi-state
    files"), under vectors/hashlife-multistate/: Wireworld grids run on the plane beside the
    grid family's own run, evolution from Macrocell and RLE files, both files read and
    written, edits with states, frames under a zoom order, snapshot scripts, and timelines."""
    import gzip

    from PIL import Image

    from heaton_life.ca.hashlife import LifeView, MultiStateHashLife, Snapshot
    from heaton_life.ca.hashlife.multistate import read_timeline, write_timeline
    from heaton_life.init import PatternMetadata

    root = VECTOR_ROOT / "hashlife-multistate"
    codec = CODECS["wireworld"]  # states × 85, as the wireworld vectors store them
    full = {"spec_version": MULTISTATE_SPEC_VERSION, "family": "hashlife-multistate"}
    full["tier"] = "bit-exact"

    def case(name: str, kind: str) -> tuple[Path, dict[str, Any]]:
        d = root / name
        d.mkdir(parents=True, exist_ok=True)
        return d, {**full, "kind": kind}

    def png(frame: NDArray[np.uint8]) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(np.ascontiguousarray(frame), mode="L").save(buf, format="PNG")
        return buf.getvalue()

    def digits(rows: NDArray[np.uint8]) -> list[str]:
        return ["".join("0123456789abcdefghijklmnopqrstuvwxyz"[v] for v in row) for row in rows]

    def cells(rows: list[str]) -> NDArray[np.uint8]:
        return np.array([[int(c, 36) for c in row] for row in rows], np.uint8)

    def notes(m: PatternMetadata) -> dict[str, Any]:
        return {"name": m.name, "author": m.author, "comments": list(m.comments)}

    # -- grid: the grid family and the plane, side by side ----------------------------------
    def grid_case(
        name: str, grid: NDArray[np.uint8], origin: tuple[int, int], gens: list[int]
    ) -> None:
        d, meta = case(f"grid-{name}", "grid")
        (d / "grid.png").write_bytes(codec.encode(grid))
        height, width = grid.shape
        x, y = origin
        u = MultiStateHashLife("WireWorld")
        u.set_rect(x, y, grid)
        w = Wireworld(size=(width, height), init=grid)
        checkpoints = []
        for gen in gens:
            u.step(gen - u.generation)
            w.step(gen - w.generation)
            assert np.array_equal(u.get_rect(x, y, x + width - 1, y + height - 1), w.state)
            assert u.population == int(np.count_nonzero(w.state))
            entry = _hashlife_entry(d, u, f"state-{gen}")
            (d / f"cells-{gen}.png").write_bytes(codec.encode(w.state))
            entry["cells"] = f"cells-{gen}.png"
            checkpoints.append(entry)
        meta.update(
            {
                "rule": "WireWorld",
                "grid": "grid.png",
                "origin": [_signed_text(x), _signed_text(y)],
                "checkpoints": checkpoints,
            }
        )
        _gap_save(d, meta)

    from heaton_life.ca.wireworld import clock_loop

    grid_case("clock", clock_loop((16, 16)), (-8, -8), [0, 1, 7, 40, 41, 100])
    junction = wireworld_from_text("TH########.\n..........#\nTH########.\n")
    grid_case("junction", place(junction, (16, 8), at=(1, 2)), (1000, -77), [0, 1, 5, 20, 64])
    circuit = np.zeros((5, 44), np.uint8)
    clock = wireworld_from_text("#TH###\n#....#\n######")
    diode = wireworld_from_text("...##...\n####.###\n...##...")
    circuit[1:4, 1:7] = clock
    circuit[2, 7:14] = 3
    circuit[1:4, 14:22] = diode
    circuit[2, 22:34] = 3
    circuit[1:4, 34:40] = clock  # its electrons reach the diode from the side it blocks
    grid_case("clocks-and-diode", circuit, (-30, 2), [0, 1, 2, 13, 50, 200, 1000])
    grid_case("soup", _wire_soup(48, 40, 21), (-24, 5), [0, 1, 2, 5, 33, 100, 1000])
    grid_case("soup-far", _wire_soup(33, 31, 8), (999_999_967, -1_000_000_000), [0, 3, 64, 333])

    # -- evolve: Macrocell and RLE files, steps of any size ---------------------------------
    def evolve_case(name: str, file_name: str, data: bytes, gens: list[int]) -> None:
        d, meta = case(f"evolve-{name}", "evolve")
        (d / file_name).write_bytes(data)
        from heaton_life.ca.hashlife.multistate import read_multistate_universe

        u = read_multistate_universe(data).universe
        checkpoints = []
        for gen in gens:
            u.step(gen - u.generation)
            checkpoints.append(_hashlife_entry(d, u, f"state-{len(checkpoints)}"))
        meta.update({"input": file_name, "checkpoints": checkpoints})
        _gap_save(d, meta)

    # A clock at the corner of a level-100 tree, far past 64-bit coordinates.
    far_clock = MultiStateHashLife()
    far_clock.set_rect(0, 1, clock_loop((16, 16)))
    clock_text = far_clock.to_macrocell().splitlines()
    tree = [line for line in clock_text if line[0].isdigit()]
    top = int(tree[-1].split()[0])
    chain = [*tree] + [f"{k} 0 0 0 {len(tree) + k - top - 1}" for k in range(top + 1, 101)]
    evolve_case(
        "clock-far-away",
        "input.mc",
        ("[M2] (example 1.0)\n#R wireworld\n#G 5\n" + "\n".join(chain) + "\n").encode(),
        [5, 6, 45, 2**64, 2**100 + 3],
    )
    soup_universe = MultiStateHashLife()
    soup_universe.set_rect(-20, 17, _wire_soup(40, 30, 33))
    soup_universe.set_generation(1_000_000)
    evolve_case(
        "soup-from-rle",
        "input.rle",
        soup_universe.to_rle().encode(),
        [1_000_000, 1_000_001, 1_000_017, 1_000_100, 1_002_048, 2**70],
    )

    # -- macrocell and rle: reading, canonical writing, and refusals ----------------------------
    def file_case(
        kind: str, name: str, text: str, error: bool = False, rule: str | None = None
    ) -> None:
        d, meta = case(f"{kind}-{name}", kind)
        ext = "mc" if kind == "macrocell" else "rle"
        (d / f"input.{ext}").write_text(text, encoding="utf-8", newline="\n")
        meta["input"] = f"input.{ext}"
        if rule is not None:
            meta["rule"] = rule
        reader = (
            MultiStateHashLife.from_macrocell
            if kind == "macrocell"
            else MultiStateHashLife.from_rle
        )
        try:
            u = reader(text, rule=rule)
        except ValueError:
            assert error, name
            meta["error"] = True
            _gap_save(d, meta)
            return
        assert not error, name
        meta.update(_hashlife_entry(d, u, "canonical"))
        try:
            rle = u.to_rle()
        except ValueError:
            meta["rle_error"] = True
        else:
            (d / "canonical.rle").write_text(rle, encoding="utf-8", newline="\n")
            meta["rle"] = "canonical.rle"
        _gap_save(d, meta)

    # Out of order, a non-minimal root, metadata, and every Wireworld state.
    file_case(
        "macrocell",
        "states-and-a-non-minimal-root",
        "[M2] (example 1.0)\n#R WireWorld\n#G 12\n#N Bits\n#C Every state, twice.\n"
        "1 3 2 1 0\n1 0 0 3 3\n2 1 0 2 2\n3 3 0 0 0\n4 0 0 0 4\n5 5 0 0 0\n",
    )
    file_case("macrocell", "level-one-root", "[M2]\n#R WireWorld\n1 3 0 2 1\n")
    file_case(
        "macrocell",
        "two-state-leaves",
        "[M2]\n#R WireWorld\n.*$*.*$\n$$..**$\n4 1 0 2 0\n",
    )
    file_case("macrocell", "no-rule", "[M2]\n1 0 1 2 3\n2 0 1 1 0\n", rule="WireWorld")
    file_case("macrocell", "empty", "[M2]\n#R WireWorld\n2 0 0 0 0\n")
    deep = ["1 3 3 3 3"] + [f"{k} 0 0 0 {k - 1}" for k in range(2, 41)]
    file_case("macrocell", "far-beyond-the-box", "[M2]\n#R WireWorld\n" + "\n".join(deep) + "\n")
    file_case("macrocell", "error-state-past-the-rule", "[M2]\n#R WireWorld\n1 0 4 0 0\n", True)
    file_case("macrocell", "error-state-256", "[M2]\n#R WireWorld\n1 0 256 0 0\n", True)
    file_case("macrocell", "error-unknown-rule", "[M2]\n#R Brain\n1 0 1 0 0\n", True)
    file_case("macrocell", "error-life-rule", "[M2]\n#R B3/S23\n1 0 1 0 0\n", True)
    file_case("macrocell", "error-wrong-level", "[M2]\n1 1 1 1 1\n3 1 0 0 0\n", True)
    file_case("macrocell", "error-forward-reference", "[M2]\n2 2 0 0 0\n1 1 1 1 1\n", True)
    file_case("macrocell", "error-level-zero", "[M2]\n0 1 1 1 1\n", True)
    file_case(
        "macrocell",
        "error-past-the-deepest-tree",
        "[M2]\n1 3 0 0 0\n" + "".join(f"{k} {k - 1} 0 0 0\n" for k in range(2, 514)),
        True,
    )
    file_case(
        "rle",
        "cxrle-position-and-generation",
        "#CXRLE Pos=-12,345 Gen=99\n#N Clock\nx = 6, y = 3, rule = WireWorld\nCBA3C$C4.C$6C!\n",
    )
    file_case("rle", "two-state-dialect", "x = 5, y = 2\nobo$3bo!\n")
    file_case("rle", "empty", "#CXRLE Gen=7\nx = 0, y = 0, rule = wireworld\n!\n")
    file_case("rle", "error-state-past-the-rule", "x = 1, y = 1, rule = WireWorld\nD!\n", True)
    file_case("rle", "error-life-rule", "x = 2, y = 1, rule = B3/S23\nAC!\n", True)
    file_case(
        "rle",
        "error-outside-the-box",
        "#CXRLE Pos=999999999,0\nx = 2, y = 1, rule = WireWorld\n.2C!\n",
        True,
    )

    # -- edit: cells, rectangles and the rectangle tools, with states -------------------------
    def apply(u: MultiStateHashLife, op: dict[str, Any]) -> None:
        kind = op["op"]
        box = tuple(op[k] for k in ("x0", "y0", "x1", "y1") if k in op)
        if kind == "set_cell":
            u.set_cell(op["x"], op["y"], op["state"])
        elif kind == "set_rect":
            u.set_rect(op["x"], op["y"], cells(op["cells"]), op["mode"])
        elif kind == "clear_rect":
            u.clear_rect(*box)
        elif kind == "clear_outside":
            u.clear_outside(*box)
        elif kind == "rotate_rect":
            op["expect"] = list(u.rotate_rect(*box, clockwise=op["clockwise"]))
        elif kind == "flip_rect":
            u.flip_rect(*box, horizontal=op["horizontal"])
        elif kind == "advance_selection":
            u.advance_selection(*box, int(op["n"]))
        elif kind == "advance_outside":
            u.advance_outside(*box, int(op["n"]))
        elif kind == "set_generation":
            u.set_generation(int(op["n"]))
        elif kind == "step":
            u.step(int(op["n"]))
        elif kind == "clear":
            u.clear()
        elif kind == "set_rule":
            u.rule = op["rule"]
        elif kind == "get_rect":
            op["expect"] = digits(u.get_rect(*box))
        elif kind == "bounding_box_in":
            found = u.bounding_box_in(*(int(v) for v in box))
            op["expect"] = None if found is None else [_signed_text(v) for v in found]
        else:
            raise AssertionError(kind)

    def edit_case(name: str, ops: list[dict[str, Any]]) -> None:
        d, meta = case(f"edit-{name}", "edit")
        u = MultiStateHashLife("WireWorld")
        for op in ops:
            before = (u.to_macrocell(), u.generation, u.rule)
            try:
                apply(u, op)
            except ValueError:
                assert op.get("error"), op
                assert (u.to_macrocell(), u.generation, u.rule) == before, op
            else:
                assert not op.get("error"), op
        meta.update({"rule": "WireWorld", "ops": ops})
        meta.update(_hashlife_entry(d, u, "final"))
        _gap_save(d, meta)

    clock_rows = digits(wireworld_from_text("#TH###\n#....#\n######"))
    edit_case(
        "cells-and-rects",
        [
            {"op": "set_cell", "x": 5, "y": -9, "state": 3},
            {"op": "set_cell", "x": -1_000_000, "y": 777_777, "state": 1},
            {"op": "set_cell", "x": 0, "y": 0, "state": 4, "error": True},
            {"op": "set_cell", "x": 1_000_000_001, "y": 0, "state": 1, "error": True},
            {"op": "set_rect", "x": -3, "y": 2, "mode": "copy", "cells": clock_rows},
            {"op": "set_rect", "x": 0, "y": 2, "mode": "or", "cells": ["0000", "1102", "0030"]},
            {"op": "set_rect", "x": 0, "y": 0, "mode": "copy", "cells": ["14"], "error": True},
            {"op": "get_rect", "x0": -4, "y0": 1, "x1": 4, "y1": 5},
            {"op": "clear_rect", "x0": -2, "y0": 3, "x1": 0, "y1": 3},
            {"op": "get_rect", "x0": -4, "y0": 1, "x1": 4, "y1": 5},
            {"op": "bounding_box_in", "x0": "-3", "y0": "2", "x1": "2", "y1": "3"},
            {"op": "bounding_box_in", "x0": "-2", "y0": "3", "x1": "0", "y1": "3"},
            {"op": "bounding_box_in", "x0": "-10", "y0": "-100", "x1": "10", "y1": "0"},
            {"op": "clear_outside", "x0": -1_000_000, "y0": -9, "x1": 5, "y1": 4},
            {"op": "set_generation", "n": "123456789012345678901234567890"},
            {"op": "set_rule", "rule": " wireWorld "},
            {"op": "set_rule", "rule": "B3/S23", "error": True},
        ],
    )
    edit_case(
        "paste-xor-and",
        [
            {"op": "set_rect", "x": 0, "y": 0, "mode": "copy", "cells": ["1101", "0110", "1011"]},
            {"op": "set_rect", "x": 1, "y": 1, "mode": "xor", "cells": ["11", "01"]},
            {"op": "set_rect", "x": 0, "y": 0, "mode": "and", "cells": ["111", "101"]},
            {"op": "get_rect", "x0": 0, "y0": 0, "x1": 3, "y1": 2},
            {"op": "set_rect", "x": 0, "y": 0, "mode": "xor", "cells": ["2"], "error": True},
            {"op": "set_cell", "x": 3, "y": 2, "state": 3},
            {"op": "set_rect", "x": 2, "y": 1, "mode": "and", "cells": ["11", "11"], "error": True},
            {"op": "set_rect", "x": 0, "y": 0, "mode": "xor", "cells": ["11", "11"]},
            {"op": "set_rect", "x": 9, "y": 9, "mode": "nand", "cells": ["1"], "error": True},
        ],
    )
    soup_rows = digits(_wire_soup(13, 9, 4))
    edit_case(
        "rotate-and-flip",
        [
            {"op": "set_rect", "x": -6, "y": -4, "mode": "copy", "cells": soup_rows},
            {"op": "rotate_rect", "x0": -6, "y0": -4, "x1": 6, "y1": 4, "clockwise": True},
            {"op": "rotate_rect", "x0": -3, "y0": -7, "x1": 5, "y1": 5, "clockwise": False},
            {"op": "flip_rect", "x0": -5, "y0": -2, "x1": 3, "y1": 2, "horizontal": True},
            {"op": "flip_rect", "x0": -6, "y0": -4, "x1": 6, "y1": 1, "horizontal": False},
            {
                "op": "rotate_rect",  # its turn would stand 11 cells tall past the box's edge
                "x0": 999_999_990,
                "y0": 999_999_999,
                "x1": 1_000_000_000,
                "y1": 1_000_000_000,
                "clockwise": True,
                "error": True,
            },
            {"op": "step", "n": "40"},
        ],
    )
    circuit_rows = digits(circuit)
    edit_case(
        "advance",
        [
            {"op": "set_rect", "x": -22, "y": -2, "mode": "copy", "cells": circuit_rows},
            {"op": "advance_selection", "x0": -21, "y0": -1, "x1": -8, "y1": 1, "n": "17"},
            {"op": "advance_outside", "x0": -21, "y0": -1, "x1": -8, "y1": 1, "n": "9"},
            {"op": "advance_selection", "x0": 10, "y0": -2, "x1": 21, "y1": 2, "n": "1000"},
            {"op": "advance_outside", "x0": 0, "y0": 0, "x1": 0, "y1": 0, "n": "0"},
            {
                "op": "advance_selection",
                "x0": 5,
                "y0": 5,
                "x1": 4,
                "y1": 5,
                "n": "1",
                "error": True,
            },
            {"op": "step", "n": "3"},
        ],
    )

    # -- render: states zoomed in and out, the zoom order, density ------------------------------
    def render_case(
        name: str, file_name: str, data: bytes, generation: int, frames: list[dict[str, Any]]
    ) -> None:
        d, meta = case(f"render-{name}", "render")
        (d / file_name).write_bytes(data)
        from heaton_life.ca.hashlife.multistate import read_multistate_universe

        u = read_multistate_universe(data).universe
        u.step(generation - u.generation)
        for i, frame in enumerate(frames):
            u.zoom_order = frame["order"]
            got = u.render(
                LifeView(int(frame["view"][0]), int(frame["view"][1]), frame["view"][2]),
                tuple(frame["size"]),
                frame["mode"],
            )
            (d / f"frame-{i}.png").write_bytes(png(got))
            frame["file"] = f"frame-{i}.png"
        meta.update({"input": file_name, "generation": str(generation), "frames": frames})
        _gap_save(d, meta)

    circuit_universe = MultiStateHashLife()
    circuit_universe.set_rect(-22, -2, circuit)
    render_case(
        "circuit-scales",
        "input.rle",
        circuit_universe.to_rle().encode(),
        13,
        [
            {"view": ["-100", "-12", 2], "size": [190, 30], "mode": "state", "order": []},
            {"view": ["-24", "-4", 0], "size": [48, 8], "mode": "state", "order": []},
            {"view": ["-12", "-2", -1], "size": [24, 4], "mode": "state", "order": []},
            {"view": ["-12", "-2", -1], "size": [24, 4], "mode": "state", "order": [3]},
            {"view": ["-6", "-1", -2], "size": [12, 2], "mode": "state", "order": [2, 1]},
            {"view": ["-6", "-1", -2], "size": [12, 2], "mode": "density", "order": []},
            {"view": ["-3", "-1", -3], "size": [6, 2], "mode": "density", "order": []},
        ],
    )
    render_case(
        "far-out",
        "input.mc",
        ("[M2]\n#R WireWorld\n" + "\n".join(deep) + "\n").encode(),
        2,
        [
            {"view": ["-2", "-2", -39], "size": [4, 4], "mode": "state", "order": []},
            {"view": ["-2", "-2", -40], "size": [4, 4], "mode": "density", "order": []},
            {"view": ["-1", "-1", -600], "size": [3, 3], "mode": "state", "order": [2]},
            {
                "view": [str(2**38 - 3), str(2**38 - 3), 0],
                "size": [6, 6],
                "mode": "state",
                "order": [],
            },
        ],
    )

    # -- snapshots: what they hold, releasing, restoring, files read into the universe ----------
    def text_of(u: MultiStateHashLife, snapshot: Snapshot) -> str:
        saved = u.snapshot()
        u.restore(snapshot)
        text = u.to_macrocell()
        u.restore(saved)
        saved.release()
        return text

    content_ids: dict[Any, int] = {}

    def node_ids(text: str) -> set[int]:
        """The nodes a canonical Macrocell text writes, as ids by level and content shared
        across texts; the empty universe's lone `1 0 0 0 0` is no node."""
        local: list[int] = []
        for line in text.splitlines()[1:]:
            if line.startswith("#"):
                continue
            level, *rest = (int(field) for field in line.split())
            key: Any = (
                (1, tuple(rest))
                if level == 1
                else (level, tuple(0 if k == 0 else local[k - 1] for k in rest))
            )
            local.append(content_ids.setdefault(key, len(content_ids) + 1))
        ids = set(local)
        ids.discard(content_ids.get((1, (0, 0, 0, 0)), -1))
        return ids

    def script(name: str, ops: list[dict[str, Any]], files: dict[str, bytes]) -> None:
        d, meta = case(f"snapshots-{name}", "snapshots")
        for file_name, data in files.items():
            (d / file_name).write_bytes(data)
        u = MultiStateHashLife("WireWorld")
        named: dict[str, Snapshot] = {}
        for index, op in enumerate(ops):
            kind = op["op"]
            before = (u.to_macrocell(), u.generation, u.rule)
            try:
                if kind == "snapshot":
                    named[op["name"]] = u.snapshot()
                elif kind == "release":
                    named[op["name"]].release()
                elif kind == "restore":
                    u.restore(named[op["name"]])
                    op["expect"] = _hashlife_entry(d, u, f"restore-{index}")
                elif kind == "read":
                    found = u.read_snapshot((d / op["input"]).read_bytes())
                    assert (u.to_macrocell(), u.generation, u.rule) == before, op
                    named[op["name"]] = found.snapshot
                    named.update(zip(op["frames"], found.frames, strict=True))
                    op["expect"] = {
                        "format": found.format,
                        "rule": found.rule,
                        "metadata": notes(found.metadata),
                        "step": None if found.step is None else str(found.step),
                    }
                elif kind == "measure":
                    listed = [named[n] for n in op["names"]]
                    footprint = u.measure_snapshots(listed)
                    seen = node_ids(u.to_macrocell())
                    assert footprint.universe_nodes == len(seen), op
                    for snapshot, count in zip(listed, footprint.added, strict=True):
                        ids = set() if snapshot.released else node_ids(text_of(u, snapshot))
                        assert count == len(ids - seen), op
                        seen |= ids
                    op["expect"] = {
                        "universe_nodes": footprint.universe_nodes,
                        "added": list(footprint.added),
                        "nodes": footprint.nodes,
                    }
                else:
                    apply(u, op)
            except ValueError:
                assert op.get("error"), op
                assert (u.to_macrocell(), u.generation, u.rule) == before, op
            else:
                assert not op.get("error"), op
        meta.update({"rule": "WireWorld", "ops": ops})
        meta.update(_hashlife_entry(d, u, "final"))
        _gap_save(d, meta)

    script(
        "clock-history",
        [
            {
                "op": "set_rect",
                "x": -8,
                "y": -8,
                "mode": "copy",
                "cells": digits(clock_loop((16, 16))),
            },
            {"op": "snapshot", "name": "gen-0"},
            {"op": "step", "n": "10"},
            {"op": "snapshot", "name": "gen-10"},
            {"op": "step", "n": "10"},
            {"op": "snapshot", "name": "gen-20"},
            {"op": "measure", "names": []},
            {"op": "measure", "names": ["gen-20", "gen-10", "gen-0"]},
            {"op": "measure", "names": ["gen-0", "gen-10", "gen-20", "gen-10"]},
            {"op": "release", "name": "gen-0"},
            {"op": "measure", "names": ["gen-20", "gen-10", "gen-0"]},
            {"op": "restore", "name": "gen-0", "error": True},
            {"op": "restore", "name": "gen-10"},
            {"op": "set_cell", "x": 30, "y": 30, "state": 2},
            {"op": "measure", "names": ["gen-20", "gen-10"]},
            {"op": "step", "n": "1000"},
        ],
        {},
    )
    recorded = MultiStateHashLife()
    recorded.set_rect(10, 10, wireworld_from_text("TH#####\n#.....#\n#######"))
    frames = []
    for gen in (0, 3, 6):
        recorded.step(gen - recorded.generation)
        frames.append(recorded.snapshot())
    timeline = write_timeline(recorded, frames, metadata=PatternMetadata("Three frames"))
    script(
        "read-files",
        [
            {"op": "set_rect", "x": 0, "y": 0, "mode": "copy", "cells": clock_rows},
            {"op": "snapshot", "name": "start"},
            {"op": "step", "n": "100"},
            {"op": "read", "input": "clock.rle", "name": "clock-file", "frames": []},
            {"op": "measure", "names": ["start", "clock-file"]},
            {"op": "read", "input": "circuit.mc", "name": "circuit-file", "frames": []},
            {
                "op": "read",
                "input": "timeline.mc.gz",
                "name": "timeline-file",
                "frames": ["frame-0", "frame-1", "frame-2"],
            },
            {"op": "read", "input": "no-rule.rle", "name": "plain-file", "frames": []},
            {"op": "measure", "names": ["timeline-file", "frame-2", "frame-1", "frame-0"]},
            {"op": "read", "input": "two-states.cells", "error": True},
            {"op": "read", "input": "unknown-rule.mc", "error": True},
            {"op": "read", "input": "too-many-states.rle", "error": True},
            {"op": "restore", "name": "circuit-file"},
            {"op": "restore", "name": "frame-1"},
            {"op": "restore", "name": "plain-file"},
            {"op": "restore", "name": "clock-file"},
            {
                "op": "measure",
                "names": ["start", "clock-file", "circuit-file", "frame-0", "frame-1", "frame-2"],
            },
            {"op": "restore", "name": "start"},
        ],
        {
            "clock.rle": b"#N Clock\nx = 6, y = 3, rule = WireWorld\nCBA3C$C4.C$6C!\n",
            "circuit.mc": circuit_universe.to_macrocell(
                PatternMetadata("Two clocks and a diode", None, ("One passes; one doesn't.",))
            ).encode(),
            "timeline.mc.gz": gzip.compress(timeline.encode(), mtime=0),
            "no-rule.rle": b"x = 3, y = 1\no2bo!\n",
            "two-states.cells": b"!Name: Blinker\nOOO\n",
            "unknown-rule.mc": b"[M2]\n#R Brain\n1 0 1 0 0\n",
            "too-many-states.rle": b"x = 2, y = 1, rule = WireWorld\nAD!\n",
        },
    )

    # -- timeline: written from frames, read back -----------------------------------------------
    def timeline_case(name: str, data: bytes, gens: list[int], metadata: PatternMetadata) -> None:
        d, meta = case(f"timeline-{name}", "timeline")
        (d / "input.rle").write_bytes(data)
        from heaton_life.ca.hashlife.multistate import read_multistate_universe

        u = read_multistate_universe(data).universe
        frames = []
        for gen in gens:
            u.step(gen - u.generation)
            frames.append(u.snapshot())
        text = write_timeline(u, frames, metadata=metadata)
        (d / "timeline.mc").write_text(text, encoding="utf-8", newline="\n")
        back = read_timeline(text)
        states = []
        for i, frame in enumerate(back.frames):
            back.universe.restore(frame)
            states.append(_hashlife_entry(d, back.universe, f"frame-{i}"))
        meta.update(
            {
                "input": "input.rle",
                "generations": [str(g) for g in gens],
                "metadata": notes(metadata),
                "timeline": "timeline.mc",
                "frames": states,
            }
        )
        _gap_save(d, meta)

    timeline_case(
        "circuit",
        circuit_universe.to_rle().encode(),
        [0, 4, 8, 12, 16],
        PatternMetadata("Circuit", "nobody", ("Five frames, four apart.",)),
    )
    timeline_case(
        "one-frame",
        b"#CXRLE Pos=5,5 Gen=9\nx = 3, y = 1, rule = WireWorld\nCBA!\n",
        [9],
        PatternMetadata(),
    )


# -- History rules (spec 0.16.0) ------------------------------------------------------------

HISTORY_SPEC_VERSION = "0.16.0"


def write_history_cases() -> None:
    """History rules (spec/history.md): History rule texts (vectors/rules/history,
    history-two-state), grid runs on every topology (vectors/lifelike-history/), RLE read
    and written, stamps, random fill and Advance Selection in History worlds
    (vectors/patterns/*-history*), a frame (vectors/render/frame-lifelike-history), files
    read into a grid, measured and refused by the two-state universe (vectors/formats/), and
    the unbounded plane through the multi-state universe (vectors/hashlife-multistate/):
    grids run beside it cell for cell inside walls of boundary cells, evolution, files and
    edits. Every case is new."""
    import io

    from PIL import Image

    from heaton_life.ca.hashlife import read_universe
    from heaton_life.ca.hashlife.multistate import MultiStateHashLife, read_multistate_universe
    from heaton_life.init import (
        PatternMetadata,
        fill_random,
        measure_pattern,
        read_pattern,
        rle_decode,
        rle_encode,
        soup,
        stamp,
    )

    def directory(family: str, name: str) -> Path:
        d = VECTOR_ROOT / family / name
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save(d: Path, family: str, meta: dict[str, Any]) -> None:
        full = {"spec_version": HISTORY_SPEC_VERSION, "family": family, "tier": "bit-exact"}
        full.update(meta)
        _gap_save(d, full)

    def gray_png(arr: Any) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(np.asarray(arr).astype(np.uint8), mode="L").save(buf, format="PNG")
        return buf.getvalue()

    def picture(d: Path, file: str, arr: Any) -> dict[str, Any]:
        (d / file).write_bytes(gray_png(arr))
        return {"file": file, "shape": list(np.asarray(arr).shape)}

    def notes(m: PatternMetadata) -> dict[str, Any]:
        return {"name": m.name, "author": m.author, "comments": list(m.comments)}

    def framed(width: int, height: int, seed: int) -> NDArray[np.uint8]:
        """A soup inside a wall of boundary cells (6): nothing gets out, so a dead-edged grid
        and the plane hold the same cells forever (spec/history.md "Evolution")."""
        grid = np.full((height, width), 6, np.uint8)
        grid[1:-1, 1:-1] = soup((width - 2, height - 2), density=0.4, seed=seed)
        return grid

    def marked(width: int, height: int, seed: int) -> NDArray[np.uint8]:
        """A soup with every state in it: marked on and off cells, start-on cells, an
        envelope patch, and a short wall of boundary cells."""
        grid = soup((width, height), density=0.4, seed=seed)
        grid[2:5, 3:7] = np.where(grid[2:5, 3:7] == 1, 3, 4)
        grid[height // 2, width // 2 - 3 : width // 2 + 3] = 5
        grid[height - 6 : height - 3, 2:5] = 2
        grid[height // 3, width - 9 : width - 2] = 6
        return grid

    # -- rules: History rule texts, with variants and without ---------------------------
    def table_hex(table: bytes) -> str:  # spec/rules.md "Vector encoding"
        return int("".join(map(str, table)), 2).to_bytes(64, "big").hex()

    def rules(name: str, valid: list[str], invalid: list[str], variants: bool) -> None:
        cases: list[dict[str, Any]] = []
        for text in valid:
            rule = compile_rule(text, presets=False, variants=variants)
            entry: dict[str, Any] = {
                "input": text,
                "canonical": rule.canonical,
                "neighborhood": rule.neighborhood,
                "table": table_hex(rule.table),
            }
            if variants:
                entry["states"] = rule.states
                entry["base"] = rule.base.canonical
            cases.append(entry)
        for text in invalid:
            found, reason = try_compile_rule(text, presets=False, variants=variants)
            assert found is None and reason is not None, text
            cases.append({"input": text, "error": True, "reason": reason})
        meta: dict[str, Any] = {"cases": cases}
        if variants:
            meta["variants"] = True
        save(directory("rules", name), "rules", meta)

    life_map = "MAP" + "".join(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"[
            int("".join(map(str, [*compile_rule("B3/S23").table, 0, 0, 0, 0][i : i + 6])), 2)
        ]
        for i in range(0, 516, 6)
    )
    rules(
        "history",
        [
            "B3/S23History",
            "b3/s23history",
            "LifeHistory",
            " LIFEHISTORY\t",
            "B36/S23History",
            "B2-a/S12History",
            "b3/s2-i34qHISTORY",
            "B2/S34HHistory",
            "b2/s34hhistory",
            "B2/S013VHistory",
            "B0/S8History",
            life_map + "History",
            life_map + "==history",
            "MAPFgFoF2gXgH5oF4B+AH4A6AHistory",
            "MAPHmkphg==History",
            "B3/S23",
            "MAP" + "A" * 79 + "History",
        ],
        [
            "B3/S23Histor",
            "B3/S23 History",
            "B3/S23HistoryHistory",
            "B3/S23HistoryH",
            "B9/S23History",
            "B1kn/SHistory",
            "B3/S23HHistoryx",
            "LifeHistoryX",
            "Life History",
            "History",
            "MAP" + "A" * 80 + "History",
        ],
        True,
    )
    rules(
        "history-two-state",
        ["B3/S23", "MAP" + "A" * 79 + "History"],
        [
            "B3/S23History",
            "LifeHistory",
            "b2/s34hhistory",
            life_map + "History",
            "B3/S23Histor",
            "B9/S23History",
        ],
        False,
    )

    # -- grids: History runs on every topology ------------------------------------------
    def run(name: str, rule: str, size: tuple[int, int], steps: list[int], **kw: Any) -> None:
        sim = LifeLike(rule, size=size, **kw)
        assert sim.rule.variant == "History", name
        write_case("lifelike-history", name, sim, steps, spec_version=HISTORY_SPEC_VERSION)

    run("life-soup-48x40-torus", "B3/S23History", (48, 40), [0, 1, 10, 100], seed=41)
    run(
        "life-marks-40x32-dead",
        "B3/S23History",
        (40, 32),
        [0, 1, 2, 10, 60],
        init=marked(40, 32, 42),
        boundary="dead",
    )
    run(
        "life-walls-30x24-dead",
        "B3/S23History",
        (30, 24),
        [0, 1, 5, 50, 200],
        init=framed(30, 24, 43),
        boundary="dead",
    )
    run(
        "highlife-marks-40x32-klein-x-shift",
        "B36/S23History",
        (40, 32),
        [0, 1, 20, 100],
        init=marked(40, 32, 44),
        boundary="klein",
        shift=2,
        axis="x",
    )
    run(
        "hexagonal-marks-32-sphere",
        "B2/S34HHistory",
        (32, 32),
        [0, 1, 10, 50],
        init=marked(32, 32, 45),
        boundary="sphere",
    )
    run(
        "vonneumann-soup-36x28-cross",
        "B2/S013VHistory",
        (36, 28),
        [0, 1, 10, 50],
        seed=46,
        boundary="cross",
    )
    run(
        "isotropic-marks-40x30-torus-shift-y",
        "B3/S2-i34qHistory",
        (40, 30),
        [0, 1, 10, 100],
        init=marked(40, 30, 47),
        boundary="torus",
        shift=3,
        axis="y",
    )
    run("map-soup-32-torus", life_map + "History", (32, 32), [0, 1, 25], seed=48)
    run(
        "b0-anti-life-24-torus",
        "B0123478/S01234678History",
        (24, 24),
        [0, 1, 2, 10],
        init=marked(24, 24, 49),
    )

    # -- patterns: RLE, stamps, random fill and Advance Selection in History worlds ------
    def rle_case(name: str, text: str) -> None:
        d = directory("patterns", name)
        (d / "input.rle").write_text(text, encoding="utf-8", newline="\n")
        grid, rule = rle_decode(text)
        canonical = rle_encode(grid, rule if rule is not None else "B3/S23")
        (d / "canonical.rle").write_text(canonical, encoding="utf-8", newline="\n")
        meta = {
            "kind": "rle",
            "input": "input.rle",
            "rule": rule,
            "grid": picture(d, "grid.png", grid),
            "canonical": "canonical.rle",
        }
        save(d, "patterns", meta)

    rle_case(
        "rle-history-lifehistory",
        "#N Every state\nx = 8, y = 3, rule = LifeHistory\n.ABA$CDEF.2A$2BF!\n",
    )
    rle_case(
        "rle-history-bounded-cxrle",
        "#CXRLE Pos=-2,-1 Gen=9\nx = 4, y = 2, rule = b36/s23history:T12,8\nFFAB$.CDE!\n",
    )
    rle_case("rle-history-two-state-letters", "x = 3, y = 2, rule = B3/S23History\nbo$obo!\n")
    rle_case("rle-history-uppercase-b-is-envelope", "x = 3, y = 1, rule = LifeHistory\nBAB!\n")

    def stamp_case(name: str, grid: Any, pattern: Any, x: int, y: int, mode: str) -> None:
        d = directory("patterns", name)
        target = np.asarray(grid, dtype=np.uint8).copy()
        meta: dict[str, Any] = {
            "kind": "stamp",
            "grid": picture(d, "grid.png", grid),
            "pattern": picture(d, "pattern.png", pattern),
            "x": x,
            "y": y,
            "torus": True,
            "mode": mode,
        }
        try:
            stamp(target, np.asarray(pattern, dtype=np.uint8), x, y, torus=True, mode=mode)  # type: ignore[arg-type]
        except ValueError:
            meta["error"] = True
        else:
            meta["expected"] = picture(d, "expected.png", target)
        save(d, "patterns", meta)

    history_grid = marked(10, 8, 50)
    history_part = np.array([[0, 6, 3], [5, 0, 2]], np.uint8)
    stamp_case("stamp-history-or", history_grid, history_part, 8, 6, "or")
    stamp_case("stamp-history-xor-error", history_grid, history_part, 1, 1, "xor")

    d = directory("patterns", "fill-random-history")
    region = (2, 1, 9, 6)
    filled = history_grid.copy()
    fill_random(filled, *region, density=0.5, seed=51)
    save(
        d,
        "patterns",
        {
            "kind": "fill-random",
            "grid": picture(d, "grid.png", history_grid),
            "region": list(region),
            "density": 0.5,
            "seed": 51,
            "expected": picture(d, "expected.png", filled),
        },
    )

    def advance_case(
        name: str, world: dict[str, Any], grid: Any, box: Any, n: int, out: bool
    ) -> None:
        d = directory("patterns", name)
        size = (grid.shape[1], grid.shape[0])
        w = LifeLike(world["rule"], size=size, init=grid, boundary=world["boundary"])
        (w.advance_outside if out else w.advance_selection)(*box, n)
        meta = {
            "kind": "advance",
            "world": world,
            "grid": picture(d, "grid.png", grid),
            "region": list(box),
            "n": n,
            "outside": out,
            "expected": picture(d, "expected.png", w.state),
        }
        save(d, "patterns", meta)

    history_torus = {"family": "lifelike", "rule": "B3/S23History", "boundary": "torus"}
    advance_case(
        "advance-selection-life-history", history_torus, marked(16, 12, 52), (3, 2, 11, 9), 6, False
    )
    history_dead = {"family": "lifelike", "rule": "B36/S23History", "boundary": "dead"}
    advance_case(
        "advance-outside-life-history-dead", history_dead, marked(16, 12, 53), (4, 4, 9, 8), 5, True
    )

    # -- render: a History grid's frame is its states -------------------------------------
    d = directory("render", "frame-lifelike-history")
    framing = LifeLike("B3/S23History", size=(24, 20), init=marked(24, 20, 54))
    framing.step(7)
    state = np.asarray(framing.state)
    (d / "state.png").write_bytes(CODECS["lifelike-history"].encode(state))
    (d / "frame.png").write_bytes(gray_png(framing.frame()))
    assert np.array_equal(framing.frame(), state)
    _gap_save(
        d,
        {
            "spec_version": HISTORY_SPEC_VERSION,
            "family": "render",
            "tier": "bit-exact",
            "kind": "frame",
            "sim_family": "lifelike-history",
            "params": {"boundary": "torus", "height": 20, "rule": "B3/S23History", "width": 24},
            "input": {"file": "state.png"},
            "output": {"file": "frame.png", "shape": list(state.shape)},
        },
    )

    # -- formats: read into a grid, measured, refused by the two-state universe ----------
    def read_case(name: str, data: bytes, ext: str) -> None:
        d = directory("formats", f"read-{name}")
        (d / f"input.{ext}").write_bytes(data)
        f = read_pattern(data)
        topology = None if f.bounded_grid is None else f.bounded_grid.topology
        canonical = rle_encode(f.cells, f.rule or "B3/S23", metadata=f.metadata, topology=topology)
        (d / "canonical.rle").write_text(canonical, encoding="utf-8", newline="\n")
        meta: dict[str, Any] = {
            "kind": "read",
            "input": f"input.{ext}",
            "trim": False,
            "limit": "default",
            "format": f.format,
            "x": _signed_text(f.x),
            "y": _signed_text(f.y),
            "rule": f.rule,
            "generation": decimal_text.digits_of(f.generation),
            "metadata": notes(f.metadata),
            "grid": picture(d, "grid.png", f.cells),
            "canonical": "canonical.rle",
        }
        if f.bounded_grid is not None:
            meta["bounded_grid"] = f.bounded_grid.suffix
        save(d, "formats", meta)

    def measure_case(name: str, data: bytes, ext: str) -> None:
        d = directory("formats", f"measure-{name}")
        (d / f"input.{ext}").write_bytes(data)
        e = measure_pattern(data)
        meta: dict[str, Any] = {
            "kind": "measure",
            "input": f"input.{ext}",
            "format": e.format,
            "width": decimal_text.digits_of(e.width),
            "height": decimal_text.digits_of(e.height),
            "x": _signed_text(e.x),
            "y": _signed_text(e.y),
            "rule": e.rule,
            "generation": decimal_text.digits_of(e.generation),
            "metadata": notes(e.metadata),
            "two_state": e.two_state,
        }
        if e.bounded_grid is not None:
            meta["bounded_grid"] = e.bounded_grid.suffix
        save(d, "formats", meta)

    def refused_case(name: str, data: bytes, ext: str) -> None:
        d = directory("formats", f"universe-error-{name}")
        (d / f"input.{ext}").write_bytes(data)
        try:
            read_universe(data)
        except ValueError:
            pass
        else:
            raise AssertionError(name)
        save(d, "formats", {"kind": "universe", "input": f"input.{ext}", "error": True})

    history_rle = (
        b"#N A marked blinker\n#CXRLE Pos=5,-2 Gen=3\nx = 5, y = 3, rule = LifeHistory\n"
        b"2.B$CEC.D$2.F!\n"
    )
    read_case("rle-history", history_rle, "rle")
    read_case(
        "rle-history-bounded",
        b"x = 3, y = 2, rule = B3/S23History:K8*,6\nFAF$BEB!\n",
        "rle",
    )
    read_case("life105-history-rule", b"#Life 1.05\n#R B3/S23History\n#P -1 0\n.*\n**\n", "lif")
    measure_case("rle-history", history_rle, "rle")
    refused_case("history-rle", history_rle, "rle")
    refused_case("history-life105", b"#Life 1.05\n#R B3/S23History\n#P 0 0\n**\n", "lif")
    refused_case("history-macrocell", b"[M2] (example 1.0)\n#R LifeHistory\n1 0 1 2 3\n", "mc")

    # -- the unbounded plane: the multi-state universe -----------------------------------
    multi = {"spec_version": HISTORY_SPEC_VERSION, "family": "hashlife-multistate"}
    multi["tier"] = "bit-exact"

    def multi_case(name: str, kind: str) -> tuple[Path, dict[str, Any]]:
        return directory("hashlife-multistate", name), {**multi, "kind": kind}

    def grid_case(
        name: str, rule: str, grid: NDArray[np.uint8], origin: tuple[int, int], gens: list[int]
    ) -> None:
        d, meta = multi_case(f"grid-{name}", "grid")
        (d / "grid.png").write_bytes(gray_png(grid))  # the states themselves
        height, width = grid.shape
        x, y = origin
        u = MultiStateHashLife(rule)
        u.set_rect(x, y, grid)
        w = LifeLike(rule, size=(width, height), init=grid, boundary="dead")
        checkpoints = []
        for gen in gens:
            u.step(gen - u.generation)
            w.step(gen - w.generation)
            assert np.array_equal(u.get_rect(x, y, x + width - 1, y + height - 1), w.state)
            assert u.population == int(np.count_nonzero(w.state))
            entry = _hashlife_entry(d, u, f"state-{gen}")
            (d / f"cells-{gen}.png").write_bytes(gray_png(w.state))
            entry["cells"] = f"cells-{gen}.png"
            checkpoints.append(entry)
        meta.update(
            {
                "rule": rule,
                "grid": "grid.png",
                "origin": [_signed_text(x), _signed_text(y)],
                "checkpoints": checkpoints,
            }
        )
        _gap_save(d, meta)

    walled = framed(34, 28, 55)
    walled[8, 6], walled[14, 20], walled[20, 9] = 3, 4, 5
    grid_case("history-wall", "B3/S23History", walled, (-9, 4), [0, 1, 2, 10, 100, 1000])
    grid_case(
        "history-hexagonal-wall", "B2/S34HHistory", framed(30, 26, 56), (3, -40), [0, 1, 7, 64, 300]
    )
    grid_case(
        "history-vonneumann-wall", "B2/S013VHistory", framed(26, 30, 57), (0, 0), [0, 1, 7, 64, 300]
    )
    inner = framed(40, 32, 58)
    inner[10:22, 20] = 6  # a wall across the middle, as stamp collections use one
    inner[5:8, 5:8] = np.where(inner[5:8, 5:8] == 1, 3, 4)
    grid_case(
        "history-marks-far",
        "B36/S23History",
        inner,
        (999_999_950, -1_000_000_000),
        [0, 1, 3, 30, 333],
    )

    def evolve_case(name: str, file_name: str, data: bytes, gens: list[int]) -> None:
        d, meta = multi_case(f"evolve-{name}", "evolve")
        (d / file_name).write_bytes(data)
        u = read_multistate_universe(data).universe
        checkpoints = []
        for gen in gens:
            u.step(gen - u.generation)
            checkpoints.append(_hashlife_entry(d, u, f"state-{len(checkpoints)}"))
        meta.update({"input": file_name, "checkpoints": checkpoints})
        _gap_save(d, meta)

    evolve_case(
        "history-glider-trail",
        "input.rle",
        b"#C A glider leaves its envelope behind it.\nx = 3, y = 3, rule = LifeHistory\n"
        b".A$2.A$3A!\n",
        [0, 4, 100, 2**40, 2**64 + 1],
    )
    soup_history = MultiStateHashLife("B3/S23History")
    soup_history.fill_random(-16, -12, 15, 11, density=0.37, seed=59)
    soup_history.set_generation(10)
    evolve_case(
        "history-soup-from-macrocell",
        "input.mc",
        soup_history.to_macrocell().replace("#R B3/S23History", "#R lifehistory").encode(),
        [10, 11, 50, 1000, 2**30],
    )

    def file_case(kind: str, name: str, text: str, error: bool = False) -> None:
        d, meta = multi_case(f"{kind}-{name}", kind)
        ext = "mc" if kind == "macrocell" else "rle"
        (d / f"input.{ext}").write_text(text, encoding="utf-8", newline="\n")
        meta["input"] = f"input.{ext}"
        reader = (
            MultiStateHashLife.from_macrocell
            if kind == "macrocell"
            else MultiStateHashLife.from_rle
        )
        try:
            u = reader(text)
        except ValueError:
            assert error, name
            meta["error"] = True
            _gap_save(d, meta)
            return
        assert not error, name
        meta.update(_hashlife_entry(d, u, "canonical"))
        (d / "canonical.rle").write_text(u.to_rle(), encoding="utf-8", newline="\n")
        meta["rle"] = "canonical.rle"
        _gap_save(d, meta)

    file_case(
        "macrocell",
        "history",
        "[M2] (example 1.0)\n#R LifeHistory\n#G 7\n1 1 2 3 0\n1 4 5 6 1\n2 1 0 2 1\n",
    )
    file_case("macrocell", "history-hexagonal", "[M2]\n#R b2/s34hhistory\n1 6 6 6 6\n2 1 0 0 1\n")
    file_case("macrocell", "error-history-b0", "[M2]\n#R B0/S8History\n1 1 0 0 0\n", True)
    file_case("macrocell", "error-history-state-7", "[M2]\n#R LifeHistory\n1 7 0 0 0\n", True)
    file_case(
        "rle",
        "history",
        "#CXRLE Pos=-4,9 Gen=12\nx = 8, y = 3, rule = LifeHistory\n.ABA$CDEF.2A$2BF!\n",
    )
    file_case("rle", "history-two-state-letters", "x = 3, y = 1, rule = B36/S23History\nobo!\n")
    file_case("rle", "error-history-state-7", "x = 1, y = 1, rule = LifeHistory\nG!\n", True)

    def apply(u: MultiStateHashLife, op: dict[str, Any]) -> None:
        kind = op["op"]
        box = tuple(op[k] for k in ("x0", "y0", "x1", "y1") if k in op)
        if kind == "set_cell":
            u.set_cell(op["x"], op["y"], op["state"])
        elif kind == "set_rect":
            u.set_rect(
                op["x"],
                op["y"],
                np.array([[int(c, 36) for c in r] for r in op["cells"]], np.uint8),
                op["mode"],
            )
        elif kind == "fill_random":
            u.fill_random(*box, op["density"], op["seed"])
        elif kind == "rotate_rect":
            op["expect"] = list(u.rotate_rect(*box, clockwise=op["clockwise"]))
        elif kind == "advance_selection":
            u.advance_selection(*box, int(op["n"]))
        elif kind == "step":
            u.step(int(op["n"]))
        elif kind == "set_rule":
            u.rule = op["rule"]
        elif kind == "get_rect":
            op["expect"] = [
                "".join("0123456789abcdefghijklmnopqrstuvwxyz"[v] for v in row)
                for row in u.get_rect(*box)
            ]
        else:
            raise AssertionError(kind)

    d, meta = multi_case("edit-history", "edit")
    u = MultiStateHashLife("B3/S23History")
    ops: list[dict[str, Any]] = [
        {"op": "fill_random", "x0": -10, "y0": -8, "x1": 9, "y1": 7, "density": 0.4, "seed": 60},
        {"op": "set_rect", "x": -3, "y": -3, "mode": "or", "cells": ["0660", "3005", "0440"]},
        {"op": "set_cell", "x": 12, "y": 0, "state": 6},
        {"op": "set_cell", "x": 13, "y": 0, "state": 7, "error": True},
        {"op": "step", "n": "9"},
        {"op": "advance_selection", "x0": -5, "y0": -5, "x1": 4, "y1": 4, "n": "6"},
        {"op": "rotate_rect", "x0": -6, "y0": -4, "x1": 7, "y1": 5, "clockwise": True},
        {"op": "set_rule", "rule": "b36/s23history"},
        {"op": "set_rule", "rule": "WireWorld", "error": True},
        {
            "op": "fill_random",
            "x0": 0,
            "y0": 0,
            "x1": 0,
            "y1": 0,
            "density": 2.0,
            "seed": 1,
            "error": True,
        },
        {"op": "step", "n": "40"},
        {"op": "get_rect", "x0": -6, "y0": -6, "x1": 6, "y1": 6},
    ]
    for op in ops:
        before = (u.to_macrocell(), u.generation, u.rule)
        try:
            apply(u, op)
        except ValueError:
            assert op.get("error"), op
            assert (u.to_macrocell(), u.generation, u.rule) == before, op
        else:
            assert not op.get("error"), op
    meta.update({"rule": "B3/S23History", "ops": ops})
    meta.update(_hashlife_entry(d, u, "final"))
    _gap_save(d, meta)


GENERATIONS_SPEC_VERSION = "0.16.0"


def _states_soup(width: int, height: int, states: int, seed: int) -> NDArray[np.uint8]:
    """A grid of states 0..states − 1 from PCG32 stream 0 (test input only)."""
    from heaton_life.core.rng import Pcg32

    draws = Pcg32(seed).fill_u32(width * height) % np.uint32(states)
    return draws.astype(np.uint8).reshape(height, width)


def write_generations_cases() -> None:
    """Generations (spec/generations.md): grid runs under vectors/generations/, rule texts
    under vectors/generations-rules/, RLE's two-letter tags and Generations headers under
    patterns/ and formats/, and Generations rules on the unbounded plane beside their grids
    under hashlife-multistate/."""
    from PIL import Image

    from heaton_life.ca import Generations
    from heaton_life.ca.generations import try_compile_generations_rule
    from heaton_life.ca.hashlife import MultiStateHashLife, Snapshot
    from heaton_life.ca.rulestring import _base64, compile_rule
    from heaton_life.init import PatternMetadata, read_pattern, rle_decode, rle_encode

    version = GENERATIONS_SPEC_VERSION
    life_map = "MAP" + _base64(list(compile_rule("B3/S23").table), "moore")

    # -- grid runs, on every topology --------------------------------------------------------
    def run(name: str, sim: Generations, steps: list[int]) -> None:
        write_case("generations", name, sim, steps, spec_version=version)

    run(
        "brians-brain-48-torus",
        Generations("B2/S/C3", size=(48, 48), density=0.3, seed=1),
        [0, 1, 5, 20, 60],
    )
    run(
        "star-wars-40x32-dead",
        Generations("345/2/4", size=(40, 32), density=0.4, seed=2, boundary="dead"),
        [0, 1, 10, 50],
    )
    run(
        "hexagonal-32-klein-x",
        Generations("B2/S34H/C5", size=(32, 32), density=0.35, seed=3, boundary="klein"),
        [0, 1, 10, 40],
    )
    run(
        "vonneumann-32x24-cross",
        Generations("B1/S1V/C4", size=(32, 24), density=0.2, seed=4, boundary="cross"),
        [0, 1, 10, 40],
    )
    run(
        "isotropic-36-sphere",
        Generations("B2-a/S12/C3", size=(36, 36), density=0.3, seed=5, boundary="sphere"),
        [0, 1, 10, 40],
    )
    run(
        "map-life-32x24-torus-shift-y",
        Generations(f"{life_map}/C4", size=(32, 24), density=0.35, seed=6, shift=3, axis="y"),
        [0, 1, 10, 40],
    )
    run(
        "b0-24-torus",
        Generations("B01/S1/C4", size=(24, 24), density=0.2, seed=7),
        [0, 1, 2, 3, 10],
    )
    run("many-states-40-torus", Generations("B3/S23/C256", size=(40, 40), seed=8), [0, 1, 60, 300])
    run("two-states-32-torus", Generations("B3/S23/C2", size=(32, 32), seed=9), [0, 1, 10, 30])
    run(
        "blob-40-dead",
        Generations("B2/S/C3", size=(40, 40), init="blob", density=0.5, seed=10, boundary="dead"),
        [0, 1, 10],
    )
    run("single-17-torus", Generations("B12/S/C5", size=(17, 17), init="single"), [0, 1, 4, 12])
    mixed = _states_soup(24, 20, 5, 11)
    run(
        "array-dying-24x20-dead",
        Generations("B2/S23/C5", size=(24, 20), init=mixed, boundary="dead"),
        [0, 1, 3, 20],
    )

    # -- rule texts ----------------------------------------------------------------------------
    def table_hex(table: bytes) -> str:
        bits = 0
        for entry in table:
            bits = bits << 1 | entry
        return format(bits, "0128x")

    def rules_case(name: str, texts: list[str], errors: bool) -> None:
        d = VECTOR_ROOT / "generations-rules" / name
        d.mkdir(parents=True, exist_ok=True)
        cases: list[dict[str, Any]] = []
        for text in texts:
            rule, reason = try_compile_generations_rule(text)
            if rule is None:
                assert errors, text
                cases.append({"input": text, "error": True, "reason": reason})
            else:
                assert not errors, text
                cases.append(
                    {
                        "input": text,
                        "canonical": rule.canonical,
                        "states": rule.states,
                        "life": rule.life.canonical,
                        "table": table_hex(rule.life.table),
                    }
                )
        meta = {
            "spec_version": version,
            "family": "generations-rules",
            "tier": "bit-exact",
            "cases": cases,
        }
        _gap_save(d, meta)

    rules_case(
        "canonical",
        [
            "345/2/4",
            "B2/S345/C4",
            "/2/3",
            " b2/s/c3\t",
            "B2/S/C03",
            "23/3/2",
            "3/3/2",
            "//2",
            "54321/33/7",
            "0123/45/9",
            "B2a/S23/C5",
            "B2-a/S12/C3",
            "B2/S34H/C5",
            "B1/S1V/C4",
            "B2/S345 / c4",
            f"{life_map}/C4",
            "B0/S8/C3",
            "B3/S23/C256",
            "B3/S23/C2",
        ],
        False,
    )
    rules_case(
        "reasons",
        [
            "",
            "   ",
            "B3/S23",
            "B3/S23/",
            "B3/S23/C",
            "B3/S23/C1",
            "B3/S23/C257",
            "B3/S23/C99999999999999999999",
            "B9/S/C3",
            "B2/S7H/C3",
            "B2a/S2V/C3",
            "B2/Sx/C3",
            "life/C3",
            "345/2/1",
            "345/2/C4",
            "B2/S/C 4",
            "B2/S/X3",
            "9/2/3",
            "B2/S/C4/C5",
        ],
        True,
    )

    # -- RLE: two-letter tags for states 25..255, and Generations headers ---------------------
    def gray_png(arr: NDArray[np.uint8]) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(arr.astype(np.uint8), mode="L").save(buf, format="PNG")
        return buf.getvalue()

    def save(family: str, name: str, meta: dict[str, Any]) -> None:
        d = VECTOR_ROOT / family / name
        _gap_save(d, {"spec_version": version, "family": family, "tier": "bit-exact", **meta})

    for name, text in [
        ("rle-two-letter-states", "x = 7, y = 2, rule = B2/S/C256\n.AXpApXqAyO$3C!\n"),
        ("rle-two-letter-states-spaced", "x = 3, y = 1, rule = B2/S/C100\n2p AqB!\n"),
        ("rle-generations-survival-birth-count", "x = 4, y = 2, rule = 345/2/4\nABC$.2A!\n"),
        ("rle-generations-bounded", "x = 3, y = 1, rule = /2/3:T20,10\nAB.A!\n"),
    ]:
        d = VECTOR_ROOT / "patterns" / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "input.rle").write_text(text, encoding="utf-8", newline="\n")
        cells, rule = rle_decode(text)
        (d / "grid.png").write_bytes(gray_png(cells))
        canonical = rle_encode(cells, rule or "B3/S23")
        (d / "canonical.rle").write_text(canonical, encoding="utf-8", newline="\n")
        save(
            "patterns",
            name,
            {
                "kind": "rle",
                "input": "input.rle",
                "rule": rule,
                "grid": {"file": "grid.png", "shape": list(cells.shape)},
                "canonical": "canonical.rle",
            },
        )

    def notes(m: PatternMetadata) -> dict[str, Any]:
        return {"name": m.name, "author": m.author, "comments": list(m.comments)}

    for name, text in [
        (
            "read-generations-survival-birth-count",
            "#N Stars\nx = 4, y = 2, rule = 345/2/4\nABC$.2A!\n",
        ),
        ("read-generations-two-letter-states", "x = 4, y = 1, rule = B2/S/C256\nApAyOX!\n"),
        ("read-bounded-generations", "x = 3, y = 2, rule = B2/S345/C4:T20,16\nABC$C.A!\n"),
    ]:
        d = VECTOR_ROOT / "formats" / name
        d.mkdir(parents=True, exist_ok=True)
        data = text.encode("utf-8")
        (d / "input.rle").write_bytes(data)
        f = read_pattern(data)
        (d / "grid.png").write_bytes(gray_png(f.cells))
        topology = None if f.bounded_grid is None else f.bounded_grid.topology
        canonical = rle_encode(f.cells, f.rule or "B3/S23", metadata=f.metadata, topology=topology)
        (d / "canonical.rle").write_text(canonical, encoding="utf-8", newline="\n")
        meta: dict[str, Any] = {
            "kind": "read",
            "input": "input.rle",
            "trim": False,
            "limit": "default",
            "format": f.format,
            "x": _signed_text(f.x),
            "y": _signed_text(f.y),
            "rule": f.rule,
            "generation": decimal_text.digits_of(f.generation),
            "metadata": notes(f.metadata),
            "grid": {"file": "grid.png", "shape": list(f.cells.shape)},
            "canonical": "canonical.rle",
        }
        if f.bounded_grid is not None:
            meta["bounded_grid"] = f.bounded_grid.suffix
        save("formats", name, meta)

    # -- the unbounded plane: Generations rules beside their dead-edged grids -------------------
    raw = CODECS["generations"]

    def ms_case(name: str, kind: str) -> tuple[Path, dict[str, Any]]:
        d = VECTOR_ROOT / "hashlife-multistate" / name
        d.mkdir(parents=True, exist_ok=True)
        return d, {
            "spec_version": version,
            "family": "hashlife-multistate",
            "tier": "bit-exact",
            "kind": kind,
        }

    def grid_case(
        name: str, rule: str, grid: NDArray[np.uint8], origin: tuple[int, int], gens: list[int]
    ) -> None:
        d, meta = ms_case(f"grid-generations-{name}", "grid")
        (d / "grid.png").write_bytes(raw.encode(grid))
        height, width = grid.shape
        x, y = origin
        u = MultiStateHashLife(rule)
        u.set_rect(x, y, grid)
        g = Generations(rule, size=(width, height), init=grid, boundary="dead")
        checkpoints = []
        for gen in gens:
            u.step(gen - u.generation)
            g.step(gen - g.generation)
            assert np.array_equal(u.get_rect(x, y, x + width - 1, y + height - 1), g.state), name
            assert u.population == int(np.count_nonzero(g.state)), name  # nothing grew outside
            entry = _hashlife_entry(d, u, f"state-{gen}")
            (d / f"cells-{gen}.png").write_bytes(raw.encode(g.state))
            entry["cells"] = f"cells-{gen}.png"
            checkpoints.append(entry)
        meta.update(
            {
                "rule": u.rule,
                "grid": "grid.png",
                "origin": [_signed_text(x), _signed_text(y)],
                "checkpoints": checkpoints,
            }
        )
        _gap_save(d, meta)

    def centered(rule_states: int, side: int, inner: int, seed: int) -> NDArray[np.uint8]:
        grid = np.zeros((side, side), np.uint8)
        lo = (side - inner) // 2
        grid[lo : lo + inner, lo : lo + inner] = _states_soup(inner, inner, rule_states, seed)
        return grid

    grid_case("star-wars", "B2/S345/C4", centered(4, 72, 20, 21), (-36, 5), [0, 1, 5, 12, 25])
    grid_case("brians-brain", "/2/3", centered(3, 64, 16, 22), (40, -100), [0, 1, 4, 10, 23])
    grid_case("256-states", "B3/S23/C256", centered(2, 80, 24, 23), (-1000, -1000), [0, 1, 7, 27])
    grid_case("hexagonal", "B2/S34H/C5", centered(5, 64, 18, 24), (0, 0), [0, 1, 6, 22])

    def file_case(kind: str, name: str, text: str, error: bool = False) -> None:
        d, meta = ms_case(f"{kind}-{name}", kind)
        ext = "mc" if kind == "macrocell" else "rle"
        (d / f"input.{ext}").write_text(text, encoding="utf-8", newline="\n")
        meta["input"] = f"input.{ext}"
        reader = (
            MultiStateHashLife.from_macrocell
            if kind == "macrocell"
            else MultiStateHashLife.from_rle
        )
        try:
            u = reader(text)
        except ValueError:
            assert error, name
            meta["error"] = True
            _gap_save(d, meta)
            return
        assert not error, name
        meta.update(_hashlife_entry(d, u, "canonical"))
        try:
            rle = u.to_rle()
        except ValueError:
            meta["rle_error"] = True
        else:
            (d / "canonical.rle").write_text(rle, encoding="utf-8", newline="\n")
            meta["rle"] = "canonical.rle"
        _gap_save(d, meta)

    file_case(
        "macrocell",
        "generations-high-states",
        "[M2]\n#R B3/S23/C256\n1 200 0 255 1\n1 0 25 49 0\n2 1 2 0 1\n",
    )
    file_case("macrocell", "generations-survival-birth-count", "[M2]\n#R 345/2/4\n1 1 2 3 0\n")
    file_case("macrocell", "error-generations-b0", "[M2]\n#R B0/S/C3\n1 0 1 0 0\n", True)
    file_case("macrocell", "error-generations-state-past", "[M2]\n#R B2/S/C3\n1 0 3 0 0\n", True)
    file_case(
        "rle",
        "generations-two-letter-tags",
        "#CXRLE Pos=-3,4 Gen=6\nx = 5, y = 2, rule = B2/S/C256\nApAyO$2.qB!\n",
    )
    file_case("rle", "generations-survival-birth-count", "x = 4, y = 2, rule = 345/2/4\nABC$.2A!\n")
    file_case("rle", "error-bounded", "x = 3, y = 1, rule = WireWorld:T30,20\nCBA!\n", True)

    # A far-away Star Wars soup, stepped: the rule given in survival/birth/count order.
    far = MultiStateHashLife("B2/S345/C4")
    far.set_rect(0, 1, _states_soup(12, 12, 4, 25))
    lines = [line for line in far.to_macrocell().splitlines() if line[0].isdigit()]
    top = int(lines[-1].split()[0])
    lines += [f"{k} 0 0 0 {len(lines) + k - top - 1}" for k in range(top + 1, 81)]
    d, meta = ms_case("evolve-generations-far-away", "evolve")
    text = "[M2]\n#R 345/2/4\n" + "\n".join(lines) + "\n"
    (d / "input.mc").write_text(text, encoding="utf-8", newline="\n")
    from heaton_life.ca.hashlife.multistate import read_multistate_universe

    u = read_multistate_universe(text).universe
    checkpoints = []
    for gen in [0, 1, 10, 30, 100]:
        u.step(gen - u.generation)
        checkpoints.append(_hashlife_entry(d, u, f"state-{len(checkpoints)}"))
    meta.update({"input": "input.mc", "checkpoints": checkpoints})
    _gap_save(d, meta)

    # Rule changes between families: a rule of fewer states is refused while a state it lacks
    # is present, in the universe and in a snapshot being restored.
    def run_script(name: str, kind: str, ops: list[dict[str, Any]]) -> None:
        d, meta = ms_case(name, kind)
        u = MultiStateHashLife("WireWorld")
        named: dict[str, Snapshot] = {}
        for index, op in enumerate(ops):
            before = (u.to_macrocell(), u.generation, u.rule)
            try:
                if op["op"] == "set_rect":
                    cells = np.array([[int(c, 36) for c in row] for row in op["cells"]], np.uint8)
                    u.set_rect(op["x"], op["y"], cells, op["mode"])
                elif op["op"] == "set_rule":
                    u.rule = op["rule"]
                elif op["op"] == "clear_rect":
                    u.clear_rect(op["x0"], op["y0"], op["x1"], op["y1"])
                elif op["op"] == "step":
                    u.step(int(op["n"]))
                elif op["op"] == "snapshot":
                    named[op["name"]] = u.snapshot()
                elif op["op"] == "restore":
                    u.restore(named[op["name"]])
                    op["expect"] = _hashlife_entry(d, u, f"restore-{index}")
                else:
                    raise AssertionError(op)
            except ValueError:
                assert op.get("error"), op
                assert (u.to_macrocell(), u.generation, u.rule) == before, op
            else:
                assert not op.get("error"), op
        meta.update({"rule": "WireWorld", "ops": ops})
        meta.update(_hashlife_entry(d, u, "final"))
        _gap_save(d, meta)

    run_script(
        "edit-generations-rule-changes",
        "edit",
        [
            {"op": "set_rect", "x": 0, "y": 0, "mode": "copy", "cells": ["3301", "0230", "1003"]},
            {"op": "set_rule", "rule": "B2/S/C3", "error": True},
            {"op": "clear_rect", "x0": 0, "y0": 0, "x1": 1, "y1": 0},
            {"op": "clear_rect", "x0": 3, "y0": 2, "x1": 3, "y1": 2},
            {"op": "set_rule", "rule": "B2/S/C3", "error": True},
            {"op": "clear_rect", "x0": 2, "y0": 1, "x1": 2, "y1": 1},
            {"op": "set_rule", "rule": "/2/3"},
            {"op": "step", "n": "5"},
            {"op": "set_rule", "rule": "B2/S345/C9"},
            {"op": "step", "n": "40"},
            {"op": "set_rect", "x": 10, "y": 10, "mode": "copy", "cells": ["1117", "0100"]},
            {"op": "set_rule", "rule": "WireWorld", "error": True},
            {"op": "step", "n": "1"},
        ],
    )
    run_script(
        "snapshots-generations-rule-changes",
        "snapshots",
        [
            {"op": "set_rule", "rule": "B2/S345/C6"},
            {"op": "set_rect", "x": -2, "y": -2, "mode": "copy", "cells": ["145", "203", "011"]},
            {"op": "snapshot", "name": "five"},
            {"op": "clear_rect", "x0": -2, "y0": -2, "x1": 0, "y1": 0},
            {"op": "set_rect", "x": 4, "y": 4, "mode": "copy", "cells": ["12", "21"]},
            {"op": "set_rule", "rule": "B2/S/C3"},
            {"op": "restore", "name": "five", "error": True},
            {"op": "set_rule", "rule": "345/2/6"},
            {"op": "restore", "name": "five"},
            {"op": "step", "n": "7"},
        ],
    )


LTL_SPEC_VERSION = "0.16.0"


def write_ltl_cases() -> None:
    """Larger than Life (spec/ltl.md): grid runs on every neighborhood and topology under
    vectors/ltl/; rule texts (canonical forms and the reasons for refusals) and the
    neighborhoods' half-widths under vectors/ltl-rules/; Advance Selection / Outside on LtL
    worlds under vectors/patterns/; LtL files read, and refused by the universe, under
    vectors/formats/. Every case is new; nothing existing changes."""
    import io

    from PIL import Image

    from heaton_life.ca import LargerThanLife
    from heaton_life.ca.hashlife import read_universe
    from heaton_life.ca.ltl import half_widths, try_parse_ltl_rule
    from heaton_life.init import PatternMetadata, read_pattern, rle_encode, soup

    def save(family: str, name: str, meta: dict[str, Any]) -> Path:
        d = VECTOR_ROOT / family / name
        d.mkdir(parents=True, exist_ok=True)
        full = {"spec_version": LTL_SPEC_VERSION, "family": family, "tier": "bit-exact"}
        full.update(meta)
        (d / "params.json").write_text(
            json.dumps(full, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(f"wrote {d.relative_to(REPO_ROOT)}")
        return d

    def case_dir(family: str, name: str) -> Path:
        d = VECTOR_ROOT / family / name
        d.mkdir(parents=True, exist_ok=True)
        return d

    def gray_png(arr: Any) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(np.asarray(arr).astype(np.uint8), mode="L").save(buf, format="PNG")
        return buf.getvalue()

    # -- grid runs: every neighborhood, two and more states, every topology -----------------
    runs: list[tuple[str, str, tuple[int, int], dict[str, Any], float, int, list[int]]] = [
        (
            "bosco-128-torus",
            "R5,C0,M1,S34..58,B34..45,NM",
            (128, 128),
            {},
            0.5,
            1,
            [0, 1, 10, 50, 100],
        ),
        (
            "majority-96-dead",
            "R4,C0,M1,S41..81,B41..81,NM",
            (96, 96),
            {"boundary": "dead"},
            0.5,
            2,
            [0, 1, 10, 40],
        ),
        ("diamond-80-torus", "R2,C0,M1,S4..7,B4..5,NN", (80, 80), {}, 0.4, 3, [0, 1, 10, 100]),
        (
            "circle-80x72-klein-x-shift",
            "R4,C0,M1,S20..35,B18..25,NC",
            (80, 72),
            {"boundary": "klein", "shift": 1},
            0.4,
            4,
            [0, 1, 10, 100],
        ),
        (
            "generations-64-cross",
            "R2,C5,M0,S3..8,B4..6,NM",
            (64, 64),
            {"boundary": "cross"},
            0.4,
            5,
            [0, 1, 10, 100],
        ),
        (
            "waffle-100-torus-shift-y",
            "R7,C0,M1,S100..200,B75..170,NM",
            (100, 100),
            {"shift": -9, "axis": "y"},
            0.5,
            6,
            [0, 1, 10, 50],
        ),
        (
            "globe-128-torus",
            "R8,C0,M0,S163..223,B74..252,NM",
            (128, 128),
            {},
            0.5,
            7,
            [0, 1, 10, 50],
        ),
        (
            "range10-128-torus",
            "R10,C0,M1,S123..212,B123..170,NM",
            (128, 128),
            {},
            0.45,
            11,
            [0, 1, 10, 50],
        ),
        (
            "circle-61-sphere-generations",
            "R3,C3,M1,S9..20,B9..14,NC",
            (61, 61),
            {"boundary": "sphere"},
            0.5,
            8,
            [0, 1, 10, 100],
        ),
    ]
    for name, rule, size, topology, density, seed, steps in runs:
        world = LargerThanLife(rule, size=size, density=density, seed=seed, **topology)
        write_case("ltl", name, world, steps, spec_version=LTL_SPEC_VERSION)

    # -- rule texts: canonical forms, and the reasons for refusals ---------------------------
    rule_cases: list[dict[str, Any]] = []
    for text in [
        "R5,C0,M1,S34..58,B34..45,NM",
        "5,34,45,34,58",
        "r5,c2,m1,s34..58,b34..45",
        "  R005,C00,M1,S034..58,B34..045,nm\t",
        "R1,C3,M0,S2..3,B3..3,NC",
        "R4,C0,M1,S41..81,B41..81",
        "R2,C5,M0,S3..8,B4..6,NN",
        "R500,C256,M0,S0..1002001,B0..0,NN",
        "1,3,3,2,3",
        "",
        "B3/S23",
        "R5,C0,M1,S34..58",
        "R5,C0,M1,S1..2,B1..2,NM,X",
        "Rx,C0,M1,S1..2,B1..2",
        "R5,K0,M1,S1..2,B1..2",
        "R5,C0,M2,S1..2,B1..2",
        "R5,C0,M1,S1-2,B1..2",
        "R5,C0,M1,S1..2,B1",
        "R5,C0,M1,S1..2,B1..2,NX",
        "R5, C0,M1,S1..2,B1..2",
        "5,34,45,34",
        "5,34,45,34,5x",
        "R0,C0,M1,S1..2,B1..2",
        "R501,C0,M1,S1..2,B1..2",
        "R5,C1,M1,S1..2,B1..2",
        "R5,C257,M1,S1..2,B1..2",
        "R5,C0,M1,S1..1002002,B1..2",
        "R5,C0,M1,S9..2,B1..2",
        "R5,C0,M1,S1..2,B09..2",
        "R99999999999,C0,M1,S1..2,B1..2",
        "R٥,C0,M1,S1..2,B1..2",
    ]:
        rule, reason = try_parse_ltl_rule(text)
        if rule is None:
            rule_cases.append({"input": text, "error": True, "reason": reason})
            continue
        rule_cases.append(
            {
                "input": text,
                "canonical": rule.canonical,
                "range": rule.range,
                "states": rule.states,
                "middle": rule.middle,
                "survival": list(rule.survival),
                "birth": list(rule.birth),
                "neighborhood": rule.neighborhood,
                "size": rule.size,
            }
        )
    save("ltl-rules", "rules", {"kind": "rules", "cases": rule_cases})

    hood_cases: list[dict[str, Any]] = []
    for hood in ("moore", "vonneumann", "circular"):
        for radius in [*range(1, 13), 20, 37, 50, 100, 500]:
            widths = half_widths(radius, hood)  # type: ignore[arg-type]
            hood_cases.append(
                {
                    "neighborhood": hood,
                    "range": radius,
                    "half_widths": list(widths),
                    "size": sum(2 * w + 1 for w in widths),
                }
            )
    save("ltl-rules", "neighborhoods", {"kind": "neighborhoods", "cases": hood_cases})

    # -- Advance Selection / Outside on LtL worlds --------------------------------------------
    def advance(
        name: str, desc: dict[str, Any], grid: Any, region: tuple[int, ...], n: int, outside: bool
    ) -> None:
        size = (grid.shape[1], grid.shape[0])
        world = LargerThanLife(
            desc["rule"],
            size=size,
            init=grid,
            boundary=desc["boundary"],
            shift=desc["shift"],
            axis=desc["axis"],
        )
        (world.advance_outside if outside else world.advance_selection)(*region, n)
        assert world.generation == 0
        d = case_dir("patterns", name)
        (d / "grid.png").write_bytes(gray_png(grid))
        (d / "expected.png").write_bytes(gray_png(world.state))
        save(
            "patterns",
            name,
            {
                "kind": "advance",
                "world": desc,
                "grid": {"file": "grid.png", "shape": list(grid.shape)},
                "expected": {"file": "expected.png", "shape": list(world.state.shape)},
                "region": list(region),
                "n": n,
                "outside": outside,
            },
        )

    bosco = {"family": "ltl", "rule": "R5,C0,M1,S34..58,B34..45,NM", "boundary": "torus"}
    bosco |= {"shift": 0, "axis": "x"}
    advance(
        "advance-selection-ltl",
        bosco,
        soup((48, 40), density=0.5, seed=21),
        (6, 4, 33, 27),
        12,
        False,
    )
    decaying = {"family": "ltl", "rule": "R2,C5,M0,S3..8,B4..6,NM", "boundary": "dead"}
    decaying |= {"shift": 0, "axis": "x"}
    mixed = soup((30, 24), density=0.45, seed=22) * np.uint8(1)
    mixed[soup((30, 24), density=0.2, seed=23) == 1] = 3  # some dying cells
    advance("advance-outside-ltl-generations", decaying, mixed, (8, 6, 19, 15), 9, True)

    # -- files: read into a grid, and refused by the universe -------------------------------
    def notes(m: PatternMetadata) -> dict[str, Any]:
        return {"name": m.name, "author": m.author, "comments": list(m.comments)}

    def read(name: str, text: str) -> None:
        d = case_dir("formats", f"read-{name}")
        data = text.encode("utf-8")
        (d / "input.rle").write_bytes(data)
        f = read_pattern(data)
        (d / "grid.png").write_bytes(gray_png(f.cells))
        topology = None if f.bounded_grid is None else f.bounded_grid.topology
        canonical = rle_encode(f.cells, f.rule or "B3/S23", metadata=f.metadata, topology=topology)
        (d / "canonical.rle").write_text(canonical, encoding="utf-8", newline="\n")
        meta: dict[str, Any] = {
            "kind": "read",
            "input": "input.rle",
            "trim": False,
            "limit": "default",
            "format": f.format,
            "x": _signed_text(f.x),
            "y": _signed_text(f.y),
            "rule": f.rule,
            "generation": decimal_text.digits_of(f.generation),
            "metadata": notes(f.metadata),
            "grid": {"file": "grid.png", "shape": list(f.cells.shape)},
            "canonical": "canonical.rle",
        }
        if f.bounded_grid is not None:
            meta["bounded_grid"] = f.bounded_grid.suffix
        save("formats", f"read-{name}", meta)

    def refused(name: str, text: str, ext: str) -> None:
        d = case_dir("formats", f"universe-{name}")
        data = text.encode("utf-8")
        (d / f"input.{ext}").write_bytes(data)
        try:
            read_universe(data)
        except ValueError as error:
            assert "Larger than Life" in str(error), error
            save(
                "formats",
                f"universe-{name}",
                {"kind": "universe", "input": f"input.{ext}", "error": True},
            )
            return
        raise AssertionError(f"universe-{name} was meant to be refused")

    read(
        "ltl-bounded",
        "#N Bosco bug\nx = 12, y = 10, rule = R5,C0,M1,S34..58,B34..45,NM:T40,30\n"
        "3b5o$2b7o$b9o$11o$11o$11o$11o$b9o$2b7o$3b5o!\n",
    )
    read("ltl-generations", "x = 5, y = 3, rule = R2,C5,M0,S3..8,B4..6,NM\n.A2B$CD2.A$5A!\n")
    read("ltl-short-form", "x = 3, y = 3, rule = 5,34,45,34,58\nobo$3o$obo!\n")
    refused("error-ltl", "x = 3, y = 1, rule = R5,C0,M1,S34..58,B34..45,NM\n3o!\n", "rle")
    refused("error-ltl-macrocell", "[M2]\n#R 5,34,45,34,58\n$$$$$$$$.***$\n", "mc")


PALETTE_SPEC_VERSION = "0.16.0"


def write_palette_cases() -> None:
    """State palettes (spec/render.md "State palettes"): each family's default palette with
    its frame values and zoom order, a colormap's palette, the named palettes, the shade;
    and windows of grids sampled by nearest cell, by state and by density ("Sampling a
    window of a grid")."""
    import io

    from PIL import Image

    from heaton_life.ca import Cyclic, Elementary, Generations, HashLife, LifeLike, Wireworld
    from heaton_life.ca.hashlife import MultiStateHashLife
    from heaton_life.render import (
        HISTORY_ZOOM_ORDER,
        colormap_palette,
        default_palette,
        default_zoom_order,
        frame_values,
        generations_palette,
        gradient_palette,
        history_palette,
        multistate_palette,
        sample_window,
        shade_colormap,
    )

    def rgb_png(table: np.ndarray) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(table.reshape(1, 256, 3), mode="RGB").save(buf, format="PNG")
        return buf.getvalue()

    def gray_png(arr: np.ndarray) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(np.ascontiguousarray(arr, dtype=np.uint8), mode="L").save(buf, format="PNG")
        return buf.getvalue()

    def write(name: str, meta: dict[str, Any], files: dict[str, bytes]) -> None:
        case_dir = VECTOR_ROOT / "render" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        for file_name, data in files.items():
            (case_dir / file_name).write_bytes(data)
        full = {"spec_version": PALETTE_SPEC_VERSION, "family": "render", "tier": "bit-exact"}
        full.update(meta)
        (case_dir / "params.json").write_text(
            json.dumps(full, indent=2, sort_keys=True) + "\n", newline="\n"
        )
        print(f"wrote {case_dir.relative_to(REPO_ROOT)}")

    def world_of(description: dict[str, Any]) -> object:
        family = description["family"]
        if family == "lifelike":
            return LifeLike(description["rule"], size=(8, 8))
        if family == "elementary":
            return Elementary(description["rule"], size=(8, 8))
        if family == "cyclic":
            return Cyclic(description["states"], size=(8, 8))
        if family == "wireworld":
            return Wireworld(size=(16, 16))
        if family == "generations":
            return Generations(description["rule"], size=(8, 8))
        if family == "hashlife":
            return HashLife(description["rule"])
        assert family == "hashlife-multistate", family
        return MultiStateHashLife(description["rule"])

    output = {"file": "palette.png", "shape": [256, 3]}

    def world_case(name: str, description: dict[str, Any], cmap: str | None = None) -> None:
        world = world_of(description)
        palette = default_palette(world) if cmap is None else colormap_palette(world, cmap)
        meta: dict[str, Any] = {
            "kind": "palette",
            "world": description,
            "frame_values": list(frame_values(world)),
            "zoom_order": list(default_zoom_order(world)),
            "output": output,
        }
        if cmap is not None:
            meta["cmap"] = cmap
        write(name, meta, {"palette.png": rgb_png(palette)})

    def builder_case(name: str, builder: dict[str, Any]) -> None:
        kind = builder["name"]
        if kind == "history":
            palette = history_palette()
        elif kind == "generations":
            palette = generations_palette(builder["states"])
        elif kind == "multistate":
            palette = multistate_palette(builder["states"])
        else:
            assert kind == "gradient", kind
            palette = gradient_palette(
                builder["states"], builder["first"], builder["last"], builder["background"]
            )
        write(
            name,
            {"kind": "palette", "builder": builder, "output": output},
            {"palette.png": rgb_png(palette)},
        )

    # Each family's default palette, its frame values and its zoom order.
    world_case("palette-lifelike", {"family": "lifelike", "rule": "B3/S23"})
    world_case("palette-lifelike-history", {"family": "lifelike", "rule": "B3/S23History"})
    world_case(
        "palette-lifelike-history-hexagonal", {"family": "lifelike", "rule": "B2/S34HHistory"}
    )
    world_case("palette-elementary", {"family": "elementary", "rule": 30})
    world_case("palette-cyclic-3", {"family": "cyclic", "states": 3})
    world_case("palette-cyclic-14", {"family": "cyclic", "states": 14})
    world_case("palette-wireworld", {"family": "wireworld"})
    world_case("palette-generations-c3", {"family": "generations", "rule": "B2/S/C3"})
    world_case("palette-generations-c4", {"family": "generations", "rule": "B2/S345/C4"})
    world_case("palette-generations-c256", {"family": "generations", "rule": "B3/S23/C256"})
    world_case("palette-hashlife", {"family": "hashlife", "rule": "B3/S23"})
    world_case(
        "palette-multistate-wireworld", {"family": "hashlife-multistate", "rule": "WireWorld"}
    )
    world_case(
        "palette-multistate-history", {"family": "hashlife-multistate", "rule": "B3/S23History"}
    )
    world_case(
        "palette-multistate-generations-c5", {"family": "hashlife-multistate", "rule": "B2/S/C5"}
    )
    # A colormap's palette: the states as the colormap shows the frames.
    world_case("palette-colormap-lifelike-fire", {"family": "lifelike", "rule": "B3/S23"}, "fire")
    world_case(
        "palette-colormap-history-violet", {"family": "lifelike", "rule": "B3/S23History"}, "violet"
    )
    world_case("palette-colormap-cyclic-5-ice", {"family": "cyclic", "states": 5}, "ice")
    world_case(
        "palette-colormap-generations-c6-gray",
        {"family": "generations", "rule": "B2/S345/C6"},
        "gray",
    )
    world_case(
        "palette-colormap-elementary-rainbow", {"family": "elementary", "rule": 90}, "rainbow"
    )
    # The palettes made by name.
    builder_case("palette-builder-history", {"name": "history"})
    builder_case("palette-builder-generations-c2", {"name": "generations", "states": 2})
    builder_case("palette-builder-generations-c17", {"name": "generations", "states": 17})
    builder_case("palette-builder-multistate-2", {"name": "multistate", "states": 2})
    builder_case("palette-builder-multistate-8", {"name": "multistate", "states": 8})
    builder_case("palette-builder-multistate-256", {"name": "multistate", "states": 256})
    builder_case(
        "palette-builder-gradient-6",
        {
            "name": "gradient",
            "states": 6,
            "first": [255, 0, 0],
            "last": [0, 0, 255],
            "background": [0, 0, 0],
        },
    )
    # Two steps: the middle state lands exactly halfway (0.5 and 1.5, half to even).
    builder_case(
        "palette-builder-gradient-ties",
        {
            "name": "gradient",
            "states": 4,
            "first": [0, 0, 3],
            "last": [1, 3, 0],
            "background": [9, 8, 7],
        },
    )
    builder_case(
        "palette-builder-gradient-2",
        {
            "name": "gradient",
            "states": 2,
            "first": [12, 34, 56],
            "last": [200, 100, 0],
            "background": [1, 2, 3],
        },
    )
    builder_case(
        "palette-builder-gradient-256",
        {
            "name": "gradient",
            "states": 256,
            "first": [255, 255, 220],
            "last": [0, 40, 110],
            "background": [8, 4, 16],
        },
    )

    # The shade between two colors.
    for name, background, color in (
        ("palette-shade-phosphor", (6, 10, 6), (170, 255, 190)),
        ("palette-shade-history", (0, 0, 0), (0, 255, 0)),
        ("palette-shade-falling", (255, 255, 220), (0, 40, 110)),
        ("palette-shade-flat", (77, 77, 77), (77, 77, 77)),
    ):
        write(
            name,
            {
                "kind": "palette-shade",
                "background": list(background),
                "color": list(color),
                "output": {"file": "lut.png", "shape": [256, 3]},
            },
            {"lut.png": rgb_png(shade_colormap(background, color))},
        )

    # Windows of grids.
    def window_case(
        name: str,
        cells: np.ndarray,
        window: tuple[int, int, int, int],
        size: tuple[int, int],
        mode: str,
        order: tuple[int, ...] = (),
    ) -> None:
        x0, y0, width, height = window
        out_width, out_height = size
        got = sample_window(
            cells, x0, y0, width, height, out_width, out_height, mode=mode, order=order
        )
        meta = {
            "kind": "window",
            "x0": x0,
            "y0": y0,
            "width": width,
            "height": height,
            "out_width": out_width,
            "out_height": out_height,
            "mode": mode,
            "order": list(order),
            "input": {"file": "cells.png", "shape": list(cells.shape)},
            "output": {"file": "window.png", "shape": [out_height, out_width]},
        }
        write(name, meta, {"cells.png": gray_png(cells), "window.png": gray_png(got)})

    # Lone live cells on a 97 x 61 grid, several of which no pixel center lands on.
    lone = np.zeros((61, 97), dtype=np.uint8)
    for y, x in ((0, 0), (3, 11), (30, 50), (31, 52), (44, 7), (60, 96), (17, 88), (52, 33)):
        lone[y, x] = 1
    window_case("window-lone-cells-state", lone, (0, 0, 97, 61), (13, 7), "state")
    window_case("window-lone-cells-nearest", lone, (0, 0, 97, 61), (13, 7), "nearest")
    window_case("window-lone-cells-density", lone, (0, 0, 97, 61), (13, 7), "density")
    # A two-state frame (0 and 255): any live cell lights its pixel.
    life = LifeLike("B3/S23", size=(150, 120), seed=11, density=0.08)
    life.step(9)
    window_case("window-life-frame-state", life.frame(), (0, 0, 150, 120), (37, 23), "state")
    window_case("window-life-density", life.state, (0, 0, 150, 120), (37, 23), "density")
    window_case("window-life-nearest-offset", life.state, (21, 13, 101, 89), (40, 31), "nearest")
    # History states: the History zoom order keeps live and marked cells over the envelope.
    history = LifeLike("B3/S23History", size=(90, 70), seed=4)
    history.step(25)
    cells = history.state.copy()
    cells[10, 10:13] = 3  # marked on
    cells[40, 60] = 5  # start on
    cells[20:23, 70] = 6  # boundary
    cells[55, 15] = 4  # marked off
    window_case(
        "window-history-order", cells, (0, 0, 90, 70), (17, 13), "state", HISTORY_ZOOM_ORDER
    )
    window_case("window-history-lowest-first", cells, (0, 0, 90, 70), (17, 13), "state")
    # Generations: alive before dying, the younger dying before the older.
    generations = Generations("B2/S345/C6", size=(64, 48), seed=8)
    generations.step(12)
    window_case("window-generations-state", generations.state, (5, 3, 57, 41), (11, 9), "state")
    # Any byte values, a window inside the grid, and an order that lists two of them.
    rng = np.random.default_rng(31)
    mixed = rng.choice(
        np.array([0, 0, 0, 0, 1, 2, 7, 128, 254, 255], dtype=np.uint8), size=(33, 45)
    )
    window_case("window-mixed-order", mixed, (4, 2, 39, 29), (10, 7), "state", (128, 7))
    window_case("window-mixed-one-pixel", mixed, (0, 0, 45, 33), (1, 1), "state", (255,))
    window_case("window-mixed-identity", mixed, (3, 5, 20, 11), (20, 11), "state")


RULETABLE_SPEC_VERSION = "0.16.0"

# Rule files the rule-table vectors run besides the starter set (spec/ruletable.md "Vector
# encoding"); each restates a family the library has, so the suites can check the run.
RULETABLE_TEXTS: dict[str, str] = {
    "Life-Table": """@RULE Life-Table
Conway's Life as a rule table: Moore, permute.
@TABLE
n_states:2
neighborhood:Moore
symmetries:permute
var a={0,1}
var b={a}
var c={a}
var d={a}
var e={a}
var f={a}
var g={a}
var h={a}
0,1,1,1,0,0,0,0,0,1  # birth on three
1,1,1,0,0,0,0,0,0,1  # survival on two
1,1,1,1,0,0,0,0,0,1  # and three
1,a,b,c,d,e,f,g,h,0  # death otherwise
""",
    "WireWorld-Table": """@RULE WireWorld-Table
Wireworld as a rule table: Moore, permute.
@TABLE
n_states:4
neighborhood:Moore
symmetries:permute
var a={0,1,2,3}
var b={a}
var c={a}
var d={a}
var e={a}
var f={a}
var g={a}
var h={a}
var n={0,2,3}
var o={n}
var p={n}
var q={n}
var r={n}
var s={n}
var t={n}
1,a,b,c,d,e,f,g,h,2
2,a,b,c,d,e,f,g,h,3
3,1,n,o,p,q,r,s,t,1
3,1,1,n,o,p,q,r,s,1
@COLORS
0 0 0 0
1 0 128 255
2 255 255 255
3 255 128 0
""",
    "Hex-B2-S34": """@RULE Hex-B2-S34
The hexagonal Life-like rule B2/S34H as a rule table: hexagonal, permute.
@TABLE
n_states:2
neighborhood:hexagonal
symmetries:permute
var a={0,1}
var b={a}
var c={a}
var d={a}
var e={a}
var f={a}
0,1,1,0,0,0,0,1
1,1,1,1,0,0,0,1
1,1,1,1,1,0,0,1
1,a,b,c,d,e,f,0
@ICONS
hexagons
""",
    "Rule30-Rows": """@RULE Rule30-Rows
Wolfram's rule 30 run on every row: oneDimensional, written without commas.
@TABLE
n_states:2
neighborhood:oneDimensional
symmetries:none
# C W E C'
0101
0011
1100
1110
""",
    "Bound-Order": """@RULE Bound-Order
Outputs bound by neighbors under rotate4reflect: where two variants of one transition
match a block with different bindings, the earlier one counts.
@TABLE
n_states:4
neighborhood:vonNeumann
symmetries:rotate4reflect
var a={1,2,3}
var b={1,2,3}
var c={0,1,2,3}
var d={c}
0,a,b,0,0,a
0,a,a,b,c,b
1,a,b,c,d,b
2,a,0,0,0,3
3,c,c,d,d,0
""",
    "Flash": """@RULE Flash
A blank block turns on and every on cell turns off: the all-0 block changes, so this runs
on grids only.
@TABLE
n_states:2
neighborhood:vonNeumann
symmetries:none
var a={0,1}
var b={a}
var c={a}
var d={a}
0,0,0,0,0,1
1,a,b,c,d,0
""",
}


def _rule_summary(rule: Any) -> dict[str, Any]:
    """What a ruletable-files ``compile`` case expects besides the tree (spec/rule-files.md
    "Vector encoding")."""
    from heaton_life.ca.rulefile import Gradient

    colors: list[dict[str, Any]] = []
    for entry in rule.colors:
        if isinstance(entry, Gradient):
            colors.append({"from": list(entry.start), "to": list(entry.end)})
        else:
            colors.append({"state": entry.state, "rgb": list(entry.rgb)})
    icons: dict[str, Any] | None = None
    if rule.icons is not None:
        if rule.icons.style is not None:
            icons = {"style": rule.icons.style}
        else:
            icons = {
                "sets": [
                    {
                        "width": s.width,
                        "colors": [[key, value] for key, value in s.colors],
                        "rows": list(s.rows),
                    }
                    for s in rule.icons.sets
                ]
            }
    return {
        "name": rule.name,
        "states": rule.states,
        "neighbors": rule.neighbors,
        "neighborhood": rule.neighborhood,
        "symmetries": rule.symmetries,
        "source": rule.source,
        "description": rule.description,
        "colors": colors,
        "names": [{"state": n.state, "name": n.name} for n in rule.names],
        "icons": icons,
    }


# Files the compile cases read besides the starter set and RULETABLE_TEXTS: every symmetry
# kind, a tree to make canonical, and every section's data.
_RULE_FILE_CASES: dict[str, str] = {
    "moore-rotate8reflect": """@RULE Moore-Turns
@TABLE
n_states:3
neighborhood:Moore
symmetries:rotate8reflect
var a={1,2}
var b={0,1,2}
0,1,2,0,0,0,0,0,0,1
0,a,0,a,0,0,0,0,b,2
1,2,a,0,0,0,0,0,0,a
2,b,b,b,0,0,0,0,0,0
""",
    "moore-rotate4-reflect": """@RULE Moore-Quarter
@TABLE
n_states:3
neighborhood:Moore
symmetries:rotate4
0,1,2,0,0,0,0,0,0,1
1,0,0,2,0,0,0,0,1,2
@RULE ignored-second-rule
@TABLE
n_states:2
""",
    "moore-reflect": """@RULE Moore-Mirror
@TABLE
N_STATES : 3
Neighborhood: MOORE
symmetries: reflect
0,1,0,0,0,0,0,0,2,1
2,0,1,1,0,0,0,0,0,0
""",
    "vonneumann-permute": """@RULE VN-Count
@TABLE
n_states:3
neighborhood:vonNeumann
symmetries:permute
var a={1,2}
var b={a}
0,a,b,0,0,1
0,2,2,2,0,2
1,a,a,a,a,0
""",
    "vonneumann-reflect": """@RULE VN-Mirror
@TABLE
n_states:3
neighborhood:vonNeumann
symmetries:reflect_horizontal
0,1,2,0,0,2
0 2 0 0 1 1
""",
    "hexagonal-rotations": """@RULE Hex-Turns
@TABLE
n_states:3
neighborhood:hexagonal
symmetries:rotate6reflect
0,1,2,0,0,0,0,1
1,2,0,2,0,0,0,2
@TREE
num_states=2
""",
    "hexagonal-rotate2": """@RULE Hex-Half
@TABLE
n_states:2
neighborhood:Hexagonal
symmetries:rotate2
0,1,1,0,0,0,0,1
""",
    "hexagonal-rotate3": """@RULE Hex-Third
@TABLE
n_states:2
neighborhood:hexagonal
symmetries:rotate3
0,1,0,1,0,0,0,1
""",
    "one-dimensional-reflect": """@RULE Row-Mirror
@TABLE
n_states:3
neighborhood:oneDimensional
symmetries:reflect
var a={1,2}
0,1,2,1
0,a,0,a
2,a,a,0
""",
    "one-dimensional-permute": """@RULE Row-Count
@TABLE
n_states:2
neighborhood:onedimensional
symmetries:permute
0,1,0,1
""",
    "tree-made-canonical": """@RULE Tree-Canon
A tree with alike nodes and one the root can't reach.
@TREE
num_states = 2
num_neighbors = 4
num_nodes = 9
1 0 1
1 0 1
1 1 1
2 0 1
2 1 0
3 3 4
4 5 5
2 2 2
5 6 6
""",
    "tree-first-then-table": """@RULE Tree-First
@TREE
num_states=2
num_neighbors=8
num_nodes=10
1 0 1
1 1 0
2 0 1
3 2 2
4 3 3
5 4 4
6 5 5
7 6 6
8 7 7
9 8 8
@TABLE
this table is never read
""",
    "data-sections": """\N{BYTE ORDER MARK}@RULE Data-Sections\r
\r
A table with colors, names and icons, CRLF line ends and a byte-order mark.\r
\r
@TABLE\r
n_states:4\r
neighborhood:vonNeumann\r
symmetries:none\r
012333 # a transition written as one word of digits\r
012300\r
@UNKNOWN\r
anything at all\r
@COLORS\r
# a comment\r
0 10 20 30\r
1 255 0 0 red\r
2 0 255 0 note 3 4\r
48 255 255 255\r
0 0 0 255 255 255\r
@NAMES\r
0 nothing\r
1   first one  \r
9 not a state here\r
@COLORS\r
1 1 1 1\r
@ICONS\r
/* XPM-style comment */\r
XPM\r
/* width height colors chars_per_pixel */\r
"7 14 2 1"\r
". c #000000"\r
"A c #ffFFff"\r
".......",\r
"..AAA.."\r
".A...A."\r
".A...A."\r
".A...A."\r
"..AAA.."\r
"......."\r
"AAAAAAA"\r
"A.....A"\r
"A.....A"\r
"A.....A"\r
"A.....A"\r
"A.....A"\r
"AAAAAAA"\r
"an extra string, ignored"\r
XPM\r
"8 8 1 2"\r
"aa c None"\r
"aaaaaaaaaaaaaaaa"\r
"aaaaaaaaaaaaaaaa"\r
"aaaaaaaaaaaaaaaa"\r
"aaaaaaaaaaaaaaaa"\r
"aaaaaaaaaaaaaaaa"\r
"aaaaaaaaaaaaaaaa"\r
"aaaaaaaaaaaaaaaa"\r
"aaaaaaaaaaaaaaaa"\r
""",
    "icon-style": """@RULE Icon-Style
@TABLE
n_states:2
neighborhood:Moore
symmetries:none
@ICONS
# the style may be any case
Diamonds
""",
}


def _rule_reason_texts() -> list[str]:
    """Texts that are no rule file, one or more for every reason of spec/rule-files.md."""
    table = "@RULE X\n@TABLE\nn_states:8\nneighborhood:vonNeumann\nsymmetries:none\n"
    tree = "@RULE X\n@TREE\nnum_states=2\nnum_neighbors=4\nnum_nodes=5\n"
    xpm = "@RULE X\n@TABLE\nn_states:2\nneighborhood:Moore\nsymmetries:none\n@ICONS\nXPM\n"
    return [
        "",
        "\n  \n\t\n",
        "\n# a comment first\n@RULE X\n@TABLE\nn_states:2\nneighborhood:Moore\nsymmetries:none\n",
        "@rule X\n",
        "@RULEX\n",
        "@RULE\n@TABLE\n",
        "@RULE   \n",
        "@RULE A B\n",
        "@RULE A,B\n",
        "@RULE A:B\n",
        "@RULE A\N{LATIN SMALL LETTER E WITH ACUTE}\n",
        "@RULE X\n@COLORS\n0 0 0 0\n",
        "@RULE X\n@UNKNOWN\n@TABLE x\n",
        "@RULE X\n@TABLE\nfoo:1\n",
        "@RULE X\n@TABLE\nneighbors:Moore\n",
        "@RULE X\n@TABLE\nn_states:2\nN_States:3\n",
        table + "0,0,0,0,0,0\nn_states:3\n",
        table + "var a={1}\nsymmetries:none\n",
        "@RULE X\n@TABLE\nneighborhood:Moore\nsymmetries:none\n0,0,0,0,0,0,0,0,0,0\n",
        "@RULE X\n@TABLE\nn_states:2\nsymmetries:none\n",
        "@RULE X\n@TABLE\nn_states:2\nneighborhood:Moore\nvar a={1}\n",
        "@RULE X\n@TABLE\nn_states:1\n",
        "@RULE X\n@TABLE\nn_states:257\n",
        "@RULE X\n@TABLE\nn_states:0000000000000000000000002\nn_states:x\n",
        "@RULE X\n@TABLE\nn_states:two\n",
        "@RULE X\n@TABLE\nn_states:\n",
        "@RULE X\n@TABLE\nneighborhood:hex\n",
        "@RULE X\n@TABLE\nneighborhood:Margolus\n",
        "@RULE X\n@TABLE\nsymmetries:rotate8\nneighborhood:vonNeumann\nn_states:2\n",
        "@RULE X\n@TABLE\nn_states:2\nneighborhood:hexagonal\nsymmetries:rotate4\n",
        "@RULE X\n@TABLE\nn_states:2\nneighborhood:oneDimensional\nsymmetries:rotate2\n",
        "@RULE X\n@TABLE\nn_states:2\nneighborhood:Moore\nsymmetries:rotate6\n0,0,0,0,0,0,0,0,0,0\n",
        table + "var\n",
        table + "var a\n",
        table + "var a b={1}\n",
        table + "var a={1\n",
        table + "var a=1\n",
        table + "var a={1,,2}\n",
        table + "var a={1}}\n",
        table + "var 12={1}\n",
        table + "var a{={1}\n",
        table + "var a:b={1}\n",
        table + "var a={1}\nvar a={2}\n",
        table + "var a={}\n",
        table + "var a={ }\n",
        table + "var a={b}\n",
        table + "var a={9}\n",
        table + "var a={0,8}\n",
        table + "0,,0,0,0,0\n",
        table + "0,0,0,0,0,0,\n",
        table + ",0,0,0,0,0,0\n",
        table + "0,0,0,0,0\n",
        table + "0,0,0,0,0,0,0\n",
        table + "00000\n",
        table + "0000000\n",
        "@RULE X\n@TABLE\nn_states:11\nneighborhood:vonNeumann\nsymmetries:none\n000000\n",
        table + "0,0,0,0,0,q\n",
        table + "0,0,0,0,0,08\n",
        table + "0,0,0,0,0,99999999999999999999\n",
        table + "var b={1,2}\n0,0,0,0,0,b\n",
        "@RULE X\n@TREE\nfoo=1\n",
        "@RULE X\n@TREE\nnum_states 2\n",
        "@RULE X\n@TREE\nnum_states=2\nnum_states=2\n",
        "@RULE X\n@TREE\nnum_states=1\n",
        "@RULE X\n@TREE\nnum_states=300\n",
        "@RULE X\n@TREE\nnum_neighbors=6\n",
        "@RULE X\n@TREE\nnum_nodes=0\n",
        "@RULE X\n@TREE\nnum_nodes=-1\n",
        "@RULE X\n@TREE\nnum_states=2\nnum_neighbors=4\n1 0 1\n",
        "@RULE X\n@TREE\nnum_states=2\nnum_neighbors=4\n",
        tree + "1 0\n",
        tree + "1 0 1 1\n",
        tree + "1 0 x\n",
        tree + "6 0 0\n",
        tree + "0 0 0\n",
        tree + "1 0 2\n",
        tree + "2 0 0\n",
        tree + "1 0 1\n2 0 5\n",
        tree + "1 0 1\n2 0 0\n3 0 1\n",
        tree + "1 0 1\n2 0 0\n3 1 1\n4 2 2\n5 3 3\n1 0 0\n",
        tree + "1 0 1\n2 0 0\n3 1 1\n4 2 2\n",
        tree + "1 0 1\n2 0 0\n3 1 1\n4 2 2\n1 1 1\n",
        table + "@COLORS\n1 2 3\n",
        table + "@COLORS\nred 1 2 3\n",
        table + "@COLORS\n1 256 0 0\n",
        table + "@COLORS\n0 0 0 0 0 1000\n",
        table + "@NAMES\nfoo\n",
        table + "@NAMES\n3\n",
        table + "@NAMES\n3x name\n",
        table + "@ICONS\nsquares\n",
        table + "@ICONS\ncircles\ndiamonds\n",
        table + '@ICONS\n"7 7 1 1"\n',
        xpm.replace("XPM\n", "circles\nXPM\n"),
        xpm + '"7 7 1 1"\n". c #000000"\n".......\n',
        xpm,
        xpm + '"7 7 1"\n',
        xpm + '"7 6 1 1"\n',
        xpm + '"7 7 1 3"\n',
        xpm + '"0 0 1 1"\n',
        xpm + '"7 7 1 1"\n". x #000000"\n',
        xpm + '"7 7 1 1"\n". c #00000"\n',
        xpm + '"7 7 2 1"\n". c #000000"\n". c #FFFFFF"\n',
        xpm + '"7 7 1 1"\n". c black"\n',
        xpm + '"7 7 1 1"\n". c #000000"\n"......"\n',
        xpm + '"7 7 1 1"\n". c #000000"\n"..x...."\n',
        xpm + '"7 7 1 1"\n". c #000000"\n"......."\n"......."\n',
        xpm + '"7 7 1 2"\n".. c #000000"\n"......."\n',
    ]


def write_ruletable_cases() -> None:
    """Rule tables (spec/ruletable.md, spec/rule-files.md): grid runs of the starter set and
    of tables that restate other families (vectors/ruletable/), rule files read and compiled,
    and the reasons a text is none (vectors/ruletable-files/), and rule tables on the
    unbounded plane (vectors/hashlife-multistate/*-ruletable-*). Every case is new."""
    from PIL import Image

    from heaton_life.ca.hashlife.multistate import MultiStateHashLife, read_multistate_universe
    from heaton_life.ca.rulefile import parse_rule_file, try_parse_rule_file
    from heaton_life.ca.ruletable import (
        STARTER_RULES,
        RuleTableCA,
        append_rule,
        starter_pattern,
        starter_rule,
    )
    from heaton_life.init import rle_encode

    def directory(family: str, name: str) -> Path:
        d = VECTOR_ROOT / family / name
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save(d: Path, family: str, meta: dict[str, Any]) -> None:
        full = {"spec_version": RULETABLE_SPEC_VERSION, "family": family, "tier": "bit-exact"}
        full.update(meta)
        _gap_save(d, full)

    def gray_png(arr: Any) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(np.asarray(arr).astype(np.uint8), mode="L").save(buf, format="PNG")
        return buf.getvalue()

    def placed(pattern: NDArray[np.uint8], size: tuple[int, int], at: tuple[int, int]) -> Any:
        width, height = size
        grid = np.zeros((height, width), np.uint8)
        x, y = at
        grid[y : y + pattern.shape[0], x : x + pattern.shape[1]] = pattern
        return grid

    # -- grid runs ------------------------------------------------------------------------
    def grid_case(name: str, world: RuleTableCA, steps: list[int], text: str | None) -> None:
        d = directory("ruletable", name)
        checkpoints = []
        current = 0
        for step in steps:
            world.step(step - current)
            current = step
            file = f"state_{step:05d}.png"
            (d / file).write_bytes(gray_png(world.state))
            checkpoints.append({"step": step, "file": file})
        params = world.params.to_dict()
        if text is not None:
            params["rule_text"] = text
        save(d, "ruletable", {"params": params, "checkpoints": checkpoints})

    def custom(name: str) -> Any:
        return parse_rule_file(RULETABLE_TEXTS[name])

    loop = starter_pattern("Langtons-Loops")
    grid_case(
        "langtons-loops",
        RuleTableCA("Langtons-Loops", size=(64, 64), init=placed(loop, (64, 64), (10, 30))),
        [0, 35, 70, 105, 120, 151, 300],
        None,
    )
    byl = starter_pattern("Byl-Loop")
    grid_case(
        "byl-loop",
        RuleTableCA("Byl-Loop", size=(32, 32), init=placed(byl, (32, 32), (14, 14))),
        [*range(28), 60, 120],
        None,
    )
    grid_case(
        "byl-loop-starter", RuleTableCA("Byl-Loop", size=(24, 20), init="starter"), [0, 25], None
    )
    grid_case(
        "evoloop",
        RuleTableCA("Evoloop", size=(96, 96), init=placed(loop, (96, 96), (30, 40))),
        [0, 128, 203, 400],
        None,
    )
    grid_case(
        "evoloop-soup",
        RuleTableCA("Evoloop", size=(32, 32), init="soup", density=0.3, seed=7),
        [0, 1, 10, 40],
        None,
    )
    grid_case(
        "langtons-ant",
        RuleTableCA("Langtons-Ant", size=(80, 56), init="starter"),
        [0, 500, 9976, 10080, 11000],
        None,
    )
    grid_case(
        "ant-llrr", RuleTableCA("Ant-LLRR", size=(32, 32), init="starter"), [0, 1000, 4000], None
    )
    grid_case(
        "ant-rlr", RuleTableCA("Ant-RLR", size=(40, 40), init="starter"), [0, 1000, 3000], None
    )
    grid_case(
        "life-table-klein",
        RuleTableCA(
            custom("Life-Table"),
            size=(48, 40),
            init="soup",
            density=0.4,
            seed=11,
            boundary="klein",
            shift=2,
            axis="y",
        ),
        [0, 1, 10, 50],
        RULETABLE_TEXTS["Life-Table"],
    )
    from heaton_life.ca.wireworld import clock_loop

    grid_case(
        "wireworld-table-torus",
        RuleTableCA(
            custom("WireWorld-Table"), size=(24, 24), init=clock_loop((24, 24)), boundary="torus"
        ),
        [0, 1, 7, 40],
        RULETABLE_TEXTS["WireWorld-Table"],
    )
    grid_case(
        "hex-table-shifted-torus",
        RuleTableCA(
            custom("Hex-B2-S34"),
            size=(40, 40),
            init="soup",
            density=0.3,
            seed=5,
            boundary="torus",
            shift=3,
        ),
        [0, 1, 10, 30],
        RULETABLE_TEXTS["Hex-B2-S34"],
    )
    grid_case(
        "rule30-rows-torus",
        RuleTableCA(
            custom("Rule30-Rows"),
            size=(64, 32),
            init="soup",
            density=0.1,
            seed=3,
            boundary="torus",
        ),
        [0, 1, 16, 31],
        RULETABLE_TEXTS["Rule30-Rows"],
    )
    grid_case(
        "bound-order-sphere",
        RuleTableCA(
            custom("Bound-Order"),
            size=(24, 24),
            init="soup",
            density=0.5,
            seed=13,
            boundary="sphere",
        ),
        [0, 1, 5, 20],
        RULETABLE_TEXTS["Bound-Order"],
    )
    tree_text = (
        "@RULE Byl-Tree\nByl's loop given as its canonical tree.\n@TREE\n"
        + starter_rule("Byl-Loop").tree_text()
    )
    grid_case(
        "byl-tree-cross",
        RuleTableCA(
            parse_rule_file(tree_text),
            size=(24, 24),
            init=placed(byl, (24, 24), (10, 10)),
            boundary="cross",
        ),
        [0, 10, 25],
        tree_text,
    )
    grid_case(
        "flash-blank",
        RuleTableCA(custom("Flash"), size=(16, 12), init="blank"),
        [0, 1, 2, 3],
        RULETABLE_TEXTS["Flash"],
    )

    # -- files ----------------------------------------------------------------------------
    def compile_case(name: str, text: str) -> None:
        d = directory("ruletable-files", f"compile-{name}")
        (d / "input.rule").write_bytes(text.encode("utf-8"))
        rule = parse_rule_file(text)
        (d / "tree.txt").write_text(rule.tree_text(), encoding="utf-8", newline="\n")
        save(
            d,
            "ruletable-files",
            {"kind": "compile", "input": "input.rule", "tree": "tree.txt", **_rule_summary(rule)},
        )

    for name in STARTER_RULES:
        compile_case(name.lower(), starter_rule(name).text)
    for name, text in RULETABLE_TEXTS.items():
        compile_case(name.lower(), text)
    compile_case("byl-tree", tree_text)
    for name, text in _RULE_FILE_CASES.items():
        compile_case(name, text)

    reasons = []
    for text in _rule_reason_texts():
        rule, error = try_parse_rule_file(text)
        assert rule is None and error is not None, text
        reasons.append({"text": text, "reason": error.reason, "line": error.line})
    d = directory("ruletable-files", "reasons")
    save(d, "ruletable-files", {"kind": "reasons", "cases": reasons})

    # -- the unbounded plane --------------------------------------------------------------
    root = VECTOR_ROOT / "hashlife-multistate"
    full = {
        "spec_version": RULETABLE_SPEC_VERSION,
        "family": "hashlife-multistate",
        "tier": "bit-exact",
    }

    def multistate(name: str, kind: str) -> tuple[Path, dict[str, Any]]:
        d = root / name
        d.mkdir(parents=True, exist_ok=True)
        return d, {**full, "kind": kind}

    d, meta = multistate("grid-ruletable-langtons-loops", "grid")
    grid = placed(loop, (64, 64), (10, 30))
    (d / "grid.png").write_bytes(gray_png(grid))
    origin = (-20, 7)
    u = MultiStateHashLife("Langtons-Loops")
    u.set_rect(origin[0], origin[1], grid)
    w = RuleTableCA("Langtons-Loops", size=(64, 64), init=grid)
    checkpoints = []
    for gen in [0, 1, 151, 300]:
        u.step(gen - u.generation)
        w.step(gen - w.generation)
        assert np.array_equal(
            u.get_rect(origin[0], origin[1], origin[0] + 63, origin[1] + 63), w.state
        )
        assert u.population == int(np.count_nonzero(w.state))
        entry = _hashlife_entry(d, u, f"state-{gen}")
        (d / f"cells-{gen}.png").write_bytes(gray_png(w.state))
        entry["cells"] = f"cells-{gen}.png"
        checkpoints.append(entry)
    meta.update(
        {
            "rule": "Langtons-Loops",
            "grid": "grid.png",
            "origin": [_signed_text(origin[0]), _signed_text(origin[1])],
            "checkpoints": checkpoints,
        }
    )
    _gap_save(d, meta)

    d, meta = multistate("evolve-ruletable-evoloop", "evolve")
    data = rle_encode(loop, "Evoloop").encode("utf-8")
    (d / "input.rle").write_bytes(data)
    u = read_multistate_universe(data).universe
    checkpoints = []
    for gen in [0, 128, 203, 400]:
        u.step(gen - u.generation)
        checkpoints.append(_hashlife_entry(d, u, f"state-{gen}"))
    meta.update({"input": "input.rle", "checkpoints": checkpoints})
    _gap_save(d, meta)

    d, meta = multistate("rle-ruletable-appended", "rle")
    mine = parse_rule_file(
        starter_rule("Byl-Loop").text.replace("@RULE Byl-Loop", "@RULE My-Byl", 1)
    )
    text = append_rule(rle_encode(byl, "My-Byl"), mine)
    (d / "input.rle").write_text(text, encoding="utf-8", newline="\n")
    u = MultiStateHashLife.from_rle(text)
    assert u.rule == "My-Byl"
    entry = _hashlife_entry(d, u, "state")
    (d / "output.rle").write_text(u.to_rle(), encoding="utf-8", newline="\n")
    meta.update({"input": "input.rle", **entry, "rle": "output.rle"})
    _gap_save(d, meta)


# Rule files whose @COLORS the palette cases apply (spec/render.md "Default palettes").
RULETABLE_PALETTE_TEXTS: dict[str, str] = {
    "Palette-Colors": """@RULE Palette-Colors
State colors and a gradient, in an order that matters: the gradient overrides the state
colors before it (but not state 0's), and the state color after it overrides the gradient.
@TABLE
n_states:6
neighborhood:vonNeumann
symmetries:none
@COLORS
0 16 24 32
1 255 0 0
2 9 9 9
0 0 255 255 255 0
5 0 255 0
""",
    "Palette-Two": """@RULE Palette-Two
Two states and a gradient: state 1 is the gradient's first color.
@TABLE
n_states:2
neighborhood:Moore
symmetries:none
@COLORS
10 20 30 200 210 220
""",
}


def write_ruletable_palette_cases() -> None:
    """Rule tables' default palettes (spec/render.md "Default palettes", spec/ruletable.md
    "Frames"): their @COLORS over the multi-state palette, on a grid and on the plane, under
    vectors/render/palette-*ruletable*/. Every case is new."""
    from PIL import Image

    from heaton_life.ca.hashlife import MultiStateHashLife
    from heaton_life.ca.rulefile import parse_rule_file
    from heaton_life.ca.ruletable import RuleTableCA, starter_rule
    from heaton_life.render import (
        colormap_palette,
        default_palette,
        default_zoom_order,
        frame_values,
    )

    def write(name: str, world: Any, description: dict[str, Any], cmap: str | None) -> None:
        palette = default_palette(world) if cmap is None else colormap_palette(world, cmap)
        buf = io.BytesIO()
        Image.fromarray(palette.reshape(1, 256, 3), mode="RGB").save(buf, format="PNG")
        case_dir = VECTOR_ROOT / "render" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        (case_dir / "palette.png").write_bytes(buf.getvalue())
        meta: dict[str, Any] = {
            "spec_version": RULETABLE_SPEC_VERSION,
            "family": "render",
            "tier": "bit-exact",
            "kind": "palette",
            "world": description,
            "frame_values": list(frame_values(world)),
            "zoom_order": list(default_zoom_order(world)),
            "output": {"file": "palette.png", "shape": [256, 3]},
        }
        if cmap is not None:
            meta["cmap"] = cmap
        (case_dir / "params.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
        print(f"wrote {case_dir.relative_to(REPO_ROOT)}")

    def grid(name: str, cmap: str | None = None) -> tuple[Any, dict[str, Any]]:
        if name in RULETABLE_PALETTE_TEXTS:
            text = RULETABLE_PALETTE_TEXTS[name]
            rule = parse_rule_file(text)
            return RuleTableCA(rule, size=(8, 8), init="blank"), {
                "family": "ruletable",
                "rule": name,
                "rule_text": text,
            }
        world = RuleTableCA(starter_rule(name), size=(8, 8), init="blank")
        return world, {"family": "ruletable", "rule": name}

    def plane(name: str) -> tuple[Any, dict[str, Any]]:
        if name in RULETABLE_PALETTE_TEXTS:
            text = RULETABLE_PALETTE_TEXTS[name]
            universe = MultiStateHashLife(parse_rule_file(text))
            return universe, {"family": "hashlife-multistate", "rule": name, "rule_text": text}
        return MultiStateHashLife(name), {"family": "hashlife-multistate", "rule": name}

    write("palette-ruletable-langtons-loops", *grid("Langtons-Loops"), None)
    write("palette-ruletable-colors", *grid("Palette-Colors"), None)
    write("palette-ruletable-two-states", *grid("Palette-Two"), None)
    write("palette-ruletable-cmap-rainbow", *grid("Palette-Colors"), "rainbow")
    write("palette-multistate-ruletable-evoloop", *plane("Evoloop"), None)
    write("palette-multistate-ruletable-colors", *plane("Palette-Colors"), None)


SUPER_SPEC_VERSION = "0.16.0"


def write_super_cases() -> None:
    """Super rules (spec/super.md): Super rule texts (vectors/rules/super,
    super-two-state), grid runs on every topology (vectors/lifelike-super/), RLE read and
    written with state 25 as pA, stamps, random fill and Advance Selection and Outside in
    Super worlds (vectors/patterns/*-super*), a frame (vectors/render/frame-lifelike-super),
    files read into a grid, measured and refused by the two-state universe
    (vectors/formats/), and the unbounded plane (vectors/hashlife-multistate/): grids run
    beside it cell for cell inside walls of boundary cells, evolution, files and edits, and
    random fill under a Generations rule. Every case is new."""
    import io

    from PIL import Image

    from heaton_life.ca.hashlife import read_universe
    from heaton_life.ca.hashlife.multistate import MultiStateHashLife, read_multistate_universe
    from heaton_life.init import (
        PatternMetadata,
        fill_random,
        measure_pattern,
        read_pattern,
        rle_decode,
        rle_encode,
        soup,
        stamp,
    )

    version = SUPER_SPEC_VERSION

    def directory(family: str, name: str) -> Path:
        d = VECTOR_ROOT / family / name
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save(d: Path, family: str, meta: dict[str, Any]) -> None:
        full = {"spec_version": version, "family": family, "tier": "bit-exact"}
        full.update(meta)
        _gap_save(d, full)

    def gray_png(arr: Any) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(np.asarray(arr).astype(np.uint8), mode="L").save(buf, format="PNG")
        return buf.getvalue()

    def picture(d: Path, file: str, arr: Any) -> dict[str, Any]:
        (d / file).write_bytes(gray_png(arr))
        return {"file": file, "shape": list(np.asarray(arr).shape)}

    def notes(m: PatternMetadata) -> dict[str, Any]:
        return {"name": m.name, "author": m.author, "comments": list(m.comments)}

    def mixed(width: int, height: int, seed: int, walls: bool = True) -> NDArray[np.uint8]:
        """Every Super state, scattered: PCG32 states 0–25 where a soup is alive, 0 elsewhere,
        and with ``walls`` a short wall of boundary cells and no other boundary cell."""
        states = _states_soup(width, height, 26, seed)
        keep = soup((width, height), density=0.45, seed=seed + 1000)
        grid = np.where(keep == 1, states, 0).astype(np.uint8)
        grid[grid == 6] = 0
        if walls:
            grid[height // 3, width - 9 : width - 2] = 6
        return grid

    def framed(width: int, height: int, seed: int) -> NDArray[np.uint8]:
        """Mixed states inside a wall of boundary cells: nothing gets out, so a dead-edged
        grid and the plane hold the same cells forever (spec/super.md "Evolution")."""
        grid = np.full((height, width), 6, np.uint8)
        grid[1:-1, 1:-1] = mixed(width - 2, height - 2, seed, walls=False)
        return grid

    def drawn(rows: list[str]) -> NDArray[np.uint8]:
        """A grid drawn as rows of base-36 state digits ('.' for 0, 'p' for 25)."""
        width = max(len(r) for r in rows)
        grid = np.zeros((len(rows), width), np.uint8)
        for y, r in enumerate(rows):
            for x, ch in enumerate(r):
                grid[y, x] = 0 if ch == "." else int(ch, 36)
        return grid

    # A world drawn by hand: gliders of a second trail (9) and of no-trail cells (13), one
    # whose parents mix 3s into no-trail cells (15), clearable (16) and hidden (24) labels
    # in their paths, vanishing labels (14), a column of no-trail marked off cells (8), and
    # the three cycling labels (18, 20, 22).
    showcase = drawn(
        [
            "................................",
            "..9.........d...........f.......",
            "...9.........d...........3......",
            ".999.......ddd.........ff3......",
            "................................",
            "........................8.......",
            "........................8.......",
            "........................8.......",
            ".........gggg...........8.......",
            "........................8.......",
            "..............oooooo....8.......",
            "........................8.......",
            "..ggggg.................8.......",
            "...........e.e.e........8.......",
            "................................",
            "................................",
            "..iikkmiikkmiikkm...............",
            "................................",
            "........................iikkmiik",
            "................................",
            "................................",
            "...........b.b..................",
            "..........b...b.................",
            "................................",
        ]
    )

    # -- rules: Super rule texts, with variants and without -----------------------------
    def table_hex(table: bytes) -> str:  # spec/rules.md "Vector encoding"
        return int("".join(map(str, table)), 2).to_bytes(64, "big").hex()

    def rules(name: str, valid: list[str], invalid: list[str], variants: bool) -> None:
        cases: list[dict[str, Any]] = []
        for text in valid:
            rule = compile_rule(text, presets=False, variants=variants)
            entry: dict[str, Any] = {
                "input": text,
                "canonical": rule.canonical,
                "neighborhood": rule.neighborhood,
                "table": table_hex(rule.table),
            }
            if variants:
                entry["states"] = rule.states
                entry["base"] = rule.base.canonical
            cases.append(entry)
        for text in invalid:
            found, reason = try_compile_rule(text, presets=False, variants=variants)
            assert found is None and reason is not None, text
            cases.append({"input": text, "error": True, "reason": reason})
        meta: dict[str, Any] = {"cases": cases}
        if variants:
            meta["variants"] = True
        save(directory("rules", name), "rules", meta)

    life_map = "MAP" + "".join(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"[
            int("".join(map(str, [*compile_rule("B3/S23").table, 0, 0, 0, 0][i : i + 6])), 2)
        ]
        for i in range(0, 516, 6)
    )
    rules(
        "super",
        [
            "B3/S23Super",
            "b3/s23super",
            "LifeSuper",
            " LIFESUPER\t",
            "B36/S23Super",
            "B2-a/S12Super",
            "b3/s2-i34qSUPER",
            "B2/S34HSuper",
            "b2/s34hsuper",
            "B2/S013VSuper",
            "B0/S8Super",
            life_map + "Super",
            life_map + "==super",
            "MAPFgFoF2gXgH5oF4B+AH4A6ASuper",
            "MAPHmkphg==Super",
            "B3/S23",
            "B3/S23History",
            "MAP" + "A" * 81 + "Super",
        ],
        [
            "B3/S23Supe",
            "B3/S23 Super",
            "B3/S23SuperSuper",
            "B3/S23SuperH",
            "B3/S23HistorySuper",
            "B3/S23SuperHistory",
            "B9/S23Super",
            "B1kn/SSuper",
            "B3/S23HSuperx",
            "LifeSuperX",
            "Life Super",
            "Super",
            "MAP" + "A" * 82 + "Super",
        ],
        True,
    )
    rules(
        "super-two-state",
        ["B3/S23", "MAP" + "A" * 81 + "Super"],
        [
            "B3/S23Super",
            "LifeSuper",
            "b2/s34hsuper",
            life_map + "Super",
            "B3/S23Supe",
            "B9/S23Super",
        ],
        False,
    )

    # -- grids: Super runs on every topology --------------------------------------------
    def run(name: str, rule: str, size: tuple[int, int], steps: list[int], **kw: Any) -> None:
        sim = LifeLike(rule, size=size, **kw)
        assert sim.rule.variant == "Super", name
        write_case("lifelike-super", name, sim, steps, spec_version=version)

    run("life-soup-48x40-torus", "B3/S23Super", (48, 40), [0, 1, 10, 100], seed=61)
    run(
        "life-mixed-40x32-dead",
        "LifeSuper",
        (40, 32),
        [0, 1, 2, 10, 60],
        init=mixed(40, 32, 62),
        boundary="dead",
    )
    run(
        "life-showcase-32x24-dead",
        "B3/S23Super",
        (32, 24),
        [0, 1, 2, 3, 4, 8, 16, 40, 100],
        init=showcase,
        boundary="dead",
    )
    run(
        "life-walls-30x24-dead",
        "B3/S23Super",
        (30, 24),
        [0, 1, 5, 50, 200],
        init=framed(30, 24, 63),
        boundary="dead",
    )
    run(
        "highlife-mixed-40x32-klein-x-shift",
        "B36/S23Super",
        (40, 32),
        [0, 1, 20, 100],
        init=mixed(40, 32, 64),
        boundary="klein",
        shift=2,
        axis="x",
    )
    run(
        "hexagonal-mixed-32-sphere",
        "B2/S34HSuper",
        (32, 32),
        [0, 1, 10, 50],
        init=mixed(32, 32, 65),
        boundary="sphere",
    )
    run(
        "vonneumann-mixed-36x28-cross",
        "B2/S013VSuper",
        (36, 28),
        [0, 1, 10, 50],
        init=mixed(36, 28, 66),
        boundary="cross",
    )
    run(
        "isotropic-mixed-40x30-torus-shift-y",
        "B3/S2-i34qSuper",
        (40, 30),
        [0, 1, 10, 100],
        init=mixed(40, 30, 67),
        boundary="torus",
        shift=3,
        axis="y",
    )
    run("map-mixed-32-torus", life_map + "Super", (32, 32), [0, 1, 25], init=mixed(32, 32, 68))
    run(
        "b0-anti-life-24-torus",
        "B0123478/S01234678Super",
        (24, 24),
        [0, 1, 2, 10],
        init=mixed(24, 24, 69),
    )
    run(
        "two-parent-mixed-32-torus",
        "B2/S0Super",
        (32, 32),
        [0, 1, 2, 5, 20],
        init=mixed(32, 32, 70),
    )

    # -- patterns: RLE, stamps, random fill and Advance in Super worlds ------------------
    def rle_case(name: str, text: str) -> None:
        d = directory("patterns", name)
        (d / "input.rle").write_text(text, encoding="utf-8", newline="\n")
        grid, rule = rle_decode(text)
        canonical = rle_encode(grid, rule if rule is not None else "B3/S23")
        (d / "canonical.rle").write_text(canonical, encoding="utf-8", newline="\n")
        meta = {
            "kind": "rle",
            "input": "input.rle",
            "rule": rule,
            "grid": picture(d, "grid.png", grid),
            "canonical": "canonical.rle",
        }
        save(d, "patterns", meta)

    rle_case(
        "rle-super-lifesuper",
        "#N Every state\nx = 13, y = 2, rule = LifeSuper\n.ABCDEFGHIJKL$MNOPQRSTUVWXpA!\n",
    )
    rle_case(
        "rle-super-bounded-cxrle",
        "#CXRLE Pos=-2,-1 Gen=9\nx = 4, y = 2, rule = b36/s23super:T12,8\nFFpAB$.MNX!\n",
    )
    rle_case("rle-super-two-state-letters", "x = 3, y = 2, rule = B3/S23Super\nbo$obo!\n")

    def stamp_case(name: str, grid: Any, pattern: Any, x: int, y: int, mode: str) -> None:
        d = directory("patterns", name)
        target = np.asarray(grid, dtype=np.uint8).copy()
        meta: dict[str, Any] = {
            "kind": "stamp",
            "grid": picture(d, "grid.png", grid),
            "pattern": picture(d, "pattern.png", pattern),
            "x": x,
            "y": y,
            "torus": True,
            "mode": mode,
        }
        try:
            stamp(target, np.asarray(pattern, dtype=np.uint8), x, y, torus=True, mode=mode)  # type: ignore[arg-type]
        except ValueError:
            meta["error"] = True
        else:
            meta["expected"] = picture(d, "expected.png", target)
        save(d, "patterns", meta)

    super_grid = mixed(10, 8, 71)
    super_part = np.array([[0, 25, 13], [24, 0, 9]], np.uint8)
    stamp_case("stamp-super-or", super_grid, super_part, 8, 6, "or")
    stamp_case("stamp-super-xor-error", super_grid, super_part, 1, 1, "xor")

    d = directory("patterns", "fill-random-super")
    region = (2, 1, 9, 6)
    filled = super_grid.copy()
    fill_random(filled, *region, density=0.5, seed=72)
    save(
        d,
        "patterns",
        {
            "kind": "fill-random",
            "grid": picture(d, "grid.png", super_grid),
            "region": list(region),
            "density": 0.5,
            "seed": 72,
            "expected": picture(d, "expected.png", filled),
        },
    )

    def advance_case(
        name: str, world: dict[str, Any], grid: Any, box: Any, n: int, out: bool
    ) -> None:
        d = directory("patterns", name)
        size = (grid.shape[1], grid.shape[0])
        w = LifeLike(world["rule"], size=size, init=grid, boundary=world["boundary"])
        (w.advance_outside if out else w.advance_selection)(*box, n)
        meta = {
            "kind": "advance",
            "world": world,
            "grid": picture(d, "grid.png", grid),
            "region": list(box),
            "n": n,
            "outside": out,
            "expected": picture(d, "expected.png", w.state),
        }
        save(d, "patterns", meta)

    super_torus = {"family": "lifelike", "rule": "B3/S23Super", "boundary": "torus"}
    advance_case(
        "advance-selection-life-super", super_torus, mixed(16, 12, 73), (3, 2, 11, 9), 6, False
    )
    super_dead = {"family": "lifelike", "rule": "B36/S23Super", "boundary": "dead"}
    advance_case(
        "advance-outside-life-super-dead", super_dead, mixed(16, 12, 74), (4, 4, 9, 8), 5, True
    )

    # -- render: a Super grid's frame is its states ---------------------------------------
    d = directory("render", "frame-lifelike-super")
    framing = LifeLike("B3/S23Super", size=(24, 20), init=mixed(24, 20, 75))
    framing.step(7)
    state = np.asarray(framing.state)
    (d / "state.png").write_bytes(CODECS["lifelike-super"].encode(state))
    (d / "frame.png").write_bytes(gray_png(framing.frame()))
    assert np.array_equal(framing.frame(), state)
    _gap_save(
        d,
        {
            "spec_version": version,
            "family": "render",
            "tier": "bit-exact",
            "kind": "frame",
            "sim_family": "lifelike-super",
            "params": {"boundary": "torus", "height": 20, "rule": "B3/S23Super", "width": 24},
            "input": {"file": "state.png"},
            "output": {"file": "frame.png", "shape": list(state.shape)},
        },
    )

    # -- formats: read into a grid, measured, refused by the two-state universe ----------
    def read_case(name: str, data: bytes, ext: str) -> None:
        d = directory("formats", f"read-{name}")
        (d / f"input.{ext}").write_bytes(data)
        f = read_pattern(data)
        topology = None if f.bounded_grid is None else f.bounded_grid.topology
        canonical = rle_encode(f.cells, f.rule or "B3/S23", metadata=f.metadata, topology=topology)
        (d / "canonical.rle").write_text(canonical, encoding="utf-8", newline="\n")
        meta: dict[str, Any] = {
            "kind": "read",
            "input": f"input.{ext}",
            "trim": False,
            "limit": "default",
            "format": f.format,
            "x": _signed_text(f.x),
            "y": _signed_text(f.y),
            "rule": f.rule,
            "generation": decimal_text.digits_of(f.generation),
            "metadata": notes(f.metadata),
            "grid": picture(d, "grid.png", f.cells),
            "canonical": "canonical.rle",
        }
        if f.bounded_grid is not None:
            meta["bounded_grid"] = f.bounded_grid.suffix
        save(d, "formats", meta)

    def measure_case(name: str, data: bytes, ext: str) -> None:
        d = directory("formats", f"measure-{name}")
        (d / f"input.{ext}").write_bytes(data)
        e = measure_pattern(data)
        meta: dict[str, Any] = {
            "kind": "measure",
            "input": f"input.{ext}",
            "format": e.format,
            "width": decimal_text.digits_of(e.width),
            "height": decimal_text.digits_of(e.height),
            "x": _signed_text(e.x),
            "y": _signed_text(e.y),
            "rule": e.rule,
            "generation": decimal_text.digits_of(e.generation),
            "metadata": notes(e.metadata),
            "two_state": e.two_state,
        }
        if e.bounded_grid is not None:
            meta["bounded_grid"] = e.bounded_grid.suffix
        save(d, "formats", meta)

    def refused_case(name: str, data: bytes, ext: str) -> None:
        d = directory("formats", f"universe-error-{name}")
        (d / f"input.{ext}").write_bytes(data)
        try:
            read_universe(data)
        except ValueError:
            pass
        else:
            raise AssertionError(name)
        save(d, "formats", {"kind": "universe", "input": f"input.{ext}", "error": True})

    super_rle = (
        b"#N A filtered blinker\n#CXRLE Pos=5,-2 Gen=3\nx = 6, y = 3, rule = LifeSuper\n"
        b"2.H$MpAMDX$2.F!\n"
    )
    read_case("rle-super", super_rle, "rle")
    read_case("rle-super-bounded", b"x = 3, y = 2, rule = B3/S23Super:K8*,6\nFpAF$BXB!\n", "rle")
    read_case("life105-super-rule", b"#Life 1.05\n#R B3/S23Super\n#P -1 0\n.*\n**\n", "lif")
    measure_case("rle-super", super_rle, "rle")
    refused_case("super-rle", super_rle, "rle")
    refused_case("super-life105", b"#Life 1.05\n#R B3/S23Super\n#P 0 0\n**\n", "lif")
    refused_case("super-macrocell", b"[M2] (example 1.0)\n#R LifeSuper\n1 0 13 25 3\n", "mc")

    # -- the unbounded plane: the multi-state universe -----------------------------------
    multi = {"spec_version": version, "family": "hashlife-multistate", "tier": "bit-exact"}

    def multi_case(name: str, kind: str) -> tuple[Path, dict[str, Any]]:
        return directory("hashlife-multistate", name), {**multi, "kind": kind}

    def grid_case(
        name: str, rule: str, grid: NDArray[np.uint8], origin: tuple[int, int], gens: list[int]
    ) -> None:
        d, meta = multi_case(f"grid-{name}", "grid")
        (d / "grid.png").write_bytes(gray_png(grid))  # the states themselves
        height, width = grid.shape
        x, y = origin
        u = MultiStateHashLife(rule)
        u.set_rect(x, y, grid)
        w = LifeLike(rule, size=(width, height), init=grid, boundary="dead")
        checkpoints = []
        for gen in gens:
            u.step(gen - u.generation)
            w.step(gen - w.generation)
            assert np.array_equal(u.get_rect(x, y, x + width - 1, y + height - 1), w.state)
            assert u.population == int(np.count_nonzero(w.state))
            entry = _hashlife_entry(d, u, f"state-{gen}")
            (d / f"cells-{gen}.png").write_bytes(gray_png(w.state))
            entry["cells"] = f"cells-{gen}.png"
            checkpoints.append(entry)
        meta.update(
            {
                "rule": rule,
                "grid": "grid.png",
                "origin": [_signed_text(x), _signed_text(y)],
                "checkpoints": checkpoints,
            }
        )
        _gap_save(d, meta)

    grid_case("super-wall", "B3/S23Super", framed(34, 28, 76), (-9, 4), [0, 1, 2, 10, 100, 1000])
    grid_case(
        "super-hexagonal-wall", "B2/S34HSuper", framed(30, 26, 77), (3, -40), [0, 1, 7, 64, 300]
    )
    grid_case(
        "super-vonneumann-wall", "B2/S013VSuper", framed(26, 30, 78), (0, 0), [0, 1, 7, 64, 300]
    )
    walled_showcase = np.full((26, 34), 6, np.uint8)
    walled_showcase[1:-1, 1:-1] = showcase
    grid_case(
        "super-showcase-far",
        "B3/S23Super",
        walled_showcase,
        (999_999_950, -1_000_000_000),
        [0, 1, 3, 30, 333],
    )

    def evolve_case(name: str, file_name: str, data: bytes, gens: list[int]) -> None:
        d, meta = multi_case(f"evolve-{name}", "evolve")
        (d / file_name).write_bytes(data)
        u = read_multistate_universe(data).universe
        checkpoints = []
        for gen in gens:
            u.step(gen - u.generation)
            checkpoints.append(_hashlife_entry(d, u, f"state-{len(checkpoints)}"))
        meta.update({"input": file_name, "checkpoints": checkpoints})
        _gap_save(d, meta)

    evolve_case(
        "super-gliders",
        "input.rle",
        b"#C A glider of each kind: the second trail, no trail, and plain.\n"
        b"x = 13, y = 3, rule = LifeSuper\n.I4.M4.A$2.I4.M4.A$3I2.3M2.3A!\n",
        [0, 4, 100, 2**40, 2**64 + 1],
    )
    soup_super = MultiStateHashLife("B3/S23Super")
    soup_super.fill_random(-16, -12, 15, 11, density=0.37, seed=79)
    soup_super.set_rect(-4, -4, mixed(8, 8, 80, walls=False), "or")
    soup_super.set_generation(10)
    evolve_case(
        "super-soup-from-macrocell",
        "input.mc",
        soup_super.to_macrocell().replace("#R B3/S23Super", "#R lifesuper").encode(),
        [10, 11, 50, 1000, 2**30],
    )

    def file_case(kind: str, name: str, text: str, error: bool = False) -> None:
        d, meta = multi_case(f"{kind}-{name}", kind)
        ext = "mc" if kind == "macrocell" else "rle"
        (d / f"input.{ext}").write_text(text, encoding="utf-8", newline="\n")
        meta["input"] = f"input.{ext}"
        reader = (
            MultiStateHashLife.from_macrocell
            if kind == "macrocell"
            else MultiStateHashLife.from_rle
        )
        try:
            u = reader(text)
        except ValueError:
            assert error, name
            meta["error"] = True
            _gap_save(d, meta)
            return
        assert not error, name
        meta.update(_hashlife_entry(d, u, "canonical"))
        (d / "canonical.rle").write_text(u.to_rle(), encoding="utf-8", newline="\n")
        meta["rle"] = "canonical.rle"
        _gap_save(d, meta)

    file_case(
        "macrocell",
        "super",
        "[M2] (example 1.0)\n#R LifeSuper\n#G 7\n1 13 25 24 0\n1 9 10 6 1\n2 1 0 2 1\n",
    )
    file_case("macrocell", "super-hexagonal", "[M2]\n#R b2/s34hsuper\n1 6 6 6 6\n2 1 0 0 1\n")
    file_case("macrocell", "error-super-b0", "[M2]\n#R B0/S8Super\n1 1 0 0 0\n", True)
    file_case("macrocell", "error-super-state-26", "[M2]\n#R LifeSuper\n1 26 0 0 0\n", True)
    file_case(
        "rle",
        "super",
        "#CXRLE Pos=-4,9 Gen=12\nx = 13, y = 2, rule = LifeSuper\n.ABCDEFGHIJKL$MNOPQRSTUVWXpA!\n",
    )
    file_case("rle", "super-two-state-letters", "x = 3, y = 1, rule = B36/S23Super\nobo!\n")
    file_case("rle", "error-super-state-26", "x = 1, y = 1, rule = LifeSuper\npB!\n", True)

    def apply(u: MultiStateHashLife, op: dict[str, Any]) -> None:
        kind = op["op"]
        box = tuple(op[k] for k in ("x0", "y0", "x1", "y1") if k in op)
        if kind == "set_cell":
            u.set_cell(op["x"], op["y"], op["state"])
        elif kind == "set_rect":
            u.set_rect(
                op["x"],
                op["y"],
                np.array([[int(c, 36) for c in r] for r in op["cells"]], np.uint8),
                op["mode"],
            )
        elif kind == "fill_random":
            u.fill_random(*box, op["density"], op["seed"])
        elif kind == "rotate_rect":
            op["expect"] = list(u.rotate_rect(*box, clockwise=op["clockwise"]))
        elif kind == "advance_selection":
            u.advance_selection(*box, int(op["n"]))
        elif kind == "step":
            u.step(int(op["n"]))
        elif kind == "set_rule":
            u.rule = op["rule"]
        elif kind == "get_rect":
            op["expect"] = [
                "".join("0123456789abcdefghijklmnopqrstuvwxyz"[v] for v in row)
                for row in u.get_rect(*box)
            ]
        else:
            raise AssertionError(kind)

    def edit_case(name: str, rule: str, ops: list[dict[str, Any]]) -> None:
        d, meta = multi_case(f"edit-{name}", "edit")
        u = MultiStateHashLife(rule)
        for op in ops:
            before = (u.to_macrocell(), u.generation, u.rule)
            try:
                apply(u, op)
            except ValueError:
                assert op.get("error"), op
                assert (u.to_macrocell(), u.generation, u.rule) == before, op
            else:
                assert not op.get("error"), op
        meta.update({"rule": rule, "ops": ops})
        meta.update(_hashlife_entry(d, u, "final"))
        _gap_save(d, meta)

    edit_case(
        "super",
        "B3/S23Super",
        [
            {
                "op": "fill_random",
                "x0": -10,
                "y0": -8,
                "x1": 9,
                "y1": 7,
                "density": 0.4,
                "seed": 81,
            },
            {"op": "set_rect", "x": -3, "y": -3, "mode": "or", "cells": ["0p60", "d00h", "0ec0"]},
            {"op": "set_cell", "x": 12, "y": 0, "state": 25},
            {"op": "set_cell", "x": 13, "y": 0, "state": 26, "error": True},
            {"op": "set_rule", "rule": "LifeHistory", "error": True},  # it lacks state 25
            {"op": "step", "n": "9"},
            {"op": "advance_selection", "x0": -5, "y0": -5, "x1": 4, "y1": 4, "n": "6"},
            {"op": "rotate_rect", "x0": -6, "y0": -4, "x1": 7, "y1": 5, "clockwise": True},
            {"op": "set_rule", "rule": "b36/s23super"},
            {"op": "step", "n": "40"},
            {"op": "get_rect", "x0": -6, "y0": -6, "x1": 6, "y1": 6},
        ],
    )
    edit_case(
        "generations-fill-random",
        "B2/S/C3",
        [
            {"op": "fill_random", "x0": -9, "y0": -6, "x1": 8, "y1": 5, "density": 0.3, "seed": 82},
            {"op": "step", "n": "5"},
            {"op": "fill_random", "x0": 0, "y0": 0, "x1": 3, "y1": 3, "density": 0.6, "seed": 83},
            {"op": "get_rect", "x0": -4, "y0": -4, "x1": 4, "y1": 4},
        ],
    )

    # -- palettes: Super's default palette, frame values and zoom order (render.md) -------
    from heaton_life.render import (
        SUPER_ZOOM_ORDER,
        colormap_palette,
        default_palette,
        default_zoom_order,
        frame_values,
        sample_window,
        super_palette,
    )

    def rgb_png(table: Any) -> bytes:
        buf = io.BytesIO()
        rows = np.asarray(table, dtype=np.uint8).reshape(1, 256, 3)
        Image.fromarray(rows, mode="RGB").save(buf, format="PNG")
        return buf.getvalue()

    palette_output = {"file": "palette.png", "shape": [256, 3]}

    def palette_case(name: str, description: dict[str, Any], cmap: str | None = None) -> None:
        d = directory("render", name)
        world: Any = (
            LifeLike(description["rule"], size=(8, 8))
            if description["family"] == "lifelike"
            else MultiStateHashLife(description["rule"])
        )
        palette = default_palette(world) if cmap is None else colormap_palette(world, cmap)
        (d / "palette.png").write_bytes(rgb_png(palette))
        meta: dict[str, Any] = {
            "kind": "palette",
            "world": description,
            "frame_values": list(frame_values(world)),
            "zoom_order": list(default_zoom_order(world)),
            "output": palette_output,
        }
        if cmap is not None:
            meta["cmap"] = cmap
        save(d, "render", meta)

    palette_case("palette-lifelike-super", {"family": "lifelike", "rule": "B3/S23Super"})
    palette_case(
        "palette-lifelike-super-vonneumann", {"family": "lifelike", "rule": "B2/S013VSuper"}
    )
    palette_case(
        "palette-multistate-super", {"family": "hashlife-multistate", "rule": "B3/S23Super"}
    )
    palette_case(
        "palette-colormap-super-fire", {"family": "lifelike", "rule": "B3/S23Super"}, "fire"
    )
    d = directory("render", "palette-builder-super")
    (d / "palette.png").write_bytes(rgb_png(super_palette()))
    save(d, "render", {"kind": "palette", "builder": {"name": "super"}, "output": palette_output})

    # A window of a world of every state ten generations on: Super's zoom order shows the
    # live and marked cells where lowest first shows envelopes and marked off cells.
    shown = LifeLike("B3/S23Super", size=(32, 24), init=mixed(32, 24, 85), boundary="dead")
    shown.step(10)
    cells = np.asarray(shown.state)
    windows = {}
    for name, order in (
        ("window-super-order", SUPER_ZOOM_ORDER),
        ("window-super-lowest-first", ()),
    ):
        got = sample_window(cells, 0, 0, 32, 24, 8, 6, mode="state", order=order)
        windows[name] = got
        d = directory("render", name)
        (d / "cells.png").write_bytes(gray_png(cells))
        (d / "window.png").write_bytes(gray_png(got))
        save(
            d,
            "render",
            {
                "kind": "window",
                "x0": 0,
                "y0": 0,
                "width": 32,
                "height": 24,
                "out_width": 8,
                "out_height": 6,
                "mode": "state",
                "order": list(order),
                "input": {"file": "cells.png", "shape": list(cells.shape)},
                "output": {"file": "window.png", "shape": [6, 8]},
            },
        )
    assert not np.array_equal(windows["window-super-order"], windows["window-super-lowest-first"])


def write_ltl_palette_cases() -> None:
    """Larger than Life's default palettes (spec/render.md "Default palettes"): phosphor's
    with two states, Generations' of its C with more, under vectors/render/palette-ltl-*/.
    Every case is new."""
    from PIL import Image

    from heaton_life.ca import LargerThanLife
    from heaton_life.render import default_palette, default_zoom_order, frame_values

    def write(name: str, rule: str) -> None:
        world = LargerThanLife(rule, size=(32, 32))
        buf = io.BytesIO()
        Image.fromarray(default_palette(world).reshape(1, 256, 3), mode="RGB").save(
            buf, format="PNG"
        )
        case_dir = VECTOR_ROOT / "render" / name
        case_dir.mkdir(parents=True, exist_ok=True)
        (case_dir / "palette.png").write_bytes(buf.getvalue())
        meta: dict[str, Any] = {
            "spec_version": PALETTE_SPEC_VERSION,
            "family": "render",
            "tier": "bit-exact",
            "kind": "palette",
            "world": {"family": "ltl", "rule": rule},
            "frame_values": list(frame_values(world)),
            "zoom_order": list(default_zoom_order(world)),
            "output": {"file": "palette.png", "shape": [256, 3]},
        }
        (case_dir / "params.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
        print(f"wrote {case_dir.relative_to(REPO_ROOT)}")

    write("palette-ltl-two-states", "R5,C0,M1,S34..58,B34..45,NM")  # Bosco's Rule
    write("palette-ltl-c5", "R2,C5,M0,S3..8,B4..6,NM")


MCELL_SPEC_VERSION = "0.16.0"


def write_mcell_cases() -> None:
    """MCell files (spec/formats.md "MCell"): files of the Life, Generations and Larger than
    Life families read into grids (each with the file the MCell writer makes of it), RLE
    files the writer takes or refuses, measures, the unbounded universes' reads and
    refusals, detection, every refusal's reason under vectors/formats/, and a Generations
    file read into the multi-state universe under vectors/hashlife-multistate/. Every case is
    new; nothing existing changes."""
    import gzip
    import io

    from PIL import Image

    from heaton_life.ca.hashlife import read_universe
    from heaton_life.ca.hashlife.multistate import read_multistate_universe
    from heaton_life.core.rng import Pcg32
    from heaton_life.init import (
        PatternFile,
        PatternMetadata,
        detect_format,
        mcell_encode,
        measure_pattern,
        read_pattern,
        rle_encode,
    )

    def save(family: str, name: str, meta: dict[str, Any]) -> None:
        d = VECTOR_ROOT / family / name
        d.mkdir(parents=True, exist_ok=True)
        full = {"spec_version": MCELL_SPEC_VERSION, "family": family, "tier": "bit-exact"}
        full.update(meta)
        _gap_save(d, full)

    def case_dir(family: str, name: str) -> Path:
        d = VECTOR_ROOT / family / name
        d.mkdir(parents=True, exist_ok=True)
        return d

    def gray_png(arr: Any) -> bytes:
        buf = io.BytesIO()
        Image.fromarray(np.asarray(arr).astype(np.uint8), mode="L").save(buf, format="PNG")
        return buf.getvalue()

    def notes(m: PatternMetadata) -> dict[str, Any]:
        return {"name": m.name, "author": m.author, "comments": list(m.comments)}

    def written(f: PatternFile, trim: bool) -> str | None:
        """The file the MCell writer makes of a read, or None when it refuses."""
        world = None if f.bounded_grid is None or trim else f.bounded_grid
        try:
            return mcell_encode(
                f.cells,
                f.rule or "B3/S23",
                topology=None if world is None else world.topology,
                metadata=f.metadata,
            )
        except ValueError:
            return None

    # -- read: into a grid, and back out through the MCell writer ---------------------------
    def read(name: str, data: bytes, ext: str, *, trim: bool = False, error: bool = False) -> None:
        d = case_dir("formats", f"read-{name}")
        (d / f"input.{ext}").write_bytes(data)
        meta: dict[str, Any] = {
            "kind": "read",
            "input": f"input.{ext}",
            "trim": trim,
            "limit": "default",
        }
        try:
            f = read_pattern(data, trim=trim)
        except ValueError:
            assert error, f"read-{name} was meant to read"
            meta["error"] = True
            save("formats", f"read-{name}", meta)
            return
        assert not error, f"read-{name} was meant to be refused"
        (d / "grid.png").write_bytes(gray_png(f.cells))
        world = None if f.bounded_grid is None or trim else f.bounded_grid
        topology = None if world is None else world.topology
        canonical = rle_encode(f.cells, f.rule or "B3/S23", metadata=f.metadata, topology=topology)
        (d / "canonical.rle").write_text(canonical, encoding="utf-8", newline="\n")
        meta.update(
            {
                "format": f.format,
                "x": _signed_text(f.x),
                "y": _signed_text(f.y),
                "rule": f.rule,
                "generation": decimal_text.digits_of(f.generation),
                "metadata": notes(f.metadata),
                "grid": {"file": "grid.png", "shape": list(f.cells.shape)},
                "canonical": "canonical.rle",
            }
        )
        if f.bounded_grid is not None:
            meta["bounded_grid"] = f.bounded_grid.suffix
        text = written(f, trim)
        if text is None:
            meta["mcell_error"] = True
        else:
            (d / "canonical.mcl").write_text(text, encoding="utf-8", newline="\n")
            meta["mcell"] = "canonical.mcl"
            again = read_pattern(text)  # the round trip
            assert np.array_equal(again.cells, f.cells), name
            assert again.bounded_grid == world, name
        save("formats", f"read-{name}", meta)

    # MCell's own example of the format, from its author's description of .mcl files.
    worms = (
        "#MCell 3.00\n#GAME Generations\n#RULE 3467/25/6\n#SPEED 20\n#BOARD 300x300\n"
        "#WRAP 0\n#D\n#D The universe of Worms.\n#D\n#D Discovered by Mirek Wojtowicz\n"
        "#D 1999.04.08\n"
        "#L ..DE.DED$.CE.E.DD$BDBABBC$.CACCEC$.A.BD.B$..B3C$3.3A$..4A$3.AA31$8.AA$\n"
        "#L 7.4A$7.3A$7.3CB$6.B.DB.A$6.CECCAC$6.CBBABDB$5.DD.E.EC$5.DED.ED\n"
    )
    glider = "#MCell 4.20\n#GAME Life\n#RULE 23/3\n#D A glider\n#L .A$..A$3A\n"
    read("mcell-worms-board", worms.encode(), "mcl")
    read("mcell-worms-trimmed", worms.encode(), "mcl", trim=True)
    read("mcell-life-glider", glider.encode(), "mcl")
    read("mcell-gzip", gzip.compress(glider.encode(), mtime=0), "mcl.gz")
    # No #GAME (Life) and no #RULE (23/3); Life's colors are alive; CRLF line ends.
    read(
        "mcell-life-colored-states",
        b"#MCell 4.20\r\n#CCOLORS 16\r\n#COLORING 2\r\n#L 2.B$A.C$jO2.aB\r\n",
        "mcl",
    )
    read("mcell-life-b0", b"#MCell 4.20\n#GAME Life\n#RULE 8/0\n#L A$.A\n", "mcl")
    read(
        "mcell-generations-two-letter-states",
        b"#MCell 4.20\n#GAME Generations\n#RULE /2/256\n#D every two-letter prefix\n"
        b"#L aA aX bA cB dC eD fE gF hG iH jI j\n#L O0$$.3.X$\n",
        "mcl",
    )
    read(
        "mcell-ltl-board",
        b"#MCell 4.20\n#GAME Larger than Life\n#RULE R5,C30,M1,\n#RULE  S34..58, B34..45,NM\n"
        b"#BOARD 40 X 30\n#L 3aB$$A\n",
        "mcl",
    )
    read(
        "mcell-ltl-plane",
        b"#MCell 4.20\n#GAME larger than life\n#RULE R2,C0,M0,S3..8,B4..6,NN\n#BOARD 12x9\n"
        b"#WRAP 0\n#D von Neumann\n#L 3.A$2.3A$3.A\n",
        "mcl",
    )
    read(
        "mcell-ignored-lines",
        b"\n#MCell 4.20\n\n#SPEED 50\n#PALETTE MCell standard\n"
        b"#DIV #NOISE,act=1,cycl=1,cell=3,stt=1\n#FUTURE something\n#GAME Life\n#RULE 23/36\n"
        b"#BOARD 20x16\n#WRAP 1\n#L 2A$2A\n",
        "mcl",
    )
    read("mcell-empty", b"#MCell 4.20\n#D only a comment\n", "mcl", error=True)
    read("mcell-error-family", b"#MCell 4.20\n#GAME Vote for Life\n#L A\n", "mcl", error=True)
    read("mcell-error-past-board", b"#MCell 4.20\n#BOARD 2x2\n#L 3A\n", "mcl", error=True)
    # RLE files through the MCell writer: metadata as #D lines, a torus, Generations, and
    # the rules and worlds no MCell family or board holds.
    read(
        "rle-to-mcell-metadata",
        b"#N Glider\n#O Someone\n#C first\n#C\nx = 3, y = 3, rule = B3/S23\nbo$2bo$3o!\n",
        "rle",
    )
    read("rle-to-mcell-torus", b"x = 6, y = 4, rule = B36/S23:T6,4\n2bo$3bo$b3o!\n", "rle")
    read("rle-to-mcell-generations", b"x = 4, y = 2, rule = B2/S345/C4\n.ABC$2C!\n", "rle")
    read("rle-to-mcell-error-isotropic", b"x = 3, y = 1, rule = B2a/S23\n3o!\n", "rle")
    read("rle-to-mcell-error-klein", b"x = 4, y = 4, rule = B3/S23:K4*,4\nbo$2bo$3o!\n", "rle")
    read("rle-to-mcell-error-history", b"x = 3, y = 1, rule = B3/S23History\n.AC!\n", "rle")

    # -- measure ------------------------------------------------------------------------------
    def measure(name: str, data: bytes, *, error: bool = False) -> None:
        d = case_dir("formats", f"measure-{name}")
        (d / "input.mcl").write_bytes(data)
        meta: dict[str, Any] = {"kind": "measure", "input": "input.mcl"}
        try:
            e = measure_pattern(data)
        except ValueError:
            assert error, f"measure-{name} was meant to measure"
            meta["error"] = True
            save("formats", f"measure-{name}", meta)
            return
        assert not error, f"measure-{name} was meant to be refused"
        meta.update(
            {
                "format": e.format,
                "width": decimal_text.digits_of(e.width),
                "height": decimal_text.digits_of(e.height),
                "x": _signed_text(e.x),
                "y": _signed_text(e.y),
                "rule": e.rule,
                "generation": decimal_text.digits_of(e.generation),
                "metadata": notes(e.metadata),
                "two_state": e.two_state,
            }
        )
        if e.bounded_grid is not None:
            meta["bounded_grid"] = e.bounded_grid.suffix
        save("formats", f"measure-{name}", meta)

    measure("mcell-worms-board", worms.encode())
    measure("mcell-life-glider", glider.encode())
    measure(
        "mcell-generations-wide",
        b"#MCell 4.20\n#GAME Generations\n#RULE 2/3/4\n#L A99999999999.C$3$B\n",
    )
    measure("mcell-empty", b"#MCell 4.20\n#D only a comment\n")
    measure("mcell-error-board", b"#MCell 4.20\n#BOARD 300\n#L A\n", error=True)
    measure(
        "mcell-error-state",
        b"#MCell 4.20\n#GAME Generations\n#RULE 2/3/4\n#L 9.D\n",
        error=True,
    )

    # -- the two-state universe -----------------------------------------------------------
    def universe(name: str, data: bytes, *, error: bool = False) -> None:
        d = case_dir("formats", f"universe-{name}")
        (d / "input.mcl").write_bytes(data)
        meta: dict[str, Any] = {"kind": "universe", "input": "input.mcl"}
        try:
            found = read_universe(data)
        except ValueError:
            assert error, f"universe-{name} was meant to read"
            meta["error"] = True
            save("formats", f"universe-{name}", meta)
            return
        assert not error, f"universe-{name} was meant to be refused"
        u = found.universe
        meta["format"] = found.format
        meta["metadata"] = notes(found.metadata)
        meta.update(_hashlife_entry(d, u, "state"))
        (d / "with-metadata.mc").write_text(
            u.to_macrocell(found.metadata), encoding="utf-8", newline="\n"
        )
        meta["with_metadata"] = "with-metadata.mc"
        (d / "with-metadata.rle").write_text(
            u.to_rle(found.metadata), encoding="utf-8", newline="\n"
        )
        meta["rle"] = "with-metadata.rle"
        save("formats", f"universe-{name}", meta)

    universe("mcell-life", glider.encode())
    universe(
        "mcell-life-highlife-far",
        b"#MCell 4.20\n#GAME Life\n#RULE 23/36\n#D a replicator\n#L 3.3A$2.A2.A$.A3.A$A3.A$A2.A$3A\n",
    )
    universe("error-mcell-board", b"#MCell 4.20\n#BOARD 64x64\n#L 3A\n", error=True)
    universe(
        "error-mcell-generations",
        b"#MCell 4.20\n#GAME Generations\n#RULE 345/2/4\n#L A\n",
        error=True,
    )
    universe(
        "error-mcell-ltl",
        b"#MCell 4.20\n#GAME Larger than Life\n#RULE R5,C0,M1,S34..58,B34..45,NM\n#L A\n",
        error=True,
    )

    # -- detection ------------------------------------------------------------------------
    inputs = [
        glider.encode(),
        b"\r\n  \n#MCell\n",
        gzip.compress(glider.encode(), mtime=0),
        b"#MCELL 4.20\n#L A\n",
        b"# MCell 4.20\n#L A\n",
    ]
    entries: list[dict[str, Any]] = []
    for data in inputs:
        entries.append({"input": data.hex(), "format": detect_format(data)})
    assert [e["format"] for e in entries] == ["mcell", "mcell", "mcell", "rle", "rle"]
    save("formats", "detect-mcell", {"kind": "detect", "inputs": entries})

    # -- every refusal's reason (spec/formats.md "MCell", "Errors") ---------------------------
    refusals = [
        "#MCell 4.20\n#L A\nA\n",
        "#MCell 4.20\n\n\n#D fine\n  #L A\nx = 3\n",
        "#MCell 4.20\n#GAME Weighted Life\n",
        "#MCell 4.20\n#GAME Rules table\n#RULE 1,0,0\n",
        "#MCell 4.20\n#GAME Cyclic CA\n",
        "#MCell 4.20\n#GAME Special rules\n#RULE WireWorld\n",
        "#MCell 4.20\n#RULE B3/S23\n",
        "#MCell 4.20\n#RULE 23/39\n",
        "#MCell 4.20\n#GAME Life\n#RULE\n",
        "#MCell 4.20\n#GAME Generations\n#RULE B2/S345/C4\n",
        "#MCell 4.20\n#GAME Generations\n#RULE 345/2\n",
        "#MCell 4.20\n#GAME Generations\n#RULE 2/3/1\n",
        "#MCell 4.20\n#GAME Generations\n#RULE 29/3/4\n",
        "#MCell 4.20\n#GAME Larger than Life\n#RULE R5,C0,M1,S34..58\n",
        "#MCell 4.20\n#GAME Larger than Life\n#RULE R11,C0,M1,S34..58,B34..45,NX\n",
        "#MCell 4.20\n#GAME Larger than Life\n",
        "#MCell 4.20\n#BOARD 0x5\n",
        "#MCell 4.20\n#BOARD 30x\n",
        "#MCell 4.20\n#BOARD 2000000001x5\n",
        "#MCell 4.20\n#BOARD 30*30\n",
        "#MCell 4.20\n#WRAP yes\n",
        "#MCell 4.20\n#WRAP 1\n#WRAP 2\n",
        "#MCell 4.20\n#L 2A!\n",
        "#MCell 4.20\n#L A12\n",
        "#MCell 4.20\n#L 3c.\n",
        "#MCell 4.20\n#L kA\n",
        "#MCell 4.20\n#L jP\n",
        "#MCell 4.20\n#L jX\n",
        "#MCell 4.20\n#GAME Generations\n#RULE 2/3/4\n#L ABCD\n",
        "#MCell 4.20\n#GAME Larger than Life\n#RULE 5,34,45,34,58\n#L aA\n",
        "#MCell 4.20\n#BOARD 2x2\n#L 3A\n",
        "#MCell 4.20\n#BOARD 4x4\n#L A$$$$A\n",
        "#MCell 4.20\n#GAME Rug Rule\n#BOARD 0x0\n#WRAP 9\n#L !\n",
    ]
    cases: list[dict[str, Any]] = []
    for text in refusals:
        try:
            read_pattern(text)
        except ValueError as error:
            message = str(error)
            assert message.startswith("invalid MCell file: "), message
            cases.append({"input": text, "message": message})
        else:
            raise AssertionError(f"meant to be refused: {text!r}")
    save("formats", "mcell-reasons", {"kind": "mcell-reasons", "cases": cases})

    # -- the multi-state universe: a Generations file, run on the unbounded plane -------------
    rng = Pcg32(31)
    soup = np.zeros((24, 30), dtype=np.uint8)
    for y in range(24):
        for x in range(30):
            draw = rng.next_u32()
            soup[y, x] = 0 if draw % 5 < 3 else draw % 4
    text = mcell_encode(soup, "B2/S345/C4", metadata=PatternMetadata(comments=("Star Wars",)))
    d = case_dir("hashlife-multistate", "evolve-generations-from-mcell")
    (d / "input.mcl").write_text(text, encoding="utf-8", newline="\n")
    u = read_multistate_universe(text).universe
    assert u.rule == "B2/S345/C4"
    checkpoints = []
    for i, generation in enumerate([0, 1, 10, 40]):
        u.step(generation - u.generation)
        checkpoints.append(_hashlife_entry(d, u, f"state-{i}"))
    save(
        "hashlife-multistate",
        "evolve-generations-from-mcell",
        {"kind": "evolve", "input": "input.mcl", "checkpoints": checkpoints},
    )


STATE_RULE_NAMES_SPEC_VERSION = "0.16.0"


def write_state_rule_name_cases() -> None:
    """State-rule names (spec/hashlife-multistate.md "Names"), under
    vectors/hashlife-multistate/names: each text gives the rule it names (its canonical name
    and states) or the reason it names none, Generations rules with B0 among the refused."""
    from heaton_life.ca.state_rules import try_state_rule

    texts = [
        # The fixed names, ASCII case and end whitespace ignored.
        "WireWorld",
        " wireworld\t",
        "\u3000WIREWORLD\u2028",
        "Langtons-Loops",
        "byl-loop",
        "EVOLOOP",
        "Langtons-Ant",
        "ant-llrr",
        "Ant-RLR",
        # History and Super rules, in every notation.
        "B3/S23History",
        "LifeHistory",
        " lifehistory ",
        "B36/S23History",
        "B2/S34HHistory",
        "b2/s013vhistory",
        "B3/S2-i34qHistory",
        "B3/S23Super",
        "LifeSuper",
        "B2/S34HSuper",
        "MAPARYXfhZofugWaH7oaIDogBZofuhogOiA6IDogIAAgAAWaH7oaIDogGiA6ICAAIAAaIDogIAAgACAAIAAAAAAAASuper",
        # Generations rules, in either spelling.
        "B2/S345/C4",
        "345/2/4",
        "/2/3",
        "B2/S/C256",
        "b2a/s23/c5",
        "B2/S34H/C5",
        # Reason 1: B0, in each family.
        "B03/S23History",
        "B0/S8Super",
        "B0/S6HHistory",
        "B03/S23/C3",
        "23/03/3",
        "B0/S/C256",
        "B0123478/S01234678/C5",
        # Reason 2: Larger than Life.
        "R2,C0,M1,S2..3,B3..3",
        "5,34,45,34,58",
        "r1,c3,m0,s2..3,b3..3,nn",
        # Reason 3: anything else, quoted as given.
        "",
        "B3/S23",
        "B03/S23",
        "Life",
        "Wire World",
        "WireWorld!",
        " it's\t",
        "\u212aireworld",
        "B3/S23/C257",
        "B2/S345/C1",
        "LifeHistory2",
        "B3/S23HistorySuper",
        "Langtons-Loops.rule",
    ]
    cases: list[dict[str, Any]] = []
    for text in texts:
        rule, reason = try_state_rule(text)
        if rule is None:
            cases.append({"input": text, "error": True, "reason": reason})
        else:
            cases.append({"input": text, "canonical": rule.canonical, "states": rule.states})
    assert sum(1 for c in cases if " has B0: " in c.get("reason", "")) == 7
    d = VECTOR_ROOT / "hashlife-multistate" / "names"
    d.mkdir(parents=True, exist_ok=True)
    meta = {
        "spec_version": STATE_RULE_NAMES_SPEC_VERSION,
        "family": "hashlife-multistate",
        "tier": "bit-exact",
        "kind": "names",
        "cases": cases,
    }
    _gap_save(d, meta)


LIVE_AND_MEASURE_SPEC_VERSION = "0.16.0"


def write_live_and_measure_cases() -> None:
    """The multi-state universe's live cells and its measure (spec/hashlife-multistate.md
    "Observables", "Measuring"), under vectors/hashlife-multistate/: edit scripts that ask
    ``live_population`` and ``live_population_in`` under History, Super, Generations and
    Wireworld rules, and ``measure-*`` files measured, then loaded for ``rule_named`` and
    their box."""
    import gzip

    from heaton_life.ca.hashlife import MultiStateHashLife
    from heaton_life.ca.hashlife.multistate import (
        measure_multistate_pattern,
        read_multistate_universe,
    )
    from heaton_life.ca.rulefile import parse_rule_file
    from heaton_life.ca.ruletable import append_rule, starter_rule
    from heaton_life.ca.wireworld import clock_loop
    from heaton_life.init import rle_encode

    def case(name: str, kind: str) -> tuple[Path, dict[str, Any]]:
        d = VECTOR_ROOT / "hashlife-multistate" / name
        d.mkdir(parents=True, exist_ok=True)
        return d, {
            "spec_version": LIVE_AND_MEASURE_SPEC_VERSION,
            "family": "hashlife-multistate",
            "tier": "bit-exact",
            "kind": kind,
        }

    def digits36(rows: list[str]) -> NDArray[np.uint8]:
        return np.array([[int(c, 36) for c in r] for r in rows], np.uint8)

    def apply(u: MultiStateHashLife, op: dict[str, Any]) -> None:
        kind = op["op"]
        box = tuple(op[k] for k in ("x0", "y0", "x1", "y1") if k in op)
        if kind == "set_cell":
            u.set_cell(op["x"], op["y"], op["state"])
        elif kind == "set_rect":
            u.set_rect(op["x"], op["y"], digits36(op["cells"]), op["mode"])
        elif kind == "step":
            u.step(int(op["n"]))
        elif kind == "set_rule":
            u.rule = op["rule"]
        elif kind == "live_population":
            op["expect"] = decimal_text.digits_of(u.live_population)
        elif kind == "live_population_in":
            cells = u.get_rect(*box)
            odd = u.rule.endswith(("History", "Super"))
            count = u.live_population_in(*box)
            assert count == int(np.count_nonzero(cells & 1 if odd else cells)), op
            op["expect"] = decimal_text.digits_of(count)
        else:
            raise AssertionError(kind)

    def edit_case(name: str, rule: str, ops: list[dict[str, Any]]) -> None:
        d, meta = case(f"edit-live-population-{name}", "edit")
        u = MultiStateHashLife(rule)
        for op in ops:
            apply(u, op)
        meta.update({"rule": rule, "ops": ops})
        meta.update(_hashlife_entry(d, u, "final"))
        _gap_save(d, meta)

    glider = ["010", "001", "111"]
    edit_case(
        "history",
        "B3/S23History",
        [
            {"op": "set_rect", "x": 0, "y": 0, "mode": "copy", "cells": glider},
            {"op": "set_rect", "x": 20, "y": -6, "mode": "copy", "cells": ["35", "46", "53"]},
            {"op": "live_population"},
            {"op": "step", "n": "40"},
            {"op": "live_population"},
            {"op": "live_population_in", "x0": 0, "y0": 0, "x1": 9, "y1": 9},
            {"op": "live_population_in", "x0": 8, "y0": 8, "x1": 14, "y1": 14},
            {"op": "live_population_in", "x0": 19, "y0": -7, "x1": 30, "y1": -3},
            {"op": "set_rule", "rule": "B3/S23Super"},
            {"op": "live_population"},
            {"op": "set_rule", "rule": "B3/S23/C7"},
            {"op": "live_population"},
            {"op": "live_population_in", "x0": 0, "y0": 0, "x1": 9, "y1": 9},
        ],
    )
    edit_case(
        "super",
        "B3/S23Super",
        [
            {"op": "set_rect", "x": -4, "y": -4, "mode": "copy", "cells": ["0d0", "00f", "hjl"]},
            {"op": "set_rect", "x": 6, "y": 0, "mode": "copy", "cells": ["79b", "8ac", "egi"]},
            {"op": "set_rect", "x": -9, "y": 5, "mode": "copy", "cells": ["k", "m", "o", "p"]},
            {"op": "live_population"},
            {"op": "live_population_in", "x0": 6, "y0": 0, "x1": 8, "y1": 2},
            {"op": "step", "n": "12"},
            {"op": "live_population"},
            {"op": "live_population_in", "x0": -9, "y0": -9, "x1": 2, "y1": 9},
            {"op": "live_population_in", "x0": 3, "y0": -9, "x1": 20, "y1": 9},
        ],
    )
    edit_case(
        "generations",
        "B2/S345/C4",
        [
            {"op": "set_rect", "x": -2, "y": -2, "mode": "copy", "cells": ["1203", "0111", "3210"]},
            {"op": "step", "n": "6"},
            {"op": "live_population"},
            {"op": "live_population_in", "x0": -3, "y0": -3, "x1": 1, "y1": 1},
        ],
    )
    wire = clock_loop((12, 12))
    edit_case(
        "wireworld",
        "WireWorld",
        [
            {
                "op": "set_rect",
                "x": 0,
                "y": 0,
                "mode": "copy",
                "cells": ["".join(str(v) for v in row) for row in wire],
            },
            {"op": "step", "n": "3"},
            {"op": "live_population"},
            {"op": "live_population_in", "x0": 0, "y0": 0, "x1": 5, "y1": 5},
        ],
    )

    def measure_case(
        name: str, data: bytes, file: str, rule: str | None = None, error: bool = False
    ) -> None:
        d, meta = case(f"measure-{name}", "measure")
        (d / file).write_bytes(data)
        meta["input"] = file
        if rule is not None:
            meta["rule"] = rule
        if error:
            for function in (measure_multistate_pattern, read_multistate_universe):
                try:
                    function(data, rule=rule)  # type: ignore[operator]
                except ValueError:
                    continue
                raise AssertionError(f"{name}: {function.__name__} took it")
            meta["error"] = True
            _gap_save(d, meta)
            return
        extent = measure_multistate_pattern(data, rule=rule)
        read = read_multistate_universe(data, rule=rule)
        box = read.universe.bounding_box()
        if box is None:
            assert (extent.width, extent.height, extent.x, extent.y) == (0, 0, 0, 0), name
        else:
            x0, y0, x1, y1 = box
            assert (extent.x, extent.y) == (x0, y0), name
            assert (extent.width, extent.height) == (x1 - x0 + 1, y1 - y0 + 1), name
        assert extent.rule == (read.universe.rule if read.rule_named else None), name
        meta["extent"] = {
            "format": extent.format,
            "width": decimal_text.digits_of(extent.width),
            "height": decimal_text.digits_of(extent.height),
            "x": _signed_text(extent.x),
            "y": _signed_text(extent.y),
            "rule": extent.rule,
            "generation": decimal_text.digits_of(extent.generation),
            "metadata": {
                "name": extent.metadata.name,
                "author": extent.metadata.author,
                "comments": list(extent.metadata.comments),
            },
            "two_state": extent.two_state,
        }
        meta["rule_named"] = read.rule_named
        _gap_save(d, meta)

    def text(value: str) -> bytes:
        return value.encode("utf-8")

    measure_case(
        "macrocell-super",
        text(
            "[M2] (example 1.0)\n#R LifeSuper\n#G 7\n#N Labels\n#O Someone\n#C Every kind\n"
            "1 13 25 24 0\n1 9 10 6 1\n2 1 0 2 1\n3 0 3 0 0\n"
        ),
        "input.mc",
    )
    measure_case("macrocell-lone-leaf", text("[M2]\n#R wireworld\n#G 3\n1 0 3 0 2\n"), "input.mc")
    measure_case("macrocell-empty", text("[M2]\n#R B2/S345/C4\n1 0 0 0 0\n2 1 1 1 1\n"), "input.mc")
    measure_case(
        "macrocell-two-state-leaves-no-rule",
        text("[M2]\n$$..*$...*$.***$\n4 0 0 1 0\n5 2 0 0 2\n"),
        "input.mc",
    )
    measure_case(
        "macrocell-no-rule-reader-rule",
        text("[M2]\n1 0 5 0 3\n2 0 1 0 0\n"),
        "input.mc",
        rule="B3/S23History",
    )
    far = ["[M2]", "#R WireWorld", "1 0 3 0 0"] + [f"{k} {k - 1} 0 0 0" for k in range(2, 81)]
    measure_case("macrocell-far", text("\n".join(far) + "\n"), "input.mc")
    wire_universe = MultiStateHashLife()
    wire_universe.set_rect(-1000, 77, clock_loop((16, 16)))
    wire_universe.step(5)
    measure_case(
        "macrocell-gzip", gzip.compress(text(wire_universe.to_macrocell()), mtime=0), "input.mc.gz"
    )
    measure_case(
        "rle-generations",
        text("#CXRLE Pos=-4,7 Gen=12\n#N Rings\nx = 9, y = 4, rule = B2/S345/C4\n3.CBA$$.2C$9.!"),
        "input.rle",
    )
    measure_case(
        "rle-no-rule-reader-rule",
        text("x = 4, y = 3\n$2bE$3bA!"),
        "input.rle",
        rule="B3/S23History",
    )
    measure_case("rle-zero-runs", text("x = 5, y = 1, rule = WireWorld\n0C2.A0B!"), "input.rle")
    byl = starter_rule("Byl-Loop")
    mine = parse_rule_file(byl.text.replace("@RULE Byl-Loop", "@RULE My-Byl", 1))
    from heaton_life.ca.ruletable import starter_pattern

    loop = starter_pattern("Byl-Loop")
    measure_case(
        "rle-appended-rule", text(append_rule(rle_encode(loop, "My-Byl"), mine)), "input.rle"
    )
    measure_case(
        "mcell-generations",
        text("#MCell 4.20\n#GAME Generations\n#RULE 345/2/4\n#D Sparks\n#L 3.A$.BC$$2.A\n"),
        "input.mcl",
    )
    measure_case(
        "error-unknown-rule", text("[M2]\n#R Nothing\n1 0 1 0 0\n"), "input.mc", error=True
    )
    measure_case("error-life-rule", text("[M2]\n#R B3/S23\n1 0 1 0 0\n"), "input.mc", error=True)
    measure_case(
        "error-no-rule-state-past-wireworld", text("[M2]\n1 0 5 0 0\n"), "input.mc", error=True
    )
    measure_case(
        "error-state-past-the-rule",
        text("x = 2, y = 1, rule = WireWorld\nAD!"),
        "input.rle",
        error=True,
    )
    measure_case(
        "error-bounded",
        text("x = 3, y = 1, rule = WireWorld:T30,20\nCBA!"),
        "input.rle",
        error=True,
    )
    measure_case(
        "error-mcell-board",
        text("#MCell 4.20\n#GAME Generations\n#RULE 345/2/4\n#BOARD 20x20\n#L A\n"),
        "input.mcl",
        error=True,
    )
    measure_case("error-plaintext", text("!Name: dots\n.O.\n"), "input.cells", error=True)


RULE_FILE_AND_CONVERT_SPEC_VERSION = "0.16.0"


def write_rule_file_and_convert_cases() -> None:
    """Macrocell files that carry a rule table outside the starter set (spec/ruletable.md
    "Files", spec/macrocell.md "Multi-state files"), and Life-like worlds converted between
    the engines (spec/hashlife-multistate.md "Converting between the engines"), under
    vectors/hashlife-multistate/."""
    from heaton_life.ca.hashlife import HashLife, MultiStateHashLife, read_universe
    from heaton_life.ca.hashlife.multistate import (
        measure_multistate_pattern,
        read_multistate_universe,
    )
    from heaton_life.ca.rulefile import parse_rule_file
    from heaton_life.ca.rulestring import try_compile_rule
    from heaton_life.ca.ruletable import append_rule, starter_pattern, starter_rule
    from heaton_life.ca.wireworld import clock_loop

    def case(name: str, kind: str) -> tuple[Path, dict[str, Any]]:
        d = VECTOR_ROOT / "hashlife-multistate" / name
        d.mkdir(parents=True, exist_ok=True)
        return d, {
            "spec_version": RULE_FILE_AND_CONVERT_SPEC_VERSION,
            "family": "hashlife-multistate",
            "tier": "bit-exact",
            "kind": kind,
        }

    mine = parse_rule_file(
        starter_rule("Byl-Loop").text.replace("@RULE Byl-Loop", "@RULE My-Byl", 1)
    )
    loop = MultiStateHashLife(mine)
    loop.set_rect(-3, 2, starter_pattern("Byl-Loop"))
    loop.step(9)
    carried = append_rule(loop.to_macrocell(), mine)

    # -- a Macrocell file carrying its rule ---------------------------------------------------
    d, meta = case("macrocell-ruletable-appended", "macrocell")
    (d / "input.mc").write_text(carried, encoding="utf-8", newline="\n")
    u = MultiStateHashLife.from_macrocell(carried)
    assert u.rule == "My-Byl"
    meta.update({"input": "input.mc", **_hashlife_entry(d, u, "state"), "rle": "canonical.rle"})
    (d / "canonical.rle").write_text(u.to_rle(), encoding="utf-8", newline="\n")
    _gap_save(d, meta)

    wire = MultiStateHashLife()
    wire.set_rect(0, 0, clock_loop((12, 12)))
    other = append_rule(wire.to_macrocell(), mine)  # #R names WireWorld: the rule is skipped
    d, meta = case("macrocell-ruletable-appended-not-named", "macrocell")
    (d / "input.mc").write_text(other, encoding="utf-8", newline="\n")
    u = MultiStateHashLife.from_macrocell(other)
    assert u.rule == "WireWorld"
    meta.update({"input": "input.mc", **_hashlife_entry(d, u, "state"), "rle": "canonical.rle"})
    (d / "canonical.rle").write_text(u.to_rle(), encoding="utf-8", newline="\n")
    _gap_save(d, meta)

    broken = "[M2]\n#R My-Byl\n1 0 1 0 0\n@RULE My-Byl\n@TABLE\nn_states:2\nnonsense\n"
    d, meta = case("macrocell-error-appended-not-a-rule-file", "macrocell")
    (d / "input.mc").write_text(broken, encoding="utf-8", newline="\n")
    try:
        MultiStateHashLife.from_macrocell(broken)
    except ValueError:
        pass
    else:
        raise AssertionError("a broken rule file read")
    meta.update({"input": "input.mc", "error": True})
    _gap_save(d, meta)

    d, meta = case("evolve-ruletable-macrocell-appended", "evolve")
    (d / "input.mc").write_text(carried, encoding="utf-8", newline="\n")
    u = read_multistate_universe(carried).universe
    checkpoints = []
    for gen in [9, 60, 151]:
        u.step(gen - u.generation)
        checkpoints.append(_hashlife_entry(d, u, f"state-{gen}"))
    meta.update({"input": "input.mc", "checkpoints": checkpoints})
    _gap_save(d, meta)

    d, meta = case("measure-macrocell-appended-rule", "measure")
    (d / "input.mc").write_text(carried, encoding="utf-8", newline="\n")
    extent = measure_multistate_pattern(carried)
    read = read_multistate_universe(carried)
    box = read.universe.bounding_box()
    assert box is not None and (extent.x, extent.y) == box[:2] and extent.rule == "My-Byl"
    meta["input"] = "input.mc"
    meta["extent"] = {
        "format": extent.format,
        "width": decimal_text.digits_of(extent.width),
        "height": decimal_text.digits_of(extent.height),
        "x": _signed_text(extent.x),
        "y": _signed_text(extent.y),
        "rule": extent.rule,
        "generation": decimal_text.digits_of(extent.generation),
        "metadata": {"name": None, "author": None, "comments": []},
        "two_state": extent.two_state,
    }
    meta["rule_named"] = read.rule_named
    _gap_save(d, meta)

    # -- converting between the engines -------------------------------------------------------
    def convert_case(
        name: str, source: str, file: str, kind: str, rule: str, error: bool = False
    ) -> None:
        d, meta = case(f"convert-{name}", "convert")
        (d / file).write_text(source, encoding="utf-8", newline="\n")
        meta.update({"input": file, "from": kind, "rule": rule})
        data = source.encode("utf-8")
        u: HashLife | MultiStateHashLife = (
            read_universe(data).universe
            if kind == "two-state"
            else read_multistate_universe(data).universe
        )
        two_state, _ = try_compile_rule(rule, presets=False)
        try:
            out: HashLife | MultiStateHashLife = (
                u.to_multistate(rule)
                if isinstance(u, HashLife) or two_state is None
                else u.to_two_state(rule)
            )
        except ValueError:
            assert error, name
            meta["error"] = True
            _gap_save(d, meta)
            return
        assert not error, name
        assert out.generation == u.generation, name
        meta.update(_hashlife_entry(d, out, "state"))
        _gap_save(d, meta)

    from heaton_life.core.rng import Pcg32

    draws = Pcg32(41).fill_u32(40 * 24)
    soup = HashLife("B36/S23")
    soup.set_rect(-20, -12, (draws < np.uint32(1503238554)).astype(np.uint8).reshape(24, 40))
    soup.step(23)
    convert_case("two-state-to-history", soup.to_rle(), "input.rle", "two-state", "B36/S23History")
    far = ["[M2]", "#R B3/S23", "#G 1234", "$$..*$...*$.***$", "4 1 0 0 0"]
    far += [f"{k} {k - 3} 0 0 0" for k in range(5, 71)]
    convert_case(
        "two-state-to-super-far", "\n".join(far) + "\n", "input.mc", "two-state", "LifeSuper"
    )
    history = MultiStateHashLife("B3/S23History")
    history.set_rect(0, 0, np.array([[0, 1, 0], [0, 0, 1], [1, 1, 1]], np.uint8))
    history.set_rect(12, -4, np.array([[3, 5, 0], [4, 6, 0], [0, 3, 3]], np.uint8))
    history.step(30)
    convert_case("history-to-two-state", history.to_macrocell(), "input.mc", "multistate", "B3/S23")
    convert_case(
        "history-to-super", history.to_macrocell(), "input.mc", "multistate", "B3/S23Super"
    )
    sup = MultiStateHashLife("B3/S23Super")
    sup.set_rect(-6, 0, np.arange(26, dtype=np.uint8).reshape(2, 13))
    sup.step(3)
    convert_case("super-to-history", sup.to_macrocell(), "input.mc", "multistate", "B3/S23History")
    convert_case(
        "super-to-two-state-lone-leaf",
        "[M2]\n#R LifeSuper\n#G 5\n1 0 25 13 2\n",
        "input.mc",
        "multistate",
        "B36/S23",
    )
    convert_case(
        "two-state-b0-even-generation",
        "#CXRLE Pos=0,0 Gen=2\nx = 3, y = 1, rule = B0/S\n3o!\n",
        "input.rle",
        "two-state",
        "B3/S23History",
    )
    convert_case(
        "error-generations-to-two-state",
        "[M2]\n#R B2/S/C3\n1 0 1 2 0\n",
        "input.mc",
        "multistate",
        "B3/S23",
        error=True,
    )
    convert_case(
        "error-two-state-to-generations",
        "x = 2, y = 1, rule = B3/S23\n2o!\n",
        "input.rle",
        "two-state",
        "B2/S/C3",
        error=True,
    )
    convert_case(
        "error-history-to-wireworld",
        "[M2]\n#R LifeHistory\n1 0 1 2 0\n",
        "input.mc",
        "multistate",
        "WireWorld",
        error=True,
    )
    convert_case(
        "error-background-alive",
        "#CXRLE Pos=0,0 Gen=3\nx = 3, y = 1, rule = B0/S\n3o!\n",
        "input.rle",
        "two-state",
        "B3/S23History",
        error=True,
    )
    convert_case(
        "error-target-background-alive",
        "[M2]\n#R LifeHistory\n#G 3\n1 0 1 2 0\n",
        "input.mc",
        "multistate",
        "B0/S",
        error=True,
    )


CARRIED_RULE_SPEC_VERSION = "0.16.0"


def write_carried_rule_cases() -> None:
    """A rule carried after a pattern has one text, whichever file carries it
    (spec/ruletable.md "Files"): RLE or Macrocell, with LF, CRLF or CR line ends, gzipped or
    not, under vectors/hashlife-multistate/carried-rule-*."""
    import gzip

    from heaton_life.ca.hashlife import MultiStateHashLife, read_multistate_universe
    from heaton_life.ca.rulefile import RuleTable, parse_rule_file
    from heaton_life.ca.ruletable import append_rule, embedded_rule, starter_pattern, starter_rule
    from heaton_life.init.formats import recognize

    mine = parse_rule_file(
        starter_rule("Byl-Loop").text.replace("@RULE Byl-Loop", "@RULE My-Byl", 1)
    )
    u = MultiStateHashLife(mine)
    u.set_rect(-3, 2, starter_pattern("Byl-Loop"))
    u.step(9)
    macrocell = append_rule(u.to_macrocell(), mine)
    rle = append_rule(u.to_rle(), mine)
    assert macrocell.endswith("\n") and rle.endswith("\n")

    def carried_case(name: str, inputs: dict[str, bytes], text: str) -> None:
        d = VECTOR_ROOT / "hashlife-multistate" / f"carried-rule-{name}"
        d.mkdir(parents=True, exist_ok=True)
        for file, data in inputs.items():
            (d / file).write_bytes(data)
            rule = read_multistate_universe(data).universe.state_rule
            assert isinstance(rule, RuleTable) and rule.text == text, (name, file)
            carried = embedded_rule(recognize(data).text)
            assert carried is not None and carried.text == text, (name, file)
        (d / "rule.txt").write_bytes(text.encode("utf-8"))
        meta = {
            "spec_version": CARRIED_RULE_SPEC_VERSION,
            "family": "hashlife-multistate",
            "tier": "bit-exact",
            "kind": "carried-rule",
            "inputs": list(inputs),
            "rule_text": "rule.txt",
        }
        _gap_save(d, meta)

    def crlf(text: str) -> str:
        return text.replace("\n", "\r\n")

    def cr(text: str) -> str:
        return text.replace("\n", "\r")

    carried_case(
        "every-carrier",
        {
            "input.mc": macrocell.encode(),
            "input-crlf.mc": crlf(macrocell).encode(),
            "input-cr.mc": cr(macrocell).encode(),
            "input.mc.gz": gzip.compress(macrocell.encode(), mtime=0),
            "input.rle": rle.encode(),
            "input-crlf.rle": crlf(rle).encode(),
            "input-cr.rle": cr(rle).encode(),
        },
        mine.text,
    )
    carried_case(
        "no-final-line-end",
        {"input.mc": macrocell.rstrip("\n").encode(), "input.rle": rle.rstrip("\n").encode()},
        mine.text.rstrip("\n"),
    )


if __name__ == "__main__":
    main()
