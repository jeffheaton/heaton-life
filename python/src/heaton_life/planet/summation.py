"""Left-to-right sums, the order the .NET port accumulates in (C# ``PlanetMath.Sum``).

Python 3.12 and later sum exact ``float`` values with compensation, so the builtin ``sum``
gives a different last bit from Python 3.11 and from .NET. A last bit can decide a later
founder opportunity or the order of two settlements, so every sum in the Planets rules
goes through ``ordered_sum``: one add at a time from ``start``, as Python 3.11 does.
Integer sums are unchanged.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, overload


@overload
def ordered_sum(values: Iterable[int], start: int = 0) -> int: ...
@overload
def ordered_sum(values: Iterable[float], start: float = 0) -> float: ...
@overload
def ordered_sum(values: Iterable[Any], start: Any = 0) -> Any: ...


def ordered_sum(values: Iterable[Any], start: Any = 0) -> Any:
    total = start
    for value in values:
        total = total + value
    return total
