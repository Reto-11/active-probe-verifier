import importlib
import importlib.metadata
import json
import logging
import sys
import types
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


@pytest.fixture(autouse=True)
def _no_verification(monkeypatch):
    monkeypatch.setattr(ses_utils, 'verify_event_message', lambda notification: True)
    monkeypatch.setattr(ses_utils, 'verify_event_topic', lambda notification: True)


def _received(message_id='message-1', content='Hello'):
    return {
        'notificationType': 'Received',
        'mail': {'messageId': message_id},
        'receipt': {'action': {'type': 'SNS'}},
        'content': content,
    }


def _body(message):
    return json.dumps({'Type': 'Notification', 'Message': json.dumps(message)})


def _post(message, setting=ABSENT):
    body = _body(message)
    request = RequestFactory().post('/webhook/', body, content_type='application/json')
    with override_settings():
        if setting is ABSENT:
            if hasattr(settings, 'AWS_SES_INBOUND_HANDLER'):
                del settings.AWS_SES_INBOUND_HANDLER
        else:
            settings.AWS_SES_INBOUND_HANDLER = setting
        return SESEventWebhookView.as_view()(request), body


def _ses_records(caplog, minlevel=logging.WARNING):
    return [
        r for r in caplog.records
        if r.name.split('.')[0] == 'django_ses' and r.levelno >= minlevel
    ]


@pytest.fixture
def modpath(tmp_path, monkeypatch):
    """Create importable modules on disk; cleaned from sys.modules afterwards."""
    before = set(sys.modules)
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()

    def make(relpath, source=''):
        p = tmp_path / relpath
        p.parent.mkdir(parents=True, exist_ok=True)
        # make packages
        d = p.parent
        while d != tmp_path:
            init = d / '__init__.py'
            if not init.exists():
                init.write_text('')
            d = d.parent
        p.write_text(source)
        importlib.invalidate_caches()
        return p

    yield make
    for name in set(sys.modules) - before:
        sys.modules.pop(name, None)


@pytest.fixture
def fake_module():
    names = []

    def make(name, **attrs):
        mod = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(mod, k, v)
        sys.modules[name] = mod
        names.append(name)
        return mod

    yield make
    for n in names:
        sys.modules.pop(n, None)


def _recording_handler():
    calls = []

    class Handler:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            calls.append(('init', kwargs))

        def handle(self, **kwargs):
            calls.append(('handle', kwargs))

    return Handler, calls


# ---------------------------------------------------------------- reported case

def test_reported_case_no_module(caplog):
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), 'MyReceiver')
    assert response.status_code == 200
    assert _ses_records(caplog)


# ------------------------------------------------- unusable values: ignored+logged

BAD_STRINGS = [
    'MyReceiver',
    '',
    ' ',
    '.',
    '..',
    '.Handler',
    'module.',
    'pkg..Handler',
    '.pkg.Handler',
    'pkg.mod.',
    'pkg..',
    'a.b.c.',
    '...',
    'no_dots_here',
]


@pytest.mark.parametrize('value', BAD_STRINGS)
def test_unusable_string_values_ignored_with_warning(value, caplog):
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), value)
    assert response.status_code == 200
    assert _ses_records(caplog)


@pytest.mark.parametrize('value', [None, ABSENT, ''])
def test_absent_none_empty_ignored_with_warning(value, caplog):
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), value)
    assert response.status_code == 200
    assert _ses_records(caplog)


def test_missing_module(caplog):
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), 'definitely_missing_pkg_xyz.mod.Handler')
    assert response.status_code == 200
    assert _ses_records(caplog)


def test_missing_top_level_module_two_parts(caplog):
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), 'definitely_missing_mod_xyz.Handler')
    assert response.status_code == 200
    assert _ses_records(caplog)


def test_name_not_in_module(caplog, fake_module):
    fake_module('ses_fake_mod_a', Other=object)
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), 'ses_fake_mod_a.Missing')
    assert response.status_code == 200
    assert _ses_records(caplog)


def test_name_not_in_real_module_on_disk(caplog, modpath):
    modpath('ses_pkg_one/receivers.py', 'class Other:\n    pass\n')
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), 'ses_pkg_one.receivers.Missing')
    assert response.status_code == 200
    assert _ses_records(caplog)


def test_module_path_points_to_package_attribute_missing(caplog, modpath):
    modpath('ses_pkg_two/receivers.py', 'class H:\n    pass\n')
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), 'ses_pkg_two.nothing.H')
    assert response.status_code == 200
    assert _ses_records(caplog)


@pytest.mark.parametrize(
    'source',
    [
        'raise ImportError("boom")\n',
        'raise ModuleNotFoundError("inner missing")\n',
        'import some_inner_dependency_that_does_not_exist_xyz\n',
        'class MyImportError(ImportError):\n    pass\nraise MyImportError("custom")\n',
        'from os import name_that_does_not_exist_xyz\n',
        'raise ImportError("with name", name="x", path="y")\n',
    ],
)
def test_module_whose_import_raises_importerror(source, caplog, modpath):
    modpath('ses_pkg_three/broken.py', source)
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), 'ses_pkg_three.broken.Handler')
    assert response.status_code == 200
    assert _ses_records(caplog)


def test_module_with_importerror_not_in_package(caplog, modpath):
    modpath('ses_broken_top.py', 'raise ImportError("bad")\n')
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), 'ses_broken_top.Handler')
    assert response.status_code == 200
    assert _ses_records(caplog)


def test_broken_module_retried_each_time(caplog, modpath):
    modpath('ses_pkg_four/broken.py', 'raise ImportError("boom")\n')
    for _ in range(3):
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger='django_ses'):
            response, _ = _post(_received(), 'ses_pkg_four.broken.Handler')
        assert response.status_code == 200
        assert _ses_records(caplog)


# ------------------------------------------------------- every email is logged

@pytest.mark.parametrize(
    'value',
    ['MyReceiver', '', None, ABSENT, 'missing_pkg_q.mod.H', 'pkg..H'],
)
def test_every_ignored_email_leaves_a_record(value, caplog):
    for i in range(4):
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger='django_ses'):
            response, _ = _post(_received(message_id=f'm-{i}'), value)
        assert response.status_code == 200
        assert _ses_records(caplog), f'email {i} left no warning'


def test_total_records_at_least_number_of_emails(caplog):
    n = 10
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        for i in range(n):
            response, _ = _post(_received(message_id=f'm-{i}'), 'MyReceiver')
            assert response.status_code == 200
    assert len(_ses_records(caplog)) >= n


def test_missing_name_every_email_logged(caplog, fake_module):
    fake_module('ses_fake_mod_b')
    for i in range(3):
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger='django_ses'):
            _post(_received(message_id=f'm-{i}'), 'ses_fake_mod_b.Nope')
        assert _ses_records(caplog)


def test_error_level_counts_as_well(caplog):
    # any level >= WARNING is acceptable; just ensure something at least that level.
    with caplog.at_level(logging.DEBUG, logger='django_ses'):
        _post(_received(), 'MyReceiver')
    assert [r for r in caplog.records
            if r.name.split('.')[0] == 'django_ses' and r.levelno >= logging.WARNING]


# ------------------------------------------------------------ valid handler

def test_valid_handler_called_once(fake_module, caplog):
    Handler, calls = _recording_handler()
    fake_module('ses_ok_mod', Handler=Handler)
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, body = _post(_received(content='Body text'), 'ses_ok_mod.Handler')
    assert response.status_code == 200
    kinds = [c[0] for c in calls]
    assert kinds == ['init', 'handle']
    init_kwargs = calls[0][1]
    assert init_kwargs['mail_obj'] == {'messageId': 'message-1'}
    assert init_kwargs['receipt'] == {'action': {'type': 'SNS'}}
    assert init_kwargs['raw_message'] == body.encode('utf-8')
    assert calls[1][1] == {'content': 'Body text'}
    assert not _ses_records(caplog)


def test_valid_handler_nested_path(modpath):
    modpath(
        'ses_pkg_ok/sub/recv.py',
        'CALLS = []\n'
        'class Handler:\n'
        '    def __init__(self, mail_obj, receipt, raw_message):\n'
        '        self.mail_obj = mail_obj\n'
        '    def handle(self, content):\n'
        '        CALLS.append((self.mail_obj, content))\n',
    )
    response, _ = _post(_received(content='abc'), 'ses_pkg_ok.sub.recv.Handler')
    assert response.status_code == 200
    mod = importlib.import_module('ses_pkg_ok.sub.recv')
    assert mod.CALLS == [({'messageId': 'message-1'}, 'abc')]


def test_valid_handler_called_once_per_email(fake_module):
    Handler, calls = _recording_handler()
    fake_module('ses_ok_mod2', Handler=Handler)
    for i in range(3):
        _post(_received(message_id=f'm-{i}', content=f'c{i}'), 'ses_ok_mod2.Handler')
    handles = [c[1] for c in calls if c[0] == 'handle']
    assert handles == [{'content': 'c0'}, {'content': 'c1'}, {'content': 'c2'}]
    inits = [c for c in calls if c[0] == 'init']
    assert len(inits) == 3


def test_handler_raising_in_handle_logged_as_error(fake_module, caplog):
    class Handler:
        def __init__(self, **kwargs):
            pass

        def handle(self, content):
            raise RuntimeError('kaboom')

    fake_module('ses_raise_mod', Handler=Handler)
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), 'ses_raise_mod.Handler')
    assert response.status_code == 200
    assert _ses_records(caplog, logging.ERROR)


def test_handler_raising_in_init_logged_as_error(fake_module, caplog):
    class Handler:
        def __init__(self, **kwargs):
            raise ValueError('init fail')

        def handle(self, content):
            pass

    fake_module('ses_raise_mod2', Handler=Handler)
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), 'ses_raise_mod2.Handler')
    assert response.status_code == 200
    assert _ses_records(caplog, logging.ERROR)


def test_handler_raising_base_exception_subclass_of_exception_types(fake_module, caplog):
    class Handler:
        def __init__(self, **kwargs):
            pass

        def handle(self, content):
            raise KeyError('missing')

    fake_module('ses_raise_mod3', Handler=Handler)
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), 'ses_raise_mod3.Handler')
    assert response.status_code == 200
    assert _ses_records(caplog, logging.ERROR)


def test_handler_not_called_when_setting_unusable(fake_module):
    Handler, calls = _recording_handler()
    fake_module('ses_ok_mod3', Handler=Handler)
    _post(_received(), 'ses_ok_mod3.Missing')
    _post(_received(), 'ses_ok_mod3')
    assert calls == []


# ------------------------------------------------------- setup notification

@pytest.mark.parametrize(
    'value',
    ['MyReceiver', '', None, ABSENT, 'missing_pkg_q.mod.H', 'pkg..H', 'ses_setup_mod.Handler', 'ses_setup_mod.Nope'],
)
def test_setup_notification_skipped_silently(value, caplog, fake_module):
    Handler, calls = _recording_handler()
    fake_module('ses_setup_mod', Handler=Handler)
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(message_id='AMAZON_SES_SETUP_NOTIFICATION'), value)
    assert response.status_code == 200
    assert calls == []
    assert not _ses_records(caplog)


def test_setup_notification_with_broken_module(caplog, modpath):
    modpath('ses_pkg_setup/broken.py', 'raise ImportError("x")\n')
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(
            _received(message_id='AMAZON_SES_SETUP_NOTIFICATION'),
            'ses_pkg_setup.broken.Handler',
        )
    assert response.status_code == 200
    assert not _ses_records(caplog)


# ------------------------------------------------------------ other events

EVENTS = [
    ('Open', 'open_received', 'open', {'ipAddress': '1.2.3.4'}),
    ('Click', 'click_received', 'click', {'link': 'http://example.com'}),
    ('Send', 'send_received', 'send', {}),
]


@pytest.mark.parametrize('value', ['MyReceiver', '', None, ABSENT, 'missing_pkg_q.mod.H'])
@pytest.mark.parametrize('event,signal_name,key,payload', EVENTS)
def test_other_events_send_signals(event, signal_name, key, payload, value):
    signal = getattr(ses_signals, signal_name, None)
    if signal is None:
        pytest.skip('signal not available')
    received = []

    def receiver(sender, **kwargs):
        received.append(kwargs)

    signal.connect(receiver)
    try:
        message = {
            'eventType': event,
            'mail': {'messageId': 'm-1', 'destination': ['a@example.com']},
            key: payload,
        }
        response, _ = _post(message, value)
    finally:
        signal.disconnect(receiver)
    assert response.status_code == 200
    assert len(received) == 1
    assert received[0].get('mail_obj', {}).get('messageId') == 'm-1'


@pytest.mark.parametrize('value', ['MyReceiver', None, ABSENT])
def test_other_events_do_not_emit_inbound_warning(value, caplog):
    message = {
        'eventType': 'Send',
        'mail': {'messageId': 'm-1'},
        'send': {},
    }
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(message, value)
    assert response.status_code == 200
    assert not _ses_records(caplog)


def test_other_events_do_not_call_inbound_handler(fake_module):
    Handler, calls = _recording_handler()
    fake_module('ses_ok_mod4', Handler=Handler)
    message = {'eventType': 'Open', 'mail': {'messageId': 'm-1'}, 'open': {}}
    response, _ = _post(message, 'ses_ok_mod4.Handler')
    assert response.status_code == 200
    assert calls == []


# ------------------------------------------------------------ edge inputs

def test_large_content(fake_module):
    Handler, calls = _recording_handler()
    fake_module('ses_ok_mod5', Handler=Handler)
    big = 'x' * 500_000
    response, _ = _post(_received(content=big), 'ses_ok_mod5.Handler')
    assert response.status_code == 200
    assert calls[-1] == ('handle', {'content': big})


def test_large_content_with_bad_setting(caplog):
    big = 'x' * 500_000
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(content=big), 'MyReceiver')
    assert response.status_code == 200
    assert _ses_records(caplog)


def test_unicode_handler_path_ignored(caplog):
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), 'módulo.Clasé')
    assert response.status_code == 200
    assert _ses_records(caplog)


def test_very_long_path_ignored(caplog):
    path = '.'.join(['seg'] * 200) + '.Handler'
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        response, _ = _post(_received(), path)
    assert response.status_code == 200
    assert _ses_records(caplog)


def test_handler_works_after_bad_setting(fake_module, caplog):
    Handler, calls = _recording_handler()
    fake_module('ses_ok_mod6', Handler=Handler)
    with caplog.at_level(logging.WARNING, logger='django_ses'):
        r1, _ = _post(_received(), 'MyReceiver')
        r2, _ = _post(_received(), 'ses_ok_mod6.Handler')
    assert r1.status_code == r2.status_code == 200
    assert [c[0] for c in calls] == ['init', 'handle']
