import io

import progressbar


def test_s3_user_added_reference_to_label_kept_and_inserted_label_removed():
    multi = progressbar.MultiBar(fd=io.StringIO(), label_format='{label}:')
    bar = progressbar.ProgressBar(
        widgets=['body'], max_value=10, fd=io.StringIO()
    )
    multi['task'] = bar
    bar.start()
    multi.render()
    assert bar.widgets == ['task:', 'body']

    # While the bar is a member, the user adds a widget at the end that
    # is the very same object as the generated label.
    bar.widgets.append(bar.widgets[0])
    assert bar.widgets == ['task:', 'body', 'task:']

    multi.pop('task')
    # Only the inserted label at the start may go; the user's widget stays.
    assert bar.widgets == ['body', 'task:']
