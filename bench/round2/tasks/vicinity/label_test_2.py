import numpy as np
import pytest

from vicinity.utils import normalize, normalize_or_copy


def _norms64(a):
    return np.linalg.norm(np.asarray(a, dtype=np.float64), axis=-1)


def _rng(seed):
    return np.random.default_rng(seed)


# ---------------------------------------------------------------- S1


@pytest.mark.parametrize("shape", [(1, 1), (4, 3), (37, 7), (3, 1000)])
def test_s1_ones_matrix_normalized_in_float16_is_same_object(shape):
    vectors = normalize(np.ones(shape, dtype=np.float16))
    assert vectors.dtype == np.float16
    before = vectors.copy()
    assert normalize_or_copy(vectors) is vectors
    assert np.array_equal(vectors, before)


@pytest.mark.parametrize("shape,seed", [((1000, 64), 1), ((5, 768), 2), ((1, 2), 3)])
def test_s1_random_matrix_normalized_in_float16_is_same_object(shape, seed):
    raw = _rng(seed).standard_normal(shape).astype(np.float16)
    vectors = normalize(raw)
    assert vectors.dtype == np.float16
    assert normalize_or_copy(vectors) is vectors


@pytest.mark.parametrize("shape,seed,src", [((500, 32), 4, np.float64), ((2, 300), 5, np.float32)])
def test_s1_matrix_normalized_in_higher_precision_then_cast_is_same_object(shape, seed, src):
    raw = _rng(seed).standard_normal(shape).astype(src)
    vectors = normalize(raw).astype(np.float16)
    assert vectors.dtype == np.float16
    assert normalize_or_copy(vectors) is vectors


def _vec_single():
    return normalize(np.array([1.0], dtype=np.float16))


def _vec_ones3():
    return normalize(np.ones(3, dtype=np.float16))


def _vec_random384():
    return normalize(_rng(6).standard_normal(384).astype(np.float16))


def _vec_cast100():
    return normalize(np.arange(1, 101, dtype=np.float64)).astype(np.float16)


@pytest.mark.parametrize(
    "builder",
    [_vec_single, _vec_ones3, _vec_random384, _vec_cast100],
    ids=["dim1", "ones3", "random384", "cast100"],
)
def test_s1_normalized_1d_float16_vector_is_same_object(builder):
    vector = builder()
    assert vector.ndim == 1
    assert vector.dtype == np.float16
    assert normalize_or_copy(vector) is vector


def test_s1_repeated_calls_keep_returning_same_object():
    vectors = normalize(_rng(7).standard_normal((64, 16)).astype(np.float16))
    before = vectors.copy()
    for _ in range(3):
        assert normalize_or_copy(vectors) is vectors
    assert np.array_equal(vectors, before)


def test_s1_output_of_float16_normalization_is_accepted_unchanged():
    vectors = np.array([[3.0, 4.0], [6.0, 8.0], [0.0, 0.0], [1.0, 2.0]], dtype=np.float16)
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert result.dtype == np.float16
    assert normalize_or_copy(result) is result


# ---------------------------------------------------------------- S2


@pytest.mark.parametrize("in_float16", [True, False])
def test_s2_unit_rows_with_zero_rows_at_any_position_is_same_object(in_float16):
    raw = _rng(8).standard_normal((20, 9))
    if in_float16:
        vectors = normalize(raw.astype(np.float16))
    else:
        vectors = normalize(raw).astype(np.float16)
    vectors = vectors.copy()
    vectors[0] = 0
    vectors[10] = 0
    vectors[-1] = 0
    assert vectors.dtype == np.float16
    before = vectors.copy()
    assert normalize_or_copy(vectors) is vectors
    assert np.array_equal(vectors, before)


@pytest.mark.parametrize("shape", [(5, 4), (6,)])
def test_s2_all_zero_float16_is_same_object(shape):
    vectors = np.zeros(shape, dtype=np.float16)
    assert normalize_or_copy(vectors) is vectors
    assert not np.any(vectors)


# ---------------------------------------------------------------- S3


@pytest.mark.parametrize("pos,scale", [(0, 1.02), (50, 0.98), (-1, 3.0)])
def test_s3_single_off_row_among_unit_rows_triggers_normalization(pos, scale):
    base = normalize(_rng(9).standard_normal((100, 16)))
    base[pos] *= scale
    vectors = base.astype(np.float16)
    before = vectors.copy()
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert np.array_equal(vectors, before)
    assert result.dtype == np.float16
    assert result.shape == vectors.shape
    assert np.allclose(_norms64(result), 1.0, atol=5e-3)
    expected = before[pos].astype(np.float64) / _norms64(before[pos])
    assert np.allclose(result[pos].astype(np.float64), expected, atol=3e-3)


def test_s3_zero_rows_stay_zero_when_other_rows_are_normalized():
    vectors = np.array(
        [
            [0.6, 0.8, 0.0],
            [0.0, 0.0, 0.0],
            [0.0, 3.0, 4.0],
            [0.0, 0.0, 0.0],
            [0.5, 0.5, 0.5],
        ],
        dtype=np.float16,
    )
    before = vectors.copy()
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert np.array_equal(vectors, before)
    assert result.dtype == np.float16
    assert result.shape == vectors.shape
    assert np.all(result[1] == 0)
    assert np.all(result[3] == 0)
    norms = _norms64(result)
    assert np.allclose(norms[[0, 2, 4]], 1.0, atol=5e-3)
    expected = np.array(
        [[0.6, 0.8, 0.0], [0.0, 0.6, 0.8], [1 / np.sqrt(3)] * 3], dtype=np.float64
    )
    assert np.allclose(result[[0, 2, 4]].astype(np.float64), expected, atol=3e-3)


@pytest.mark.parametrize(
    "values,expected",
    [
        ([3.0, 4.0], [0.6, 0.8]),
        ([0.6 * 0.98, 0.8 * 0.98], [0.6, 0.8]),
    ],
    ids=["3-4", "short2pct"],
)
def test_s3_off_1d_float16_vector_is_normalized(values, expected):
    vector = np.array(values, dtype=np.float16)
    before = vector.copy()
    result = normalize_or_copy(vector)
    assert result is not vector
    assert np.array_equal(vector, before)
    assert result.dtype == np.float16
    assert result.shape == (2,)
    assert abs(float(_norms64(result)) - 1.0) < 5e-3
    assert np.allclose(result.astype(np.float64), expected, atol=3e-3)


def test_s3_all_rows_off_by_various_factors_are_normalized():
    rng = _rng(10)
    base = normalize(rng.standard_normal((200, 10)))
    scales = np.where(
        np.arange(200) % 2 == 0, rng.uniform(1.1, 3.0, 200), rng.uniform(0.3, 0.9, 200)
    )
    vectors = (base * scales[:, None]).astype(np.float16)
    before = vectors.copy()
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert np.array_equal(vectors, before)
    assert result.dtype == np.float16
    assert result.shape == vectors.shape
    assert np.allclose(_norms64(result), 1.0, atol=5e-3)
    expected = before.astype(np.float64) / _norms64(before)[:, None]
    assert np.allclose(result.astype(np.float64), expected, atol=3e-3)


# ---------------------------------------------------------------- S4


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_s4_normalized_float32_float64_is_same_object(dtype):
    rng = _rng(11)
    matrix = normalize(rng.standard_normal((300, 50)).astype(dtype))
    vector = normalize(rng.standard_normal(40).astype(dtype))
    assert matrix.dtype == dtype and vector.dtype == dtype
    assert normalize_or_copy(matrix) is matrix
    assert normalize_or_copy(vector) is vector


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("length", [1.0001, 0.9999])
def test_s4_tiny_length_error_is_still_normalized(dtype, length):
    vectors = np.array(
        [[0.0, 1.0, 0.0], [length, 0.0, 0.0], [0.0, 0.0, 1.0]], dtype=dtype
    )
    before = vectors.copy()
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert np.array_equal(vectors, before)
    assert result.dtype == dtype
    expected = np.array([[0.0, 1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    assert np.allclose(result, expected, atol=1e-5)


# ---------------------------------------------------------------- S5


@pytest.mark.parametrize(
    "vectors",
    [
        np.array([[1, 0, 0], [0, -1, 0], [0, 0, 1]], dtype=np.int64),
        np.array([0, 0, -1], dtype=np.int32),
    ],
    ids=["int64-matrix", "int32-vector"],
)
def test_s5_unit_integer_input_is_same_object(vectors):
    assert normalize_or_copy(vectors) is vectors


@pytest.mark.parametrize(
    "vectors,expected",
    [
        (np.array([[3, 4], [6, 8]], dtype=np.int64), [[0.6, 0.8], [0.6, 0.8]]),
        (np.array([[1, 1], [0, 2]], dtype=np.int32), [[2 ** -0.5, 2 ** -0.5], [0.0, 1.0]]),
        (np.array([3, 4], dtype=np.int64), [0.6, 0.8]),
    ],
    ids=["int64-matrix", "int32-matrix", "int64-vector"],
)
def test_s5_non_unit_integer_input_is_normalized_to_float(vectors, expected):
    before = vectors.copy()
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert np.array_equal(vectors, before)
    assert vectors.dtype == before.dtype
    assert np.issubdtype(result.dtype, np.floating)
    assert np.allclose(result, expected, atol=1e-5)
