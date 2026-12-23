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


def test_s5_non_ascii_handler_path_is_used(monkeypatch):
    monkeypatch.setattr(ses_utils, 'verify_event_message', lambda n: True)
    monkeypatch.setattr(ses_utils, 'verify_event_topic', lambda n: True)
    created = []
    handled = []

    class Receiver:
        def __init__(self, mail_obj, receipt, raw_message):
            created.append((mail_obj, receipt, raw_message))

        def handle(self, content):
            handled.append(content)

    name = 'récepteurs_inbound'
    module = types.ModuleType(name)
    module.Receiver = Receiver
    monkeypatch.setitem(sys.modules, name, module)

    message = {
        'notificationType': 'Received',
        'mail': {'messageId': 'message-1'},
        'receipt': {'recipients': ['a@example.com']},
        'content': 'Hello',
    }
    body = json.dumps({'Type': 'Notification', 'Message': json.dumps(message)})
    request = RequestFactory().post('/webhook/', body, content_type='application/json')
    with override_settings(AWS_SES_INBOUND_HANDLER=name + '.Receiver'):
        response = SESEventWebhookView.as_view()(request)

    assert response.status_code == 200
    assert created == [({'messageId': 'message-1'}, {'recipients': ['a@example.com']}, body.encode('utf-8'))]
    assert handled == ['Hello']
