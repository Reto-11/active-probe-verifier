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


def test_catalog_is_first_script_in_widget_media(monkeypatch):
    urlconf = types.ModuleType('task_catalog_urlconf')
    urlconf.urlpatterns = [
        path(
            'jsi18n/',
            JavaScriptCatalog.as_view(packages=['recurrence']),
            name='javascript-catalog',
        ),
    ]
    monkeypatch.setitem(sys.modules, 'task_catalog_urlconf', urlconf)

    with override_settings(ROOT_URLCONF='task_catalog_urlconf'):
        media = str(forms.RecurrenceWidget().media)

    assert 'src="/jsi18n/"' in media
    assert media.index('src="/jsi18n/"') < media.index('recurrence-widget.js')
