from __future__ import annotations

import json
import sys

from python_discovery import PythonInfo


def test_s5_armv7l_build_on_aarch64_kernel_keeps_platform_string_machine() -> None:
    current = PythonInfo.from_exe(sys.executable, resolve_to_host=False)
    assert current is not None
    data = json.loads(current.to_json())
    data["sysconfig_platform"] = "linux-armv7l"
    data["marker_environment"]["platform_machine"] = "aarch64"
    info = PythonInfo.from_dict(data)
    assert info.machine == "armv7l"
    assert info.spec.endswith("-armv7l")
