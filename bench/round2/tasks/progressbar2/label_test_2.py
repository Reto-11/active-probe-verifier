import io
import time

import progressbar


def _multi(**kwargs):
    kwargs.setdefault('fd', io.StringIO())
    kwargs.setdefault('label_format', '{label}:')
    return progressbar.MultiBar(**kwargs)


def _bar(*widgets):
    if not widgets:
        widgets = ('body',)
    return progressbar.ProgressBar(
        widgets=list(widgets), max_value=10, fd=io.StringIO()
    )


def _join(multi, key, bar):
    multi[key] = bar
    if not bar.started():
        bar.start()
    multi.render()


def _expire(multi, key):
    for _ in range(200):
        time.sleep(0.02)
        multi.render()
        if key not in multi:
            return
    raise AssertionError('bar never expired')


# ---------------------------------------------------------------- S1

def test_s1_del_removes_prepended_label():
    multi = _multi()
    bar = _bar()
    _join(multi, 'task', bar)
    assert bar.widgets == ['task:', 'body']
    del multi['task']
    assert bar.widgets == ['body']


def test_s1_pop_with_default_removes_label():
    multi = _multi()
    bar = _bar()
    _join(multi, 'task', bar)
    assert multi.pop('task', None) is bar
    assert bar.widgets == ['body']


def test_s1_popitem_removes_label_of_popped_bar_only():
    multi = _multi()
    a = _bar()
    b = _bar()
    _join(multi, 'a', a)
    _join(multi, 'b', b)
    key, popped = multi.popitem()
    assert key == 'b' and popped is b
    assert b.widgets == ['body']
    assert a.widgets == ['a:', 'body']


def test_s1_clear_removes_labels_of_all_bars():
    multi = _multi()
    a = _bar()
    b = _bar('x', 'y')
    _join(multi, 'a', a)
    _join(multi, 'b', b)
    multi.clear()
    assert a.widgets == ['body']
    assert b.widgets == ['x', 'y']


def test_s1_replacement_by_assignment_removes_label():
    multi = _multi()
    old = _bar()
    new = _bar()
    _join(multi, 'task', old)
    multi['task'] = new
    assert old.widgets == ['body']


def test_s1_replacement_by_update_removes_label():
    multi = _multi()
    old = _bar()
    new = _bar()
    _join(multi, 'task', old)
    multi.update({'task': new})
    assert old.widgets == ['body']


def test_s1_replacement_by_update_kwargs_removes_label():
    multi = _multi()
    old = _bar()
    new = _bar()
    _join(multi, 'task', old)
    multi.update(task=new)
    assert old.widgets == ['body']


def test_s1_replacement_by_inplace_or_removes_label():
    multi = _multi()
    old = _bar()
    new = _bar()
    _join(multi, 'task', old)
    multi |= {'task': new}
    assert old.widgets == ['body']


def test_s1_append_label_removed_on_pop():
    multi = _multi(prepend_label=False, append_label=True)
    bar = _bar()
    _join(multi, 'task', bar)
    assert bar.widgets == ['body', 'task:']
    multi.pop('task')
    assert bar.widgets == ['body']


def test_s1_both_labels_removed_on_pop():
    multi = _multi(prepend_label=True, append_label=True)
    bar = _bar()
    _join(multi, 'task', bar)
    assert bar.widgets == ['task:', 'body', 'task:']
    multi.pop('task')
    assert bar.widgets == ['body']


def test_s1_expiry_through_remove_finished_removes_label():
    multi = _multi(remove_finished=0.01)
    bar = _bar()
    _join(multi, 'task', bar)
    assert bar.widgets == ['task:', 'body']
    bar.finish()
    multi.render()
    _expire(multi, 'task')
    assert bar.widgets == ['body']


def test_s1_expiry_removes_both_labels_when_labelled_on_finish():
    multi = _multi(
        remove_finished=0.01, prepend_label=True, append_label=True
    )
    bar = _bar()
    multi['task'] = bar
    bar.start()
    bar.finish()
    multi.render()
    _expire(multi, 'task')
    assert bar.widgets == ['body']


# ---------------------------------------------------------------- S2

def test_s2_repeated_pop_and_readd_keeps_single_label():
    multi = _multi()
    bar = _bar()
    _join(multi, 'task', bar)
    for _ in range(4):
        multi.pop('task')
        assert bar.widgets == ['body']
        multi['task'] = bar
        multi.render()
        multi.render()
        assert bar.widgets == ['task:', 'body']


def test_s2_readd_after_del_with_both_labels():
    multi = _multi(prepend_label=True, append_label=True)
    bar = _bar()
    _join(multi, 'task', bar)
    for _ in range(3):
        del multi['task']
        multi['task'] = bar
        multi.render()
        assert bar.widgets == ['task:', 'body', 'task:']


def test_s2_readd_under_other_key_uses_new_key():
    multi = _multi()
    bar = _bar()
    _join(multi, 'task', bar)
    multi.pop('task')
    multi['other'] = bar
    multi.render()
    assert bar.widgets == ['other:', 'body']


def test_s2_readd_after_clear():
    multi = _multi()
    bar = _bar()
    _join(multi, 'task', bar)
    multi.clear()
    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['task:', 'body']


def test_s2_readd_after_being_replaced():
    multi = _multi()
    bar = _bar()
    other = _bar()
    _join(multi, 'task', bar)
    multi['task'] = other
    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['task:', 'body']


def test_s2_join_second_multibar_after_leaving_first():
    first = _multi()
    second = _multi(label_format='<{label}>')
    bar = _bar()
    _join(first, 'task', bar)
    first.pop('task')
    second['job'] = bar
    second.render()
    assert bar.widgets == ['<job>', 'body']
    second.pop('job')
    assert bar.widgets == ['body']
    first['task'] = bar
    first.render()
    assert bar.widgets == ['task:', 'body']


def test_s2_readd_after_expiry_gets_one_label():
    multi = _multi(remove_finished=0.01)
    bar = _bar()
    _join(multi, 'task', bar)
    bar.finish()
    multi.render()
    _expire(multi, 'task')
    multi['task'] = bar
    multi.render()
    assert 'task' in multi
    assert bar.widgets == ['task:', 'body']


# ---------------------------------------------------------------- S3

def test_s3_widgets_added_during_membership_stay_in_order():
    multi = _multi()
    bar = _bar('a', 'b')
    _join(multi, 'task', bar)
    bar.widgets.insert(2, 'mid')
    bar.widgets.append('tail')
    assert bar.widgets == ['task:', 'a', 'mid', 'b', 'tail']
    multi.pop('task')
    assert bar.widgets == ['a', 'mid', 'b', 'tail']


def test_s3_same_text_widget_after_prepended_label_stays():
    multi = _multi()
    bar = _bar('body', 'task:')
    _join(multi, 'task', bar)
    assert bar.widgets == ['task:', 'body', 'task:']
    multi.pop('task')
    assert bar.widgets == ['body', 'task:']


def test_s3_same_text_widget_before_appended_label_stays():
    multi = _multi(prepend_label=False, append_label=True)
    bar = _bar('task:', 'body')
    _join(multi, 'task', bar)
    assert bar.widgets == ['task:', 'body', 'task:']
    multi.pop('task')
    assert bar.widgets == ['task:', 'body']


def test_s3_never_labelled_bar_unchanged_on_pop():
    multi = _multi()
    bar = _bar('task:', 'body')
    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['task:', 'body']
    multi.pop('task')
    assert bar.widgets == ['task:', 'body']


def test_s3_labels_disabled_bar_unchanged_on_clear():
    multi = _multi(prepend_label=False, append_label=False)
    bar = _bar('task:', 'body', 'task:')
    _join(multi, 'task', bar)
    assert bar.widgets == ['task:', 'body', 'task:']
    multi.clear()
    assert bar.widgets == ['task:', 'body', 'task:']


def test_s3_hand_removed_label_leaves_nothing_else_removed():
    multi = _multi()
    bar = _bar()
    _join(multi, 'task', bar)
    bar.widgets.pop(0)
    bar.widgets.append('task:')
    assert bar.widgets == ['body', 'task:']
    multi.pop('task')
    assert bar.widgets == ['body', 'task:']


def test_s3_hand_removed_label_then_replacement():
    multi = _multi()
    bar = _bar('body', 'more')
    _join(multi, 'task', bar)
    del bar.widgets[0]
    multi['task'] = _bar()
    assert bar.widgets == ['body', 'more']


# ---------------------------------------------------------------- S4

def test_s4_label_format_changed_after_labelling():
    multi = _multi()
    bar = _bar()
    _join(multi, 'task', bar)
    multi.label_format = '[{label}]'
    multi.pop('task')
    assert bar.widgets == ['body']
    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['[task]', 'body']


def test_s4_prepend_disabled_after_labelling():
    multi = _multi()
    bar = _bar()
    _join(multi, 'task', bar)
    multi.prepend_label = False
    multi.append_label = True
    multi.pop('task')
    assert bar.widgets == ['body']
    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['body', 'task:']


def test_s4_append_disabled_after_labelling_on_clear():
    multi = _multi(prepend_label=True, append_label=True)
    bar = _bar()
    _join(multi, 'task', bar)
    multi.append_label = False
    multi.label_format = '{label}!'
    multi.clear()
    assert bar.widgets == ['body']
    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['task!', 'body']


def test_s4_append_enabled_after_prepend_labelling():
    multi = _multi()
    bar = _bar()
    _join(multi, 'task', bar)
    multi.append_label = True
    del multi['task']
    assert bar.widgets == ['body']
    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['task:', 'body', 'task:']


def test_s4_settings_changed_before_expiry():
    multi = _multi(remove_finished=0.01)
    bar = _bar()
    _join(multi, 'task', bar)
    bar.finish()
    multi.render()
    multi.label_format = '#{label}'
    multi.prepend_label = False
    _expire(multi, 'task')
    assert bar.widgets == ['body']


# ---------------------------------------------------------------- S5

def test_s5_repeated_renders_keep_single_label():
    multi = _multi(prepend_label=True, append_label=True)
    bar = _bar()
    _join(multi, 'task', bar)
    for _ in range(5):
        multi.render()
    assert bar.widgets == ['task:', 'body', 'task:']


def test_s5_reassign_same_key_does_not_relabel():
    multi = _multi()
    bar = _bar()
    _join(multi, 'task', bar)
    multi['task'] = bar
    assert bar.widgets == ['task:', 'body']
    multi.render()
    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['task:', 'body']


def test_s5_update_with_same_bar_does_not_relabel():
    multi = _multi()
    bar = _bar()
    _join(multi, 'task', bar)
    multi.update({'task': bar})
    multi |= {'task': bar}
    multi.render()
    assert bar.widgets == ['task:', 'body']




def test_s5_other_bar_unaffected_by_expiry():
    multi = _multi(remove_finished=0.01)
    done = _bar()
    stay = _bar()
    _join(multi, 'done', done)
    _join(multi, 'stay', stay)
    done.finish()
    multi.render()
    _expire(multi, 'done')
    multi.render()
    assert done.widgets == ['body']
    assert stay.widgets == ['stay:', 'body']
