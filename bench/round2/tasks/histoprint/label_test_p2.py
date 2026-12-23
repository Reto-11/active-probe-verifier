import io

import numpy as np

import histoprint as hp


def _render(counts, edges):
    out = io.StringIO()
    hp.print_hist((counts, edges), file=out, stack=True, symbols="=|", lines=12, columns=40, use_color=False)
    return out.getvalue()


def test_s3_six_stacked_all_negative_matches_all_zero():
    edges = np.array([0.0, 1.0, 2.0])
    counts = -np.ones((6, 2)) * 3.0
    zeros = np.zeros((6, 2))
    assert _render(counts, edges) == _render(zeros, edges)
