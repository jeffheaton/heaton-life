"""Reproducible CPU timings and same-runtime checksums for spec/lenia-performance.md."""

import csv
import hashlib
import math
import platform
import statistics
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import numpy as np

from heaton_life.lenia import (
    ClassicLenia,
    FlowLenia,
    LeniaCatalog,
    LeniaRule,
    LeniaSearch,
    LeniaSearchRecipe,
    expanded_example,
    write_lenia_experiment,
    write_lenia_search,
)


def peak_mib() -> float | None:
    if sys.platform == "win32":
        return None
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
        1048576 if sys.platform == "darwin" else 1024
    )


def measure(run: Callable[[], Any], count: int) -> tuple[Any, list[float]]:
    ms = []
    result = None
    for _ in range(count):
        started = time.perf_counter_ns()
        result = run()
        ms.append((time.perf_counter_ns() - started) / 1e6)
    return result, ms


def main() -> None:
    print(
        f"Python {platform.python_version()}, NumPy {np.__version__}, {platform.machine()}",
        file=sys.stderr,
    )
    writer = csv.writer(sys.stdout)
    writer.writerow(
        [
            "case",
            "operation",
            "workers",
            "samples",
            "median_ms",
            "p95_ms",
            "peak_rss_mib",
            "allocated_bytes",
            "sha256",
        ]
    )

    def report(name: str, op: str, ms: list[float], data: bytes = b"", workers: int = 1) -> None:
        writer.writerow(
            (
                name,
                op,
                workers,
                len(ms),
                statistics.median(ms),
                sorted(ms)[math.ceil(0.95 * len(ms)) - 1],
                peak_mib(),
                None,
                hashlib.sha256(data).hexdigest() if data else "",
            )
        )
        sys.stdout.flush()

    catalog, times = measure(LeniaCatalog.builtin, 1)
    assert len(catalog.entries) == 530
    report("catalog", "cold", times, "".join(s.id for s in catalog.entries).encode())
    orbium = catalog.get("chan-5eee3cb8e158551d")
    world, times = measure(orbium.create_world, 1)
    report("catalog", "first_world", times, world.state.tobytes())
    world, times = measure(orbium.create_world, 11)
    report("catalog", "reopen", times, world.state.tobytes())

    cases: list[tuple[str, Callable[[], Any]]] = [
        ("classic128", lambda: ClassicLenia(size=(128, 128))),
        ("classic256", lambda: ClassicLenia(size=(256, 256))),
        ("classic512", lambda: ClassicLenia(size=(512, 512))),
        ("classic320x192", lambda: ClassicLenia(size=(320, 192))),
        ("classic1024", lambda: ClassicLenia(size=(1024, 1024))),
        ("expanded256", lambda: expanded_example(3)),
        ("flow128", lambda: FlowLenia(size=(128, 128))),
        ("local64", FlowLenia.example),
    ]
    for name, create in cases:
        world, times = measure(create, 1)
        report(name, "create", times, world.state.tobytes())
        preview, times = measure(world.preview_step, 1)
        report(name, "first_preview", times, preview.next_state.tobytes())
        preview, times = measure(world.preview_step, 7)
        report(name, "preview", times, preview.next_state.tobytes())
        del preview
        world.step(3)
        _, times = measure(world.step, 21)
        report(name, "step", times, write_lenia_experiment(world))
        if name == "classic256":
            samples = []
            for r in range(14, 25):
                _, times = measure(
                    lambda r=r, world=world: world.reconfigure(LeniaRule(r, 0.15, 0.017, 0.1)), 1
                )
                samples.extend(times)
            report(name, "kernel_rebuild", samples, world.preview_step().next_state.tobytes())
        del world

    for name, source in [
        ("classic128", ClassicLenia(size=(128, 128))),
        ("expanded128", expanded_example(size=(128, 128))),
    ]:
        recipe = LeniaSearchRecipe(source, 3, 8, 2, 2, rounds=2, batch_size=4, mutate_cells=True)
        reference = None
        for workers in (1, 4):

            def sweep(recipe: LeniaSearchRecipe = recipe, workers: int = workers) -> bytes:
                return write_lenia_search(LeniaSearch(recipe).run(workers))

            saved, times = measure(sweep, 3)
            assert reference is None or saved == reference
            reference = saved
            report(name, "search", times, saved, workers)
    recipe = LeniaSearchRecipe(orbium.create_world(), 3, 512, 16, 4)
    delays = []
    for _ in range(5):
        event = threading.Event()
        session = LeniaSearch(recipe)
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(session.advance, 4, cancel=event)
            time.sleep(0.005)
            start = time.perf_counter_ns()
            event.set()
            committed = pending.result()
            delays.append((time.perf_counter_ns() - start) / 1e6)
            if committed or session.completed:
                raise RuntimeError("A canceled batch committed")
    report("orbium256", "cancel", delays, workers=4)


if __name__ == "__main__":
    main()
