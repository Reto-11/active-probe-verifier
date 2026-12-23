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
from django.urls import path, reverse
from django.views.i18n import JavaScriptCatalog

from recurrence import forms


def test_s2_leading_slash_route_is_not_protocol_relative(monkeypatch):
    name = 'break_leading_slash_urlconf'
    urlconf = types.ModuleType(name)
    urlconf.urlpatterns = [
        path(
            '/jsi18n/',
            JavaScriptCatalog.as_view(packages=['recurrence']),
            name='javascript-catalog',
        ),
    ]
    monkeypatch.setitem(sys.modules, name, urlconf)

    with override_settings(ROOT_URLCONF=name):
        expected = reverse('javascript-catalog')
        media = str(forms.RecurrenceWidget().media)

    assert 'src="//jsi18n/"' not in media
    assert 'src="%s"' % expected in media
