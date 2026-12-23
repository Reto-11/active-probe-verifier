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

from django.http import HttpResponse
from django.test import override_settings
from django.urls import path
from django.views.i18n import JavaScriptCatalog

from recurrence import forms


def _unrelated(request):
    return HttpResponse('ok')


def test_s5_catalog_for_other_package_named_javascript_catalog_adds_nothing(monkeypatch):
    baseline_conf = types.ModuleType('task_s5_baseline_urlconf')
    baseline_conf.urlpatterns = [
        path('home/', _unrelated, name='home'),
    ]
    monkeypatch.setitem(sys.modules, 'task_s5_baseline_urlconf', baseline_conf)

    other_conf = types.ModuleType('task_s5_other_package_urlconf')
    other_conf.urlpatterns = [
        path('home/', _unrelated, name='home'),
        path(
            'jsi18n/',
            JavaScriptCatalog.as_view(packages=['other']),
            name='javascript-catalog',
        ),
    ]
    monkeypatch.setitem(sys.modules, 'task_s5_other_package_urlconf', other_conf)

    with override_settings(ROOT_URLCONF='task_s5_baseline_urlconf'):
        baseline = forms.RecurrenceWidget().media
        baseline_js = list(baseline._js)
        baseline_str = str(baseline)

    with override_settings(ROOT_URLCONF='task_s5_other_package_urlconf'):
        media = forms.RecurrenceWidget().media
        media_js = list(media._js)
        media_str = str(media)

    assert '/jsi18n/' not in media_str
    assert media_js == baseline_js
    assert media_str == baseline_str
