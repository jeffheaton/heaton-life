"""Serializable PCG32 following Heaton Life's XSH-RR contract."""

from __future__ import annotations

import math

from heaton_life.core import detmath


class Pcg32:
    mask = (1 << 64) - 1

    def __init__(self, seed: int, sequence: int) -> None:
        self.increment = (sequence << 1) | 1
        self.state = 0
        self.next_word()
        self.state = (self.state + seed) & self.mask
        self.next_word()

    def next_word(self) -> int:
        old = self.state
        self.state = (old * 6364136223846793005 + self.increment) & self.mask
        shifted = (((old >> 18) ^ old) >> 27) & 0xFFFFFFFF
        rotation = old >> 59
        return ((shifted >> rotation) | (shifted << ((-rotation) & 31))) & 0xFFFFFFFF

    def uniform(self) -> float:
        return (self.next_word() + 0.5) / 4294967296.0

    def wait(self, mean_years: int) -> int:
        return max(1, math.ceil(-detmath.log(self.uniform()) * mean_years))
