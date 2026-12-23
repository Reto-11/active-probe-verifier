from dataclasses import field, make_dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import List, Optional, Union

import pytest

from snakemake_interface_common.exceptions import (
    InvalidPluginException,
    WorkflowError,
)
from snakemake_interface_common.plugin_registry.plugin import PluginBase, SettingsBase


def read(annotation, value, default=None, **metadata):
    """Pass value through get_settings for a field with the given annotation."""
    settings_type = make_dataclass(
        "Settings",
        [
            (
                "vals",
                annotation,
                field(default=default, metadata={"help": "vals", **metadata}),
            )
        ],
        bases=(SettingsBase,),
    )

    class Plugin(PluginBase):
        @property
        def name(self):
            return "test"

        @property
        def cli_prefix(self):
            return "test"

        @property
        def settings_cls(self):
            return settings_type

    return Plugin().get_settings(SimpleNamespace(test_vals=value)).vals


def check(result, expected):
    assert isinstance(result, list)
    assert result == expected
    assert [type(x) for x in result] == [type(x) for x in expected]


CONVERSIONS = [
    (int, ["3", "1", "3"], [3, 1, 3]),
    (int, [7, 8], [7, 8]),
    (int, ["5"], [5]),
    (float, ["1.5", "2"], [1.5, 2.0]),
    (str, ["/a:/a", "/b:/b"], ["/a:/a", "/b:/b"]),
    (str, ["abc"], ["abc"]),
    (Path, ["/x/a", "b"], [Path("/x/a"), Path("b")]),
]


@pytest.mark.parametrize("item_type, value, expected", CONVERSIONS)
def test_s1_typing_list(item_type, value, expected):
    check(read(List[item_type], value, nargs="+"), expected)


@pytest.mark.parametrize("item_type, value, expected", CONVERSIONS)
def test_s1_builtin_list(item_type, value, expected):
    check(read(list[item_type], value, nargs="+"), expected)


@pytest.mark.parametrize("annotation", [List[int], list[int], List[str], List[Path]])
def test_s1_empty_list(annotation):
    check(read(annotation, [], default=None, nargs="*"), [])


@pytest.mark.parametrize(
    "annotation, value, expected",
    [
        (Optional[List[int]], ["1", "2"], [1, 2]),
        (Optional[list[int]], ["1", "2"], [1, 2]),
        (Optional[List[str]], ["a"], ["a"]),
        (Optional[list[float]], ["0.5"], [0.5]),
        (Optional[List[Path]], ["/a"], [Path("/a")]),
        (Optional[List[int]], [], []),
    ],
)
def test_s2_optional_list(annotation, value, expected):
    check(read(annotation, value, nargs="+"), expected)


@pytest.mark.parametrize("annotation", [List[int], Optional[List[int]]])
def test_s2_none_keeps_default(annotation):
    marker = (1, 2)
    assert read(annotation, None, default=marker, nargs="+") is marker
    assert read(annotation, None, default=None, nargs="+") is None


@pytest.mark.parametrize(
    "annotation",
    [List[Path], list[Path], Optional[List[Path]], Optional[list[Path]]],
)
@pytest.mark.parametrize("incoming", [str, Path])
def test_s3_path_items_expanded(annotation, incoming, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("LABEL_TEST_DIR", "sub")
    value = [incoming("/plain"), incoming("~/a"), incoming("/x/$LABEL_TEST_DIR/b")]
    check(
        read(annotation, value, nargs="+"),
        [Path("/plain"), tmp_path / "a", Path("/x/sub/b")],
    )


def test_s3_str_items_not_expanded(monkeypatch):
    monkeypatch.setenv("LABEL_TEST_DIR", "sub")
    value = ["~/a", "$LABEL_TEST_DIR/b"]
    check(read(List[str], value, nargs="+"), ["~/a", "$LABEL_TEST_DIR/b"])


@pytest.mark.parametrize(
    "annotation, item_type, value, expected",
    [
        (List[int], int, ["1", "2"], [1, 2]),
        (Optional[List[int]], int, ["1"], [1]),
        (List[str], str, ["a", "b"], ["a", "b"]),
        (List[str], int, ["4", "5"], [4, 5]),
        (list, float, ["1.5"], [1.5]),
        (List[int], int, [], []),
    ],
)
def test_s4_metadata_type_applies_to_items(annotation, item_type, value, expected):
    check(read(annotation, value, nargs="+", type=item_type), expected)


def test_s4_metadata_path_type_expanded(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    check(read(List[Path], ["~/a"], nargs="+", type=Path), [tmp_path / "a"])


@pytest.mark.parametrize(
    "annotation", [List[int], list[int], Optional[List[int]], Optional[list[int]]]
)
@pytest.mark.parametrize("value", [["x", "1"], ["1", "x"], ["x"]])
def test_s5_invalid_item(annotation, value):
    with pytest.raises(WorkflowError):
        read(annotation, value, nargs="+")


def test_s5_invalid_item_metadata_type():
    with pytest.raises(WorkflowError):
        read(List[int], ["1", "x"], nargs="+", type=int)


@pytest.mark.parametrize(
    "annotation, value, metadata, expected",
    [
        (int, "5", {}, 5),
        (Optional[int], "5", {}, 5),
        (float, "1.5", {}, 1.5),
        (str, "abc", {}, "abc"),
        (Optional[str], "abc", {}, "abc"),
        (str, "5", {"type": int}, 5),
    ],
)
def test_s6_single_values(annotation, value, metadata, expected):
    result = read(annotation, value, **metadata)
    assert result == expected
    assert type(result) is type(expected)


@pytest.mark.parametrize("annotation", [Path, Optional[Path]])
def test_s6_single_path_expanded(annotation, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("LABEL_TEST_DIR", "sub")
    assert read(annotation, "~/$LABEL_TEST_DIR") == tmp_path / "sub"


def test_s6_single_invalid_value():
    with pytest.raises(WorkflowError):
        read(int, "x")


def test_s6_bare_list_items_untouched():
    check(read(list, ["1", 2, "~/a"]), ["1", 2, "~/a"])


def test_s6_parse_func_gets_whole_value():
    calls = []

    def parse(value):
        calls.append(value)
        return {"parsed": list(value)}

    result = read(
        List[int], ["1", "2"], nargs="+", parse_func=parse, unparse_func=str
    )
    assert calls == [["1", "2"]]
    assert result == {"parsed": ["1", "2"]}


def test_s6_union_rejected():
    with pytest.raises(InvalidPluginException):
        read(Union[int, str], "1")
