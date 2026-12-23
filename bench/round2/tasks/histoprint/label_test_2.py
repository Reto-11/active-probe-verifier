import io
import re
import warnings

import numpy as np
import pytest
from uhi.numpy_plottable import ensure_plottable_histogram

import histoprint as hp
from histoprint.formatter import HistFormatter

NL = chr(10)
BSL = chr(92)
HBAR = chr(0x2550)
VBAR = chr(0x2502)
CROSS = chr(0x256A)
BLOCK = chr(0x2588)
TICK = chr(0x2577)
COMPOSE_BSL = chr(0x20E5)
COMPOSE_SL = chr(0x20EB)
CGJ = chr(0x034F)
ANSI = re.compile(chr(27) + '[[][0-9;]*m')

EDGES2 = np.array([0.0, 1.0, 2.0])
EDGES3 = np.array([0.0, 1.0, 2.0, 3.0])


def render(hist, **kw):
    kw.setdefault('use_color', False)
    kw.setdefault('lines', 14)
    kw.setdefault('columns', 50)
    out = io.StringIO()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        hp.print_hist(hist, file=out, **kw)
    return out.getvalue()


def clipped(c):
    return np.maximum(np.asarray(c), 0)


def plot_lines(text):
    return [
        line
        for line in text.split(NL)
        if not line.strip().startswith(('Tot:', 'Avg:', 'Std:'))
    ]


def stat_line(text, key):
    return next(line for line in text.split(NL) if line.strip().startswith(key))


def visible_width(line):
    s = ANSI.sub('', line)
    for ch in (CGJ, COMPOSE_BSL, COMPOSE_SL):
        s = s.replace(ch, '')
    return len(s)


DATASETS = [
    (np.array([3.0, -5.0, 1.0]), EDGES3),
    (np.array([1.0, -10.0, 2.0, 0.5]), np.array([0.0, 0.5, 2.0, 3.0, 6.0])),
    (np.array([[4.0, 4.0], [-1.0, 1.0]]), EDGES2),
    (np.array([[-1.0, 1.0], [4.0, 4.0]]), EDGES2),
    (np.array([[2.0, -1.0, 3.0], [-4.0, 2.0, 1.0], [1.0, 1.0, -2.0]]), EDGES3),
    (np.array([[4.0, 1.0], [-3.0, 1.0]]), EDGES2),
    (np.array([[3, -2, 5], [-1, 4, 2]]), EDGES3),
]

OPTIONS = [
    {},
    {'stack': True},
    {'count_area': False},
    {'scale_bin_width': False},
    {'stack': True, 'count_area': False, 'scale_bin_width': False},
    {'title': 'T', 'labels': ('a', 'b', 'c')},
    {'print_top_edge': True},
    {'max_count': 7.5},
    {'symbols': '/' + BSL},
    {'symbols': '=|', 'stack': True},
    {'use_color': True},
    {'fg_colors': 'rgb', 'bg_colors': '000', 'use_color': True, 'stack': True},
]


@pytest.mark.parametrize('opts', OPTIONS, ids=[str(i) for i in range(len(OPTIONS))])
def test_s2_plot_matches_clipped_contents(opts):
    for counts, edges in DATASETS:
        assert render((counts, edges), **opts) == render((clipped(counts), edges), **opts)


@pytest.mark.parametrize('stack', [False, True])
def test_s2_summary_plot_part_matches_clipped(stack):
    counts = np.array([[4.0, -1.0, 2.0], [1.0, 2.0, 3.0]])
    kw = {'stack': stack, 'summary': True, 'labels': ('a', 'b'), 'symbols': '=|'}
    neg = render((counts, EDGES3), **kw)
    pos = render((clipped(counts), EDGES3), **kw)
    assert plot_lines(neg) == plot_lines(pos)


def test_s2_issue_examples_stay_within_columns():
    examples = [
        ((np.array([[4.0, 1.0], [-3.0, 1.0]]), EDGES2), {'stack': True, 'symbols': '=|'}),
        ((np.array([-1.0, -3.0]), EDGES2), {}),
        ((np.array([[4.0, 4.0], [-1.0, 1.0]]), EDGES2), {'symbols': '=|'}),
    ]
    variants = [
        {},
        {'count_area': False},
        {'scale_bin_width': False},
        {'count_area': False, 'scale_bin_width': False},
        {'use_color': True},
    ]
    for hist, kw in examples:
        for variant in variants:
            text = render(hist, columns=40, lines=12, **kw, **variant)
            for line in text.split(NL):
                assert visible_width(line) <= 40
            assert text == render((clipped(hist[0]), hist[1]), columns=40, lines=12, **kw, **variant)


def test_s2_stacked_header_and_bar_use_individual_contents():
    text = render(
        (np.array([[4.0, 1.0], [-3.0, 1.0]]), EDGES2),
        stack=True,
        symbols='=|',
        columns=40,
        lines=12,
        count_area=False,
        scale_bin_width=False,
    )
    lines = text.split(NL)
    assert lines[0].endswith('4 ' + TICK)
    assert lines[1] == '  1.000 _' + HBAR * 31


@pytest.mark.parametrize('stack', [False, True])
def test_s2_sequence_of_plottables_matches_clipped(stack):
    counts = np.array([[2.0, -3.0, 1.0], [-1.0, 2.0, 4.0]])
    neg = [ensure_plottable_histogram((row.copy(), EDGES3)) for row in counts]
    pos = [ensure_plottable_histogram((row.copy(), EDGES3)) for row in clipped(counts)]
    kw = {'stack': stack, 'symbols': '=|', 'labels': ('x', 'y')}
    assert render(neg, **kw) == render(pos, **kw)
    assert render(neg, **kw) == render((clipped(counts), EDGES3), **kw)


def test_s2_text_hist_negative_weights(monkeypatch):
    monkeypatch.setenv('COLUMNS', '50')
    monkeypatch.setenv('LINES', '20')
    data = np.array([0.5, 0.5, 1.5, 2.5, 2.5])
    weights = np.array([1.0, 1.0, -3.0, 1.5, 0.5])
    out = io.StringIO()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        hp.text_hist(data, bins=EDGES3, weights=weights, file=out)
    ref = io.StringIO()
    hp.print_hist((np.array([2.0, 0.0, 2.0]), EDGES3), file=ref)
    assert out.getvalue() == ref.getvalue()


def test_s2_histformatter_direct_and_reuse():
    kw = {'lines': 12, 'columns': 40, 'use_color': False, 'stack': True, 'symbols': '=|'}
    neg = np.array([[4.0, 1.0], [-3.0, 1.0]])
    other = np.array([[1.0, 2.0], [3.0, 0.0]])
    fmt = HistFormatter(EDGES2, **kw)
    first = fmt.format_histogram(neg)
    assert first == HistFormatter(EDGES2, **kw).format_histogram(clipped(neg))
    assert fmt.format_histogram(other) == HistFormatter(EDGES2, **kw).format_histogram(other)
    assert fmt.format_histogram(neg) == first


def _bars(counts, symbols, stack=False):
    text = render(
        (counts, EDGES2), symbols=symbols, stack=stack, columns=40, lines=10,
        count_area=False, scale_bin_width=False,
    )
    return text, [line[9:] for line in text.split(NL)[1:3]]


def test_s1_overlay_negative_second_leaves_no_mark():
    counts = np.array([[4.0, 4.0], [-1.0, 1.0]])
    text, bars = _bars(counts, '=|')
    assert bars[0] and set(bars[0]) == {HBAR}
    assert CROSS in bars[1]
    assert text == _bars(clipped(counts), '=|')[0]


def test_s1_overlay_negative_first_leaves_no_mark():
    counts = np.array([[-1.0, 1.0], [4.0, 4.0]])
    text, bars = _bars(counts, '=|')
    assert bars[0] and set(bars[0]) == {VBAR}
    assert text == _bars(clipped(counts), '=|')[0]


def test_s1_stacked_negative_middle_has_no_segment():
    counts = np.array([[2.0, 2.0], [-5.0, 1.0], [3.0, 1.0]])
    text, bars = _bars(counts, '=|=', stack=True)
    assert bars[0] and set(bars[0]) == {HBAR}
    assert VBAR in bars[1]
    assert text == _bars(clipped(counts), '=|=', stack=True)[0]


def test_s1_composing_symbol_not_drawn_for_negative():
    counts = np.array([[4.0, 4.0], [-1.0, 1.0]])
    text, bars = _bars(counts, '=' + BSL)
    assert COMPOSE_BSL not in bars[0]
    assert COMPOSE_BSL in bars[1]
    assert text == _bars(clipped(counts), '=' + BSL)[0]


S3_CASES = [
    (np.array([-1.0, -2.0, -3.0]), EDGES3, {}),
    (np.array([0.0, -1.0, 0.0, -0.5]), np.array([0.0, 1.0, 2.0, 3.0, 4.0]), {'count_area': False, 'scale_bin_width': False}),
    (np.array([[-1.0, -2.0], [-3.0, 0.0]]), EDGES2, {'stack': True}),
    (np.array([[-1.0, -2.0], [-3.0, 0.0]]), EDGES2, {'labels': ('a', 'b'), 'title': 'x'}),
    (np.array([-4.0, -1.0]), EDGES2, {'summary': True, 'labels': ('n',)}),
]


@pytest.mark.parametrize('case', S3_CASES, ids=[str(i) for i in range(len(S3_CASES))])
def test_s3_nonpositive_matches_all_zero(case):
    counts, edges, kw = case
    neg = render((counts, edges), **kw)
    zero = render((np.zeros(counts.shape), edges), **kw)
    assert plot_lines(neg) == plot_lines(zero)


def test_s3_no_bar_glyphs_when_nothing_positive():
    counts = np.array([[-1.0, -2.0, -3.0], [-2.0, 0.0, -1.0]])
    for stack in (False, True):
        text = render((counts, EDGES3), stack=stack, columns=40, lines=12)
        for ch in (BLOCK, VBAR, HBAR, CROSS, COMPOSE_BSL, COMPOSE_SL):
            assert ch not in text
        for line in text.split(NL):
            assert visible_width(line) <= 40


def test_s4_single_summary_uses_real_contents():
    text = render((np.array([4.0, -1.0, 2.0]), EDGES3), summary=True)
    assert '5.00e+00' in stat_line(text, 'Tot:')
    assert '1.10e+00' in stat_line(text, 'Avg:')
    assert '1.02e+00' in stat_line(text, 'Std:')


def test_s4_stacked_summary_uses_real_contents():
    counts = np.array([[4.0, -1.0, 2.0], [1.0, -2.0, 4.0]])
    for stack in (False, True):
        text = render((counts, EDGES3), summary=True, stack=stack, labels=('a', 'b'))
        tot = stat_line(text, 'Tot:')
        avg = stat_line(text, 'Avg:')
        std = stat_line(text, 'Std:')
        assert '5.00e+00' in tot and '3.00e+00' in tot
        assert tot.index('5.00e+00') < tot.index('3.00e+00')
        assert avg.index('1.10e+00') < avg.index('2.50e+00')
        assert std.index('1.02e+00') < std.index('8.16e-01')


def test_s4_repeated_and_plottable_route():
    arr = np.array([4.0, -1.0, 2.0])
    for _ in range(2):
        text = render((arr, EDGES3), summary=True)
        assert '5.00e+00' in stat_line(text, 'Tot:')
    plottable = [ensure_plottable_histogram((arr.copy(), EDGES3))]
    for _ in range(2):
        text = render(plottable, summary=True)
        assert '5.00e+00' in stat_line(text, 'Tot:')
        assert '1.10e+00' in stat_line(text, 'Avg:')


def test_s5_golden_single():
    text = render(
        (np.array([1.0, 2.0]), EDGES2), columns=30, lines=4, symbols='=',
        count_area=False, scale_bin_width=False,
    )
    expected = (
        '  0.000 _' + ' ' * 18 + '2 ' + TICK + NL
        + '  1.000 _' + HBAR * 10 + NL
        + '  2.000 _' + HBAR * 21 + NL
    )
    assert text == expected


def test_s5_golden_overlay():
    text = render(
        (np.array([[2.0, 1.0], [1.0, 2.0]]), EDGES2), columns=30, lines=4, symbols='=|',
        count_area=False, scale_bin_width=False,
    )
    expected = (
        '  0.000 _' + ' ' * 18 + '2 ' + TICK + NL
        + '  1.000 _' + CROSS * 10 + HBAR * 11 + NL
        + '  2.000 _' + CROSS * 10 + VBAR * 11 + NL
    )
    assert text == expected
