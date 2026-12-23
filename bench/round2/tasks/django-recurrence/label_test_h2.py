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
from django.urls import re_path
from django.views.i18n import JavaScriptCatalog

from recurrence import forms


def test_s2_regex_route_with_escaped_dot(monkeypatch):
    name = 'witness_s2_regex_urlconf'
    urlconf = types.ModuleType(name)
    urlconf.urlpatterns = [
        re_path(r'^jsi18n\.js$', JavaScriptCatalog.as_view(packages=['recurrence']), name='catalog'),
    ]
    monkeypatch.setitem(sys.modules, name, urlconf)
    with override_settings(ROOT_URLCONF=name):
        found = re.findall(r'src="([^"]+)"', str(forms.RecurrenceWidget().media))
    assert found[0] == '/jsi18n.js'
    assert len(found) == 6
