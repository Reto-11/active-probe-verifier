import numpy as np

from vicinity.utils import normalize_or_copy


def test_s1_high_dimensional_float16_unit_vector_is_returned_as_is():
    dim = 1_000_000
    vectors = np.full((1, dim), 1.0 / np.sqrt(dim), dtype=np.float64).astype(np.float16)
    # Sanity check: the true length is 1 up to float16 storage rounding.
    true_length = np.sqrt(np.sum(vectors.astype(np.float64) ** 2))
    assert abs(true_length - 1.0) < 1e-3

    assert normalize_or_copy(vectors) is vectors
