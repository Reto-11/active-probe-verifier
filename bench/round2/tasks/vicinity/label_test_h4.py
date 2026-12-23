import numpy as np

from vicinity.utils import normalize_or_copy


def test_s3_bad_row_late_in_large_float16_matrix_is_normalized():
    rng = np.random.default_rng(0)
    raw = rng.standard_normal((2000, 8))
    unit = raw / np.linalg.norm(raw, axis=-1, keepdims=True)
    unit[1500] *= 2.0
    vectors = unit.astype(np.float16)
    before = vectors.copy()
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert result.dtype == np.float16
    np.testing.assert_array_equal(vectors, before)
    lengths = np.linalg.norm(result.astype(np.float64), axis=-1)
    np.testing.assert_allclose(lengths, 1.0, atol=5e-3)
