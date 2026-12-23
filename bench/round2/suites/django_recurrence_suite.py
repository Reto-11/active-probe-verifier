import contextlib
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

import pytest
from django.http import HttpResponse
from django.test import override_settings
from django.urls import include, path, re_path, set_script_prefix
from django.conf.urls.i18n import i18n_patterns
from django.utils import translation
from django.views.decorators.cache import cache_page
from django.views.i18n import JavaScriptCatalog, JSONCatalog

from recurrence import forms

_counter = itertools.count()


def _unrelated(request):
    return HttpResponse('x')


class SubRecurrence(JavaScriptCatalog):
    packages = ['recurrence']


class SubOther(JavaScriptCatalog):
    packages = ['django.contrib.staticfiles']


class SubAll(JavaScriptCatalog):
    pass


def rec_catalog(**kw):
    return JavaScriptCatalog.as_view(packages=['recurrence'], **kw)


def other_catalog():
    return JavaScriptCatalog.as_view(packages=['django.contrib.staticfiles'])


@pytest.fixture(autouse=True)
def _reset_cache():
    # Reset any module level cache an implementation may keep.
    for name in ('_recurrence_javascript_catalog_url',):
        if hasattr(forms, name):
            setattr(forms, name, None)
    yield
    for name in ('_recurrence_javascript_catalog_url',):
        if hasattr(forms, name):
            setattr(forms, name, None)


@contextlib.contextmanager
def urlconf(patterns, **extra):
    name = 'issue_urlconf_%d' % next(_counter)
    mod = types.ModuleType(name)
    mod.urlpatterns = patterns
    sys.modules[name] = mod
    try:
        with override_settings(ROOT_URLCONF=name, **extra):
            yield
    finally:
        sys.modules.pop(name, None)


def srcs_of(media):
    return re.findall(r'<script[^>]*\ssrc="([^"]*)"', str(media))


def render(patterns, **extra):
    with urlconf(patterns, **extra):
        return srcs_of(forms.RecurrenceWidget().media)


@pytest.fixture
def baseline():
    return render([])


def test_baseline_shape(baseline):
    assert len(baseline) == 5
    assert 'recurrence-widget.js' in ''.join(baseline)
    assert baseline[-1].endswith('recurrence-widget.init.js')


def test_reported_case(baseline):
    s = render([path('jsi18n/', rec_catalog(), name='javascript-catalog')])
    assert s[0] == '/jsi18n/'
    assert s[1:] == baseline


def test_catalog_without_name(baseline):
    s = render([path('jsi18n/', rec_catalog())])
    assert s == ['/jsi18n/'] + baseline


def test_catalog_with_other_packages_too(baseline):
    view = JavaScriptCatalog.as_view(
        packages=['django.contrib.staticfiles', 'recurrence'])
    assert render([path('c/', view)]) == ['/c/'] + baseline


def test_catalog_recurrence_first_of_several_packages(baseline):
    view = JavaScriptCatalog.as_view(
        packages=['recurrence', 'django.contrib.staticfiles'])
    assert render([path('c/', view)]) == ['/c/'] + baseline


def test_catalog_with_tuple_packages(baseline):
    view = JavaScriptCatalog.as_view(packages=('recurrence',))
    assert render([path('c/', view)]) == ['/c/'] + baseline


def test_catalog_without_packages_serves_everything(baseline):
    assert render([path('all/', JavaScriptCatalog.as_view())]) == ['/all/'] + baseline


def test_catalog_for_other_package_is_skipped(baseline):
    assert render([path('o/', other_catalog(), name='jsc')]) == baseline


def test_similar_package_name_is_not_a_match(baseline):
    view = JavaScriptCatalog.as_view(packages=['recurrencex'])
    assert render([path('o/', view)]) == baseline


def test_json_catalog_is_skipped(baseline):
    s = render([
        path('json/', JSONCatalog.as_view(packages=['recurrence'])),
        path('json2/', JSONCatalog.as_view()),
    ])
    assert s == baseline


def test_json_catalog_skipped_then_js_catalog_found(baseline):
    s = render([
        path('json/', JSONCatalog.as_view(packages=['recurrence'])),
        path('js/', rec_catalog()),
    ])
    assert s == ['/js/'] + baseline


def test_unrelated_views_are_skipped(baseline):
    s = render([
        path('a/', _unrelated, name='a'),
        path('b/', _unrelated),
    ])
    assert s == baseline


def test_unrelated_then_catalog(baseline):
    s = render([path('a/', _unrelated), path('js/', rec_catalog())])
    assert s == ['/js/'] + baseline


def test_subclass_with_packages_attribute(baseline):
    assert render([path('s/', SubRecurrence.as_view())]) == ['/s/'] + baseline


def test_subclass_with_other_packages_attribute(baseline):
    assert render([path('s/', SubOther.as_view())]) == baseline


def test_subclass_without_packages_serves_all(baseline):
    assert render([path('s/', SubAll.as_view())]) == ['/s/'] + baseline


def test_as_view_overrides_subclass_to_other(baseline):
    view = SubRecurrence.as_view(packages=['django.contrib.staticfiles'])
    assert render([path('s/', view)]) == baseline


def test_as_view_overrides_subclass_to_recurrence(baseline):
    view = SubOther.as_view(packages=['recurrence'])
    assert render([path('s/', view)]) == ['/s/'] + baseline


def test_cache_page_decorated(baseline):
    view = cache_page(60)(rec_catalog())
    assert render([path('c/', view, name='c')]) == ['/c/'] + baseline


def test_custom_decorated_and_double_decorated(baseline):
    def deco(f):
        @functools.wraps(f)
        def wrapper(*a, **k):
            return f(*a, **k)
        return wrapper

    view = deco(cache_page(30)(deco(rec_catalog())))
    assert render([path('c/', view)]) == ['/c/'] + baseline


def test_decorated_catalog_for_other_package_skipped(baseline):
    view = cache_page(60)(other_catalog())
    assert render([path('c/', view)]) == baseline


def test_included_without_namespace(baseline):
    inner = [path('jsi18n/', rec_catalog(), name='jsc')]
    assert render([path('i/', include(inner))]) == ['/i/jsi18n/'] + baseline


def test_included_with_namespace(baseline):
    inner = [path('jsi18n/', rec_catalog(), name='jsc')]
    s = render([path('ns/', include((inner, 'myns'), namespace='myns'))])
    assert s == ['/ns/jsi18n/'] + baseline


def test_namespaced_without_url_name(baseline):
    inner = [path('jsi18n/', rec_catalog())]
    s = render([path('ns/', include((inner, 'myns'), namespace='myns'))])
    assert s == ['/ns/jsi18n/'] + baseline


def test_app_namespace_without_instance_namespace(baseline):
    inner = [path('jsi18n/', rec_catalog(), name='jsc')]
    s = render([path('ns/', include((inner, 'appns')))])
    assert s == ['/ns/jsi18n/'] + baseline


def test_deeply_nested_mixed(baseline):
    leaf = [path('jsi18n/', rec_catalog())]
    mid = [path('y/', include((leaf, 'inner'), namespace='inner'))]
    top = [path('x/', include(mid))]
    s = render([path('root/', include((top, 'outer'), namespace='outer'))])
    assert s == ['/root/x/y/jsi18n/'] + baseline


def test_nested_namespaces_same_name_twice(baseline):
    a = [path('js/', other_catalog(), name='jsc')]
    b = [path('js/', rec_catalog(), name='jsc')]
    s = render([
        path('a/', include((a, 'a'), namespace='a')),
        path('b/', include((b, 'b'), namespace='b')),
    ])
    assert s == ['/b/js/'] + baseline


def test_re_path_catalog(baseline):
    assert render([re_path(r'^jsi18n/$', rec_catalog())]) == ['/jsi18n/'] + baseline


def test_same_name_other_package_first_recurrence_second(baseline):
    s = render([
        path('a/', other_catalog(), name='jsc'),
        path('b/', rec_catalog(), name='jsc'),
    ])
    assert s == ['/b/'] + baseline


def test_same_name_recurrence_first_other_second(baseline):
    s = render([
        path('a/', rec_catalog(), name='jsc'),
        path('b/', other_catalog(), name='jsc'),
    ])
    assert s == ['/a/'] + baseline


def test_same_name_as_unrelated_view(baseline):
    s = render([
        path('u/', _unrelated, name='jsc'),
        path('b/', rec_catalog(), name='jsc'),
    ])
    assert s == ['/b/'] + baseline
    s = render([
        path('b/', rec_catalog(), name='jsc'),
        path('u/', _unrelated, name='jsc'),
    ])
    assert s == ['/b/'] + baseline


def test_same_name_in_include_vs_top_level(baseline):
    inner = [path('js/', rec_catalog(), name='jsc')]
    s = render([
        path('top/', other_catalog(), name='jsc'),
        path('in/', include(inner)),
    ])
    assert s == ['/in/js/'] + baseline


def test_catalog_needing_arguments_is_skipped(baseline):
    s = render([path('<str:x>/jsi18n/', rec_catalog(), name='jsc')])
    assert s == baseline


def test_catalog_needing_regex_group_args_is_skipped(baseline):
    s = render([re_path(r'^(?P<x>\d+)/jsi18n/$', rec_catalog())])
    assert s == baseline


def test_catalog_needing_args_then_usable_one_found(baseline):
    s = render([
        path('<str:x>/jsi18n/', rec_catalog(), name='jsc'),
        path('ok/', rec_catalog()),
    ])
    assert s == ['/ok/'] + baseline


def test_included_catalog_needing_args_skipped(baseline):
    inner = [path('js/', rec_catalog())]
    s = render([path('<int:n>/', include(inner))])
    assert s == baseline


def test_first_matching_catalog_in_url_order(baseline):
    s = render([
        path('a/', rec_catalog()),
        path('b/', rec_catalog()),
    ])
    assert s == ['/a/'] + baseline


def test_many_unrelated_patterns_before_catalog(baseline):
    pats = [path('p%d/' % i, _unrelated, name='p%d' % i) for i in range(300)]
    pats += [path('o/', other_catalog())]
    pats += [path('js/', rec_catalog())]
    assert render(pats) == ['/js/'] + baseline


def test_script_prefix_is_included(baseline):
    set_script_prefix('/app/')
    try:
        s = render([path('jsi18n/', rec_catalog(), name='jsc')])
    finally:
        set_script_prefix('/')
    assert s == ['/app/jsi18n/'] + baseline


def test_script_prefix_nested_without_name(baseline):
    set_script_prefix('/mount/')
    try:
        inner = [path('js/', rec_catalog())]
        s = render([path('n/', include((inner, 'ns'), namespace='ns'))])
    finally:
        set_script_prefix('/')
    assert s == ['/mount/n/js/'] + baseline


def test_i18n_patterns_follow_active_language(baseline):
    pats = i18n_patterns(path('jsi18n/', rec_catalog(), name='jsc'))
    with urlconf(pats, LANGUAGE_CODE='en',
                 LANGUAGES=[('en', 'English'), ('de', 'German')]):
        with translation.override('en'):
            en = srcs_of(forms.RecurrenceWidget().media)
        with translation.override('de'):
            de = srcs_of(forms.RecurrenceWidget().media)
        with translation.override('en'):
            en2 = srcs_of(forms.RecurrenceWidget().media)
    assert en == ['/en/jsi18n/'] + baseline
    assert de == ['/de/jsi18n/'] + baseline
    assert en2 == en


def test_i18n_patterns_same_widget_instance_rerendered(baseline):
    pats = i18n_patterns(path('jsi18n/', rec_catalog()))
    with urlconf(pats, LANGUAGE_CODE='en',
                 LANGUAGES=[('en', 'English'), ('de', 'German')]):
        widget = forms.RecurrenceWidget()
        with translation.override('de'):
            de = srcs_of(widget.media)
        with translation.override('en'):
            en = srcs_of(widget.media)
    assert de[0] == '/de/jsi18n/'
    assert en[0] == '/en/jsi18n/'


def test_no_stale_result_between_urlconfs(baseline):
    assert render([path('one/', rec_catalog())])[0] == '/one/'
    assert render([]) == baseline
    assert render([path('two/', rec_catalog())])[0] == '/two/'
    assert render([path('x/', other_catalog())]) == baseline


def test_repeated_rendering_is_stable(baseline):
    with urlconf([path('js/', rec_catalog())]):
        w = forms.RecurrenceWidget()
        first = srcs_of(w.media)
        second = srcs_of(w.media)
        third = srcs_of(forms.RecurrenceWidget().media)
    assert first == second == third == ['/js/'] + baseline


def test_field_widget_media_includes_catalog(baseline):
    with urlconf([path('js/', rec_catalog())]):
        s = srcs_of(forms.RecurrenceField().widget.media)
    assert s == ['/js/'] + baseline


def test_debug_mode_scripts_preserved():
    with override_settings(DEBUG=True):
        plain = render([])
        with_cat = render([path('js/', rec_catalog())])
    assert with_cat == ['/js/'] + plain
    assert any('jquery.js' in x for x in plain)
    with override_settings(DEBUG=False):
        assert any('jquery.min.js' in x for x in render([]))


def test_css_unchanged_with_catalog():
    with urlconf([]):
        css_plain = str(forms.RecurrenceWidget().media['css']) if False else \
            re.findall(r'href="([^"]*)"', str(forms.RecurrenceWidget().media))
    with urlconf([path('js/', rec_catalog())]):
        css_cat = re.findall(r'href="([^"]*)"', str(forms.RecurrenceWidget().media))
    assert css_plain == css_cat
    assert any('recurrence.css' in c for c in css_plain)


def test_no_suitable_view_media_string_identical():
    with urlconf([]):
        plain = str(forms.RecurrenceWidget().media)
    with urlconf([path('o/', other_catalog()), path('u/', _unrelated),
                  path('j/', JSONCatalog.as_view())]):
        other = str(forms.RecurrenceWidget().media)
    assert plain == other


def test_widget_renders_with_catalog():
    with urlconf([path('js/', rec_catalog())]):
        html = forms.RecurrenceWidget().render('rec', '')
    assert 'recurrence-widget' in html
    assert '<textarea' in html
