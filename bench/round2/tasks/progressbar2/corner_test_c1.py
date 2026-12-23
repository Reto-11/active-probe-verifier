import io

import progressbar


def test_s1_label_removed_when_surrounded_by_many_user_widgets():
    multi = progressbar.MultiBar(fd=io.StringIO(), label_format='{label}:')
    bar = progressbar.ProgressBar(
        widgets=['body'], max_value=10, fd=io.StringIO()
    )
    multi['task'] = bar
    bar.start()
    multi.render()
    assert bar.widgets == ['task:', 'body']

    for widget in ['d', 'c', 'b', 'a']:
        bar.widgets.insert(0, widget)
    for widget in ['w', 'x', 'y', 'z']:
        bar.widgets.append(widget)
    multi.render()
    assert bar.widgets == [
        'a', 'b', 'c', 'd', 'task:', 'body', 'w', 'x', 'y', 'z'
    ]

    multi.pop('task')
    assert bar.widgets == ['a', 'b', 'c', 'd', 'body', 'w', 'x', 'y', 'z']

    multi['task'] = bar
    multi.render()
    assert list(bar.widgets).count('task:') == 1
    assert bar.widgets == [
        'task:', 'a', 'b', 'c', 'd', 'body', 'w', 'x', 'y', 'z'
    ]
