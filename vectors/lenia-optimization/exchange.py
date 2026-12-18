"""Generate or check standalone Python/Unity checkpoints in a scratch folder."""

import argparse
from pathlib import Path

from heaton_life.lenia import (
    FlowLenia,
    LeniaCatalog,
    LeniaCourse,
    LeniaSearch,
    LeniaSearchOptions,
    LeniaSearchRecipe,
    LeniaVolumeCatalog,
    expanded_example,
    read_lenia_search,
    write_lenia_search,
)


def verify(expected: LeniaSearch, file: Path, count: int = 33) -> None:
    actual = read_lenia_search(file.read_bytes())
    assert actual.complete and actual.completed == expected.completed == count
    assert actual.recipe.family == expected.recipe.family
    assert actual.recipe.channel == expected.recipe.channel
    assert actual.recipe.interaction == expected.recipe.interaction
    assert actual.recipe.volume_source_id == expected.recipe.volume_source_id
    assert actual.recipe.options == expected.recipe.options
    assert actual.recipe.seed == expected.recipe.seed
    assert actual.recipe.validation_seeds == expected.recipe.validation_seeds
    assert actual.best is not None and expected.best is not None
    assert actual.best.id == expected.best.id
    assert [r.id for r in actual.elites] == [r.id for r in expected.elites]
    for a, b in zip(actual.results, expected.results, strict=True):
        assert a.id == b.id and actual.lineage(a.id) == expected.lineage(b.id)
        assert a.rule == b.rule and a.candidate.cell_index == b.candidate.cell_index
        assert actual.bin_for(a) == expected.bin_for(b)
        for seed in (None, *actual.recipe.validation_seeds):
            if actual.recipe.is_volume:
                left = (
                    a.create_volume()
                    if seed is None
                    else a.candidate.create_validation_volume(seed)
                )
                right = (
                    b.create_volume()
                    if seed is None
                    else b.candidate.create_validation_volume(seed)
                )
            else:
                left = (
                    a.create_world() if seed is None else a.candidate.create_validation_world(seed)
                )
                right = (
                    b.create_world() if seed is None else b.candidate.create_validation_world(seed)
                )
                if actual.recipe.is_extended_flow:
                    assert isinstance(left, FlowLenia) and isinstance(right, FlowLenia)
                    assert left.same_environment(right)
            assert left.generation == right.generation
            assert left.state.shape == right.state.shape
            assert left.state.tobytes() == right.state.tobytes()
        assert abs(a.score - b.score) <= 1e-6


def spatial(inputs: Path, returned: Path | None) -> None:
    for name in ("volume", "flow"):
        paused = inputs / f"{name}-py.hsearch"
        complete = inputs / f"{name}-full.hsearch"
        if returned is None:
            world = (
                LeniaVolumeCatalog.builtin().get("chan3d-003").create_world((32, 32, 32))
                if name == "volume"
                else LeniaCourse.create(LeniaCourse.published(), 3)
            )
            options = LeniaSearchOptions("cma_me", "speed", "mass", 5, True, (3, 2, 1))
            search = LeniaSearch(
                LeniaSearchRecipe(
                    world,
                    options=options,
                    size=3,
                    horizon=8,
                    warmup=2,
                    interval=2,
                    rounds=1,
                    batch_size=4,
                    mutate_cells=True,
                )
            )
            while search.completed < 9:
                search.advance(2)
            assert search.completed == 9
            paused.write_bytes(write_lenia_search(search))
            complete.write_bytes(write_lenia_search(search.run(2)))
        else:
            expected = read_lenia_search(complete.read_bytes())
            verify(expected, returned / f"{name}-app.hsearch", 13)
        print(name, "passed" if returned else "created")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "inputs", type=Path, help="New checkpoint directory or original inputs for verification"
    )
    parser.add_argument(
        "--returned", type=Path, help="Verify completed files from the Unity Editor"
    )
    parser.add_argument(
        "--spatial",
        action="store_true",
        help="Use the 3D Classic and extended Flow PlayMode fixtures",
    )
    args = parser.parse_args()
    if args.returned is None:
        args.inputs.mkdir(parents=True, exist_ok=False)
    if args.spatial:
        spatial(args.inputs, args.returned)
        return
    for profile in ["classic", "expanded"]:
        for method in ["map_elites", "cma_me"]:
            name = f"{profile}-{method}"
            paused = args.inputs / f"{name}-py.hsearch"
            complete = args.inputs / f"{name}-py-full.hsearch"
            if args.returned is None:
                classic = profile == "classic"
                w = (
                    LeniaCatalog.builtin().get("chan-d6475252fc81b1c0").create_world((64, 64))
                    if classic
                    else expanded_example(3, size=(128, 128))
                )
                options = LeniaSearchOptions(method, "speed", "mass", 5, True, (3, 2, 1))
                s = LeniaSearch(
                    LeniaSearchRecipe(
                        w,
                        options=options,
                        size=3,
                        rounds=6,
                        batch_size=4,
                        horizon=12,
                        warmup=4,
                        interval=2,
                        mutate_cells=True,
                        channel=0 if classic else 2,
                        interaction=0 if classic else 4,
                    )
                )
                while s.completed < 17:
                    s.advance(2)
                assert s.completed == 17
                paused.write_bytes(write_lenia_search(s))
                complete.write_bytes(write_lenia_search(s.run(2)))
            else:
                expected = read_lenia_search(complete.read_bytes())
                verify(expected, args.returned / f"{name}-unity.hsearch")
                if name == "classic-cma_me":
                    verify(expected, args.returned / f"{name}-app.hsearch")
            print(name, "passed" if args.returned else "created")


if __name__ == "__main__":
    main()
