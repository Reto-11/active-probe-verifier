import os
import re
import sys
import types

import django
from django.conf import settings

if not settings.configured and not os.environ.get('DJANGO_SETTINGS_MODULE'):
    settings.configure(
        INSTALLED_APPS=['django.contrib.staticfiles', 'recurrence'],
        STATIC_URL='/static/',
        SECRET_KEY='tests',
    )
django.setup()

from django.test import override_settings
from django.urls import path
from django.views.i18n import JSONCatalog

from recurrence import forms


class RecurrenceJSON(JSONCatalog):
    packages = ['recurrence']


def test_s3_jsoncatalog_subclass_is_passed_over(monkeypatch):
    urlconf = types.ModuleType('witness_s3_json_urlconf')
    urlconf.urlpatterns = [path('x/', RecurrenceJSON.as_view(), name='x')]
    monkeypatch.setitem(sys.modules, 'witness_s3_json_urlconf', urlconf)
    with override_settings(ROOT_URLCONF='witness_s3_json_urlconf'):
        found = re.findall(r'src="([^"]+)"', str(forms.RecurrenceWidget().media))
    assert '/x/' not in found
    assert len(found) == 5
    assert found[0].endswith('jquery.min.js')
