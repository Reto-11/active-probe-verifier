import numpy as np

from vicinity.utils import normalize_or_copy


def test_s5_int16_vectors_are_normalized_precisely():
    vectors = np.array([[3, 4], [6, 8]], dtype=np.int16)
    before = vectors.copy()
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert np.issubdtype(result.dtype, np.floating)
    np.testing.assert_allclose(result, [[0.6, 0.8], [0.6, 0.8]], atol=1e-6)
    np.testing.assert_array_equal(vectors, before)
