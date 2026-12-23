import io
import time

import pytest

import progressbar


def make_multi(**kwargs):
    kwargs.setdefault('label_format', '{label}:')
    return progressbar.MultiBar(fd=io.StringIO(), **kwargs)


def make_bar(widgets=None, max_value=10):
    if widgets is None:
        widgets = ['body']
    return progressbar.ProgressBar(
        widgets=list(widgets), max_value=max_value, fd=io.StringIO()
    )


def add_and_render(multi, key, bar, start=True):
    multi[key] = bar
    if start:
        bar.start()
    multi.render()
    return bar


def labelled(key='task', body=None):
    return [f'{key}:'] + list(body or ['body'])


# ---------------------------------------------------------------- reported


def test_reported_case():
    multi = make_multi()
    bar = make_bar()
    multi['task'] = bar
    bar.start()
    multi.render()
    assert bar.widgets == ['task:', 'body']

    multi.pop('task')
    assert bar.widgets == ['body']

    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['task:', 'body']


def test_label_present_while_member():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    assert bar.widgets == ['task:', 'body']
    multi.render()
    multi.render()
    assert bar.widgets == ['task:', 'body']


# ------------------------------------------------------- ways of leaving


def _pop(multi, bar, key):
    assert multi.pop(key) is bar


def _del(multi, bar, key):
    del multi[key]


def _popitem(multi, bar, key):
    assert multi.popitem() == (key, bar)


def _clear(multi, bar, key):
    multi.clear()


def _replace(multi, bar, key):
    multi[key] = make_bar()


def _update_replace(multi, bar, key):
    multi.update({key: make_bar()})


def _pop_default(multi, bar, key):
    assert multi.pop(key, None) is bar


LEAVERS = [
    _pop,
    _del,
    _popitem,
    _clear,
    _replace,
    _update_replace,
    _pop_default,
]


@pytest.mark.parametrize('leave', LEAVERS)
def test_leaving_removes_generated_label(leave):
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    assert bar.widgets == ['task:', 'body']
    leave(multi, bar, 'task')
    assert bar.widgets == ['body']


@pytest.mark.parametrize('leave', LEAVERS)
def test_readding_after_leaving_labels_once(leave):
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    leave(multi, bar, 'task')
    if 'task' in multi:
        multi.pop('task')
    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['task:', 'body']


@pytest.mark.parametrize('leave', LEAVERS)
def test_leaving_with_both_ends(leave):
    multi = make_multi(append_label=True)
    bar = add_and_render(multi, 'task', make_bar())
    assert bar.widgets == ['task:', 'body', 'task:']
    leave(multi, bar, 'task')
    assert bar.widgets == ['body']


@pytest.mark.parametrize('leave', LEAVERS)
def test_leaving_with_append_only(leave):
    multi = make_multi(prepend_label=False, append_label=True)
    bar = add_and_render(multi, 'task', make_bar())
    assert bar.widgets == ['body', 'task:']
    leave(multi, bar, 'task')
    assert bar.widgets == ['body']


def test_pop_returns_bar_and_default_for_missing():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    assert multi.pop('task') is bar
    sentinel = object()
    assert multi.pop('task', sentinel) is sentinel
    assert bar.widgets == ['body']


def test_repeated_cycles_never_accumulate():
    multi = make_multi()
    bar = make_bar()
    for _ in range(5):
        multi['task'] = bar
        if not bar.started():
            bar.start()
        multi.render()
        multi.render()
        assert bar.widgets == ['task:', 'body']
        multi.pop('task')
        assert bar.widgets == ['body']


def test_repeated_cycles_both_ends():
    multi = make_multi(append_label=True)
    bar = make_bar()
    for _ in range(4):
        multi['task'] = bar
        if not bar.started():
            bar.start()
        multi.render()
        assert bar.widgets == ['task:', 'body', 'task:']
        del multi['task']
        assert bar.widgets == ['body']


# ------------------------------------------------------- expiry / finished


def test_remove_finished_expiry_removes_label():
    multi = make_multi(remove_finished=0.05)
    bar = add_and_render(multi, 'task', make_bar())
    bar.finish()
    multi.render()
    assert 'task' in multi
    time.sleep(0.15)
    multi.render()
    assert 'task' not in multi
    assert 'task:' not in bar.widgets
    assert 'body' in bar.widgets


def test_remove_finished_expiry_both_ends():
    multi = make_multi(remove_finished=0.05, append_label=True)
    bar = add_and_render(multi, 'task', make_bar())
    bar.finish()
    multi.render()
    time.sleep(0.15)
    multi.render()
    assert 'task' not in multi
    assert bar.widgets == ['body']


def test_readd_after_expiry_labels_once():
    multi = make_multi(remove_finished=0.05)
    bar = add_and_render(multi, 'task', make_bar())
    bar.finish()
    multi.render()
    time.sleep(0.15)
    multi.render()
    assert 'task' not in multi
    multi['task'] = bar
    multi.render()
    assert bar.widgets.count('task:') == 1
    assert bar.widgets == ['task:', 'body']


def test_expiry_of_one_bar_does_not_touch_others():
    multi = make_multi(remove_finished=0.05)
    a = add_and_render(multi, 'a', make_bar())
    b = add_and_render(multi, 'b', make_bar())
    a.finish()
    multi.render()
    time.sleep(0.15)
    multi.render()
    assert 'a' not in multi
    assert a.widgets == ['body']
    assert b.widgets == ['b:', 'body']


# ------------------------------------------------ settings changed later


def test_label_format_changed_after_labelling():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    multi.label_format = '[{label}] >>'
    multi.pop('task')
    assert bar.widgets == ['body']


def test_label_format_changed_then_readd_uses_new_format():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    multi.label_format = '[{label}]'
    multi.pop('task')
    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['[task]', 'body']


def test_prepend_disabled_after_labelling():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    multi.prepend_label = False
    multi.pop('task')
    assert bar.widgets == ['body']


def test_append_disabled_after_labelling():
    multi = make_multi(append_label=True)
    bar = add_and_render(multi, 'task', make_bar())
    multi.append_label = False
    multi.pop('task')
    assert bar.widgets == ['body']


def test_both_disabled_after_labelling():
    multi = make_multi(append_label=True)
    bar = add_and_render(multi, 'task', make_bar())
    multi.prepend_label = False
    multi.append_label = False
    multi.pop('task')
    assert bar.widgets == ['body']


def test_append_enabled_after_labelling_does_not_remove_extra():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    multi.append_label = True
    multi.pop('task')
    assert bar.widgets == ['body']


def test_settings_changed_then_readd_uses_current_settings():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    multi.pop('task')
    multi.prepend_label = False
    multi.append_label = True
    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['body', 'task:']


# --------------------------------------------------------- preserved widgets


def test_widget_added_while_member_is_kept_at_end():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    bar.widgets.append('extra')
    multi.pop('task')
    assert bar.widgets == ['body', 'extra']


def test_widget_added_in_front_while_member_is_kept():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    bar.widgets.insert(0, 'first')
    multi.pop('task')
    assert bar.widgets == ['first', 'body']


def test_widget_added_after_end_label_is_kept():
    multi = make_multi(append_label=True)
    bar = add_and_render(multi, 'task', make_bar())
    bar.widgets.append('extra')
    bar.widgets.insert(0, 'first')
    multi.pop('task')
    assert bar.widgets == ['first', 'body', 'extra']


def test_widget_in_middle_kept_in_order():
    multi = make_multi(append_label=True)
    bar = add_and_render(multi, 'task', make_bar(['a', 'b', 'c']))
    bar.widgets.insert(2, 'mid')
    multi.pop('task')
    assert bar.widgets == ['a', 'mid', 'b', 'c']


def test_user_widget_equal_to_label_at_start_is_kept():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar(['task:', 'body']))
    assert bar.widgets == ['task:', 'task:', 'body']
    multi.pop('task')
    assert bar.widgets == ['task:', 'body']


def test_user_widget_equal_to_label_at_end_is_kept():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar(['body', 'task:']))
    multi.pop('task')
    assert bar.widgets == ['body', 'task:']


def test_user_widgets_equal_to_label_with_both_ends():
    multi = make_multi(append_label=True)
    bar = add_and_render(multi, 'task', make_bar(['task:', 'body', 'task:']))
    assert len(bar.widgets) == 5
    multi.pop('task')
    assert bar.widgets == ['task:', 'body', 'task:']


def test_user_widget_equal_to_label_survives_readd_cycle():
    multi = make_multi()
    bar = make_bar(['task:', 'body'])
    for _ in range(3):
        multi['task'] = bar
        if not bar.started():
            bar.start()
        multi.render()
        assert bar.widgets == ['task:', 'task:', 'body']
        multi.pop('task')
        assert bar.widgets == ['task:', 'body']


def test_never_labelled_bar_untouched_on_leaving():
    multi = make_multi()
    bar = make_bar(['task:', 'body'])
    multi['task'] = bar
    multi.pop('task')
    assert bar.widgets == ['task:', 'body']


@pytest.mark.parametrize('leave', LEAVERS)
def test_never_rendered_bar_untouched_for_all_leavers(leave):
    multi = make_multi(append_label=True)
    bar = make_bar(['task:', 'body', 'task:'])
    multi['task'] = bar
    leave(multi, bar, 'task')
    assert bar.widgets == ['task:', 'body', 'task:']


def test_labels_disabled_nothing_removed():
    multi = make_multi(prepend_label=False, append_label=False)
    bar = add_and_render(multi, 'task', make_bar(['task:', 'body']))
    assert bar.widgets == ['task:', 'body']
    multi.pop('task')
    assert bar.widgets == ['task:', 'body']


def test_label_removed_by_hand_nothing_else_removed():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    bar.widgets.pop(0)
    multi.pop('task')
    assert bar.widgets == ['body']


def test_label_removed_by_hand_equal_text_widget_kept():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar(['body', 'task:']))
    assert bar.widgets == ['task:', 'body', 'task:']
    bar.widgets.pop(0)
    multi.pop('task')
    assert bar.widgets == ['body', 'task:']


def test_end_label_removed_by_hand_only_start_label_removed():
    multi = make_multi(append_label=True)
    bar = add_and_render(multi, 'task', make_bar())
    bar.widgets.pop()
    multi.pop('task')
    assert bar.widgets == ['body']


# ------------------------------------------------------------ re-adding


def test_readd_under_different_key():
    multi = make_multi()
    bar = add_and_render(multi, 'one', make_bar())
    assert bar.widgets == ['one:', 'body']
    multi.pop('one')
    multi['two'] = bar
    multi.render()
    assert bar.widgets == ['two:', 'body']


def test_readd_under_different_key_both_ends():
    multi = make_multi(append_label=True)
    bar = add_and_render(multi, 'one', make_bar())
    multi.pop('one')
    multi['two'] = bar
    multi.render()
    assert bar.widgets == ['two:', 'body', 'two:']


def test_join_different_multibar_after_leaving():
    first = make_multi()
    second = make_multi(label_format='<{label}>')
    bar = add_and_render(first, 'task', make_bar())
    first.pop('task')
    assert bar.widgets == ['body']
    second['job'] = bar
    second.render()
    assert bar.widgets == ['<job>', 'body']
    second.pop('job')
    assert bar.widgets == ['body']


def test_different_multibar_with_other_ends():
    first = make_multi()
    second = make_multi(prepend_label=False, append_label=True)
    bar = add_and_render(first, 'task', make_bar())
    first.clear()
    second['task'] = bar
    second.render()
    assert bar.widgets == ['body', 'task:']


def test_move_between_multibars_repeatedly():
    a = make_multi(label_format='A{label}')
    b = make_multi(label_format='B{label}')
    bar = make_bar()
    a['x'] = bar
    bar.start()
    a.render()
    for _ in range(3):
        assert bar.widgets == ['Ax', 'body']
        a.pop('x')
        b['y'] = bar
        b.render()
        assert bar.widgets == ['By', 'body']
        b.pop('y')
        a['x'] = bar
        a.render()


def test_replacement_key_taken_by_other_bar():
    multi = make_multi()
    first = add_and_render(multi, 'task', make_bar())
    second = add_and_render(multi, 'task', make_bar(['other']))
    assert first.widgets == ['body']
    assert second.widgets == ['task:', 'other']
    multi.render()
    assert second.widgets == ['task:', 'other']
    assert 'task' in multi and multi['task'] is second


def test_replaced_bar_can_move_to_other_key():
    multi = make_multi()
    first = add_and_render(multi, 'task', make_bar())
    multi['task'] = make_bar(['other'])
    multi['moved'] = first
    multi.render()
    assert first.widgets == ['moved:', 'body']


# ------------------------------------------------- bars that stay unchanged


def test_assigning_same_bar_to_same_key_keeps_label():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    multi['task'] = bar
    assert bar.widgets == ['task:', 'body']
    multi.render()
    assert bar.widgets == ['task:', 'body']
    assert multi['task'] is bar


def test_assigning_same_bar_to_same_key_keeps_label_both_ends():
    multi = make_multi(append_label=True)
    bar = add_and_render(multi, 'task', make_bar())
    multi['task'] = bar
    multi.render()
    assert bar.widgets == ['task:', 'body', 'task:']


def test_update_with_same_bar_keeps_label():
    multi = make_multi()
    bar = add_and_render(multi, 'task', make_bar())
    multi.update({'task': bar})
    multi.render()
    assert bar.widgets == ['task:', 'body']


def test_removing_one_bar_keeps_others_labelled_once():
    multi = make_multi()
    bars = {k: add_and_render(multi, k, make_bar()) for k in 'abc'}
    multi.pop('b')
    multi.render()
    multi.render()
    assert bars['a'].widgets == ['a:', 'body']
    assert bars['b'].widgets == ['body']
    assert bars['c'].widgets == ['c:', 'body']


def test_replacing_one_bar_keeps_others_labelled_once():
    multi = make_multi(append_label=True)
    a = add_and_render(multi, 'a', make_bar())
    b = add_and_render(multi, 'b', make_bar())
    multi['a'] = make_bar(['new'])
    multi.render()
    assert a.widgets == ['body']
    assert b.widgets == ['b:', 'body', 'b:']


def test_clear_then_readd_all():
    multi = make_multi()
    bars = {k: add_and_render(multi, k, make_bar()) for k in 'abc'}
    multi.clear()
    for k, b in bars.items():
        assert b.widgets == ['body']
    for k, b in bars.items():
        multi[k] = b
    multi.render()
    for k, b in bars.items():
        assert b.widgets == [f'{k}:', 'body']


def test_unstarted_bar_leaving_and_initial_render():
    multi = make_multi()
    bar = make_bar()
    multi['task'] = bar
    multi.render()
    multi.pop('task')
    assert bar.widgets == ['body']


def test_multiple_widget_bar_cycle():
    multi = make_multi(append_label=True)
    bar = make_bar(['a', 'b', 'c', 'd'])
    for _ in range(3):
        multi['t'] = bar
        if not bar.started():
            bar.start()
        multi.render()
        assert bar.widgets == ['t:', 'a', 'b', 'c', 'd', 't:']
        multi.pop('t')
        assert bar.widgets == ['a', 'b', 'c', 'd']


# ----------------------------------------------------------------- larger


def test_many_bars_clear_and_readd():
    multi = make_multi(append_label=True)
    bars = {}
    for i in range(100):
        bars[f'k{i}'] = add_and_render(multi, f'k{i}', make_bar())
    multi.render()
    for k, b in bars.items():
        assert b.widgets == [f'{k}:', 'body', f'{k}:']
    multi.clear()
    for b in bars.values():
        assert b.widgets == ['body']
    other = make_multi()
    for k, b in bars.items():
        other[k] = b
    other.render()
    for k, b in bars.items():
        assert b.widgets == [f'{k}:', 'body']


def test_many_bars_popitem_until_empty():
    multi = make_multi()
    bars = [add_and_render(multi, f'k{i}', make_bar()) for i in range(50)]
    while multi:
        multi.popitem()
    for b in bars:
        assert b.widgets == ['body']


def test_long_key_and_special_characters_in_label():
    multi = make_multi(label_format='{label:5.5}|')
    bar = add_and_render(multi, 'a-very-long-key {x}', make_bar())
    assert bar.widgets[0] == 'a-ver|'
    multi.pop('a-very-long-key {x}')
    assert bar.widgets == ['body']


def test_default_label_format_cycle():
    multi = progressbar.MultiBar(fd=io.StringIO())
    bar = make_bar()
    multi['task'] = bar
    bar.start()
    multi.render()
    assert len(bar.widgets) == 2
    first_label = bar.widgets[0]
    multi.pop('task')
    assert bar.widgets == ['body']
    multi['task'] = bar
    multi.render()
    assert bar.widgets == [first_label, 'body']
