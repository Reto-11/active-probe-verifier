import io
import re

import numpy as np
import pytest

import histoprint as hp


def render(counts, edges, **kwargs):
    out = io.StringIO()
    kwargs.setdefault("columns", 40)
    kwargs.setdefault("use_color", False)
    hp.print_hist((np.asarray(counts), np.asarray(edges)), file=out, **kwargs)
    return out.getvalue()


def clip(counts):
    a = np.asarray(counts)
    return np.where(a < 0, 0, a)


EDGES2 = np.array([0.0, 1.0, 2.0])
EDGES5 = np.linspace(0.0, 5.0, 6)


def same_as_clipped(counts, edges, **kw):
    got = render(counts, edges, **kw)
    exp = render(clip(counts), edges, **kw)
    assert got == exp
    return got


# ---------- reported cases ----------

def test_issue_stack_case():
    counts = np.array([[4.0, 1.0], [-3.0, 1.0]])
    got = same_as_clipped(counts, EDGES2, stack=True, symbols="=|")
    assert all(len(line) <= 40 for line in got.splitlines())


def test_issue_stack_case_not_combined_clip():
    # clipping applies per histogram, not on the bin total
    counts = np.array([[4.0, 1.0], [-3.0, 1.0]])
    got = render(counts, EDGES2, stack=True, symbols="=|")
    wrong = render(np.array([[1.0, 1.0], [0.0, 1.0]]), EDGES2, stack=True, symbols="=|")
    assert got != wrong


def test_issue_all_negative_single():
    got = same_as_clipped(np.array([-1.0, -3.0]), EDGES2)
    assert all(len(line) <= 40 for line in got.splitlines())
    assert "█" not in got


def test_issue_overlay_symbol_not_drawn():
    counts = np.array([[4.0, 4.0], [-1.0, 1.0]])
    got = same_as_clipped(counts, EDGES2, symbols="=|")
    first_bin = got.splitlines()[1]
    assert "|" not in first_bin


def test_all_negative_equals_all_zero():
    neg = render(np.array([-1.0, -2.0, -3.0]), [0, 1, 2, 3])
    zero = render(np.zeros(3), [0, 1, 2, 3])
    assert neg == zero


def test_all_negative_multi_equals_all_zero():
    neg = render(-np.arange(1, 7, dtype=float).reshape(2, 3), [0, 1, 2, 3], stack=True)
    zero = render(np.zeros((2, 3)), [0, 1, 2, 3], stack=True)
    assert neg == zero


def test_header_max_ignores_negative():
    got = render(np.array([2.0, -100.0, 1.0]), [0, 1, 2, 3])
    exp = render(np.array([2.0, 0.0, 1.0]), [0, 1, 2, 3])
    assert got == exp
    assert "100" not in got.splitlines()[0]


def test_large_negative_does_not_scale():
    same_as_clipped(np.array([5.0, -1e6, 3.0]), [0, 1, 2, 3])


# ---------- single hist variations ----------

@pytest.mark.parametrize("columns", [20, 40, 80, 120])
def test_single_columns(columns):
    got = same_as_clipped(np.array([3.0, -2.0, 5.0, -7.0, 1.0]), EDGES5, columns=columns)
    assert all(len(line) <= columns for line in got.splitlines())


@pytest.mark.parametrize("lines", [None, 5, 12, 30])
def test_single_lines(lines):
    kw = {} if lines is None else {"lines": lines}
    same_as_clipped(np.array([3.0, -2.0, 5.0, -7.0, 1.0]), EDGES5, **kw)


def test_single_integer_dtype():
    same_as_clipped(np.array([3, -2, 5, -7, 1]), EDGES5)


def test_single_negative_zero_and_tiny():
    same_as_clipped(np.array([1.0, -0.0, -1e-12, 2.0, -1e-300]), EDGES5)


def test_single_fractional():
    same_as_clipped(np.array([0.5, -0.25, 0.125, -0.75, 0.3]), EDGES5)


def test_single_one_bin_negative():
    same_as_clipped(np.array([-4.0]), [0.0, 1.0])


def test_single_one_bin_positive_unchanged():
    got = render(np.array([4.0]), [0.0, 1.0])
    assert "█" in got


def test_numpy_histogram_input():
    rng = np.random.default_rng(1)
    data = rng.normal(size=500)
    c, e = np.histogram(data, bins=10)
    c = c.astype(float) - 30
    out1, out2 = io.StringIO(), io.StringIO()
    hp.print_hist((c, e), file=out1, columns=50, use_color=False)
    hp.print_hist((np.where(c < 0, 0, c), e), file=out2, columns=50, use_color=False)
    assert out1.getvalue() == out2.getvalue()


# ---------- options ----------

def test_with_title():
    same_as_clipped(np.array([3.0, -2.0, 5.0]), [0, 1, 2, 3], title="Hello")


def test_with_labels_overlay():
    counts = np.array([[3.0, -2.0, 5.0], [-1.0, 4.0, 2.0]])
    same_as_clipped(counts, [0, 1, 2, 3], labels=["a", "b"])


def test_with_labels_stack():
    counts = np.array([[3.0, -2.0, 5.0], [-1.0, 4.0, 2.0]])
    same_as_clipped(counts, [0, 1, 2, 3], labels=["a", "b"], stack=True)


def test_with_color():
    counts = np.array([[3.0, -2.0, 5.0], [-1.0, 4.0, 2.0]])
    same_as_clipped(counts, [0, 1, 2, 3], use_color=True)
    same_as_clipped(counts, [0, 1, 2, 3], use_color=True, stack=True)


def test_with_max_count():
    same_as_clipped(np.array([3.0, -2.0, 5.0]), [0, 1, 2, 3], max_count=10)


def test_with_count_area_variable_edges():
    edges = [0.0, 1.0, 3.0, 4.0, 8.0]
    same_as_clipped(np.array([3.0, -2.0, 5.0, -1.0]), edges, count_area=True, lines=20)
    same_as_clipped(np.array([3.0, 2.0, -5.0, 1.0]), edges, count_area=False, lines=20)


def test_count_area_stack():
    edges = [0.0, 1.0, 3.0, 4.0, 8.0]
    counts = np.array([[3.0, -2.0, 5.0, 1.0], [-1.0, 4.0, 2.0, -3.0]])
    same_as_clipped(counts, edges, count_area=True, stack=True, lines=20)


@pytest.mark.parametrize("symbols", ["=|", "█▒░", "ab", " ."])
def test_symbols(symbols):
    counts = np.array([[3.0, -2.0, 5.0], [-1.0, 4.0, 2.0]])
    same_as_clipped(counts, [0, 1, 2, 3], symbols=symbols)
    same_as_clipped(counts, [0, 1, 2, 3], symbols=symbols, stack=True)


def test_composing_symbols():
    counts = np.array([[3.0, -2.0, 5.0], [-1.0, 4.0, 2.0]])
    same_as_clipped(counts, [0, 1, 2, 3], symbols="a\u0336b", stack=False)


def test_non_unit_edges_exponent():
    edges = np.array([0.0, 1000.0, 2000.0, 3000.0])
    same_as_clipped(np.array([3.0, -2.0, 5.0]), edges)


# ---------- multiple hists ----------

def test_overlay_negative_in_longest():
    # the negative histogram would otherwise be "longest" by magnitude
    counts = np.array([[1.0, 2.0, 3.0], [-9.0, -8.0, 1.0]])
    same_as_clipped(counts, [0, 1, 2, 3])


def test_overlay_three_hists():
    counts = np.array([[1.0, -2.0, 3.0, 4.0], [-1.0, 5.0, -3.0, 2.0], [2.0, 2.0, 2.0, -9.0]])
    same_as_clipped(counts, [0, 1, 2, 3, 4], symbols="=|-")


def test_stack_three_hists():
    counts = np.array([[1.0, -2.0, 3.0, 4.0], [-1.0, 5.0, -3.0, 2.0], [2.0, 2.0, 2.0, -9.0]])
    same_as_clipped(counts, [0, 1, 2, 3, 4], stack=True, symbols="=|-")


def test_stack_negative_sum_bin():
    counts = np.array([[1.0, 2.0], [-5.0, -5.0]])
    got = same_as_clipped(counts, EDGES2, stack=True)
    assert "█" in got or "=" in got or got.count("\n") > 0


def test_stack_all_negative_bin_among_positive():
    counts = np.array([[-1.0, 3.0], [-2.0, 3.0]])
    same_as_clipped(counts, EDGES2, stack=True)


def test_stack_width_bounded():
    counts = np.array([[10.0, 1.0, 3.0], [-9.0, 1.0, 3.0], [-8.0, 1.0, 3.0]])
    got = same_as_clipped(counts, [0, 1, 2, 3], stack=True, columns=30)
    assert all(len(line) <= 30 for line in got.splitlines())


@pytest.mark.parametrize("stack", [False, True])
@pytest.mark.parametrize("seed", range(6))
def test_random_multi(stack, seed):
    rng = np.random.default_rng(seed)
    n_h = int(rng.integers(1, 4))
    n_b = int(rng.integers(1, 12))
    counts = rng.normal(scale=10, size=(n_h, n_b))
    edges = np.sort(rng.uniform(0, 10, size=n_b + 1))
    same_as_clipped(counts, edges, stack=stack, columns=int(rng.integers(30, 100)))


@pytest.mark.parametrize("seed", range(4))
def test_random_integers_large(seed):
    rng = np.random.default_rng(100 + seed)
    counts = rng.integers(-1000, 1000, size=(2, 50))
    same_as_clipped(counts, np.arange(51.0), stack=bool(seed % 2), columns=60)


def test_larger_input_many_bins():
    rng = np.random.default_rng(7)
    counts = rng.normal(size=(3, 200))
    same_as_clipped(counts, np.arange(201.0), columns=80)


# ---------- summary ----------

def _nums(text):
    return [float(x) for x in re.findall(r"-?\d+\.?\d*(?:e[+-]?\d+)?", text)]


def test_summary_plot_part_matches_clipped():
    counts = np.array([5.0, -2.0, 4.0])
    edges = [0, 1, 2, 3]
    got = render(counts, edges, summary=True).splitlines()
    exp = render(clip(counts), edges, summary=True).splitlines()
    n = 1 + 3  # header + bins
    assert got[:n] == exp[:n]


def test_summary_uses_real_contents():
    counts = np.array([5.0, -2.0, 4.0])
    edges = [0, 1, 2, 3]
    got = render(counts, edges, summary=True)
    exp = render(clip(counts), edges, summary=True)
    assert got != exp
    summary_part = "\n".join(got.splitlines()[4:])
    assert 7.0 in _nums(summary_part)  # Tot = 5 - 2 + 4
    clipped_part = "\n".join(exp.splitlines()[4:])
    assert 9.0 in _nums(clipped_part)
    assert 9.0 not in _nums(summary_part)


def test_summary_negative_total():
    counts = np.array([1.0, -5.0])
    got = render(counts, EDGES2, summary=True)
    summary_part = "\n".join(got.splitlines()[3:])
    assert -4.0 in _nums(summary_part)


def test_summary_multi_plot_part():
    counts = np.array([[4.0, 1.0], [-3.0, 1.0]])
    got = render(counts, EDGES2, summary=True, stack=True, symbols="=|").splitlines()
    exp = render(clip(counts), EDGES2, summary=True, stack=True, symbols="=|").splitlines()
    assert got[:3] == exp[:3]
    assert got != exp


def test_summary_unchanged_without_negatives():
    counts = np.array([[4.0, 1.0], [3.0, 1.0]])
    a = render(counts, EDGES2, summary=True)
    b = render(counts.copy(), EDGES2, summary=True)
    assert a == b
    assert 7.0 in _nums("\n".join(a.splitlines()[3:]))


# ---------- unchanged behaviour ----------

def test_positive_unchanged_deterministic_bars():
    got = render(np.array([4.0, 2.0]), EDGES2, columns=40)
    lines = got.splitlines()
    assert len(lines) == 3
    assert lines[1].count("█") > lines[2].count("█") > 0
    assert lines[1].count("█") <= 40


def test_positive_input_not_mutated():
    counts = np.array([[4.0, -1.0], [-3.0, 1.0]])
    orig = counts.copy()
    render(counts, EDGES2)
    render(counts, EDGES2, stack=True)
    np.testing.assert_array_equal(counts, orig)


def test_zero_hist_unchanged():
    got = render(np.zeros(3), [0, 1, 2, 3])
    assert "█" not in got
    assert all(len(line) <= 40 for line in got.splitlines())


def test_existing_all_negative_no_bars():
    out = io.StringIO()
    hist = (np.array([-1.0, -2.0, -3.0]), np.array([0.0, 1.0, 2.0, 3.0]))
    hp.print_hist(hist, file=out, lines=12, columns=40, use_color=False)
    lines = out.getvalue().splitlines()
    assert all(len(line) <= 40 for line in lines)
    assert all("█" not in line for line in lines)
