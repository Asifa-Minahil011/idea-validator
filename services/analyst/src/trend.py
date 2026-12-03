"""Trend slope and niche labels. Pure functions, no I/O."""
import numpy as np


def slope(counts: list[int]) -> float:
    """Monthly growth as a fraction of the mean count (0.1 = +10% of average per month)."""
    if len(counts) < 3:
        return 0.0
    mean = float(np.mean(counts))
    if mean == 0:
        return 0.0
    return float(np.polyfit(np.arange(len(counts)), np.array(counts, float), 1)[0] / mean)


def label(s: float, size: int, median_size: float, rise: float = 0.10, big: float = 1.5) -> str:
    if s >= rise:
        return "rising"
    if size >= big * median_size:
        return "saturated"
    return "flat"
