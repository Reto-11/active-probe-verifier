import importlib.metadata
import json
import logging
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


def _request(i):
    message = {
        'notificationType': 'Received',
        'mail': {'messageId': 'message-%d' % i},
        'receipt': {},
        'content': 'Hello %d' % i,
    }
    body = json.dumps({'Type': 'Notification', 'Message': json.dumps(message)})
    return RequestFactory().post('/webhook/', body, content_type='application/json')


def test_s4_every_ignored_email_logs_warning(monkeypatch, caplog):
    monkeypatch.setattr(ses_utils, 'verify_event_message', lambda notification: True)
    monkeypatch.setattr(ses_utils, 'verify_event_topic', lambda notification: True)
    view = SESEventWebhookView.as_view()

    with override_settings(AWS_SES_INBOUND_HANDLER=None):
        with caplog.at_level(logging.DEBUG, logger='django_ses'):
            for i in range(150):
                caplog.clear()
                response = view(_request(i))
                assert response.status_code == 200
                warnings = [
                    r for r in caplog.records
                    if (r.name == 'django_ses' or r.name.startswith('django_ses.'))
                    and r.levelno >= logging.WARNING
                ]
                assert warnings, 'email %d was ignored without a WARNING or higher record' % i
