import os
import pathlib

import pytest

import confuse


def make_view(value):
    return confuse.RootView([confuse.ConfigSource.of({"p": value})])["p"]


def layered(*values):
    """Build a view from sources in priority order (first = highest)."""
    sources = [confuse.ConfigSource.of({"p": v}) for v in values]
    return confuse.RootView(sources)["p"]


# ---------- reported case ----------

def test_empty_string_is_none():
    assert make_view("").as_optional_path() is None


def test_empty_string_not_path_instance():
    result = make_view("").as_optional_path()
    assert not isinstance(result, pathlib.Path)


def test_empty_string_not_cwd():
    result = make_view("").as_optional_path()
    assert result != pathlib.Path(".")
    assert result != pathlib.Path(os.getcwd())


def test_empty_string_repeated_calls():
    v = make_view("")
    assert v.as_optional_path() is None
    assert v.as_optional_path() is None


def test_empty_string_nested_view():
    root = confuse.RootView(
        [confuse.ConfigSource.of({"a": {"log_file": ""}})]
    )
    assert root["a"]["log_file"].as_optional_path() is None


def test_empty_string_from_yaml_like_config(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text('log_file: ""\n')
    config = confuse.Configuration("confuse_test_app", read=False)
    config.set_file(str(cfg))
    assert config["log_file"].as_optional_path() is None


# ---------- null / missing ----------

def test_none_value_is_none():
    assert make_view(None).as_optional_path() is None


def test_missing_key_is_none():
    root = confuse.RootView([confuse.ConfigSource.of({"other": 1})])
    assert root["p"].as_optional_path() is None


def test_missing_nested_is_none():
    root = confuse.RootView([confuse.ConfigSource.of({})])
    assert root["a"]["b"].as_optional_path() is None


# ---------- real paths ----------

def test_real_absolute_path():
    r = make_view("/tmp/x").as_optional_path()
    assert str(r) == "/tmp/x"


def test_real_path_returns_path_object():
    r = make_view("/tmp/x").as_optional_path()
    assert isinstance(r, pathlib.Path)


def test_relative_path_not_none():
    r = make_view("some/rel/path").as_optional_path()
    assert r is not None
    assert isinstance(r, pathlib.Path)
    assert r.name == "path"


def test_dot_path_not_none():
    r = make_view(".").as_optional_path()
    assert r is not None
    assert isinstance(r, pathlib.Path)


def test_dotdot_path_not_none():
    assert make_view("..").as_optional_path() is not None


def test_whitespace_string_not_none():
    r = make_view(" ").as_optional_path()
    assert r is not None


def test_tilde_expansion_same_as_as_path():
    v = make_view("~/foo")
    assert v.as_optional_path() == v.as_path()


def test_path_with_spaces():
    r = make_view("/tmp/a b/c").as_optional_path()
    assert str(r) == "/tmp/a b/c"


def test_unicode_path():
    r = make_view("/tmp/dïr/файл").as_optional_path()
    assert str(r) == "/tmp/dïr/файл"


def test_very_long_path():
    p = "/" + "/".join(["seg" * 10] * 100)
    r = make_view(p).as_optional_path()
    assert str(r) == p


def test_path_object_value():
    r = make_view(pathlib.Path("/tmp/y")).as_optional_path()
    assert r == pathlib.Path("/tmp/y")


def test_path_equals_as_path_for_real_value():
    v = make_view("/tmp/z")
    assert v.as_optional_path() == v.as_path()


# ---------- wrong types still raise ----------

@pytest.mark.parametrize("bad", [5, 0, 3.14, 0.0, True, False, [], ["a"], {"a": 1}, {}])
def test_wrong_type_raises(bad):
    with pytest.raises(confuse.ConfigTypeError):
        make_view(bad).as_optional_path()


def test_false_raises():
    with pytest.raises(confuse.ConfigTypeError):
        make_view(False).as_optional_path()


def test_list_raises():
    with pytest.raises(confuse.ConfigTypeError):
        make_view(["/a"]).as_optional_path()


def test_zero_raises():
    with pytest.raises(confuse.ConfigTypeError):
        make_view(0).as_optional_path()


# ---------- layering / priority ----------

def test_empty_high_hides_lower_path():
    assert layered("", "/low/path").as_optional_path() is None


def test_real_high_overrides_empty_low():
    r = layered("/high", "").as_optional_path()
    assert str(r) == "/high"


def test_real_high_overrides_real_low():
    r = layered("/high", "/low").as_optional_path()
    assert str(r) == "/high"


def test_empty_high_hides_lower_via_set():
    config = confuse.RootView([confuse.ConfigSource.of({"p": "/low"})])
    config.set({"p": ""})
    assert config["p"].as_optional_path() is None


def test_none_high_falls_through_to_lower():
    # null/missing in a higher source does not hide a lower value
    r = layered(None, "/low").as_optional_path()
    assert str(r) == "/low"


def test_missing_high_falls_through_to_lower():
    root = confuse.RootView(
        [
            confuse.ConfigSource.of({"other": 1}),
            confuse.ConfigSource.of({"p": "/low"}),
        ]
    )
    assert str(root["p"].as_optional_path()) == "/low"


def test_empty_both_layers():
    assert layered("", "").as_optional_path() is None


def test_empty_low_only_when_high_missing():
    root = confuse.RootView(
        [
            confuse.ConfigSource.of({"other": 1}),
            confuse.ConfigSource.of({"p": ""}),
        ]
    )
    assert root["p"].as_optional_path() is None


# ---------- must stay unchanged ----------

def test_as_path_empty_string_still_returns_path():
    r = make_view("").as_path()
    assert isinstance(r, pathlib.Path)


def test_as_path_empty_matches_template():
    v = make_view("")
    assert v.as_path() == v.get(confuse.Path())


def test_as_filename_empty_matches_template():
    v = make_view("")
    assert v.as_filename() == v.get(confuse.Filename())
    assert v.as_filename() is not None


def test_as_filename_real():
    assert make_view("/tmp/f").as_filename() == "/tmp/f"


def test_as_path_real():
    assert str(make_view("/tmp/f").as_path()) == "/tmp/f"


def test_optional_path_template_empty_unchanged():
    v = make_view("")
    r = v.get(confuse.Optional(confuse.Path()))
    assert r == v.get(confuse.Path())
    assert r is not None


def test_optional_filename_template_empty_unchanged():
    v = make_view("")
    r = v.get(confuse.Optional(confuse.Filename()))
    assert r is not None
    assert r == v.get(confuse.Filename())


def test_path_template_empty_unchanged():
    v = make_view("")
    assert isinstance(v.get(confuse.Path()), pathlib.Path)


def test_filename_template_empty_unchanged():
    v = make_view("")
    assert isinstance(v.get(confuse.Filename()), str)


def test_optional_template_none_unchanged():
    assert make_view(None).get(confuse.Optional(confuse.Path())) is None


def test_optional_template_default_for_missing():
    root = confuse.RootView([confuse.ConfigSource.of({})])
    r = root["p"].get(confuse.Optional(confuse.Path(), default="x"))
    assert r == "x"


def test_as_path_wrong_type_still_raises():
    with pytest.raises(confuse.ConfigTypeError):
        make_view(5).as_path()


def test_as_path_missing_raises_not_found():
    root = confuse.RootView([confuse.ConfigSource.of({})])
    with pytest.raises(confuse.NotFoundError):
        root["p"].as_path()


def test_other_shortcuts_unaffected():
    v = make_view("")
    assert v.as_str() == ""
