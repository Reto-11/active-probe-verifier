import importlib.metadata
import itertools
import json
import logging
import sys
import types
from contextlib import contextmanager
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

from django_ses import signals  # noqa: E402
from django_ses import utils as ses_utils  # noqa: E402
from django_ses.views import SESEventWebhookView  # noqa: E402

UNSET = object()
MISSING = 'missing_inbound_module_zz.MyReceiver'
_counter = itertools.count()


class _ListHandler(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.records = []

    def emit(self, record):
        self.records.append(record)


@contextmanager
def captured_logs():
    logger = logging.getLogger('django_ses')
    handler = _ListHandler()
    old_level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.WARNING)
    try:
        yield handler.records
    finally:
        logger.removeHandler(handler)
        logger.setLevel(old_level)


@contextmanager
def inbound_setting(value):
    if value is UNSET:
        with override_settings(AWS_SES_INBOUND_HANDLER='placeholder'):
            del settings.AWS_SES_INBOUND_HANDLER
            yield
    else:
        with override_settings(AWS_SES_INBOUND_HANDLER=value):
            yield


@pytest.fixture(autouse=True)
def trusted_messages(monkeypatch):
    monkeypatch.setattr(ses_utils, 'verify_event_message', lambda notification: True)
    monkeypatch.setattr(ses_utils, 'verify_event_topic', lambda notification: True)


def make_body(message_id='message-1', event='Received', key='notificationType', **extra):
    message = {key: event, 'mail': {'messageId': message_id}}
    if event == 'Received':
        message.update(receipt={'recipients': ['a@example.com']}, content='Hello')
    message.update(extra)
    return json.dumps({'Type': 'Notification', 'Message': json.dumps(message)})


def post(value, body=None):
    '''Post one notification; return the response and the WARNING+ records.'''
    request = RequestFactory().post('/webhook/', body or make_body(), content_type='application/json')
    with inbound_setting(value), captured_logs() as records:
        response = SESEventWebhookView.as_view()(request)
    return response, list(records)


def assert_ignored(value, body=None):
    response, records = post(value, body)
    assert response.status_code == 200
    assert records


@pytest.fixture
def write_module(tmp_path, monkeypatch):
    def _write(source):
        name = 'inbound_label_mod_%d' % next(_counter)
        (tmp_path / (name + '.py')).write_text(source)
        monkeypatch.syspath_prepend(str(tmp_path))
        return name

    return _write


@pytest.fixture
def recorder(monkeypatch):
    created = []
    handled = []

    class Receiver:
        def __init__(self, mail_obj, receipt, raw_message):
            created.append((mail_obj, receipt, raw_message))

        def handle(self, content):
            handled.append(content)

    name = 'inbound_label_ok_%d' % next(_counter)
    module = types.ModuleType(name)
    module.Receiver = Receiver
    monkeypatch.setitem(sys.modules, name, module)
    return types.SimpleNamespace(path=name + '.Receiver', created=created, handled=handled)


# 1. No value


@pytest.mark.parametrize('value', [UNSET, None, ''], ids=['absent', 'none', 'empty'])
def test_s1_no_value_is_ignored_and_logged(value):
    assert_ignored(value)


def test_s1_no_value_with_event_type_key():
    assert_ignored(None, make_body(key='eventType'))


# 2. Not a full dotted path


@pytest.mark.parametrize(
    'value',
    ['MyReceiver', '.', '.MyReceiver', '.my_app.MyReceiver', 'json..MyReceiver', 'json.'],
    ids=['no-dot', 'only-dot', 'no-module', 'leading-dot', 'double-dot', 'trailing-dot'],
)
def test_s2_malformed_path_is_ignored_and_logged(value):
    assert_ignored(value)


# 3. Cannot be imported


@pytest.mark.parametrize(
    'value',
    [MISSING, 'missing_inbound_package_zz.sub.module.MyReceiver', 'json.missing_submodule_zz.MyReceiver'],
    ids=['module', 'package', 'submodule'],
)
def test_s3_missing_module(value):
    assert_ignored(value)


@pytest.mark.parametrize(
    'source',
    [
        'raise ImportError("broken")\n',
        'from json import name_that_does_not_exist_zz\n',
        'import missing_dependency_zz\n',
        'class CustomError(ImportError):\n    pass\n\n\nraise CustomError("broken")\n',
    ],
    ids=['plain', 'missing-name', 'missing-dependency', 'subclass'],
)
def test_s3_module_raises_import_error(write_module, source):
    assert_ignored(write_module(source) + '.MyReceiver')


def test_s3_name_not_in_module(write_module):
    assert_ignored(write_module('class Other:\n    pass\n') + '.MyReceiver')


# 4. Every ignored email is logged


@pytest.mark.parametrize(
    'value',
    [UNSET, None, '', 'MyReceiver', MISSING],
    ids=['absent', 'none', 'empty', 'no-dot', 'missing-module'],
)
def test_s4_every_ignored_email_is_logged(value):
    for number in range(3):
        assert_ignored(value, make_body(message_id='message-%d' % number))


def test_s4_every_email_is_logged_when_import_keeps_failing(write_module):
    path = write_module('raise ImportError("broken")\n') + '.MyReceiver'
    for number in range(3):
        assert_ignored(path, make_body(message_id='message-%d' % number))


# 5. Usable handlers


@pytest.mark.parametrize('key', ['notificationType', 'eventType'])
def test_s5_usable_handler_receives_email(recorder, key):
    body = make_body(key=key)
    response, records = post(recorder.path, body)
    assert response.status_code == 200
    assert records == []
    assert recorder.created == [
        ({'messageId': 'message-1'}, {'recipients': ['a@example.com']}, body.encode('utf-8'))
    ]
    assert recorder.handled == ['Hello']


def test_s5_handler_is_called_once_per_email(recorder):
    for number in range(3):
        post(recorder.path, make_body(message_id='message-%d' % number))
    assert [mail['messageId'] for mail, _, _ in recorder.created] == ['message-0', 'message-1', 'message-2']
    assert recorder.handled == ['Hello'] * 3


@pytest.mark.parametrize('error', [ValueError, ImportError])
@pytest.mark.parametrize('where', ['create', 'handle'])
def test_s5_handler_exception_is_logged_as_error(monkeypatch, error, where):
    class Receiver:
        def __init__(self, **kwargs):
            if where == 'create':
                raise error('from handler')

        def handle(self, content):
            raise error('from handler')

    module = types.ModuleType('inbound_label_raising')
    module.Receiver = Receiver
    monkeypatch.setitem(sys.modules, 'inbound_label_raising', module)
    response, records = post('inbound_label_raising.Receiver')
    assert response.status_code == 200
    assert any(record.levelno >= logging.ERROR for record in records)


# 6. Setup notification and other events


@pytest.mark.parametrize(
    'value',
    [UNSET, None, 'MyReceiver', MISSING],
    ids=['absent', 'none', 'no-dot', 'missing-module'],
)
def test_s6_setup_notification_is_skipped_quietly(value):
    response, records = post(value, make_body(message_id='AMAZON_SES_SETUP_NOTIFICATION'))
    assert response.status_code == 200
    assert records == []


def test_s6_setup_notification_does_not_call_usable_handler(recorder):
    response, records = post(recorder.path, make_body(message_id='AMAZON_SES_SETUP_NOTIFICATION'))
    assert response.status_code == 200
    assert records == []
    assert recorder.created == []
    assert recorder.handled == []


@pytest.mark.parametrize(
    'event, signal_name, value',
    [
        ('Open', 'open_received', None),
        ('Click', 'click_received', 'MyReceiver'),
        ('Send', 'send_received', MISSING),
    ],
    ids=['open', 'click', 'send'],
)
def test_s6_other_events_still_send_signals(event, signal_name, value):
    received = []

    def receiver(sender, mail_obj, **kwargs):
        received.append(mail_obj)

    signal = getattr(signals, signal_name)
    signal.connect(receiver)
    try:
        response, _ = post(value, make_body(event=event, key='eventType', **{event.lower(): {}}))
    finally:
        signal.disconnect(receiver)
    assert response.status_code == 200
    assert received == [{'messageId': 'message-1'}]
