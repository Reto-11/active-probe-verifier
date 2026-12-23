import datetime
import io
import time

import pytest

import progressbar

WAYS = [
    'pop',
    'pop_default',
    'del',
    'popitem',
    'clear',
    'replace',
    'update',
    'ior',
    'expire',
]


def make_multi(prepend=True, append=False, label_format='{label}:', **kwargs):
    return progressbar.MultiBar(
        fd=io.StringIO(),
        prepend_label=prepend,
        append_label=append,
        label_format=label_format,
        **kwargs,
    )


def make_multi_for(way, **kwargs):
    if way == 'expire':
        kwargs['remove_finished'] = datetime.timedelta(milliseconds=1)
    return make_multi(**kwargs)


def make_bar(*widgets):
    return progressbar.ProgressBar(
        widgets=list(widgets) or ['body'],
        max_value=10,
        fd=io.StringIO(),
        term_width=80,
    )


def add_and_render(multi, key, bar):
    multi[key] = bar
    if not bar.started():
        bar.start()
    multi.render()


def labelled(key, own, prepend, append):
    label = key + ':'
    return [label] * prepend + list(own) + [label] * append


def leave(multi, key, way):
    bar = multi[key]
    if way == 'pop':
        assert multi.pop(key) is bar
    elif way == 'pop_default':
        assert multi.pop(key, None) is bar
    elif way == 'del':
        del multi[key]
    elif way == 'popitem':
        assert multi.popitem() == (key, bar)
    elif way == 'clear':
        multi.clear()
    elif way == 'replace':
        multi[key] = make_bar('other')
    elif way == 'update':
        multi.update({key: make_bar('other')})
    elif way == 'ior':
        multi |= {key: make_bar('other')}
    elif way == 'expire':
        if not bar.finished():
            bar.finish()
        multi.render()
        time.sleep(0.02)
        multi.render()
    else:
        raise AssertionError(way)
    assert all(member is not bar for member in multi.values())


@pytest.mark.parametrize('way', WAYS)
def test_s1_leaving_removes_labels_at_both_ends(way):
    multi = make_multi_for(way, prepend=True, append=True)
    bar = make_bar('body', 'tail')
    add_and_render(multi, 'task', bar)
    assert bar.widgets == ['task:', 'body', 'tail', 'task:']
    leave(multi, 'task', way)
    assert bar.widgets == ['body', 'tail']


@pytest.mark.parametrize('way', ['pop', 'clear', 'replace'])
@pytest.mark.parametrize('prepend,append', [(True, False), (False, True)])
def test_s1_leaving_removes_label_at_single_end(way, prepend, append):
    multi = make_multi(prepend=prepend, append=append)
    bar = make_bar('body')
    add_and_render(multi, 'task', bar)
    assert bar.widgets == labelled('task', ['body'], prepend, append)
    leave(multi, 'task', way)
    assert bar.widgets == ['body']


def test_s1_clear_removes_labels_of_every_bar():
    multi = make_multi(append=True)
    bars = {key: make_bar('body-' + key) for key in ('a', 'b', 'c')}
    for key, bar in bars.items():
        add_and_render(multi, key, bar)
    multi.clear()
    for key, bar in bars.items():
        assert bar.widgets == ['body-' + key]


@pytest.mark.parametrize('way', ['pop', 'popitem', 'clear', 'update', 'expire'])
def test_s2_repeated_adding_labels_once(way):
    multi = make_multi_for(way, prepend=True, append=True)
    bar = make_bar('body')
    add_and_render(multi, 'task', bar)
    for _ in range(3):
        leave(multi, 'task', way)
        assert bar.widgets == ['body']
        add_and_render(multi, 'task', bar)
        assert bar.widgets == ['task:', 'body', 'task:']


def test_s2_added_again_under_another_key():
    multi = make_multi(append=True)
    bar = make_bar('body')
    add_and_render(multi, 'first', bar)
    multi.pop('first')
    add_and_render(multi, 'second', bar)
    assert bar.widgets == ['second:', 'body', 'second:']


def test_s2_added_to_another_multibar_after_leaving():
    first = make_multi()
    second = make_multi(prepend=False, append=True, label_format='<{label}>')
    bar = make_bar('body')
    add_and_render(first, 'task', bar)
    first.pop('task')
    add_and_render(second, 'job', bar)
    assert bar.widgets == ['body', '<job>']
    second.pop('job')
    assert bar.widgets == ['body']




def test_s2_rendered_output_shows_label_once():
    multi = make_multi()
    bar = make_bar('body')
    add_and_render(multi, 'task', bar)
    multi.pop('task')
    multi['task'] = bar
    multi.fd.seek(0)
    multi.fd.truncate(0)
    multi.render(force=True)
    output = multi.fd.getvalue()
    assert 'body' in output
    assert output.count('task:') == 1


@pytest.mark.parametrize('prepend,append', [(True, False), (False, True)])
def test_s3_own_widgets_with_label_text_stay(prepend, append):
    own = ['task:', 'body', 'task:', 'end'] if append else ['x', 'task:', 'y']
    multi = make_multi(prepend=prepend, append=append)
    bar = make_bar(*own)
    add_and_render(multi, 'task', bar)
    assert bar.widgets == labelled('task', own, prepend, append)
    multi.pop('task')
    assert bar.widgets == own


@pytest.mark.parametrize('prepend,append', [(False, True), (True, True)])
def test_s3_own_widget_equal_to_plain_key_stays(prepend, append):
    key = 'spam'
    own = [key, 'body', key, 'end']
    multi = make_multi(prepend=prepend, append=append, label_format='{label}')
    bar = make_bar(*own)
    add_and_render(multi, key, bar)
    assert len(bar.widgets) == len(own) + prepend + append
    multi.pop(key)
    assert bar.widgets == own


def test_s3_never_labelled_bar_loses_nothing():
    multi = make_multi(append=True)
    own = ['task:', 'body', 'task:']
    bar = make_bar(*own)
    multi['task'] = bar
    multi.pop('task')
    assert bar.widgets == own
    multi['task'] = bar
    multi.clear()
    assert bar.widgets == own


def test_s3_widgets_added_during_membership_stay():
    multi = make_multi(append=True)
    bar = make_bar('body')
    add_and_render(multi, 'task', bar)
    bar.widgets.insert(0, 'front')
    bar.widgets.append('back')
    multi.pop('task')
    assert bar.widgets == ['front', 'body', 'back']


@pytest.mark.parametrize('append', [False, True])
def test_s3_label_taken_out_by_hand_costs_nothing_else(append):
    own = ['body', 'task:'] if append else ['task:', 'body']
    multi = make_multi(prepend=not append, append=append)
    bar = make_bar(*own)
    add_and_render(multi, 'task', bar)
    assert len(bar.widgets) == 3
    del bar.widgets[-1 if append else 0]
    multi.pop('task')
    assert bar.widgets == own


def test_s4_changed_label_format():
    multi = make_multi(append=True)
    bar = make_bar('body')
    add_and_render(multi, 'task', bar)
    multi.label_format = '[{label}]'
    multi.pop('task')
    assert bar.widgets == ['body']
    add_and_render(multi, 'task', bar)
    assert bar.widgets == ['[task]', 'body', '[task]']


def test_s4_changed_label_ends():
    multi = make_multi(prepend=True, append=False)
    bar = make_bar('body')
    add_and_render(multi, 'task', bar)
    multi.prepend_label = False
    multi.append_label = True
    multi.pop('task')
    assert bar.widgets == ['body']
    add_and_render(multi, 'task', bar)
    assert bar.widgets == ['body', 'task:']


def test_s5_assigning_same_bar_to_its_key_keeps_one_label():
    multi = make_multi(append=True)
    bar = make_bar('body')
    add_and_render(multi, 'task', bar)
    for _ in range(2):
        multi['task'] = bar
        assert bar.widgets == ['task:', 'body', 'task:']
        multi.render()
        assert bar.widgets == ['task:', 'body', 'task:']


def test_s5_other_bars_keep_their_label():
    multi = make_multi()
    keep = make_bar('keep')
    gone = make_bar('gone')
    swapped = make_bar('swapped')
    add_and_render(multi, 'keep', keep)
    add_and_render(multi, 'gone', gone)
    add_and_render(multi, 'swapped', swapped)
    multi.pop('gone')
    multi['swapped'] = make_bar('new')
    assert multi.pop('missing', None) is None
    assert keep.widgets == ['keep:', 'keep']
    multi.render()
    multi.render()
    assert keep.widgets == ['keep:', 'keep']
    assert gone.widgets == ['gone']
    assert swapped.widgets == ['swapped']
