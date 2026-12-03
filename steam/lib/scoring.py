"""Knapsack value for a game: review quality (Wilson lower bound) times popularity.

Popularity is log10(1 + players online) / log10(1 + PLAYERS_REFERENCE), capped at 1,
so a game with PLAYERS_REFERENCE or more players online counts fully and a game
with nobody playing scores 0.
"""

import math


def wilson_lower_bound(positive, total, z=1.96):
    """Lower bound of the Wilson score interval for positive/total.

    Returns 0.0 when total == 0.
    """
    if total <= 0:
        return 0.0
    n = total
    p_hat = positive / n
    z2 = z * z
    centre = p_hat + z2 / (2 * n)
    margin = z * math.sqrt(p_hat * (1 - p_hat) / n + z2 / (4 * n * n))
    # clamp float noise (e.g. 0/n gives ~-2e-17)
    return min(1.0, max(0.0, (centre - margin) / (1 + z2 / n)))


def review_score(positive, total):
    """Integer knapsack value in [0, 1000]: round(1000 * Wilson lower bound)."""
    return round(1000 * wilson_lower_bound(positive, total))


PLAYERS_REFERENCE = 100_000


def popularity(players):
    """Players online mapped to [0, 1] on a log scale; None or <= 0 gives 0."""
    if not players or players <= 0:
        return 0.0
    return min(1.0, math.log10(1 + players) / math.log10(1 + PLAYERS_REFERENCE))


def value_score(positive, total, players):
    """Integer knapsack value in [0, 1000]: round(1000 * Wilson lower bound * popularity)."""
    return round(1000 * wilson_lower_bound(positive, total) * popularity(players))
