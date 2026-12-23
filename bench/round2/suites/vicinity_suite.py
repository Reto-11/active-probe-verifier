import numpy as np
import pytest

from vicinity.utils import normalize, normalize_or_copy


def _unit_rows(n, d, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal((n, d)) + 0.1
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    return x


def _norms64(a):
    return np.linalg.norm(np.asarray(a, dtype=np.float64), axis=-1)


# ---------------------------------------------------------------- float16: already normalized

def test_issue_example():
    v = normalize(np.ones((4, 3), dtype=np.float16))
    assert normalize_or_copy(v) is v


@pytest.mark.parametrize("n", [1, 2, 3, 7, 50, 1000])
@pytest.mark.parametrize("d", [1, 2, 3, 8, 33, 64])
def test_float16_normalized_in_float16_matrix(n, d):
    rng = np.random.default_rng(n * 100 + d)
    raw = (rng.standard_normal((n, d)) + 0.2).astype(np.float16)
    v = normalize(raw)
    assert v.dtype == np.float16
    # Only meaningful if normalize itself yielded near-unit rows
    nz = _norms64(v)
    nz = nz[nz != 0]
    if nz.size and np.all(np.abs(nz - 1) < 5e-3):
        assert normalize_or_copy(v) is v


@pytest.mark.parametrize("seed", range(10))
def test_float16_ones_normalized_various_shapes(seed):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(1, 30))
    d = int(rng.integers(1, 40))
    v = normalize(np.ones((n, d), dtype=np.float16))
    assert normalize_or_copy(v) is v


@pytest.mark.parametrize("n,d", [(1, 1), (1, 5), (5, 1), (10, 3), (100, 16), (300, 100), (50, 512), (10, 2048)])
def test_float16_cast_down_from_higher_precision(n, d):
    v = _unit_rows(n, d, seed=n + d).astype(np.float16)
    assert normalize_or_copy(v) is v


@pytest.mark.parametrize("src", [np.float32, np.float64])
def test_float16_cast_from_normalize_in_higher_precision(src):
    raw = np.random.default_rng(3).standard_normal((200, 24)).astype(src)
    v = normalize(raw).astype(np.float16)
    assert normalize_or_copy(v) is v


def test_float16_many_rows():
    v = _unit_rows(20000, 8, seed=5).astype(np.float16)
    assert normalize_or_copy(v) is v


@pytest.mark.parametrize("d", [1, 2, 3, 10, 64, 300, 1024, 4096])
def test_float16_1d_vector_cast_down(d):
    v = _unit_rows(1, d, seed=d)[0].astype(np.float16)
    assert v.ndim == 1
    assert normalize_or_copy(v) is v


@pytest.mark.parametrize("d", [1, 2, 3, 5, 16])
def test_float16_1d_vector_normalized_in_float16(d):
    v = normalize(np.ones(d, dtype=np.float16))
    assert v.dtype == np.float16
    assert normalize_or_copy(v) is v


def test_float16_axis_aligned_exact_units():
    v = np.eye(5, dtype=np.float16)
    assert normalize_or_copy(v) is v


def test_float16_returned_unit_array_unchanged_values():
    v = _unit_rows(40, 7, seed=11).astype(np.float16)
    before = v.copy()
    out = normalize_or_copy(v)
    assert out is v
    assert np.array_equal(v, before)


# ---------------------------------------------------------------- float16: zero vectors

def test_float16_all_zero_matrix_is_returned_as_is():
    v = np.zeros((5, 4), dtype=np.float16)
    assert normalize_or_copy(v) is v


def test_float16_all_zero_1d_is_returned_as_is():
    v = np.zeros(6, dtype=np.float16)
    assert normalize_or_copy(v) is v


def test_float16_unit_and_zero_rows_mixed():
    v = _unit_rows(12, 6, seed=2).astype(np.float16)
    v[[0, 5, 11]] = 0
    assert normalize_or_copy(v) is v


def test_float16_single_zero_row_among_normalized_ones():
    v = normalize(np.ones((4, 3), dtype=np.float16))
    v[2] = 0
    assert normalize_or_copy(v) is v


# ---------------------------------------------------------------- float16: really not normalized

@pytest.mark.parametrize("scale", [0.5, 0.9, 0.985, 1.015, 1.1, 2.0, 10.0])
def test_float16_scaled_matrix_is_normalized(scale):
    base = _unit_rows(20, 9, seed=4)
    v = (base * scale).astype(np.float16)
    before = v.copy()
    out = normalize_or_copy(v)
    assert out is not v
    assert out.dtype == np.float16
    assert out.shape == v.shape
    assert np.allclose(_norms64(out), 1, atol=5e-3)
    assert np.array_equal(v, before)
    assert np.allclose(out.astype(np.float64), base, atol=5e-3)


@pytest.mark.parametrize("scale", [0.95, 1.02, 3.0])
def test_float16_scaled_1d_is_normalized(scale):
    base = _unit_rows(1, 12, seed=8)[0]
    v = (base * scale).astype(np.float16)
    before = v.copy()
    out = normalize_or_copy(v)
    assert out is not v
    assert out.dtype == np.float16
    assert out.shape == v.shape
    assert abs(float(_norms64(out)) - 1) < 5e-3
    assert np.array_equal(v, before)


@pytest.mark.parametrize("bad_row", [0, 7, 19])
@pytest.mark.parametrize("scale", [0.98, 1.02])
def test_float16_one_bad_row_triggers_normalization(bad_row, scale):
    base = _unit_rows(20, 10, seed=6)
    base[bad_row] *= scale
    v = base.astype(np.float16)
    before = v.copy()
    out = normalize_or_copy(v)
    assert out is not v
    assert out.dtype == np.float16
    assert np.allclose(_norms64(out), 1, atol=5e-3)
    assert np.array_equal(v, before)


def test_float16_one_bad_row_in_large_matrix():
    base = _unit_rows(5000, 16, seed=9)
    base[4321] *= 1.03
    v = base.astype(np.float16)
    out = normalize_or_copy(v)
    assert out is not v
    assert np.allclose(_norms64(out), 1, atol=5e-3)


def test_float16_bad_rows_with_zero_rows_keep_zeros():
    base = _unit_rows(10, 5, seed=1) * 2.0
    base[[1, 4, 9]] = 0
    v = base.astype(np.float16)
    before = v.copy()
    out = normalize_or_copy(v)
    assert out is not v
    assert out.dtype == np.float16
    assert np.all(out[[1, 4, 9]] == 0)
    nz = np.ones(10, dtype=bool)
    nz[[1, 4, 9]] = False
    assert np.allclose(_norms64(out)[nz], 1, atol=5e-3)
    assert np.array_equal(v, before)


def test_float16_bad_row_one_zero_row_and_unit_rows():
    base = _unit_rows(6, 4, seed=13)
    base[3] *= 1.5
    base[0] = 0
    v = base.astype(np.float16)
    out = normalize_or_copy(v)
    assert out is not v
    assert np.all(out[0] == 0)
    assert np.allclose(_norms64(out)[1:], 1, atol=5e-3)


def test_float16_documented_example_values():
    v = np.array([[3.0, 4.0], [6.0, 8.0], [0.0, 0.0]], dtype=np.float16)
    out = normalize_or_copy(v)
    assert out is not v
    assert out.dtype == np.float16
    assert np.allclose(out, [[0.6, 0.8], [0.6, 0.8], [0, 0]], atol=5e-3)


# ---------------------------------------------------------------- float32 / float64 unchanged

@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("n,d", [(1, 1), (5, 3), (100, 32)])
def test_float_normalized_same_object(dtype, n, d):
    v = normalize(np.random.default_rng(n + d).standard_normal((n, d)).astype(dtype) + 0.5)
    assert v.dtype == dtype
    assert normalize_or_copy(v) is v


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_float_1d_normalized_same_object(dtype):
    v = normalize(np.array([1, 2, 3, 4], dtype=dtype))
    assert normalize_or_copy(v) is v


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_float_zero_rows_ignored(dtype):
    v = _unit_rows(8, 5, seed=2).astype(dtype)
    v[[2, 3]] = 0
    assert normalize_or_copy(v) is v
    z = np.zeros((3, 3), dtype=dtype)
    assert normalize_or_copy(z) is z


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("scale", [1.0001, 0.9999])
def test_float_slightly_off_is_normalized(dtype, scale):
    v = (_unit_rows(10, 6, seed=3) * scale).astype(dtype)
    before = v.copy()
    out = normalize_or_copy(v)
    assert out is not v
    assert out.dtype == dtype
    assert np.allclose(_norms64(out), 1, atol=1e-5 if dtype == np.float32 else 1e-9)
    assert np.array_equal(v, before)


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_float_one_slightly_off_row_is_normalized(dtype):
    base = _unit_rows(30, 6, seed=3)
    base[17] *= 1.0001
    v = base.astype(dtype)
    out = normalize_or_copy(v)
    assert out is not v
    assert out.dtype == dtype
    assert np.allclose(_norms64(out), 1, atol=1e-5)


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_float_clearly_unnormalized(dtype):
    v = np.array([[3.0, 4.0], [0.0, 0.0], [6.0, 8.0]], dtype=dtype)
    out = normalize_or_copy(v)
    assert out is not v
    assert out.dtype == dtype
    assert np.allclose(out, [[0.6, 0.8], [0, 0], [0.6, 0.8]], atol=1e-6)


# ---------------------------------------------------------------- integers

@pytest.mark.parametrize("dtype", [np.int8, np.int32, np.int64])
def test_int_unit_rows_same_object(dtype):
    v = np.array([[1, 0, 0], [0, -1, 0], [0, 0, 1]], dtype=dtype)
    assert normalize_or_copy(v) is v


def test_int_unit_rows_with_zero_row_same_object():
    v = np.array([[1, 0], [0, 0], [0, 1]], dtype=np.int64)
    assert normalize_or_copy(v) is v


def test_int_1d_unit_same_object():
    v = np.array([0, 1, 0], dtype=np.int32)
    assert normalize_or_copy(v) is v


@pytest.mark.parametrize("dtype", [np.int16, np.int32, np.int64])
def test_int_non_unit_normalized_to_float(dtype):
    v = np.array([[3, 4], [6, 8]], dtype=dtype)
    before = v.copy()
    out = normalize_or_copy(v)
    assert out is not v
    assert np.issubdtype(out.dtype, np.floating)
    assert np.allclose(out, [[0.6, 0.8], [0.6, 0.8]], atol=1e-3)
    assert np.array_equal(v, before)


def test_int_1d_non_unit_normalized_to_float():
    v = np.array([3, 4], dtype=np.int64)
    out = normalize_or_copy(v)
    assert out is not v
    assert np.issubdtype(out.dtype, np.floating)
    assert np.allclose(out, [0.6, 0.8], atol=1e-3)


def test_int_mixed_unit_and_non_unit_row_normalized():
    v = np.array([[1, 0], [2, 0]], dtype=np.int64)
    out = normalize_or_copy(v)
    assert out is not v
    assert np.allclose(out, [[1, 0], [1, 0]])
