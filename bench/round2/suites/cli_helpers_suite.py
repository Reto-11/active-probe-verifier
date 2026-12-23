import itertools
from collections import namedtuple

import pytest

from cli_helpers.tabular_output import TabularOutputFormatter, format_output

FORMATS = list(TabularOutputFormatter().supported_formats)

HEADERS = ["i", "s", "f"]
BASE = [(1, "x", 1.5), (2, None, 2.5), (3, "z", None)]


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def render(data, headers, fmt, **kwargs):
    out = format_output(data, headers, fmt, **kwargs)
    if isinstance(out, str):
        return out
    return "\n".join(out)


def recorder(store):
    """A preprocessor that makes two independent passes over every row."""

    def pre(data, headers, column_types=None, **kwargs):
        rows = list(data)
        store["rows"] = rows
        store["types"] = column_types
        store["pass1"] = [list(r) for r in rows]
        store["pass2"] = [list(r) for r in rows]
        return rows, headers

    return pre


class CountingIter(object):
    """A custom iterator class (not a generator, not a builtin)."""

    def __init__(self, values):
        self._it = iter(values)

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._it)

    next = __next__


FACTORIES = {
    "map": lambda t: map(lambda x: x, t),
    "generator": lambda t: (x for x in t),
    "iter_list": lambda t: iter(list(t)),
    "iter_tuple": lambda t: iter(tuple(t)),
    "chain": lambda t: itertools.chain(t),
    "reversed": lambda t: reversed(list(reversed(list(t)))),
    "filter": lambda t: filter(lambda x: True, t),
    "islice": lambda t: itertools.islice(t, len(t)),
    "custom": lambda t: CountingIter(t),
}
FACTORY_NAMES = sorted(FACTORIES)


def iter_data(rows, factory):
    return (FACTORIES[factory](r) for r in rows)


def list_data(rows):
    return [list(r) for r in rows]


def compare_all_formats(rows, headers, factory, **kwargs):
    bad = []
    for fmt in FORMATS:
        expected = render(list_data(rows), headers, fmt, **kwargs)
        got = render(iter_data(rows, factory), headers, fmt, **kwargs)
        if expected != got:
            bad.append(fmt)
    assert not bad, "formats differing from list-based output: %s" % bad


# --------------------------------------------------------------------------
# the reported case
# --------------------------------------------------------------------------
def test_reported_case_function():
    rows = (map(str, row) for row in [(1, 2), (3, 4)])
    out = render(rows, ["a", "b"], "csv")
    assert out.splitlines() == ["a,b", "1,2", "3,4"]


def test_reported_case_formatter_class_default_format():
    rows = (map(str, row) for row in [(1, 2), (3, 4)])
    fmt = TabularOutputFormatter(format_name="csv")
    out = fmt.format_output(rows, ["a", "b"])
    if not isinstance(out, str):
        out = "\n".join(out)
    assert out.splitlines() == ["a,b", "1,2", "3,4"]


def test_reported_case_formatter_class_explicit_format_and_types():
    rows = (map(str, row) for row in [(1, 2), (3, 4)])
    out = TabularOutputFormatter().format_output(
        rows, ["a", "b"], "csv", column_types=[str, str]
    )
    if not isinstance(out, str):
        out = "\n".join(out)
    assert out.splitlines() == ["a,b", "1,2", "3,4"]


@pytest.mark.parametrize("factory", FACTORY_NAMES)
def test_csv_values_present_for_each_iterator_kind(factory):
    rows = [("1", "2"), ("3", "4")]
    out = render(iter_data(rows, factory), ["a", "b"], "csv")
    assert out.splitlines() == ["a,b", "1,2", "3,4"]


@pytest.mark.parametrize("factory", FACTORY_NAMES)
def test_every_format_matches_list_rows(factory):
    compare_all_formats(BASE, HEADERS, factory)


@pytest.mark.parametrize("factory", ["map", "generator", "custom"])
def test_every_format_matches_list_rows_with_column_types_given(factory):
    compare_all_formats(BASE, HEADERS, factory, column_types=[int, str, float])


def test_every_format_matches_with_formatter_class():
    f = TabularOutputFormatter()
    bad = []
    for fmt in FORMATS:
        exp = f.format_output(list_data(BASE), HEADERS, fmt)
        got = f.format_output(iter_data(BASE, "generator"), HEADERS, fmt)
        if not isinstance(exp, str):
            exp = "\n".join(exp)
        if not isinstance(got, str):
            got = "\n".join(got)
        if exp != got:
            bad.append(fmt)
    assert not bad


def test_missing_value_kwarg_with_iterator_rows():
    rows = [(1, None), (2, "q")]
    exp = render(list_data(rows), ["a", "b"], "csv", missing_value="NULL")
    got = render(iter_data(rows, "map"), ["a", "b"], "csv", missing_value="NULL")
    assert exp == got
    assert "NULL" in got


# --------------------------------------------------------------------------
# rows that cannot be read after the next row is requested
# --------------------------------------------------------------------------
def test_groupby_groups_csv():
    rows = (g for _, g in itertools.groupby("aabbcc"))
    out = render(rows, ["x", "y"], "csv")
    assert out.splitlines() == ["x,y", "a,a", "b,b", "c,c"]


@pytest.mark.parametrize("with_types", [False, True])
def test_groupby_groups_seen_fully_by_preprocessor(with_types):
    store = {}
    rows = (g for _, g in itertools.groupby([1, 1, 2, 2, 3, 3]))
    kwargs = {"column_types": [int, int]} if with_types else {}
    render(rows, ["x", "y"], "csv", preprocessors=(recorder(store),), **kwargs)
    assert store["pass1"] == [[1, 1], [2, 2], [3, 3]]
    assert store["pass2"] == [[1, 1], [2, 2], [3, 3]]


def test_groupby_groups_every_format():
    bad = []
    for fmt in FORMATS:
        exp = render([[1, 1], [2, 2], [3, 3]], ["x", "y"], fmt)
        got = render(
            (g for _, g in itertools.groupby([1, 1, 2, 2, 3, 3])), ["x", "y"], fmt
        )
        if exp != got:
            bad.append(fmt)
    assert not bad


@pytest.mark.parametrize("with_types", [False, True])
def test_rows_invalidated_when_next_row_requested(with_types):
    def lazy_rows(n):
        for i in range(n):
            g = (v for v in (i, i * 10))
            yield g
            g.close()

    kwargs = {"column_types": [int, int]} if with_types else {}
    out = render(lazy_rows(3), ["a", "b"], "csv", **kwargs)
    assert out.splitlines() == ["a,b", "0,0", "1,10", "2,20"]


@pytest.mark.parametrize("with_types", [False, True])
def test_rows_reading_shared_buffer_are_snapshotted_in_time(with_types):
    def rows():
        buf = [0, 0]
        for i in range(3):
            buf[:] = [i, i * 2]
            yield iter(buf)

    kwargs = {"column_types": [int, int]} if with_types else {}
    out = render(rows(), ["a", "b"], "csv", **kwargs)
    assert out.splitlines() == ["a,b", "0,0", "1,2", "2,4"]


# --------------------------------------------------------------------------
# preprocessors see re-iterable rows
# --------------------------------------------------------------------------
@pytest.mark.parametrize("with_types", [False, True])
@pytest.mark.parametrize("factory", ["map", "generator", "custom"])
def test_preprocessor_can_iterate_rows_repeatedly(factory, with_types):
    store = {}
    kwargs = {"column_types": [int, str, float]} if with_types else {}
    render(
        iter_data(BASE, factory),
        HEADERS,
        "csv",
        preprocessors=(recorder(store),),
        **kwargs
    )
    expected = list_data(BASE)
    assert store["pass1"] == expected
    assert store["pass2"] == expected


@pytest.mark.parametrize("with_types", [False, True])
def test_row_is_not_its_own_iterator(with_types):
    seen = {}

    def pre(data, headers, column_types=None, **kwargs):
        rows = list(data)
        seen["ok"] = [iter(r) is not r for r in rows]
        seen["len"] = [len(list(r)) for r in rows]
        return rows, headers

    kwargs = {"column_types": [int, str, float]} if with_types else {}
    render(iter_data(BASE, "generator"), HEADERS, "csv", preprocessors=(pre,), **kwargs)
    assert seen["ok"] == [True] * 3
    assert seen["len"] == [3, 3, 3]


@pytest.mark.parametrize("with_types", [False, True])
def test_chained_user_preprocessors_both_see_full_rows(with_types):
    s1, s2 = {}, {}
    kwargs = {"column_types": [int, str, float]} if with_types else {}
    render(
        iter_data(BASE, "map"),
        HEADERS,
        "csv",
        preprocessors=(recorder(s1), recorder(s2)),
        **kwargs
    )
    assert s1["pass2"] == list_data(BASE)
    assert s2["pass2"] == list_data(BASE)


@pytest.mark.parametrize("with_types", [False, True])
def test_transforming_preprocessor_with_two_passes(with_types):
    def pre(data, headers, column_types=None, **kwargs):
        rows = list(data)
        widths = [sum(1 for _ in r) for r in rows]
        out = [[str(v) + "!" for v in r] for r in rows]
        assert widths == [len(o) for o in out]
        return out, headers

    kwargs = {"column_types": [str, str]} if with_types else {}
    rows = [("a", "b"), ("c", "d")]
    got = render(iter_data(rows, "generator"), ["x", "y"], "csv", preprocessors=(pre,), **kwargs)
    assert got.splitlines() == ["x,y", "a!,b!", "c!,d!"]


# --------------------------------------------------------------------------
# column types
# --------------------------------------------------------------------------
def test_column_types_for_iterator_rows_explicit():
    store = {}
    render(iter_data(BASE, "map"), HEADERS, "csv", preprocessors=(recorder(store),))
    assert list(store["types"]) == [int, str, float]


@pytest.mark.parametrize(
    "rows",
    [
        [(1, 2), (3, 4)],
        [(1, "a"), (2.5, "b")],
        [(None, 1), (None, 2)],
        [(1, None), (2, "s"), (3, None)],
        [(1.5, 2), (2, 3)],
    ],
)
@pytest.mark.parametrize("factory", ["generator", "map"])
def test_column_types_match_list_equivalent(rows, factory):
    s_list, s_iter = {}, {}
    render(list_data(rows), ["a", "b"], "csv", preprocessors=(recorder(s_list),))
    render(iter_data(rows, factory), ["a", "b"], "csv", preprocessors=(recorder(s_iter),))
    assert list(s_iter["types"]) == list(s_list["types"])


def test_ragged_iterator_rows_column_types_and_output():
    rows = [[1, 2, 3], [4], [5, 6]]
    s_list, s_iter = {}, {}
    exp = render(list_data(rows), ["a", "b", "c"], "csv", preprocessors=(recorder(s_list),))
    got = render(iter_data(rows, "generator"), ["a", "b", "c"], "csv", preprocessors=(recorder(s_iter),))
    assert exp == got
    assert list(s_iter["types"]) == list(s_list["types"])
    assert s_iter["pass2"] == rows


def test_given_column_types_are_used_as_given():
    store = {}
    given = [str, str, str]
    render(
        iter_data(BASE, "generator"),
        HEADERS,
        "csv",
        preprocessors=(recorder(store),),
        column_types=given,
    )
    assert list(store["types"]) == [str, str, str]


def test_given_column_types_change_output_same_as_lists():
    types = [str, str, str]
    exp = render(list_data(BASE), HEADERS, "simple", column_types=types)
    got = render(iter_data(BASE, "map"), HEADERS, "simple", column_types=types)
    assert exp == got


# --------------------------------------------------------------------------
# mixed rows, identity, no mutation
# --------------------------------------------------------------------------
@pytest.mark.parametrize("with_types", [False, True])
def test_mixed_iterator_and_ordinary_rows(with_types):
    P = namedtuple("P", "a b")
    tup = (3, 4)
    lst = [5, 6]
    nt = P(7, 8)

    def make():
        return [iter([1, 2]), tup, (v for v in (9, 10)), nt, lst, map(int, "11")]

    store = {}
    kwargs = {"column_types": [int, int]} if False else {}
    if with_types:
        kwargs = {"column_types": [int, int]}
    data = [iter([1, 2]), tup, (v for v in (9, 10)), nt, lst]
    originals = list(data)
    out = render(
        iter(data), ["a", "b"], "csv", preprocessors=(recorder(store),), **kwargs
    )
    rows = store["rows"]
    assert rows[1] is tup
    assert rows[3] is nt
    assert rows[4] is lst
    assert store["pass1"] == [[1, 2], [3, 4], [9, 10], [7, 8], [5, 6]]
    assert store["pass2"] == store["pass1"]
    assert out.splitlines() == ["a,b", "1,2", "3,4", "9,10", "7,8", "5,6"]
    assert originals[1] is tup


@pytest.mark.parametrize("with_types", [False, True])
def test_mixed_rows_every_format_match_lists(with_types):
    kwargs = {"column_types": [int, int]} if with_types else {}
    bad = []
    for fmt in FORMATS:
        exp = render([[1, 2], (3, 4), [5, 6]], ["a", "b"], fmt, **kwargs)
        got = render([iter([1, 2]), (3, 4), (x for x in (5, 6))], ["a", "b"], fmt, **kwargs)
        if exp != got:
            bad.append(fmt)
    assert not bad


@pytest.mark.parametrize("with_types", [False, True])
@pytest.mark.parametrize("container", ["list", "tuple", "generator"])
def test_non_iterator_rows_passed_as_same_objects(container, with_types):
    P = namedtuple("P", "a b")
    rows = [P(1, 2), (3, 4), [5, 6], P(7, 8)]
    data = {
        "list": list(rows),
        "tuple": tuple(rows),
        "generator": (r for r in rows),
    }[container]
    store = {}
    kwargs = {"column_types": [int, int]} if with_types else {}
    render(data, ["a", "b"], "csv", preprocessors=(recorder(store),), **kwargs)
    assert len(store["rows"]) == len(rows)
    for got, orig in zip(store["rows"], rows):
        assert got is orig
    assert type(store["rows"][0]) is P


@pytest.mark.parametrize("with_types", [False, True])
def test_input_list_is_not_modified(with_types):
    a = map(str, (1, 2))
    b = (3, 4)
    c = (str(v) for v in (5, 6))
    d = [7, 8]
    data = [a, b, c, d]
    before = list(data)
    kwargs = {"column_types": [str, str]} if with_types else {}
    render(data, ["x", "y"], "csv", **kwargs)
    assert len(data) == 4
    assert all(x is y for x, y in zip(data, before))


@pytest.mark.parametrize("with_types", [False, True])
def test_input_list_of_ordinary_rows_unchanged_and_repeatable(with_types):
    data = [(1, "a"), (2, "b")]
    snapshot = list(data)
    kwargs = {"column_types": [int, str]} if with_types else {}
    first = render(data, ["n", "s"], "csv", **kwargs)
    second = render(data, ["n", "s"], "csv", **kwargs)
    assert first == second
    assert data == snapshot
    assert all(x is y for x, y in zip(data, snapshot))
    assert first.splitlines() == ["n,s", "1,a", "2,b"]


def test_documented_enumerate_example_still_works():
    data = enumerate(("87", "80", "79"), 1)
    out = TabularOutputFormatter(format_name="simple").format_output(
        data, ("day", "temperature")
    )
    lines = [ln.rstrip() for ln in out.splitlines()]
    assert lines[0].split() == ["day", "temperature"]
    assert [ln.split() for ln in lines[2:]] == [["1", "87"], ["2", "80"], ["3", "79"]]


# --------------------------------------------------------------------------
# edge and larger inputs
# --------------------------------------------------------------------------
def test_empty_data():
    exp = render([], ["a", "b"], "csv")
    got = render(iter([]), ["a", "b"], "csv")
    assert exp == got
    assert got.splitlines()[0] == "a,b"


def test_empty_iterator_row_among_rows():
    rows = [[1, 2], [], [3, 4]]
    exp = render(list_data(rows), ["a", "b"], "csv")
    got = render((iter(r) for r in rows), ["a", "b"], "csv")
    assert exp == got


def test_single_row_single_column():
    out = render([iter(["v"])], ["h"], "csv")
    assert out.splitlines() == ["h", "v"]


def test_large_data_matches_lists():
    rows = [(i, "s%d" % i, i / 2.0, None if i % 7 == 0 else i * 3) for i in range(3000)]
    headers = ["a", "b", "c", "d"]
    for fmt in ("csv", "simple", "ascii"):
        exp = render(list_data(rows), headers, fmt)
        got = render((map(lambda x: x, r) for r in rows), headers, fmt)
        assert exp == got


def test_large_data_with_groupby_and_preprocessor():
    values = sorted(i // 3 for i in range(3000))
    store = {}
    rows = (g for _, g in itertools.groupby(values))
    out = render(rows, ["a", "b", "c"], "csv", preprocessors=(recorder(store),))
    assert len(store["pass2"]) == 1000
    assert all(len(r) == 3 for r in store["pass2"])
    assert store["pass2"][10] == [10, 10, 10]
    assert len(out.splitlines()) == 1001


def test_unicode_and_special_characters_in_iterator_rows():
    rows = [("é", "a,b"), ("ü", 'q"r')]
    for fmt in ("csv", "tsv", "simple"):
        exp = render(list_data(rows), ["x", "y"], fmt)
        got = render(iter_data(rows, "generator"), ["x", "y"], fmt)
        assert exp == got
