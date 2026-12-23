import json
import os
import subprocess
import sys
from pathlib import Path

import pytest_env.plugin

PACKAGE_PARENT = str(Path(pytest_env.plugin.__file__).resolve().parents[1])

DUMP_TEST = '''
import json
import os
from pathlib import Path


def test_dump():
    Path(os.environ["DUMP_FILE"]).write_text(json.dumps(dict(os.environ)), encoding="utf-8")
'''


def test_s1_value_from_loaded_overridden_env_file_counts_as_set(tmp_path):
    project = tmp_path / "project"
    package = project / "packages" / "storage"
    package.mkdir(parents=True)
    (project / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\n"
        'python_files = ["test_*.py"]\n'
        "[tool.pytest_env]\n"
        "merge_nested = true\n"
        'env_files = ["table.env"]\n'
        'PE_SHARED = { value = "{PE_STORAGE}", transform = true, skip_if_set = true }\n',
        encoding="utf-8",
    )
    (package / "pyproject.toml").write_text(
        '[tool.pytest_env]\nPE_STORAGE = { value = "{PE_SHARED}", transform = true }\n', encoding="utf-8"
    )
    (project / "table.env").write_text("PE_OTHER=table\n", encoding="utf-8")
    (project / "over.env").write_text("PE_SHARED=fromover\n", encoding="utf-8")
    (package / "test_dump.py").write_text(DUMP_TEST, encoding="utf-8")
    dump = tmp_path / "dump.json"
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"PYTEST_ADDOPTS", "PYTEST_PLUGINS"} and not key.startswith("PE_")
    }
    env.update(
        DUMP_FILE=str(dump),
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH=os.pathsep.join(filter(None, [PACKAGE_PARENT, os.environ.get("PYTHONPATH")])),
    )
    result = subprocess.run(
        [
            sys.executable, "-m", "pytest", "-p", "pytest_env.plugin", "-p", "no:cacheprovider",
            "-o", "env_files=over.env", "packages/storage",
        ],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    values = json.loads(dump.read_text(encoding="utf-8"))
    assert values["PE_SHARED"] == "fromover"
    assert values["PE_STORAGE"] == "fromover"
