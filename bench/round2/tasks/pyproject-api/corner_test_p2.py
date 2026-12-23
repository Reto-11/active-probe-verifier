from __future__ import annotations

import json
import os

from pyproject_api import SubprocessFrontend


def test_s3_project_folder_modules_not_imported(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("PYTHONSAFEPATH", raising=False)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    project = tmp_path / "project"
    name = f"back{os.pathsep}end"
    backend = project / name
    backend.mkdir(parents=True)
    (backend / "build_tester.py").write_text(
        "def get_requires_for_build_wheel(config_settings=None):\n    return ['wheel']\n", encoding="utf-8"
    )
    # the project folder is not listed in backend-path, so nothing in it may be imported
    marker = tmp_path / "imported.txt"
    for module in ("json", "runpy"):
        (project / f"{module}.py").write_text(
            f"with open({str(marker)!r}, 'a') as handler:\n"
            f"    handler.write({module!r})\n"
            "raise RuntimeError('project folder must not be importable')\n",
            encoding="utf-8",
        )
    (project / "pyproject.toml").write_text(
        f'[build-system]\nrequires = []\nbuild-backend = "build_tester"\nbackend-path = [{json.dumps(name)}]\n',
        encoding="utf-8",
    )
    frontend = SubprocessFrontend(*SubprocessFrontend.create_args_from_folder(project)[:-1])

    result = frontend.get_requires_for_build_wheel()

    assert [requirement.name for requirement in result.requires] == ["wheel"]
    assert not marker.exists()
