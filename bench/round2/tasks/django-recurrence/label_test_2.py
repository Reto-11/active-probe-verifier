import functools
import itertools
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

from django import forms as djforms
from django.conf.urls.i18n import i18n_patterns
from django.contrib.staticfiles.storage import staticfiles_storage
from django.http import HttpResponse
from django.templatetags.static import static
from django.test import override_settings
from django.urls import get_script_prefix, include, path, re_path, set_script_prefix
from django.utils import translation
from django.views.decorators.cache import cache_page
from django.views.generic import RedirectView, View
from django.views.i18n import JavaScriptCatalog, JSONCatalog

from recurrence import forms


_counter = itertools.count()
_SRC = re.compile(r'<script\b[^>]*?\bsrc="([^"]*)"')
_HREF = re.compile(r'<link\b[^>]*?\bhref="([^"]*)"')


def _install(monkeypatch, patterns):
    name = 'label2_s_urlconf_%d' % next(_counter)
    mod = types.ModuleType(name)
    mod.urlpatterns = patterns
    monkeypatch.setitem(sys.modules, name, mod)
    return name


def _baseline_js():
    extra = '' if settings.DEBUG else '.min'
    return [
        static('admin/js/vendor/jquery/jquery%s.js' % extra),
        static('admin/js/jquery.init.js'),
        staticfiles_storage.url('recurrence/js/recurrence.js'),
        staticfiles_storage.url('recurrence/js/recurrence-widget.js'),
        staticfiles_storage.url('recurrence/js/recurrence-widget.init.js'),
    ]


def _baseline_css():
    return [staticfiles_storage.url('recurrence/css/recurrence.css')]


def _baseline_media_str():
    return str(djforms.Media(
        js=_baseline_js(),
        css={'all': tuple(_baseline_css())},
    ))


def _srcs(media):
    return _SRC.findall(str(media))


def _render(urlconf):
    with override_settings(ROOT_URLCONF=urlconf):
        return str(forms.RecurrenceWidget().media)


def _expect_catalog(media, url):
    assert _srcs(media) == [url] + _baseline_js()


def _expect_baseline(media):
    assert _srcs(media) == _baseline_js()
    assert media == _baseline_media_str()


def unrelated(request, *args, **kwargs):
    return HttpResponse('x')


class UnrelatedView(View):
    def get(self, request, *args, **kwargs):
        return HttpResponse('x')


def _wraps_deco(func):
    @functools.wraps(func)
    def wrapper(request, *args, **kwargs):
        return func(request, *args, **kwargs)
    return wrapper


class RecurrenceCatalog(JavaScriptCatalog):
    packages = ['recurrence']


class OtherCatalog(JavaScriptCatalog):
    packages = ['someotherapp']


class PlainSubCatalog(JavaScriptCatalog):
    pass


class RecurrenceJSON(JSONCatalog):
    packages = ['recurrence']


# ---------------- S1 ----------------

def test_s1_catalog_first_then_usual_scripts(monkeypatch):
    name = _install(monkeypatch, [
        path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence']), name='javascript-catalog'),
    ])
    _expect_catalog(_render(name), '/jsi18n/')
















def test_s1_field_widget_and_form_media(monkeypatch):
    name = _install(monkeypatch, [
        path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence'])),
    ])

    class TheForm(djforms.Form):
        rec = forms.RecurrenceField()

    with override_settings(ROOT_URLCONF=name):
        field_media = str(forms.RecurrenceField().widget.media)
        form_media = str(TheForm().media)
    _expect_catalog(field_media, '/jsi18n/')
    _expect_catalog(form_media, '/jsi18n/')


def test_s1_repeated_rendering_adds_catalog_once(monkeypatch):
    name = _install(monkeypatch, [
        path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence'])),
    ])
    with override_settings(ROOT_URLCONF=name):
        widget = forms.RecurrenceWidget()
        first = str(widget.media)
        second = str(widget.media)
        third = str(forms.RecurrenceWidget().media)
    for media in (first, second, third):
        _expect_catalog(media, '/jsi18n/')
        assert _srcs(media).count('/jsi18n/') == 1


def test_s1_css_unchanged_with_catalog(monkeypatch):
    name = _install(monkeypatch, [
        path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence'])),
    ])
    media = _render(name)
    assert _HREF.findall(media) == _baseline_css()


def test_s1_widget_with_attrs_and_options(monkeypatch):
    name = _install(monkeypatch, [
        path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence'])),
    ])
    with override_settings(ROOT_URLCONF=name):
        media = str(forms.RecurrenceWidget(attrs={'class': 'x'}, foo=1).media)
    _expect_catalog(media, '/jsi18n/')


def test_s1_debug_mode_order(monkeypatch):
    name = _install(monkeypatch, [
        path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence'])),
    ])
    with override_settings(ROOT_URLCONF=name, DEBUG=True):
        media = str(forms.RecurrenceWidget().media)
        expected = ['/jsi18n/'] + _baseline_js()
    assert _srcs(media) == expected
    assert 'jquery.min.js' not in media


# ---------------- S2 ----------------









def test_s2_same_name_on_later_pattern(monkeypatch):
    name = _install(monkeypatch, [
        path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence']), name='javascript-catalog'),
        path('other/', unrelated, name='javascript-catalog'),
    ])
    _expect_catalog(_render(name), '/jsi18n/')




def test_s2_script_prefix_top_level(monkeypatch):
    name = _install(monkeypatch, [
        path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence']), name='javascript-catalog'),
    ])
    old = get_script_prefix()
    set_script_prefix('/mount/')
    try:
        media = _render(name)
    finally:
        set_script_prefix(old)
    _expect_catalog(media, '/mount/jsi18n/')




# ---------------- S3 ----------------













def test_s3_catalog_needing_arguments_skipped_then_found(monkeypatch):
    name = _install(monkeypatch, [
        path('<str:lang>/jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence']), name='javascript-catalog'),
        path('<int:pk>/', include([path('js/', JavaScriptCatalog.as_view())])),
        path('jsi18n/', JavaScriptCatalog.as_view(packages=['recurrence'])),
    ])
    _expect_catalog(_render(name), '/jsi18n/')






# ---------------- S4 ----------------

_LANGS = [('en', 'English'), ('de', 'German'), ('fr', 'French')]








# ---------------- S5 ----------------





