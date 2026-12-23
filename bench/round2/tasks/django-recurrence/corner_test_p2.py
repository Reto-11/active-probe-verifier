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
from django.urls import include, path, resolve
from django.views.i18n import JavaScriptCatalog

from recurrence import forms


def test_s2_catalog_in_second_include_with_same_namespace(monkeypatch):
    def unrelated(request):
        return HttpResponse('ok')

    catalog = JavaScriptCatalog.as_view(packages=['recurrence'])
    name = 'task_same_namespace_urlconf'
    urlconf = types.ModuleType(name)
    urlconf.urlpatterns = [
        path('first/', include(([path('page/', unrelated, name='page')], 'shared'))),
        path('second/', include(([path('jsi18n/', catalog, name='catalog')], 'shared'))),
    ]
    monkeypatch.setitem(sys.modules, name, urlconf)

    with override_settings(ROOT_URLCONF=name):
        # The view really is reachable at this URL.
        assert resolve('/second/jsi18n/').func is catalog
        media = str(forms.RecurrenceWidget().media)

    assert 'src="/second/jsi18n/"' in media
    assert media.index('src="/second/jsi18n/"') == media.index('src="')
