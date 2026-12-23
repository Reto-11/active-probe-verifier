import os

from pyproject_api import SubprocessFrontend


def test_s2_backend_path_ahead_even_if_also_in_caller_pythonpath(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    backend = root / "backend"
    backend.mkdir(parents=True)
    (backend / "s_backend.py").write_text(
        "import s_shared\n\n\ndef get_requires_for_build_wheel(config_settings=None):\n    return [s_shared.VALUE]\n",
        encoding="utf-8",
    )
    (backend / "s_shared.py").write_text("VALUE = 'inside'\n", encoding="utf-8")
    caller = tmp_path / "caller"
    caller.mkdir()
    (caller / "s_shared.py").write_text("VALUE = 'caller'\n", encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([str(caller), str(backend)]))
    frontend = SubprocessFrontend(root, (backend,), "s_backend", None, ())
    result = frontend.get_requires_for_build_wheel()
    assert [requirement.name for requirement in result.requires] == ["inside"]
