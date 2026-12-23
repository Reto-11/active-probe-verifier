import os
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


def test_s3_captured_argument_with_default_does_not_crash(monkeypatch):
    name = 'break_captured_default_urlconf'
    urlconf = types.ModuleType(name)
    urlconf.urlpatterns = [
        path(
            '<str:section>/jsi18n/',
            JavaScriptCatalog.as_view(packages=['recurrence']),
            {'section': 'main'},
        ),
        path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence'])),
    ]
    monkeypatch.setitem(sys.modules, name, urlconf)

    with override_settings(ROOT_URLCONF=name):
        media = str(forms.RecurrenceWidget().media)

    # Either the first view is passed over, or its URL is built from the default.
    candidates = ['src="/jsi18n/"', 'src="/main/jsi18n/"']
    found = [c for c in candidates if c in media]
    assert found
    assert media.index(found[0]) < media.index('recurrence-widget.js')
