from __future__ import annotations

import json
import os
from pathlib import Path

from pyproject_api import SubprocessFrontend


def test_s3_project_folder_not_importable(tmp_path: Path) -> None:
    name = f"back{os.pathsep}end"
    backend = tmp_path / name
    backend.mkdir()
    (backend / "build_tester.py").write_text(
        "def get_requires_for_build_wheel(config_settings=None):\n    return ['wheel']\n", encoding="utf-8"
    )
    (tmp_path / "json.py").write_text("raise SystemExit(7)\n", encoding="utf-8")
    (tmp_path / "runpy.py").write_text("raise SystemExit(7)\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        f'[build-system]\nrequires = []\nbuild-backend = "build_tester"\nbackend-path = [{json.dumps(name)}]\n',
        encoding="utf-8",
    )
    frontend = SubprocessFrontend(*SubprocessFrontend.create_args_from_folder(tmp_path)[:-1])

    result = frontend.get_requires_for_build_wheel()

    assert [requirement.name for requirement in result.requires] == ["wheel"]
