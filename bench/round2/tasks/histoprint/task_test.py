import io

import numpy as np

import histoprint as hp


def test_all_negative_histogram_draws_no_bars():
    out = io.StringIO()
    hist = (np.array([-1.0, -2.0, -3.0]), np.array([0.0, 1.0, 2.0, 3.0]))
    hp.print_hist(hist, file=out, lines=12, columns=40, use_color=False)
    lines = out.getvalue().splitlines()
    assert all(len(line) <= 40 for line in lines)
    assert all("█" not in line for line in lines)
