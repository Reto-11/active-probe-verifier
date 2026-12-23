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


class _ListHandler(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.records = []

    def emit(self, record):
        self.records.append(record)


def test_s3_name_whose_lazy_import_fails_is_ignored(monkeypatch):
    monkeypatch.setattr(ses_utils, 'verify_event_message', lambda n: True)
    monkeypatch.setattr(ses_utils, 'verify_event_topic', lambda n: True)

    def lazy(name):
        raise ImportError('optional dependency needed for %s is not installed' % name)

    module = types.ModuleType('inbound_lazy_witness_mod')
    module.__getattr__ = lazy
    monkeypatch.setitem(sys.modules, 'inbound_lazy_witness_mod', module)

    message = {
        'notificationType': 'Received',
        'mail': {'messageId': 'message-1'},
        'receipt': {'recipients': ['a@example.com']},
        'content': 'Hello',
    }
    body = json.dumps({'Type': 'Notification', 'Message': json.dumps(message)})
    request = RequestFactory().post('/webhook/', body, content_type='application/json')

    logger = logging.getLogger('django_ses')
    handler = _ListHandler()
    old_level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.WARNING)
    try:
        with override_settings(AWS_SES_INBOUND_HANDLER='inbound_lazy_witness_mod.MyReceiver'):
            response = SESEventWebhookView.as_view()(request)
    finally:
        logger.removeHandler(handler)
        logger.setLevel(old_level)

    assert response.status_code == 200
    assert handler.records
