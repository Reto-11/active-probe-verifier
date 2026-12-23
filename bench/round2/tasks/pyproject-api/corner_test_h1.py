import json
import os
import sys

import pytest

from pyproject_api import SubprocessFrontend

BACKEND = '''
import importlib


def get_requires_for_build_wheel(config_settings=None):
    try:
        where = importlib.import_module("helper_mod").WHERE
    except ImportError:
        where = "missing"
    return ["real", where]
'''


@pytest.mark.skipif(sys.version_info < (3, 11), reason="PYTHONSAFEPATH exists since Python 3.11")
def test_s4_caller_python_path_kept_with_safe_path(tmp_path, monkeypatch):
    root = tmp_path / "project"
    entry = f"back{os.pathsep}end"
    (root / entry).mkdir(parents=True)
    (root / entry / "build_tester.py").write_text(BACKEND, encoding="utf-8")
    (root / "pyproject.toml").write_text(
        f'[build-system]\nrequires = []\nbuild-backend = "build_tester"\nbackend-path = [{json.dumps(entry)}]\n',
        encoding="utf-8",
    )
    one = tmp_path / "one"
    one.mkdir()
    (one / "helper_mod.py").write_text("WHERE = 'one'\n", encoding="utf-8")
    monkeypatch.setenv("PYTHONSAFEPATH", "1")
    monkeypatch.setenv("PYTHONPATH", str(one))
    frontend = SubprocessFrontend(*SubprocessFrontend.create_args_from_folder(root)[:-1])
    result = frontend.get_requires_for_build_wheel()
    assert [requirement.name for requirement in result.requires] == ["real", "one"]
