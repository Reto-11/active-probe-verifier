import numpy as np

from vicinity.utils import normalize_or_copy


def test_s1_high_dimensional_unit_vector_with_tiny_components_is_returned_as_is():
    n_small = 2_000_000
    small = np.full(n_small, 1.5e-4, dtype=np.float64)
    small_mass = float(np.sum(small.astype(np.float16).astype(np.float64) ** 2))
    big = np.sqrt(1.0 - small_mass)
    v64 = np.concatenate([[big], small])
    v64 = v64 / np.linalg.norm(v64)
    v = v64.astype(np.float16)
    assert v.dtype == np.float16
    true_norm = np.linalg.norm(v.astype(np.float64))
    assert abs(true_norm - 1.0) < 2e-3
    assert normalize_or_copy(v) is v
