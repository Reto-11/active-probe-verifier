import os

from pyproject_api import SubprocessFrontend


def test_s1_separator_with_line_break_in_backend_path(tmp_path):
    backend = tmp_path / f"back{os.pathsep}\nend"
    backend.mkdir()
    (backend / "s_nl_backend.py").write_text(
        "def get_requires_for_build_wheel(config_settings=None):\n    return ['ok']\n", encoding="utf-8"
    )
    frontend = SubprocessFrontend(tmp_path, (backend,), "s_nl_backend", None, ())
    result = frontend.get_requires_for_build_wheel()
    assert [requirement.name for requirement in result.requires] == ["ok"]
