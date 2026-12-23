import importlib.metadata
import json
import logging
import sys
import types
from unittest import mock

import django
from django.conf import settings

_real_version = importlib.metadata.version


def _version(name):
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

from django_ses import utils as ses_utils  # noqa: E402
from django_ses.views import SESEventWebhookView  # noqa: E402


def test_s5_handler_attribute_error_is_logged_as_error(monkeypatch, caplog):
    monkeypatch.setattr(ses_utils, 'verify_event_message', lambda notification: True)
    monkeypatch.setattr(ses_utils, 'verify_event_topic', lambda notification: True)
    handled = []

    class Receiver:
        def __init__(self, mail_obj, receipt, raw_message):
            pass

        def handle(self, content):
            handled.append(content)
            raise AttributeError('raised by the handler itself')

    module = types.ModuleType('witness_attr_error_handler_mod')
    module.Receiver = Receiver
    monkeypatch.setitem(sys.modules, 'witness_attr_error_handler_mod', module)

    message = {
        'notificationType': 'Received',
        'mail': {'messageId': 'message-1'},
        'receipt': {'recipients': ['a@example.com']},
        'content': 'Hello',
    }
    body = json.dumps({'Type': 'Notification', 'Message': json.dumps(message)})
    request = RequestFactory().post('/webhook/', body, content_type='application/json')

    with override_settings(AWS_SES_INBOUND_HANDLER='witness_attr_error_handler_mod.Receiver'):
        with caplog.at_level(logging.DEBUG, logger='django_ses'):
            response = SESEventWebhookView.as_view()(request)

    assert response.status_code == 200
    assert handled == ['Hello']
    assert any(
        r.levelno >= logging.ERROR
        for r in caplog.records
        if r.name == 'django_ses' or r.name.startswith('django_ses.')
    )
