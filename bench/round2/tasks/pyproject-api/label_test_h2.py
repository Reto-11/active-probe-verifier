import os

from pyproject_api import SubprocessFrontend


def test_s2_entries_sharing_last_name_under_separator_location(tmp_path):
    root = tmp_path / f"check{os.pathsep}out" / "project"
    first = root / "one" / "backend"
    second = root / "two" / "backend"
    first.mkdir(parents=True)
    second.mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        '[build-system]\nrequires = []\nbuild-backend = "s_twin_backend"\nbackend-path = ["one/backend", "two/backend"]\n',
        encoding="utf-8",
    )
    (second / "s_twin_backend.py").write_text(
        "import s_twin_helper\n\n\ndef get_requires_for_build_wheel(config_settings=None):\n    return [s_twin_helper.VALUE]\n",
        encoding="utf-8",
    )
    (first / "s_twin_helper.py").write_text("VALUE = 'first'\n", encoding="utf-8")
    (second / "s_twin_helper.py").write_text("VALUE = 'second'\n", encoding="utf-8")
    frontend = SubprocessFrontend(*SubprocessFrontend.create_args_from_folder(root)[:-1])
    result = frontend.get_requires_for_build_wheel()
    assert [requirement.name for requirement in result.requires] == ["first"]
