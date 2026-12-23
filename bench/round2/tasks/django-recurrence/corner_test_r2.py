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
from django.urls import get_script_prefix, path, reverse, set_script_prefix
from django.views.i18n import JavaScriptCatalog

from recurrence import forms


def test_s2_script_prefix_is_quoted(monkeypatch):
    name = 'break_script_prefix_urlconf'
    urlconf = types.ModuleType(name)
    urlconf.urlpatterns = [
        path(
            'jsi18n/',
            JavaScriptCatalog.as_view(packages=['recurrence']),
            name='javascript-catalog',
        ),
    ]
    monkeypatch.setitem(sys.modules, name, urlconf)

    old_prefix = get_script_prefix()
    set_script_prefix('/team#one/')
    try:
        with override_settings(ROOT_URLCONF=name):
            expected = reverse('javascript-catalog')
            media = str(forms.RecurrenceWidget().media)
    finally:
        set_script_prefix(old_prefix)

    assert expected == '/team%23one/jsi18n/'
    assert 'src="%s"' % expected in media
