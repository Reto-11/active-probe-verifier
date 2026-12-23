import importlib.metadata
import json
import logging
from unittest import mock

import django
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

from django_ses import utils as ses_utils  # noqa: E402
from django_ses.views import SESEventWebhookView  # noqa: E402


def test_handler_without_module_is_logged_and_ignored(monkeypatch, caplog):
    monkeypatch.setattr(ses_utils, 'verify_event_message', lambda notification: True)
    monkeypatch.setattr(ses_utils, 'verify_event_topic', lambda notification: True)
    message = {
        'notificationType': 'Received',
        'mail': {'messageId': 'message-1'},
        'receipt': {},
        'content': 'Hello',
    }
    body = json.dumps({'Type': 'Notification', 'Message': json.dumps(message)})
    request = RequestFactory().post('/webhook/', body, content_type='application/json')

    with override_settings(AWS_SES_INBOUND_HANDLER='MyReceiver'):
        with caplog.at_level(logging.WARNING, logger='django_ses'):
            response = SESEventWebhookView.as_view()(request)

    assert response.status_code == 200
    assert [r for r in caplog.records if r.name.startswith('django_ses')]
