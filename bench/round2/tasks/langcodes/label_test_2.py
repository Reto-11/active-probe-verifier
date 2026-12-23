import gc
import itertools
import json
import os
import subprocess
import sys
import tracemalloc

import pytest

from langcodes import Language, standardize_tag, tag_distance, tag_is_valid
from langcodes.tag_parser import LanguageTagError

LIMIT = 5000
MANY = 5500
RETAIN_LIMIT = 3_000_000

_counter = itertools.count(0x100000)


def fresh():
    return format(next(_counter), '06x')


TEMPLATES = [
    'en-{v}',
    'en-US-{v}',
    'zh-Hant-TW-{v}',
    'sh-{v}',
    'iw-{v}',
    'en-QU-{v}',
    'zh-cmn-{v}',
    'en-a-{v}',
    'en-x-{v}',
    'und-{v}',
    'sr-Cyrl-{v}',
    'de-1996-{v}',
    'ja-Latn-{v}-x-p{v}',
]


def tags(count):
    for i in range(count):
        yield TEMPLATES[i % len(TEMPLATES)].format(v=fresh())


def live_languages():
    gc.collect()
    gc.collect()
    return sum(1 for obj in gc.get_objects() if isinstance(obj, Language))


def flood(count=MANY):
    for i, tag in enumerate(tags(count)):
        kind = i % 4
        if kind == 0:
            Language.get(tag)
        elif kind == 1:
            Language.get(tag, normalize=False)
        elif kind == 2:
            tag_is_valid(tag)
        else:
            standardize_tag(tag)


def spellings(base, count):
    letters = [i for i, c in enumerate(base) if c.isalpha()]
    seps = [i for i, c in enumerate(base) if c == '-']
    for n in range(count):
        chars = list(base)
        for bit, pos in enumerate(seps):
            if n >> bit & 1:
                chars[pos] = '_'
        rest = n >> len(seps)
        for bit, pos in enumerate(letters):
            if rest >> bit & 1:
                chars[pos] = chars[pos].upper()
        yield ''.join(chars)


def retained_by(op, items):
    items = list(items)
    for item in items[:64]:
        op(item)
    gc.collect()
    tracemalloc.start()
    try:
        before = tracemalloc.get_traced_memory()[0]
        for item in items:
            op(item)
        gc.collect()
        retained = tracemalloc.get_traced_memory()[0] - before
    finally:
        tracemalloc.stop()
    return retained


# ---------------- S1 ----------------

def test_s1_tag_is_valid_on_invalid_tags_levels_off():
    for _ in range(MANY):
        tag_is_valid('en-' + fresh())
    assert live_languages() <= LIMIT


def test_s1_get_normalize_false_levels_off():
    for tag in tags(MANY):
        Language.get(tag, normalize=False)
    assert live_languages() <= LIMIT


def test_s1_get_normalize_true_mixed_kinds_levels_off():
    for tag in tags(MANY):
        Language.get(tag)
    assert live_languages() <= LIMIT


def test_s1_standardize_tag_levels_off():
    for i, tag in enumerate(tags(MANY)):
        standardize_tag(tag, macro=(i % 2 == 0))
    assert live_languages() <= LIMIT


def test_s1_get_from_language_objects_levels_off():
    for _ in range(MANY):
        Language.get(Language.make(language='sh', territory='QU', variants=[fresh()]))
    assert live_languages() <= LIMIT


def test_s1_tag_distance_levels_off():
    for _ in range(3000):
        tag_distance('en-GB-' + fresh(), 'fr-' + fresh())
    assert live_languages() <= LIMIT


def test_s1_repeated_tags_mixed_with_new_ones_levels_off():
    for i in range(MANY):
        Language.get('en-US')
        tag_is_valid('en-US')
        Language.get('pt-BR-' + fresh(), normalize=(i % 2 == 0))
    assert live_languages() <= LIMIT


# ---------------- S2 ----------------

def test_s2_make_levels_off():
    for i in range(MANY):
        v = fresh()
        Language.make(language='en', territory='GB' if i % 2 else None, variants=[v])
    assert live_languages() <= LIMIT


def test_s2_update_levels_off():
    base = Language.make(language='fr')
    for _ in range(MANY):
        base.update(Language.make(territory='CA', private='x-' + fresh()))
    del base
    assert live_languages() <= LIMIT


def test_s2_maximize_levels_off():
    for i in range(MANY):
        v = fresh()
        if i % 2:
            Language.get('en-' + v).maximize()
        else:
            Language.make(language='de', variants=[v]).maximize()
    assert live_languages() <= LIMIT


def test_s2_simplify_script_levels_off():
    for _ in range(MANY):
        Language.make(language='en', script='Latn', variants=[fresh()]).simplify_script()
    assert live_languages() <= LIMIT


def test_s2_broaden_levels_off():
    for _ in range(4000):
        Language.get('en-Latn-US-' + fresh()).broaden()
    assert live_languages() <= LIMIT


def test_s2_chained_derivations_levels_off():
    for tag in tags(3000):
        Language.get(tag, normalize=False).maximize().simplify_script().broaden()
    assert live_languages() <= LIMIT


# ---------------- S3 ----------------

def test_s3_spellings_with_both_normalize_settings_retain_little():
    Language.get('en-Latn-US-oxendict')
    Language.get('en-Latn-US-oxendict', normalize=False)

    def op(tag):
        Language.get(tag, normalize=True)
        Language.get(tag, normalize=False)

    retained = retained_by(op, spellings('en-latn-us-oxendict', 13000))
    assert retained <= RETAIN_LIMIT


def test_s3_spellings_through_helpers_retain_little():
    standardize_tag('zh-cmn-hans-cn')
    tag_is_valid('zh-cmn-hans-cn')
    state = {'i': 0}

    def op(tag):
        state['i'] += 1
        if state['i'] % 2:
            standardize_tag(tag)
        else:
            tag_is_valid(tag)

    retained = retained_by(op, spellings('zh-cmn-hans-cn', 25000))
    assert retained <= RETAIN_LIMIT


# ---------------- S4 ----------------

def test_s4_get_twice_returns_same_object_late_in_process():
    flood()
    for i, tag in enumerate(tags(3000)):
        norm = i % 3 != 0
        first = Language.get(tag, normalize=norm)
        second = Language.get(tag, normalize=norm)
        assert second is first


def test_s4_make_twice_returns_same_object_late_in_process():
    flood()
    for i in range(3000):
        v = fresh()

        def kwargs():
            return dict(
                language='en',
                script='Latn' if i % 2 else None,
                territory='GB' if i % 3 else None,
                variants=[v],
                extensions=['a-' + v] if i % 4 == 0 else None,
                private='x-' + v if i % 5 == 0 else None,
            )

        first = Language.make(**kwargs())
        second = Language.make(**kwargs())
        assert second is first


def test_s4_identity_holds_between_floods():
    known = ['sh-QU', 'zh-min', 'sgn-US', 'en-gb-oed', 'iw', 'und', 'en-US', 'zh-cmn-hans-cn']
    for round_number in range(16):
        flood(400)
        for tag in known:
            for norm in (True, False):
                first = Language.get(tag, normalize=norm)
                second = Language.get(tag, normalize=norm)
                assert second is first
        new_tag = 'es-MX-' + fresh()
        first = Language.get(new_tag)
        assert Language.get(new_tag) is first
        first = Language.make()
        assert Language.make() is first
        v = fresh()
        first = Language.make(language='nl', variants=[v])
        assert Language.make(language='nl', variants=[v]) is first


def test_s4_get_of_language_object_twice_returns_same_object():
    flood()
    for _ in range(500):
        obj = Language.make(language='iw', territory='QU', variants=[fresh()])
        first = Language.get(obj)
        assert Language.get(obj) is first
        first = Language.get(obj, normalize=False)
        assert Language.get(obj, normalize=False) is first


# ---------------- S5 ----------------

OUTCOME_SRC = '''
from langcodes import Language, standardize_tag, tag_is_valid
from langcodes.tag_parser import LanguageTagError

def _outcome(fn):
    try:
        return ["ok", fn()]
    except LanguageTagError:
        return ["LanguageTagError", None]
    except Exception as e:
        return ["other:" + type(e).__name__, None]

def outcomes(tags, reverse=False):
    result = {}
    for tag in tags:
        steps = [
            ("true", lambda: repr(Language.get(tag, normalize=True))),
            ("str_true", lambda: str(Language.get(tag, normalize=True))),
            ("false", lambda: repr(Language.get(tag, normalize=False))),
            ("str_false", lambda: str(Language.get(tag, normalize=False))),
            ("standard", lambda: standardize_tag(tag)),
            ("valid", lambda: tag_is_valid(tag)),
        ]
        if reverse:
            steps.reverse()
        entry = {}
        for name, fn in steps:
            entry[name] = _outcome(fn)
        result[tag] = entry
    return result
'''

CHECK_TAGS = [
    'en-US', 'EN_us', 'en-uk', 'sgn-US', 'SGN-us', 'en-gb-oed', 'EN-GB-OED',
    'en_GB_oed', 'zh-min', 'zh-min-nan', 'sh-QU', 'sh', 'iw', 'in', 'mo', 'und',
    'root', 'und-ibe', 'zh-cmn-hans-cn', 'ZH-CMN-HANS-CN', 'spa-latn-mx',
    'spa-mx-latn', 'SPA-MX-LATN', 'ja-latn-hepburn', 'nn-Latn-NO-x-thingy',
    'zh-Hant', 'zh-HK', 'i-klingon', 'en-a-bbb-x-a-ccc', 'C.UTF-8', '',
]


def _fresh_process_outcomes():
    code = OUTCOME_SRC + '\nimport json, sys\nprint(json.dumps(outcomes(json.loads(sys.argv[1]))))\n'
    env = dict(os.environ)
    env['PYTHONPATH'] = os.pathsep.join(p for p in sys.path if p)
    proc = subprocess.run(
        [sys.executable, '-c', code, json.dumps(CHECK_TAGS)],
        capture_output=True, text=True, timeout=120, env=env,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


def test_s5_results_match_fresh_process():
    expected = _fresh_process_outcomes()
    assert expected['spa-mx-latn']['true'][0] == 'LanguageTagError'
    assert expected['spa-mx-latn']['false'][0] == 'LanguageTagError'
    ns = {}
    exec(OUTCOME_SRC, ns)
    flood()
    got = json.loads(json.dumps(ns['outcomes'](CHECK_TAGS, reverse=True)))
    assert got == expected
    flood()
    got = json.loads(json.dumps(ns['outcomes'](list(reversed(CHECK_TAGS)), reverse=False)))
    assert got == expected


def test_s5_normalize_flags_give_their_own_answers():
    cases = [
        ('sgn-US', 'ase', 'sgn-US'),
        ('en-gb-oed', 'en-GB-oxendict', 'en-gb-oed'),
        ('iw', 'he', 'iw'),
        ('in', 'id', 'in'),
    ]
    flood()
    for tag, normalized, raw in cases:
        assert str(Language.get(tag, normalize=False)) == raw
        assert str(Language.get(tag, normalize=True)) == normalized
        assert str(Language.get(tag, normalize=False)) == raw
    flood()
    for tag, normalized, raw in cases:
        assert str(Language.get(tag)) == normalized
        assert str(Language.get(tag, normalize=False)) == raw
        assert str(Language.get(tag)) == normalized


def test_s5_new_tags_late_parse_like_early_ones():
    def check():
        v = fresh()
        tag = 'iw-QU-' + v
        assert str(Language.get(tag, normalize=False)) == 'iw-QU-' + v
        assert str(Language.get(tag)) == 'he-EU-' + v
        assert str(Language.get(tag, normalize=False)) == 'iw-QU-' + v
        assert str(Language.get('en-' + v).maximize()) == 'en-Latn-US-' + v

    check()
    flood()
    check()
    flood()
    check()


def test_s5_malformed_tags_still_raise():
    flood()
    for _ in range(3):
        assert standardize_tag('spa-latn-mx') == 'es-MX'
        with pytest.raises(LanguageTagError):
            Language.get('spa-mx-latn')
        with pytest.raises(LanguageTagError):
            Language.get('spa-mx-latn', normalize=False)
        with pytest.raises(LanguageTagError):
            standardize_tag('spa-mx-latn')
        assert tag_is_valid('spa-mx-latn') is False
        assert tag_is_valid('spa-Latn-MX') is True
        flood(1000)


# ---------------- S6 ----------------

def _snapshot(obj):
    return (
        repr(obj), str(obj), obj.to_tag(), obj.to_dict(), obj.language, obj.script,
        obj.territory, tuple(obj.extlangs or ()), tuple(obj.variants or ()),
        tuple(obj.extensions or ()), obj.private,
    )


def test_s6_many_held_parsed_objects_keep_values():
    held = [Language.get(tag, normalize=(i % 2 == 0)) for i, tag in enumerate(tags(MANY))]
    before = [_snapshot(obj) for obj in held]
    flood()
    flood()
    after = [_snapshot(obj) for obj in held]
    assert after == before


def test_s6_held_objects_keep_working():
    held = []
    for i in range(MANY):
        v = fresh()
        if i % 2:
            held.append(Language.make(language='en', script='Latn', variants=[v]))
        else:
            held.append(Language.get('zh-Hant-' + v))
    sample = held[::50]
    before_values = [_snapshot(obj) for obj in held]
    before_methods = [
        (
            str(obj.maximize()),
            str(obj.simplify_script()),
            [str(x) for x in obj.broaden()],
            str(obj.update(Language.make(territory='GB'))),
            standardize_tag(obj),
        )
        for obj in sample
    ]
    derived = [obj.maximize() for obj in sample]
    derived_before = [_snapshot(obj) for obj in derived]
    flood()
    flood()
    assert [_snapshot(obj) for obj in held] == before_values
    assert [_snapshot(obj) for obj in derived] == derived_before
    after_methods = [
        (
            str(obj.maximize()),
            str(obj.simplify_script()),
            [str(x) for x in obj.broaden()],
            str(obj.update(Language.make(territory='GB'))),
            standardize_tag(obj),
        )
        for obj in sample
    ]
    assert after_methods == before_methods
