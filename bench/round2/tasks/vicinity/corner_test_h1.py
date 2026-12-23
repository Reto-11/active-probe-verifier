import numpy as np

from vicinity.utils import normalize, normalize_or_copy


def test_s1_very_high_dimensional_vector_cast_down_is_same_object():
    vector = normalize(np.ones(10**6, dtype=np.float64)).astype(np.float16)
    assert vector.dtype == np.float16
    assert vector.ndim == 1
    assert normalize_or_copy(vector) is vector
