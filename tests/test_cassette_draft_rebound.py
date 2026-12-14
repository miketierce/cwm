import numpy as np
import pytest

from analysis.cassette_draft_rebound import contrast


def test_rebound_can_disappear_after_matching_arriving_token():
    correction = np.array([0] * 10 + [1] * 10)
    hit = np.array([True] + [False] * 9 + [False] + [True] * 9)
    result = contrast(hit, correction == 0, correction)
    assert result['difference_pp'] == pytest.approx(80.)
    assert result['matched_pp'] == pytest.approx(0.)
    assert result['supported_misses'] == 10
    with pytest.raises(ValueError):
        contrast(correction == 0, hit, correction)