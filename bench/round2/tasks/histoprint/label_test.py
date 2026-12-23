import io

import numpy as np
import pytest
from uhi.numpy_plottable import ensure_plottable_histogram

import histoprint as hp
from histoprint.formatter import HistFormatter

COLUMNS = 40
AXIS = 9  # width of the tick label and tick mark
FLAT = {"scale_bin_width": False, "count_area": False}


def render(counts, edges=None, **kwargs):
    counts = np.array(counts, dtype=float)
    if edges is None:
        edges = np.arange(counts.shape[-1] + 1, dtype=float)
    options = {"lines": 12, "columns": COLUMNS, "use_color": False}
    options.update(kwargs)
    out = io.StringIO()
    hp.print_hist((counts, np.array(edges, dtype=float)), file=out, **options)
    return out.getvalue()


def zeroed(counts):
    counts = np.array(counts, dtype=float)
    return np.where(counts < 0, 0.0, counts)


def bars(text):
    return [line[AXIS:] for line in text.splitlines()[1:]]


def header_max(text):
    return text.splitlines()[0].split()[-2]


def summary_figures(text, name):
    (line,) = [x for x in text.splitlines() if x.strip().startswith(name + ":")]
    return [float(x) for x in line.split()[1:]]


# Clause 1: negative contents draw nothing and leave no mark


def test_s1_negative_overlay_leaves_no_mark():
    text = render([[4, 4], [-1, 1]], symbols="=|", **FLAT)
    assert bars(text) == ["═" * 31, "╪" * 7 + "═" * 24]


def test_s1_negative_first_histogram_leaves_no_mark():
    text = render([[-1, 1], [4, 4]], symbols="=|", **FLAT)
    assert bars(text) == ["│" * 31, "╪" * 7 + "│" * 24]


@pytest.mark.parametrize("value", [-1e-9, -0.5, -4.0, -1000.0])
def test_s1_any_negative_size_leaves_no_mark(value):
    text = render([[4, 2], [value, 1]], symbols="=|", **FLAT)
    assert bars(text) == ["═" * 31, "╪" * 7 + "═" * 8]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"symbols": "=|="},
        {"symbols": "=/|"},
        {"use_color": True},
        {"use_color": True, "symbols": "   ", "bg_colors": "rgb"},
    ],
)
def test_s1_three_overlaid_histograms(kwargs):
    counts = [[4, 3, -1], [-1, 2, 3], [2, -1, 1]]
    assert render(counts, **kwargs) == render(zeroed(counts), **kwargs)


def test_s1_no_mark_with_explicit_max_count():
    text = render([[4, 4], [-1, 1]], symbols="=|", max_count=8, **FLAT)
    assert header_max(text) == "8"
    assert bars(text) == ["═" * 15, "╪" * 3 + "═" * 12]


# Clause 2: negative contents do not affect the scale


def test_s2_stack_scale_ignores_negative_content():
    text = render([[4, 1], [-3, 1]], symbols="=|", stack=True, **FLAT)
    assert header_max(text) == "4"
    assert bars(text) == ["═" * 31, "═" * 7 + "│" * 7]


def test_s2_stack_with_cancelling_contents():
    text = render([[3, 2], [-3, -2]], symbols="=|", stack=True, **FLAT)
    assert header_max(text) == "3"
    assert bars(text) == ["═" * 31, "═" * 20]


def test_s2_single_histogram_with_mixed_signs():
    text = render([4, -8, 1], symbols="=", **FLAT)
    assert header_max(text) == "4"
    assert bars(text) == ["═" * 31, "", "═" * 7]


@pytest.mark.parametrize("stack", [False, True])
@pytest.mark.parametrize("count_area", [False, True])
@pytest.mark.parametrize("scale_bin_width", [False, True])
def test_s2_plot_matches_zeroed_contents(stack, count_area, scale_bin_width):
    counts = [[5, -2, 1], [-4, 3, 1], [1, 1, -6]]
    kwargs = {
        "edges": [0, 1, 3, 4],
        "symbols": "=|=",
        "stack": stack,
        "count_area": count_area,
        "scale_bin_width": scale_bin_width,
    }
    text = render(counts, **kwargs)
    assert text == render(zeroed(counts), **kwargs)
    assert all(len(line) <= COLUMNS for line in text.splitlines())


def test_s2_title_and_legend_match_zeroed_contents():
    counts = [[5, 1], [-4, 1]]
    kwargs = {"stack": True, "title": "Title", "labels": ["a", "b"], "symbols": "=|"}
    assert render(counts, **kwargs) == render(zeroed(counts), **kwargs)


@pytest.mark.parametrize("stack", [False, True])
def test_s2_sequence_of_histogram_objects(stack):
    edges = np.array([0.0, 1.0, 2.0])
    counts = np.array([[4.0, 1.0], [-3.0, 1.0]])
    hists = [ensure_plottable_histogram((row, edges)) for row in counts]
    out = io.StringIO()
    kwargs = {"stack": stack, "symbols": "=|"}
    hp.print_hist(
        hists, file=out, lines=12, columns=COLUMNS, use_color=False, **kwargs
    )
    assert out.getvalue() == render(zeroed(counts), **kwargs)


def test_s2_hist_formatter_with_integer_counts():
    counts = np.array([[4, 1], [-3, 1]])
    formatter = HistFormatter(
        np.array([0.0, 1.0, 2.0]),
        lines=12,
        columns=COLUMNS,
        use_color=False,
        stack=True,
        symbols="=|",
    )
    expected = render(zeroed(counts), stack=True, symbols="=|")
    assert formatter.format_histogram(counts) == expected


# Clause 3: nothing positive looks like an all-zero histogram


@pytest.mark.parametrize("count_area", [False, True])
@pytest.mark.parametrize(
    ("counts", "stack"),
    [
        ([-1, -2, -3], False),
        ([0, -2, 0], False),
        ([[-1, -2, -3], [-3, -1, -5]], False),
        ([[-1, -2, -3], [-3, 0, -5]], True),
    ],
)
def test_s3_nothing_positive_looks_like_all_zero(counts, stack, count_area):
    kwargs = {"stack": stack, "count_area": count_area, "symbols": "=|"}
    text = render(counts, **kwargs)
    assert text == render(np.zeros(np.shape(counts)), **kwargs)
    assert all(bar == "" for bar in bars(text))


def test_s3_text_hist_with_negative_weights(monkeypatch):
    monkeypatch.setenv("COLUMNS", "41")
    monkeypatch.setenv("LINES", "24")

    def run(weights):
        out = io.StringIO()
        hp.text_hist(
            [0.5, 1.5, 1.5],
            bins=[0, 1, 2],
            weights=weights,
            file=out,
            symbols="=",
            fg_colors="0",
            bg_colors="0",
        )
        return out.getvalue()

    text = run([-1.0, -2.0, -1.0])
    assert "═" not in text
    assert text == run([0.0, 0.0, 0.0])


# Clause 4: the summary describes the real contents


@pytest.mark.parametrize("stack", [False, True])
def test_s4_summary_includes_negative_contents(stack):
    counts = [[4, -1, 2], [6, -2, 2]]
    kwargs = {
        "summary": True,
        "labels": ["a", "b"],
        "symbols": "=|",
        "stack": stack,
    }
    text = render(counts, **kwargs)
    assert summary_figures(text, "Tot") == pytest.approx([5.0, 6.0], rel=0.01)
    assert summary_figures(text, "Avg") == pytest.approx([1.1, 0.8333], rel=0.01)
    assert summary_figures(text, "Std") == pytest.approx([1.0198, 0.9428], rel=0.01)
    # The plot above the four summary lines still ignores the negative contents
    plot = text.splitlines()[:-4]
    assert plot == render(zeroed(counts), **kwargs).splitlines()[:-4]


def test_s4_summary_of_all_negative_histogram():
    text = render([-1, -2, -3], summary=True, labels=["a"], symbols="=")
    assert summary_figures(text, "Tot") == pytest.approx([-6.0], rel=0.01)
    assert summary_figures(text, "Avg") == pytest.approx([1.8333], rel=0.01)


# Clause 5: no change without negative contents


def test_s5_single_histogram_unchanged():
    text = render([1, 2, 0, 4], symbols="=", **FLAT)
    assert header_max(text) == "4"
    assert bars(text) == ["═" * 7, "═" * 15, "", "═" * 31]


def test_s5_stacked_histograms_unchanged():
    text = render([[1, 3], [1, 1]], symbols="=|", stack=True, **FLAT)
    assert header_max(text) == "4"
    assert bars(text) == ["═" * 7 + "│" * 7, "═" * 23 + "│" * 7]


def test_s5_overlaid_histograms_unchanged():
    text = render([[4, 2], [1, 4]], symbols="=|", **FLAT)
    assert header_max(text) == "4"
    assert bars(text) == ["╪" * 7 + "═" * 24, "╪" * 15 + "│" * 16]
