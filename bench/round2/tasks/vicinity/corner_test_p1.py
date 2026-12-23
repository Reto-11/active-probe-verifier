from fractions import Fraction

import numpy as np

from vicinity.utils import normalize_or_copy


def test_s3_length_off_by_one_percent_is_normalized():
    vectors = np.array([[1.0, 1161 / 8192, 1991 / 524288]], dtype=np.float16)
    exact_sq = sum(Fraction(float(x)) ** 2 for x in vectors[0])
    assert exact_sq >= Fraction(10201, 10000)
    original = vectors.copy()
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert result.dtype == np.float16
    assert np.array_equal(vectors, original)
    norms = np.linalg.norm(result.astype(np.float64), axis=-1)
    assert np.allclose(norms, 1.0, atol=3e-3)
