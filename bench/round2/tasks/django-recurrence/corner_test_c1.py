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


def test_s3_catalog_with_argument_defaulted_in_extra_dict_is_passed_over(monkeypatch):
    urlconf = types.ModuleType('s3_extra_default_arg_urlconf')
    urlconf.urlpatterns = [
        path(
            'jsi18n/<str:packages>/',
            JavaScriptCatalog.as_view(),
            {'packages': 'recurrence'},
        ),
        path(
            'catalog/',
            JavaScriptCatalog.as_view(packages=['recurrence']),
            name='javascript-catalog',
        ),
    ]
    monkeypatch.setitem(sys.modules, 's3_extra_default_arg_urlconf', urlconf)

    with override_settings(ROOT_URLCONF='s3_extra_default_arg_urlconf'):
        media = str(forms.RecurrenceWidget().media)

    assert 'src="/catalog/"' in media
    assert media.index('src="/catalog/"') < media.index('jquery')
    assert media.index('src="/catalog/"') < media.index('recurrence-widget.js')
