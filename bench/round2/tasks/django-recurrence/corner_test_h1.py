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
from django.views.i18n import JavaScriptCatalog

from recurrence import forms


def test_s3_catalog_with_captured_default_is_passed_over(monkeypatch):
    name = 'witness_s3_captured_default_urlconf'
    urlconf = types.ModuleType(name)
    urlconf.urlpatterns = [
        path('<str:lang>/jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence']), {'lang': 'en'}),
        path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence'])),
    ]
    monkeypatch.setitem(sys.modules, name, urlconf)
    with override_settings(ROOT_URLCONF=name):
        media = str(forms.RecurrenceWidget().media)
    srcs = re.findall(r'src="([^"]+)"', media)
    assert srcs[0] == '/jsi18n/'
    assert len(srcs) == 6
    assert srcs[4].endswith('recurrence/js/recurrence-widget.js')
