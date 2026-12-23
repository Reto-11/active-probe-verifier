import os
import typing
from dataclasses import field, make_dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import List, Optional, Union

import pytest

from snakemake_interface_common.exceptions import (
    InvalidPluginException,
    WorkflowError,
)
from snakemake_interface_common.plugin_registry.plugin import (
    PluginBase,
    SettingsBase,
)


def make_plugin(annotation, metadata=None, default=None, default_factory=None):
    md = {"help": "h"}
    if metadata:
        md.update(metadata)
    if default_factory is not None:
        f = field(default_factory=default_factory, metadata=md)
    else:
        f = field(default=default, metadata=md)
    settings_cls = make_dataclass(
        "DynSettings", [("vals", annotation, f)], bases=(SettingsBase,)
    )

    class DynPlugin(PluginBase):
        @property
        def name(self):
            return "test"

        @property
        def cli_prefix(self):
            return "test"

        @property
        def settings_cls(self):
            return settings_cls

    return DynPlugin()


def get(annotation, value, metadata=None, default=None, default_factory=None):
    plugin = make_plugin(annotation, metadata, default, default_factory)
    return plugin.get_settings(SimpleNamespace(test_vals=value)).vals


NARGS = {"nargs": "+"}


# ---------- reported case ----------

def test_typing_List_int_converted():
    assert get(List[int], ["80", "443"], NARGS, default_factory=list) == [80, 443]


def test_builtin_list_int_converted():
    assert get(list[int], ["80", "443"], NARGS, default_factory=list) == [80, 443]


def test_result_is_list_of_ints():
    res = get(List[int], ["1", "2", "3"], NARGS, default_factory=list)
    assert isinstance(res, list)
    assert all(type(x) is int for x in res)


def test_order_preserved():
    vals = ["5", "3", "9", "1", "3"]
    assert get(List[int], vals, NARGS, default_factory=list) == [5, 3, 9, 1, 3]


@pytest.mark.parametrize("ann", [Optional[List[int]], Optional[list[int]]])
def test_optional_list_int(ann):
    assert get(ann, ["7", "8"], NARGS) == [7, 8]


@pytest.mark.parametrize("ann", [List[int], list[int]])
def test_single_item(ann):
    assert get(ann, ["42"], NARGS, default_factory=list) == [42]


@pytest.mark.parametrize(
    "ann",
    [List[int], list[int], Optional[List[int]], Optional[list[int]]],
)
def test_empty_list_stays_empty(ann):
    res = get(ann, [], NARGS, default_factory=list)
    assert res == []
    assert isinstance(res, list)


# ---------- item types ----------

@pytest.mark.parametrize("ann", [List[str], list[str], Optional[List[str]]])
def test_str_items_untouched(ann):
    vals = ["1", "a:b", "", " x "]
    assert get(ann, vals, NARGS) == vals


def test_str_items_not_converted_numeric_looking():
    res = get(List[str], ["001", "2"], NARGS, default_factory=list)
    assert res == ["001", "2"]
    assert all(type(x) is str for x in res)


@pytest.mark.parametrize("ann", [List[float], list[float], Optional[List[float]]])
def test_float_items(ann):
    res = get(ann, ["1.5", "2", "-3e2"], NARGS)
    assert res == [1.5, 2.0, -300.0]
    assert all(type(x) is float for x in res)


@pytest.mark.parametrize("ann", [List[Path], list[Path], Optional[List[Path]]])
def test_path_items(ann):
    res = get(ann, ["/a/b", "rel/c"], NARGS)
    assert res == [Path("/a/b"), Path("rel/c")]
    assert all(isinstance(x, Path) for x in res)


def test_path_items_expand_user(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    res = get(List[Path], ["~/x", "~/y/z"], NARGS, default_factory=list)
    assert res == [tmp_path / "x", tmp_path / "y" / "z"]


def test_path_items_expand_env(monkeypatch):
    monkeypatch.setenv("SIF_TEST_DIR", "/some/where")
    res = get(List[Path], ["$SIF_TEST_DIR/a", "plain"], NARGS, default_factory=list)
    assert res == [Path("/some/where/a"), Path("plain")]


@pytest.mark.parametrize(
    "item_type,items",
    [
        (int, ["1", "-2", "30"]),
        (float, ["1.5", "2"]),
        (str, ["a", "12"]),
        (Path, ["~/q", "$HOME/r", "s"]),
    ],
)
def test_items_match_single_valued_treatment(item_type, items):
    listed = get(List[item_type], items, NARGS, default_factory=list)
    singles = [get(item_type, i) for i in items]
    assert listed == singles
    assert [type(x) for x in listed] == [type(x) for x in singles]


def test_mixed_nonstring_input_items_int():
    assert get(List[int], ["1", 2, 3.0], NARGS, default_factory=list) == [1, 2, 3]


# ---------- larger inputs ----------

def test_large_list():
    n = 5000
    vals = [str(i) for i in range(n)]
    res = get(List[int], vals, NARGS, default_factory=list)
    assert res == list(range(n))


def test_large_str_list_identity_of_content():
    vals = [f"item{i}" for i in range(3000)]
    assert get(List[str], vals, NARGS, default_factory=list) == vals


def test_duplicates_kept():
    assert get(List[int], ["1", "1", "1"], NARGS, default_factory=list) == [1, 1, 1]


def test_negative_and_zero_ints():
    assert get(List[int], ["0", "-1", "+5"], NARGS, default_factory=list) == [0, -1, 5]


# ---------- errors ----------

@pytest.mark.parametrize("ann", [List[int], list[int], Optional[List[int]]])
def test_bad_int_item_raises_workflow_error(ann):
    with pytest.raises(WorkflowError):
        get(ann, ["1", "abc", "3"], NARGS)


def test_bad_first_and_last_item():
    with pytest.raises(WorkflowError):
        get(List[int], ["x", "1"], NARGS, default_factory=list)
    with pytest.raises(WorkflowError):
        get(List[int], ["1", "x"], NARGS, default_factory=list)


def test_bad_float_item_raises():
    with pytest.raises(WorkflowError):
        get(List[float], ["1.0", "nope"], NARGS, default_factory=list)


def test_single_bad_value_still_raises():
    with pytest.raises(WorkflowError):
        get(int, "abc")


# ---------- explicit metadata type ----------

def test_metadata_type_overrides_annotation_for_items():
    res = get(List[str], ["1", "2"], {"nargs": "+", "type": int}, default_factory=list)
    assert res == [1, 2]


def test_metadata_type_with_bare_list_annotation():
    res = get(list, ["1", "2"], {"nargs": "+", "type": int}, default_factory=list)
    assert res == [1, 2]


def test_metadata_type_float_overrides_int_annotation():
    res = get(List[int], ["1.5", "2"], {"nargs": "+", "type": float}, default_factory=list)
    assert res == [1.5, 2.0]


def test_metadata_type_bad_item_raises():
    with pytest.raises(WorkflowError):
        get(List[str], ["1", "z"], {"nargs": "+", "type": int}, default_factory=list)


def test_metadata_type_path_items():
    res = get(List[str], ["a", "b/c"], {"nargs": "+", "type": Path}, default_factory=list)
    assert res == [Path("a"), Path("b/c")]


def test_metadata_type_single_valued_unchanged():
    assert get(str, "5", {"type": int}) == 5


# ---------- must stay unchanged ----------

def test_single_int():
    assert get(int, "12") == 12


def test_single_optional_int():
    assert get(Optional[int], "12") == 12


def test_single_str_untouched():
    assert get(str, "12") == "12"


def test_single_float_and_path():
    assert get(float, "2.5") == 2.5
    assert get(Path, "a/b") == Path("a/b")


def test_bare_list_items_untouched():
    vals = ["1", "2", "x"]
    assert get(list, vals, NARGS, default_factory=list) == vals


def test_bare_list_empty():
    assert get(list, [], NARGS, default_factory=list) == []


def test_none_leaves_default_factory():
    assert get(List[int], None, NARGS, default_factory=lambda: [9]) == [9]


def test_none_leaves_default_none():
    assert get(Optional[List[int]], None, NARGS) is None


def test_none_leaves_default_single():
    assert get(Optional[int], None, default=3) == 3


def test_input_list_not_mutated():
    vals = ["1", "2"]
    get(List[int], vals, NARGS, default_factory=list)
    assert vals == ["1", "2"]


def test_parse_func_called_once_with_whole_value():
    calls = []

    def parse(v):
        calls.append(v)
        return ("parsed", tuple(v))

    md = {"nargs": "+", "parse_func": parse, "unparse_func": lambda v: v}
    res = get(List[int], ["1", "2", "3"], md, default_factory=list)
    assert res == ("parsed", ("1", "2", "3"))
    assert calls == [["1", "2", "3"]]


def test_parse_func_single_value():
    calls = []

    def parse(v):
        calls.append(v)
        return v.upper()

    md = {"parse_func": parse, "unparse_func": lambda v: v}
    assert get(str, "abc", md) == "ABC"
    assert calls == ["abc"]


def test_parse_func_without_unparse_func_rejected():
    with pytest.raises(InvalidPluginException):
        get(List[int], ["1"], {"nargs": "+", "parse_func": lambda v: v},
            default_factory=list)


def test_union_of_real_types_rejected_single():
    with pytest.raises(InvalidPluginException):
        get(Union[int, str], "1")


def test_other_fields_in_same_settings_unaffected():
    from dataclasses import dataclass

    @dataclass
    class S(SettingsBase):
        a: List[int] = field(default_factory=list, metadata={"help": "a", "nargs": "+"})
        b: int = field(default=0, metadata={"help": "b"})
        c: str = field(default="d", metadata={"help": "c"})
        d: Optional[List[Path]] = field(default=None, metadata={"help": "d", "nargs": "+"})

    class P(PluginBase):
        @property
        def name(self):
            return "test"

        @property
        def cli_prefix(self):
            return "test"

        @property
        def settings_cls(self):
            return S

    s = P().get_settings(
        SimpleNamespace(test_a=["1", "2"], test_b="4", test_c=None, test_d=["x"])
    )
    assert s.a == [1, 2]
    assert s.b == 4
    assert s.c == "d"
    assert s.d == [Path("x")]
