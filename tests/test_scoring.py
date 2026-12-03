import pytest

from steam.lib.scoring import review_score, wilson_lower_bound


def test_zero_total_is_zero():
    assert wilson_lower_bound(0, 0) == 0.0
    assert review_score(0, 0) == 0


def test_known_value():
    # 81/100 at z=1.96 -> 0.7222 (standard Wilson interval worked example)
    assert wilson_lower_bound(81, 100) == pytest.approx(0.72221, abs=1e-5)
    assert review_score(81, 100) == 722


def test_small_perfect_sample_ranks_below_large_95pct():
    assert review_score(20, 20) < review_score(380000, 400000)
    assert wilson_lower_bound(20, 20) < wilson_lower_bound(380000, 400000)


def test_bounds():
    assert wilson_lower_bound(0, 10) == 0.0
    for pos, tot in [(1, 1), (10, 10), (5, 10), (999, 1000)]:
        lb = wilson_lower_bound(pos, tot)
        assert 0.0 <= lb <= pos / tot


def test_monotonic_in_positive_for_fixed_total():
    scores = [wilson_lower_bound(p, 200) for p in range(201)]
    assert all(a < b for a, b in zip(scores, scores[1:]))


def test_monotonic_in_sample_size_for_fixed_ratio():
    scores = [wilson_lower_bound(9 * n, 10 * n) for n in (1, 10, 100, 1000, 10000)]
    assert all(a < b for a, b in zip(scores, scores[1:]))
    assert scores[-1] < 0.9


def test_review_score_is_int_in_range():
    s = review_score(392000, 400000)
    assert isinstance(s, int) and 0 <= s <= 1000
    assert s == round(1000 * wilson_lower_bound(392000, 400000))


# ---------------------------------------------------------------- popularity

from steam.lib.scoring import PLAYERS_REFERENCE, popularity, value_score


def test_popularity_zero_and_missing():
    assert popularity(0) == 0.0
    assert popularity(None) == 0.0
    assert popularity(-5) == 0.0
    assert value_score(380000, 400000, 0) == 0


def test_popularity_caps_at_reference():
    assert popularity(PLAYERS_REFERENCE) == pytest.approx(1.0)
    assert popularity(10 * PLAYERS_REFERENCE) == 1.0
    assert value_score(380000, 400000, PLAYERS_REFERENCE) == review_score(380000, 400000)


def test_popularity_log_scale_and_monotonic():
    vals = [popularity(p) for p in (1, 10, 100, 1000, 10000, 100000)]
    assert all(a < b for a, b in zip(vals, vals[1:]))
    # log scale: 1,000 players is about 60% of the way to 100,000
    assert popularity(1000) == pytest.approx(0.6, abs=0.01)


def test_value_score_popular_beats_obscure_at_same_quality():
    assert value_score(9500, 10000, 20000) > value_score(9500, 10000, 50)
    assert 0 <= value_score(9500, 10000, 50) <= 1000
