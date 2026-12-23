import importlib
import importlib.metadata
import json
import logging
import sys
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

SOURCE = '''
CALLS = []


class Outer:
    class Inner:
        def __init__(self, mail_obj=None, receipt=None, raw_message=None):
            CALLS.append('init')

        def handle(self, content):
            CALLS.append(content)
'''


def test_s3_module_part_that_is_a_class_cannot_be_imported(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(ses_utils, 'verify_event_message', lambda notification: True)
    monkeypatch.setattr(ses_utils, 'verify_event_topic', lambda notification: True)
    name = 'witness_nested_inbound_mod'
    (tmp_path / (name + '.py')).write_text(SOURCE)
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()
    monkeypatch.delitem(sys.modules, name, raising=False)
    message = {
        'notificationType': 'Received',
        'mail': {'messageId': 'message-1'},
        'receipt': {'recipients': ['a@example.com']},
        'content': 'Hello',
    }
    body = json.dumps({'Type': 'Notification', 'Message': json.dumps(message)})
    request = RequestFactory().post('/webhook/', body, content_type='application/json')
    try:
        with override_settings(AWS_SES_INBOUND_HANDLER=name + '.Outer.Inner'):
            with caplog.at_level(logging.WARNING, logger='django_ses'):
                response = SESEventWebhookView.as_view()(request)
        assert response.status_code == 200
        records = [
            r for r in caplog.records
            if (r.name == 'django_ses' or r.name.startswith('django_ses.')) and r.levelno >= logging.WARNING
        ]
        assert records
        module = sys.modules.get(name)
        assert module is None or module.CALLS == []
    finally:
        sys.modules.pop(name, None)
