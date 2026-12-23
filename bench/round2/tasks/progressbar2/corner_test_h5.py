import io

import progressbar


def test_s3_widget_added_during_membership_from_other_bar_stays():
    first = progressbar.MultiBar(fd=io.StringIO(), label_format='{label}:')
    second = progressbar.MultiBar(fd=io.StringIO(), label_format='{label}:')
    a = progressbar.ProgressBar(
        widgets=['a-body'], max_value=10, fd=io.StringIO()
    )
    b = progressbar.ProgressBar(
        widgets=['b-body'], max_value=10, fd=io.StringIO()
    )
    first['a'] = a
    a.start()
    first.render()
    second['b'] = b
    b.start()
    second.render()
    assert a.widgets == ['a:', 'a-body']
    b.widgets.append(a.widgets[0])
    assert b.widgets == ['b:', 'b-body', 'a:']
    second.pop('b')
    assert b.widgets == ['b-body', 'a:']
