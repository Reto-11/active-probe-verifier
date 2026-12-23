from __future__ import annotations

import json
import sys

from python_discovery import PythonInfo


def test_s5_darwin_single_arch_build_uses_platform_string() -> None:
    current = PythonInfo.from_exe(sys.executable, resolve_to_host=False)
    assert current is not None
    data = json.loads(current.to_json())
    data["platform"] = "darwin"
    data["sysconfig_platform"] = "macosx-11.0-arm64"
    data["marker_environment"]["sys_platform"] = "darwin"
    data["marker_environment"]["platform_machine"] = "x86_64"
    assert PythonInfo.from_dict(data).machine == "arm64"
