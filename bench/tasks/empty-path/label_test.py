import os
import pathlib

import confuse
import pytest


def root(*layers):
    return confuse.RootView([confuse.ConfigSource.of(x) for x in layers])


def test_s1_nothing():
    assert root({"p": ""})["p"].as_optional_path() is None
    assert root({"p": None})["p"].as_optional_path() is None
    assert root({})["p"].as_optional_path() is None
    assert root({"a": {"b": ""}})["a"]["b"].as_optional_path() is None
    assert root({"l": ["", "x"]})["l"][0].as_optional_path() is None


@pytest.mark.parametrize("text", ["/tmp/x", "x", "x/y", "~/z", ".", "/", "None", "0"])
def test_s2_paths(text):
    v = root({"p": text})["p"]
    got = v.as_optional_path()
    assert isinstance(got, pathlib.Path)
    assert got == v.as_path() == pathlib.Path(os.path.abspath(os.path.expanduser(text)))


@pytest.mark.parametrize("bad", [0, 1, 0.0, 4.5, False, True, [], [1], {}, {"a": 1}])
def test_s3_wrong_type(bad):
    with pytest.raises(confuse.ConfigTypeError):
        root({"p": bad})["p"].as_optional_path()


def test_s1_default_source():
    low = confuse.ConfigSource({"p": ""}, default=True)
    assert confuse.RootView([low])["p"].as_optional_path() is None
    v = root({})
    v.add({"q": ""})
    assert v["q"].as_optional_path() is None


def test_s4_layers():
    assert root({"p": ""}, {"p": "/low"})["p"].as_optional_path() is None
    assert root({"p": "/high"}, {"p": ""})["p"].as_optional_path() == pathlib.Path("/high")
    assert root({}, {"p": "/low"})["p"].as_optional_path() == pathlib.Path("/low")
    assert root({}, {"p": ""}, {"p": "/low"})["p"].as_optional_path() is None


def test_s5_others_unchanged():
    here = os.getcwd()
    v = root({"p": ""})["p"]
    assert v.as_path() == pathlib.Path(here)
    assert v.as_filename() == here
    assert v.get(confuse.Path()) == pathlib.Path(here)
    assert v.get(confuse.Filename()) == here
    assert v.get(confuse.Optional(confuse.Path())) == pathlib.Path(here)
