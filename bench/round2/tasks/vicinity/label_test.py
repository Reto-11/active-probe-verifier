import numpy as np
import pytest

from vicinity.utils import normalize, normalize_or_copy


def random_vectors(shape, seed=42):
    return np.random.default_rng(seed).standard_normal(shape)


def unit_vectors(shape, dtype, seed=42):
    raw = random_vectors(shape, seed)
    return (raw / np.linalg.norm(raw, axis=-1, keepdims=True)).astype(dtype)


def lengths(vectors):
    return np.linalg.norm(np.asarray(vectors, dtype=np.float64), axis=-1)


# Clause 1: normalized float16 input is returned as the same object


@pytest.mark.parametrize('shape', [(500, 2), (500, 3), (500, 16), (1000, 384), (50, 1024)])
def test_s1_matrix_normalized_in_float16(shape):
    vectors = normalize(random_vectors(shape).astype(np.float16))
    assert vectors.dtype == np.float16
    assert normalize_or_copy(vectors) is vectors


@pytest.mark.parametrize('source', [np.float32, np.float64])
@pytest.mark.parametrize('shape', [(500, 3), (500, 128), (20, 4096)])
def test_s1_matrix_cast_down_to_float16(shape, source):
    vectors = unit_vectors(shape, source).astype(np.float16)
    assert normalize_or_copy(vectors) is vectors


def test_s1_single_row_matrix():
    vectors = normalize(np.ones((1, 3), dtype=np.float16))
    assert normalize_or_copy(vectors) is vectors


def test_s1_one_dimensional_constant_vector():
    vector = normalize(np.ones(3, dtype=np.float16))
    assert vector.dtype == np.float16
    assert normalize_or_copy(vector) is vector


def test_s1_many_one_dimensional_vectors():
    for row in unit_vectors((200, 64), np.float16):
        vector = row.copy()
        assert normalize_or_copy(vector) is vector


# Clause 2: zero vectors are ignored


@pytest.mark.parametrize('zero_rows', [[0], [25], [49], [0, 10, 49]])
def test_s2_unit_rows_with_zero_rows(zero_rows):
    vectors = unit_vectors((50, 32), np.float16)
    vectors[zero_rows] = 0
    assert normalize_or_copy(vectors) is vectors


@pytest.mark.parametrize('shape', [(5,), (3, 5)])
def test_s2_only_zeros(shape):
    vectors = np.zeros(shape, dtype=np.float16)
    assert normalize_or_copy(vectors) is vectors


# Clause 3: float16 input that is really not unit length is normalized


def check_float16_normalized(vectors):
    before = vectors.copy()
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert not np.shares_memory(result, vectors)
    assert result.dtype == np.float16
    assert result.shape == vectors.shape
    np.testing.assert_array_equal(vectors, before)
    expected = np.where(lengths(before) > 0, 1.0, 0.0)
    np.testing.assert_allclose(lengths(result), expected, atol=4e-3)
    return result


@pytest.mark.parametrize('factor', [0.5, 0.99, 1.01, 3.0])
def test_s3_scaled_matrix(factor):
    vectors = (unit_vectors((100, 64), np.float64) * factor).astype(np.float16)
    check_float16_normalized(vectors)


@pytest.mark.parametrize('position', [0, 50, 99])
def test_s3_single_bad_row(position):
    raw = unit_vectors((100, 64), np.float64)
    raw[position] *= 1.02
    check_float16_normalized(raw.astype(np.float16))


def test_s3_zero_rows_stay_zero():
    raw = unit_vectors((20, 16), np.float64) * 2.0
    raw[[0, 7, 19]] = 0
    result = check_float16_normalized(raw.astype(np.float16))
    assert not result[[0, 7, 19]].any()


def test_s3_one_dimensional_vector():
    result = check_float16_normalized(np.array([3.0, 4.0], dtype=np.float16))
    np.testing.assert_allclose(result, [0.6, 0.8], atol=4e-3)


# Clause 4: float32 and float64 are unchanged


@pytest.mark.parametrize('dtype', [np.float32, np.float64])
def test_s4_normalized_input_is_returned(dtype):
    vectors = normalize(random_vectors((500, 384)).astype(dtype))
    assert normalize_or_copy(vectors) is vectors
    vector = vectors[0].copy()
    assert normalize_or_copy(vector) is vector
    vectors[3] = 0
    assert normalize_or_copy(vectors) is vectors


@pytest.mark.parametrize('dtype', [np.float32, np.float64])
@pytest.mark.parametrize('factor', [0.999, 0.9998, 1.0002, 1.001, 2.0])
@pytest.mark.parametrize('shape', [(64,), (50, 64)])
def test_s4_slightly_off_input_is_normalized(dtype, factor, shape):
    vectors = (unit_vectors(shape, np.float64) * factor).astype(dtype)
    before = vectors.copy()
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert result.dtype == dtype
    np.testing.assert_allclose(lengths(result), 1.0, atol=1e-5)
    np.testing.assert_array_equal(vectors, before)


# Clause 5: integers are unchanged


@pytest.mark.parametrize('dtype', [np.int8, np.int64])
def test_s5_integer_unit_rows_are_returned(dtype):
    vectors = np.array([[1, 0, 0], [0, -1, 0], [0, 0, 1]], dtype=dtype)
    assert normalize_or_copy(vectors) is vectors


@pytest.mark.parametrize('dtype', [np.int32, np.int64])
@pytest.mark.parametrize('values', [[3, 4], [[3, 4], [6, 8]]])
def test_s5_integer_vectors_are_normalized(dtype, values):
    vectors = np.array(values, dtype=dtype)
    before = vectors.copy()
    result = normalize_or_copy(vectors)
    assert result is not vectors
    assert np.issubdtype(result.dtype, np.floating)
    np.testing.assert_allclose(result, np.broadcast_to([0.6, 0.8], vectors.shape), atol=1e-6)
    np.testing.assert_array_equal(vectors, before)
