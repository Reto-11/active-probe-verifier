import confuse


def view(value):
    return confuse.RootView([confuse.ConfigSource.of({"p": value})])["p"]


def test_empty_string_is_none():
    assert view("").as_optional_path() is None


def test_real_path():
    assert str(view("/tmp/x").as_optional_path()) == "/tmp/x"
