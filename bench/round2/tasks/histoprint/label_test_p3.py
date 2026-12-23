import io

import numpy as np

import histoprint as hp


def _render(counts, edges):
    out = io.StringIO()
    hp.print_hist(
        (counts, edges),
        file=out,
        stack=True,
        symbols="=",
        lines=12,
        columns=40,
        use_color=False,
    )
    return out.getvalue()


def test_s2_stack_negative_in_sixth_histogram():
    edges = np.array([0.0, 1.0, 2.0])
    counts = np.array(
        [
            [4.0, 1.0],
            [0.0, 0.0],
            [0.0, 0.0],
            [0.0, 0.0],
            [0.0, 0.0],
            [-3.0, 1.0],
        ]
    )
    zeroed = np.where(counts < 0, 0.0, counts)
    assert _render(counts, edges) == _render(zeroed, edges)
