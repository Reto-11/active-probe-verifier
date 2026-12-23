import numpy as np

from vicinity.utils import normalize, normalize_or_copy


def test_normalized_float16_matrix_is_returned_as_is():
    vectors = normalize(np.ones((4, 3), dtype=np.float16))
    assert vectors.dtype == np.float16
    assert normalize_or_copy(vectors) is vectors


def test_clearly_unnormalized_float16_matrix_is_normalized():
    vectors = np.array([[3.0, 4.0], [6.0, 8.0]], dtype=np.float16)
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert np.allclose(result, [[0.6, 0.8], [0.6, 0.8]], atol=5e-3)
