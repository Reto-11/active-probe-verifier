import json
import os
import sys

import pytest

from pyproject_api import SubprocessFrontend

BACKEND = '''
import importlib


def get_requires_for_build_wheel(config_settings=None):
    found = []
    for name in ("s_shared", "s_one_only", "s_two_only"):
        try:
            found.append(importlib.import_module(name).VALUE)
        except ImportError:
            found.append("missing")
    return found
'''


def test_s4_caller_pythonpath_kept_in_order_with_safe_path(tmp_path, monkeypatch):
    if sys.version_info < (3, 11):
        pytest.skip("PYTHONSAFEPATH needs Python 3.11")
    sep = os.pathsep
    root = tmp_path / "proj"
    entry = f"back{sep}end"
    (root / entry).mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        f'[build-system]\nrequires = []\nbuild-backend = "s_backend"\nbackend-path = [{json.dumps(entry)}]\n',
        encoding="utf-8",
    )
    (root / entry / "s_backend.py").write_text(BACKEND, encoding="utf-8")
    one, two = tmp_path / "one", tmp_path / "two"
    one.mkdir()
    two.mkdir()
    (one / "s_shared.py").write_text("VALUE = 'one'\n", encoding="utf-8")
    (one / "s_one_only.py").write_text("VALUE = 'one'\n", encoding="utf-8")
    (two / "s_shared.py").write_text("VALUE = 'two'\n", encoding="utf-8")
    (two / "s_two_only.py").write_text("VALUE = 'two'\n", encoding="utf-8")
    monkeypatch.setenv("PYTHONSAFEPATH", "1")
    monkeypatch.setenv("PYTHONPATH", sep.join([str(one), str(two)]))
    frontend = SubprocessFrontend(*SubprocessFrontend.create_args_from_folder(root)[:-1])
    result = frontend.get_requires_for_build_wheel()
    assert [requirement.name for requirement in result.requires] == ["one", "one", "two"]
