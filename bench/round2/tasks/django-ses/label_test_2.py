import contextlib
import importlib
import importlib.metadata
import itertools
import json
import logging
import sys
from unittest import mock

import django
import pytest
from django.conf import settings

_real_version = importlib.metadata.version


def _version(name):
    # The package may be run from a source tree that has no installed metadata.
    try:
        return _real_version(name)
    except importlib.metadata.PackageNotFoundError:
        if name.replace('-', '_') == 'django_ses':
            return '4.11.0'
        raise


if not settings.configured:
    settings.configure(
        SECRET_KEY='test',
        ALLOWED_HOSTS=['*'],
        USE_TZ=True,
        DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}},
        INSTALLED_APPS=['django.contrib.auth', 'django.contrib.contenttypes', 'django_ses'],
    )
with mock.patch.object(importlib.metadata, 'version', _version):
    import django_ses  # noqa: F401

    django.setup()

from django.test import RequestFactory, override_settings  # noqa: E402

from django_ses import signals as ses_signals  # noqa: E402
from django_ses import utils as ses_utils  # noqa: E402
from django_ses.views import SESEventWebhookView  # noqa: E402

ABSENT = object()
_counter = itertools.count()

HANDLER_SRC = '''
CALLS = []


class Handler:
    def __init__(self, mail_obj=None, receipt=None, raw_message=None):
        CALLS.append(('init', mail_obj, receipt, raw_message))

    def handle(self, *, content):
        CALLS.append(('handle', content))


class Boom:
    def __init__(self, mail_obj=None, receipt=None, raw_message=None):
        CALLS.append(('init', mail_obj, receipt, raw_message))

    def handle(self, *, content):
        CALLS.append(('handle', content))
        raise RuntimeError('handler failure')
'''

BROKEN_SRC = '''
raise ImportError('broken on purpose')
'''

IMPORT_ERROR_SOURCES = [
    BROKEN_SRC,
    '''
class BrokenDependency(ImportError):
    pass


raise BrokenDependency('subclass of ImportError')
''',
    '''
raise ImportError('with name', name='some_other_module', path='/nowhere')
''',
    '''
from django_ses import no_such_name_for_label_tests  # noqa


class Handler:
    def __init__(self, **kwargs):
        raise AssertionError('must not be created')
''',
    '''
import no_such_dependency_for_label_tests  # noqa


class Handler:
    def __init__(self, **kwargs):
        raise AssertionError('must not be created')
''',
]


@pytest.fixture(autouse=True)
def _verified(monkeypatch, caplog):
    monkeypatch.setattr(ses_utils, 'verify_event_message', lambda notification: True)
    monkeypatch.setattr(ses_utils, 'verify_event_topic', lambda notification: True)
    caplog.set_level(logging.DEBUG, logger='django_ses')


@pytest.fixture
def make_pkg(tmp_path, monkeypatch):
    created = []
    monkeypatch.syspath_prepend(str(tmp_path))

    def make(modules):
        name = 'ses_label_pkg_%d' % next(_counter)
        root = tmp_path / name
        root.mkdir()
        init_src = modules.get('__init__', '')
        (root / '__init__.py').write_text(init_src)
        for mod, src in modules.items():
            if mod == '__init__':
                continue
            (root / (mod + '.py')).write_text(src)
        importlib.invalidate_caches()
        created.append(name)
        return name

    yield make
    for key in list(sys.modules):
        for name in created:
            if key == name or key.startswith(name + '.'):
                sys.modules.pop(key, None)


@pytest.fixture
def good_pkg(make_pkg):
    return make_pkg({'inbound': HANDLER_SRC})


def _calls(pkg):
    mod = sys.modules.get(pkg + '.inbound')
    if mod is None:
        return []
    return list(getattr(mod, 'CALLS', []))


def _handles(pkg):
    return [c for c in _calls(pkg) if c[0] == 'handle']


def _received_message(message_id='message-1', content='Hello'):
    return {
        'notificationType': 'Received',
        'mail': {
            'messageId': message_id,
            'source': 'sender@example.com',
            'destination': ['inbox@example.com'],
        },
        'receipt': {'recipients': ['inbox@example.com'], 'action': {'type': 'SNS'}},
        'content': content,
    }


def _post(message):
    body = json.dumps({'Type': 'Notification', 'MessageId': 'sns-1', 'Message': json.dumps(message)})
    request = RequestFactory().post('/webhook/', body, content_type='application/json')
    response = SESEventWebhookView.as_view()(request)
    return response, body.encode('utf-8')


def _records(caplog, level=logging.WARNING):
    return [
        r
        for r in caplog.records
        if (r.name == 'django_ses' or r.name.startswith('django_ses.')) and r.levelno >= level
    ]


@contextlib.contextmanager
def _handler_setting(value):
    if value is ABSENT:
        with override_settings():
            del settings.AWS_SES_INBOUND_HANDLER
            yield
    else:
        with override_settings(AWS_SES_INBOUND_HANDLER=value):
            yield


def _send(caplog, value, message):
    caplog.clear()
    with _handler_setting(value):
        return _post(message)


def _assert_ignored(caplog, value, message=None):
    response, _ = _send(caplog, value, message or _received_message())
    assert response.status_code == 200, value
    assert _records(caplog), 'expected a WARNING-or-higher record for %r' % (value,)


# S1

def test_s1_absent_setting_ignores_inbound_email(caplog):
    _assert_ignored(caplog, ABSENT)


def test_s1_none_setting_ignores_inbound_email(caplog):
    _assert_ignored(caplog, None)


def test_s1_empty_setting_ignores_inbound_email(caplog):
    _assert_ignored(caplog, '')


# S2

def test_s2_malformed_paths_ignore_inbound_email(caplog):
    values = [
        'MyReceiver',
        '.',
        '..',
        '...',
        '.Handler',
        'Handler.',
        'module.',
        '.module.Handler',
        'package..Handler',
        'package.module.',
        'package.module..Handler',
        'django_ses.views.',
    ]
    for value in values:
        _assert_ignored(caplog, value)


def test_s2_bare_importable_module_name_is_ignored(caplog):
    for value in ['django_ses', 'json']:
        _assert_ignored(caplog, value)


def test_s2_empty_part_around_real_handler_does_not_call_it(caplog, good_pkg):
    values = [
        '.' + good_pkg + '.inbound.Handler',
        good_pkg + '..inbound.Handler',
        good_pkg + '.inbound..Handler',
        good_pkg + '.inbound.Handler.',
        good_pkg + '.inbound.Handler..',
    ]
    for value in values:
        _assert_ignored(caplog, value)
        assert _calls(good_pkg) == [], value


# S3

def test_s3_missing_top_level_module_is_ignored(caplog):
    _assert_ignored(caplog, 'no_such_pkg_for_label_tests.inbound.Handler')


def test_s3_missing_submodule_of_existing_package_is_ignored(caplog, good_pkg):
    _assert_ignored(caplog, good_pkg + '.nothere.Handler')
    _assert_ignored(caplog, 'django_ses.no_such_module_for_label_tests.Handler')


def test_s3_name_missing_from_own_module_is_ignored(caplog, good_pkg):
    _assert_ignored(caplog, good_pkg + '.inbound.NoSuchHandler')
    _assert_ignored(caplog, good_pkg + '.inbound.handler')
    assert _handles(good_pkg) == []


def test_s3_name_missing_from_package_module_is_ignored(caplog):
    _assert_ignored(caplog, 'django_ses.views.NoSuchHandlerForLabelTests')


def test_s3_import_error_while_importing_module_is_ignored(caplog, make_pkg):
    for src in IMPORT_ERROR_SOURCES:
        pkg = make_pkg({'inbound': src})
        _assert_ignored(caplog, pkg + '.inbound.Handler')


def test_s3_import_error_in_package_init_is_ignored(caplog, make_pkg):
    pkg = make_pkg({'__init__': BROKEN_SRC, 'inbound': HANDLER_SRC})
    _assert_ignored(caplog, pkg + '.inbound.Handler')


# S4

def test_s4_every_ignored_email_is_logged(caplog):
    values = [
        ABSENT,
        None,
        '',
        'MyReceiver',
        'package..Handler',
        'no_such_pkg_for_label_tests.inbound.Handler',
        'django_ses.views.NoSuchHandlerForLabelTests',
    ]
    for value in values:
        for i in range(3):
            _assert_ignored(caplog, value, _received_message(message_id='message-%d' % i))


def test_s4_resent_email_with_broken_module_logged_each_time(caplog, make_pkg):
    pkg = make_pkg({'inbound': BROKEN_SRC})
    message = _received_message(message_id='resent-message')
    for _ in range(4):
        _assert_ignored(caplog, pkg + '.inbound.Handler', message)
    missing = make_pkg({'inbound': HANDLER_SRC})
    for _ in range(3):
        _assert_ignored(caplog, missing + '.inbound.Missing', message)


def test_s4_each_email_checks_the_current_setting(caplog, good_pkg):
    good = good_pkg + '.inbound.Handler'
    sequence = ['MyReceiver', good, good_pkg + '.inbound.Missing', None, good, '', ABSENT, good]
    handled = 0
    for i, value in enumerate(sequence):
        response, _ = _send(caplog, value, _received_message(message_id='m-%d' % i, content='body-%d' % i))
        assert response.status_code == 200
        handles = _handles(good_pkg)
        if value is good:
            handled += 1
            assert len(handles) == handled
            assert handles[-1] == ('handle', 'body-%d' % i)
        else:
            assert _records(caplog), value
            assert len(handles) == handled


# S5

def test_s5_usable_handler_receives_arguments(caplog, good_pkg):
    message = _received_message(message_id='good-1', content='Hello there')
    response, body = _send(caplog, good_pkg + '.inbound.Handler', message)
    assert response.status_code == 200
    assert _calls(good_pkg) == [
        ('init', message['mail'], message['receipt'], body),
        ('handle', 'Hello there'),
    ]


def test_s5_handler_called_once_per_email(caplog, good_pkg):
    path = good_pkg + '.inbound.Handler'
    for i, content in enumerate(['a', 'b', 'a']):
        response, _ = _send(caplog, path, _received_message(message_id='m-%d' % i, content=content))
        assert response.status_code == 200
    calls = _calls(good_pkg)
    assert [c[0] for c in calls] == ['init', 'handle'] * 3
    assert _handles(good_pkg) == [('handle', 'a'), ('handle', 'b'), ('handle', 'a')]
    assert [c[1]['messageId'] for c in calls if c[0] == 'init'] == ['m-0', 'm-1', 'm-2']


def test_s5_handler_exception_is_logged_as_error_and_answered_200(caplog, good_pkg):
    path = good_pkg + '.inbound.Boom'
    for i in range(2):
        response, _ = _send(caplog, path, _received_message(message_id='boom-%d' % i, content='c%d' % i))
        assert response.status_code == 200
        assert _records(caplog, logging.ERROR)
    assert _handles(good_pkg) == [('handle', 'c0'), ('handle', 'c1')]


# S6

def _setup_message():
    return _received_message(message_id='AMAZON_SES_SETUP_NOTIFICATION', content=None)


def test_s6_setup_notification_skipped_quietly_for_unusable_settings(caplog):
    values = [
        ABSENT,
        None,
        '',
        'MyReceiver',
        '.x.Y',
        'package..Handler',
        'no_such_pkg_for_label_tests.inbound.Handler',
        'django_ses.views.NoSuchHandlerForLabelTests',
    ]
    for value in values:
        response, _ = _send(caplog, value, _setup_message())
        assert response.status_code == 200
        assert _records(caplog) == [], value


def test_s6_setup_notification_does_not_call_usable_handler(caplog, good_pkg):
    for _ in range(2):
        response, _ = _send(caplog, good_pkg + '.inbound.Handler', _setup_message())
        assert response.status_code == 200
        assert _records(caplog) == []
    assert _calls(good_pkg) == []


def test_s6_setup_notification_with_broken_module_is_quiet(caplog, make_pkg):
    pkg = make_pkg({'inbound': BROKEN_SRC})
    response, _ = _send(caplog, pkg + '.inbound.Handler', _setup_message())
    assert response.status_code == 200
    assert _records(caplog) == []


EVENTS = [
    ('Open', 'open_received', 'open'),
    ('Click', 'click_received', 'click'),
    ('Send', 'send_received', 'send'),
    ('Delivery', 'delivery_received', 'delivery'),
]


def _check_event_signal(caplog, value, event_type, signal_name, key):
    got = []

    def receiver(sender, **kwargs):
        got.append(kwargs)

    signal = getattr(ses_signals, signal_name)
    signal.connect(receiver, weak=False)
    try:
        message = {
            'eventType': event_type,
            'mail': {'messageId': 'evt-' + key},
            key: {'timestamp': '2024-01-01T00:00:00.000Z'},
        }
        response, _ = _send(caplog, value, message)
    finally:
        signal.disconnect(receiver)
    assert response.status_code == 200
    assert len(got) == 1, (event_type, value)
    assert got[0]['mail_obj'] == {'messageId': 'evt-' + key}


def test_s6_other_events_send_signals_whatever_the_setting(caplog):
    values = [ABSENT, None, '', 'MyReceiver', 'no_such_pkg_for_label_tests.inbound.Handler']
    for event_type, signal_name, key in EVENTS:
        for value in values:
            _check_event_signal(caplog, value, event_type, signal_name, key)


def test_s6_other_events_with_usable_or_broken_handler(caplog, good_pkg, make_pkg):
    broken = make_pkg({'inbound': BROKEN_SRC})
    for event_type, signal_name, key in EVENTS:
        _check_event_signal(caplog, good_pkg + '.inbound.Handler', event_type, signal_name, key)
        _check_event_signal(caplog, broken + '.inbound.Handler', event_type, signal_name, key)
    assert _calls(good_pkg) == []
