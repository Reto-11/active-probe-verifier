import numpy as np

from vicinity.utils import normalize_or_copy


def test_s3_high_dimensional_float16_vector_two_percent_off_is_normalized():
    dim = 1_398_101
    value = 1810 * 2.0**-21  # exactly representable in float16
    vectors = np.full((1, dim), value, dtype=np.float16)
    # Sanity check: the true length is off by clearly more than 1%.
    true_length = np.sqrt(np.sum(vectors.astype(np.float64) ** 2))
    assert true_length > 1.015

    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert result.dtype == np.float16
