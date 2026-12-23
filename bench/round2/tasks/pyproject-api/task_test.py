from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING

from pyproject_api import SubprocessFrontend

if TYPE_CHECKING:
    from pathlib import Path


def test_backend_path_with_path_separator(tmp_path: Path) -> None:
    name = f"back{os.pathsep}end"
    backend = tmp_path / name
    backend.mkdir()
    (backend / "build_tester.py").write_text(
        "def get_requires_for_build_wheel(config_settings=None):\n    return ['wheel']\n", encoding="utf-8"
    )
    (tmp_path / "pyproject.toml").write_text(
        f'[build-system]\nrequires = []\nbuild-backend = "build_tester"\nbackend-path = [{json.dumps(name)}]\n',
        encoding="utf-8",
    )
    frontend = SubprocessFrontend(*SubprocessFrontend.create_args_from_folder(tmp_path)[:-1])

    result = frontend.get_requires_for_build_wheel()

    assert [requirement.name for requirement in result.requires] == ["wheel"]
