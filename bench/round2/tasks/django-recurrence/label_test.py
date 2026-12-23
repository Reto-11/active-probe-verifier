import importlib.util
import itertools
import os
import re
import sys
import types

import django
import pytest
from django.conf import settings

if not settings.configured and not os.environ.get('DJANGO_SETTINGS_MODULE'):
    settings.configure(
        INSTALLED_APPS=['django.contrib.staticfiles', 'recurrence'],
        STATIC_URL='/static/',
        SECRET_KEY='tests',
    )
django.setup()

from django import forms as django_forms
from django.conf.urls.i18n import i18n_patterns
from django.http import HttpResponse
from django.test import override_settings
from django.urls import get_script_prefix, include, path, re_path, set_script_prefix
from django.utils import translation
from django.views.decorators.cache import cache_page
from django.views.generic import View
from django.views.i18n import JavaScriptCatalog, JSONCatalog

from recurrence import forms

_counter = itertools.count()

USUAL_SCRIPTS = [
    'admin/js/vendor/jquery/jquery.min.js',
    'admin/js/jquery.init.js',
    'recurrence/js/recurrence.js',
    'recurrence/js/recurrence-widget.js',
    'recurrence/js/recurrence-widget.init.js',
]


class RecurrenceCatalog(JavaScriptCatalog):
    packages = ['recurrence']


class AdminCatalog(JavaScriptCatalog):
    packages = ['django.contrib.admin']


class PlainSubclass(JavaScriptCatalog):
    pass


def function_view(request):
    return HttpResponse('')


def catalog():
    return JavaScriptCatalog.as_view(packages=['recurrence'])


@pytest.fixture
def load(monkeypatch):
    """Install a root URLconf and return a fresh copy of recurrence.forms,
    so that nothing remembered from another URLconf can interfere."""
    overrides = []

    def use(*urlpatterns):
        number = next(_counter)
        name = 'label_urlconf_%d' % number
        urlconf = types.ModuleType(name)
        urlconf.urlpatterns = list(urlpatterns)
        monkeypatch.setitem(sys.modules, name, urlconf)
        override = override_settings(ROOT_URLCONF=name, DEBUG=False)
        override.enable()
        overrides.append(override)
        spec = importlib.util.spec_from_file_location(
            'recurrence.forms_under_test_%d' % number, forms.__file__)
        fresh = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fresh)
        return fresh

    yield use
    for override in reversed(overrides):
        override.disable()


def scripts(media):
    return re.findall(r'src="([^"]+)"', str(media))


def assert_usual(found, expected=USUAL_SCRIPTS):
    assert len(found) == len(expected), found
    for script, suffix in zip(found, expected):
        assert script.endswith('/' + suffix), found


def assert_catalog(media, url):
    found = scripts(media)
    assert found[0] == url
    assert_usual(found[1:])


# s1: suitable views are found and come first

@pytest.mark.parametrize('initkwargs, name', [
    ({'packages': ['recurrence']}, 'javascript-catalog'),
    ({'packages': ('recurrence',)}, 'javascript-catalog'),
    ({'packages': ['django.contrib.admin', 'recurrence']}, 'javascript-catalog'),
    ({}, 'javascript-catalog'),
    ({'packages': ['recurrence']}, None),
    ({}, None),
])
def test_s1_catalog_is_first(load, initkwargs, name):
    fresh = load(path('jsi18n/', JavaScriptCatalog.as_view(**initkwargs), name=name))
    assert_catalog(fresh.RecurrenceWidget().media, '/jsi18n/')


@pytest.mark.parametrize('view_class, initkwargs', [
    (RecurrenceCatalog, {}),
    (PlainSubclass, {}),
    (AdminCatalog, {'packages': ['recurrence']}),
])
def test_s1_subclass(load, view_class, initkwargs):
    fresh = load(path('jsi18n/', view_class.as_view(**initkwargs), name='catalog'))
    assert_catalog(fresh.RecurrenceWidget().media, '/jsi18n/')


def test_s1_decorated_view(load):
    fresh = load(path('jsi18n/', cache_page(60)(catalog()), name='catalog'))
    assert_catalog(fresh.RecurrenceWidget().media, '/jsi18n/')


def test_s1_media_of_a_form(load):
    fresh = load(path('jsi18n/', catalog(), name='catalog'))

    class EventForm(django_forms.Form):
        dates = fresh.RecurrenceField()

    assert_catalog(EventForm().media, '/jsi18n/')


# s2: any position, namespace and name

@pytest.mark.parametrize('name', ['catalog', None])
def test_s2_plain_include(load, name):
    inner = [path('jsi18n/', catalog(), name=name)]
    fresh = load(path('a/', include([path('b/', include(inner))])))
    assert_catalog(fresh.RecurrenceWidget().media, '/a/b/jsi18n/')


@pytest.mark.parametrize('name', ['catalog', None])
def test_s2_namespaced_include(load, name):
    inner = [path('jsi18n/', catalog(), name=name)]
    fresh = load(path('calendar/', include((inner, 'calendar'))))
    assert_catalog(fresh.RecurrenceWidget().media, '/calendar/jsi18n/')


def test_s2_nested_namespaces(load):
    inner = [path('jsi18n/', catalog(), name='catalog')]
    middle = [path('inner/', include((inner, 'inner')))]
    fresh = load(path('outer/', include((middle, 'outer'))))
    assert_catalog(fresh.RecurrenceWidget().media, '/outer/inner/jsi18n/')


def test_s2_instance_namespace_and_regex_route(load):
    inner = [re_path(r'^jsi18n/$', catalog(), name='catalog')]
    fresh = load(path('work/', include((inner, 'calendar'), namespace='work')))
    assert_catalog(fresh.RecurrenceWidget().media, '/work/jsi18n/')


@pytest.mark.parametrize('recurrence_first', [True, False])
def test_s2_other_pattern_with_the_same_name(load, recurrence_first):
    patterns = [
        path('jsi18n/', catalog(), name='javascript-catalog'),
        path('other/', AdminCatalog.as_view(), name='javascript-catalog'),
    ]
    if not recurrence_first:
        patterns.reverse()
    fresh = load(*patterns)
    assert_catalog(fresh.RecurrenceWidget().media, '/jsi18n/')


def test_s2_script_prefix(load):
    fresh = load(path('jsi18n/', catalog(), name='catalog'))
    previous = get_script_prefix()
    set_script_prefix('/mounted/')
    try:
        found = scripts(fresh.RecurrenceWidget().media)
    finally:
        set_script_prefix(previous)
    assert found[0] == '/mounted/jsi18n/'


# s3: unsuitable views are passed over

UNSUITABLE = {
    'other-packages': lambda: path(
        'x/', JavaScriptCatalog.as_view(packages=['django.contrib.admin']), name='x'),
    'similar-package-name': lambda: path(
        'x/', JavaScriptCatalog.as_view(packages=['recurrence_extras']), name='x'),
    'json-recurrence': lambda: path(
        'x/', JSONCatalog.as_view(packages=['recurrence']), name='x'),
    'json-all': lambda: path('x/', JSONCatalog.as_view()),
    'subclass-other-packages': lambda: path('x/', AdminCatalog.as_view(), name='x'),
    'as-view-wins': lambda: path(
        'x/', RecurrenceCatalog.as_view(packages=['django.contrib.admin']), name='x'),
    'needs-argument': lambda: path('x/<str:token>/', catalog(), name='x'),
}


@pytest.mark.parametrize('kind', sorted(UNSUITABLE))
def test_s3_unsuitable_view_is_not_used(load, kind):
    fresh = load(
        path('function/', function_view, name='function'),
        path('class/', View.as_view(), name='class'),
        UNSUITABLE[kind](),
    )
    assert_usual(scripts(fresh.RecurrenceWidget().media))


@pytest.mark.parametrize('kind', sorted(UNSUITABLE))
def test_s3_search_continues(load, kind):
    fresh = load(
        path('function/', function_view, name='function'),
        path('class/', View.as_view(), name='class'),
        path('sub/', include([UNSUITABLE[kind]()])),
        path('jsi18n/', catalog(), name='catalog'),
    )
    assert_catalog(fresh.RecurrenceWidget().media, '/jsi18n/')


# s4: the URL follows the active language

def test_s4_url_follows_active_language(load):
    fresh = load(*i18n_patterns(path('jsi18n/', catalog(), name='catalog')))
    widget = fresh.RecurrenceWidget()
    for language in ['de', 'fr', 'de']:
        with translation.override(language):
            assert_catalog(widget.media, '/%s/jsi18n/' % language)


def test_s4_namespaced_include_follows_active_language(load):
    inner = [path('jsi18n/', catalog(), name='catalog')]
    fresh = load(*i18n_patterns(path('calendar/', include((inner, 'calendar')))))
    for language in ['fr', 'de']:
        with translation.override(language):
            assert_catalog(
                fresh.RecurrenceWidget().media, '/%s/calendar/jsi18n/' % language)


# s5: nothing changes without a catalog

def test_s5_media_without_catalog(load):
    fresh = load()
    widget = fresh.RecurrenceWidget()
    assert_usual(scripts(widget.media))
    assert_usual(scripts(widget.media))


def test_s5_media_without_catalog_in_debug(load):
    fresh = load(path('function/', function_view))
    expected = ['admin/js/vendor/jquery/jquery.js'] + USUAL_SCRIPTS[1:]
    with override_settings(DEBUG=True):
        found = scripts(fresh.RecurrenceWidget().media)
    assert_usual(found, expected)
