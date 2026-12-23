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
from django.urls import include, path
from django.views.i18n import JavaScriptCatalog

from recurrence import forms


def test_s2_catalog_found_three_include_levels_deep(monkeypatch):
    urlconf = types.ModuleType('s2_deep_include_catalog_urlconf')
    urlconf.urlpatterns = [
        path('a/', include([
            path('b/', include([
                path('c/', include([
                    path(
                        'jsi18n/',
                        JavaScriptCatalog.as_view(packages=['recurrence']),
                    ),
                ])),
            ])),
        ])),
    ]
    monkeypatch.setitem(sys.modules, 's2_deep_include_catalog_urlconf', urlconf)

    with override_settings(ROOT_URLCONF='s2_deep_include_catalog_urlconf'):
        media = str(forms.RecurrenceWidget().media)

    marker = 'src="/a/b/c/jsi18n/"'
    assert marker in media
    first_script = media.index('<script')
    assert media.index(marker) < media.index('<script', first_script + 1)
    assert media.index(marker) < media.index('jquery.init.js')
    assert media.index(marker) < media.index('recurrence-widget.js')
