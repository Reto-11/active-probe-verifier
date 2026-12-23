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
from django.urls import include, path
from django.views.i18n import JavaScriptCatalog

from recurrence import forms


def _unrelated(request):
    return HttpResponse('x')


def test_s2_catalog_in_second_include_with_shared_namespace(monkeypatch):
    first = [path('page/', _unrelated, name='page')]
    second = [
        path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence'])),
    ]
    urlconf = types.ModuleType('task_dup_ns_urlconf')
    urlconf.urlpatterns = [
        path('first/', include((first, 'shared'), namespace='shared')),
        path('second/', include((second, 'shared'), namespace='shared')),
    ]
    monkeypatch.setitem(sys.modules, 'task_dup_ns_urlconf', urlconf)

    with override_settings(ROOT_URLCONF='task_dup_ns_urlconf'):
        media = str(forms.RecurrenceWidget().media)

    assert 'src="/second/jsi18n/"' in media
    assert media.index('src="/second/jsi18n/"') < media.index('recurrence-widget.js')
