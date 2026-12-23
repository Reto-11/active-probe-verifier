import numpy as np

from vicinity.utils import normalize_or_copy


def test_s3_high_dim_float16_off_by_five_percent_is_normalized():
    rng = np.random.default_rng(0)
    raw = rng.standard_normal((10, 4096))
    unit = raw / np.linalg.norm(raw, axis=-1, keepdims=True)
    vectors = (unit * 1.05).astype(np.float16)
    before = vectors.copy()
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert result.dtype == np.float16
    np.testing.assert_array_equal(vectors, before)
    lengths = np.linalg.norm(result.astype(np.float64), axis=-1)
    np.testing.assert_allclose(lengths, 1.0, atol=5e-3)
