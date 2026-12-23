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
from django.urls import get_script_prefix, path, set_script_prefix
from django.views.i18n import JavaScriptCatalog

from recurrence import forms


def _scripts():
    return re.findall(r'src="([^"]+)"', str(forms.RecurrenceWidget().media))


def test_s2_script_prefix_used_after_earlier_rendering(monkeypatch):
    name = 'witness_s2_prefix_urlconf'
    urlconf = types.ModuleType(name)
    urlconf.urlpatterns = [
        path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence'])),
    ]
    monkeypatch.setitem(sys.modules, name, urlconf)
    previous = get_script_prefix()
    try:
        with override_settings(ROOT_URLCONF=name):
            set_script_prefix('/')
            first = _scripts()
            set_script_prefix('/mounted/')
            second = _scripts()
    finally:
        set_script_prefix(previous)
    assert first[0] == '/jsi18n/'
    assert second[0] == '/mounted/jsi18n/'
