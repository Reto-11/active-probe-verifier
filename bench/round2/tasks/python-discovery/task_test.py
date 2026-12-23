from __future__ import annotations

import json
import platform
import sys

from python_discovery import PythonInfo


def test_universal2_machine_is_the_interpreters_own() -> None:
    target = "x86_64" if platform.machine().lower() in {"arm64", "aarch64"} else "arm64"
    current = PythonInfo.from_exe(sys.executable, resolve_to_host=False)
    assert current is not None
    data = json.loads(current.to_json())
    data["sysconfig_platform"] = "macosx-11.0-universal2"
    data["marker_environment"]["platform_machine"] = target

    assert PythonInfo.from_dict(data).machine == target
