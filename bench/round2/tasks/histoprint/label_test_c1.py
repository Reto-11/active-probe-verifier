import io

import numpy as np

import histoprint as hp


def _render(counts, edges, **kwargs):
    out = io.StringIO()
    hp.print_hist((counts, edges), file=out, **kwargs)
    return out.getvalue()


def test_s2_negative_in_late_stacked_histogram_does_not_shrink_scale():
    edges = np.array([0.0, 1.0])
    counts = np.array([[4.0], [0.0], [0.0], [0.0], [0.0], [-3.0]])
    zeroed = np.clip(counts, 0, None)
    kwargs = {"stack": True, "columns": 40, "lines": 12, "use_color": False}
    got = _render(counts, edges, **kwargs)
    expected = _render(zeroed, edges, **kwargs)
    assert got == expected
