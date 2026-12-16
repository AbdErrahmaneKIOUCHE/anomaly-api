from __future__ import annotations

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from anomaly_api.detector import Method, detect, scores

SERIES = [10.0, 11.0, 9.0, 10.0, 12.0, 10.0, 11.0, 95.0, 10.0, 9.0]

finite = st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False)


@pytest.mark.parametrize("method", list(Method))
def test_detects_the_obvious_spike(method: Method) -> None:
    found = detect(SERIES, method, threshold=2.5)
    assert [a.index for a in found] == [7]
    assert found[0].value == 95.0


def test_mad_is_robust_where_zscore_is_masked() -> None:
    # Two big outliers inflate the std so much that z-score misses them; MAD does not.
    values = [1.0, 2.0] * 5 + [100.0, 100.0]
    assert detect(values, Method.ZSCORE) == []
    assert {a.index for a in detect(values, Method.MAD)} == {10, 11}


def test_default_threshold_is_used_when_none() -> None:
    assert detect(SERIES, Method.MAD) == detect(SERIES, Method.MAD, threshold=3.5)


def test_mad_falls_back_to_mean_absolute_deviation_when_mad_is_zero() -> None:
    values = [5.0] * 9 + [50.0]
    found = detect(values, Method.MAD)
    assert [a.index for a in found] == [9]


@pytest.mark.parametrize("method", list(Method))
def test_constant_series_has_no_anomaly(method: Method) -> None:
    assert scores([3.0] * 5, method) == [0.0] * 5
    assert detect([3.0] * 5, method) == []


@pytest.mark.parametrize(
    ("values", "threshold", "message"),
    [
        ([1.0], None, "at least two"),
        ([1.0, math.nan], None, "finite"),
        ([1.0, math.inf], None, "finite"),
        ([1.0, 2.0], 0.0, "positive"),
    ],
)
def test_invalid_input_is_rejected(
    values: list[float], threshold: float | None, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        detect(values, Method.MAD, threshold)


# --------------------------------------------------------------------------- #
# Property-based tests: invariants that must hold for *any* input.
# --------------------------------------------------------------------------- #
@given(st.lists(finite, min_size=2, max_size=200), st.sampled_from(list(Method)))
def test_scores_are_non_negative_and_one_per_point(values: list[float], method: Method) -> None:
    result = scores(values, method)
    assert len(result) == len(values)
    assert all(s >= 0 for s in result)


@given(
    st.lists(st.integers(min_value=-1000, max_value=1000), min_size=2, max_size=100),
    st.integers(min_value=-1000, max_value=1000),
    st.sampled_from(list(Method)),
)
def test_scores_are_shift_invariant(values: list[int], shift: int, method: Method) -> None:
    original = scores([float(v) for v in values], method)
    shifted = scores([float(v + shift) for v in values], method)
    assert all(
        math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
        for a, b in zip(original, shifted, strict=True)
    )
