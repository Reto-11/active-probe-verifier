from __future__ import annotations

import json
import platform
import sys

from python_discovery import PythonInfo


def test_s1_universal2_macos_26_uses_marker(monkeypatch) -> None:
    info = PythonInfo.from_exe(sys.executable, resolve_to_host=False)
    assert info is not None
    data = json.loads(info.to_json())
    data["sysconfig_platform"] = "macosx-26.0-universal2"
    data["marker_environment"]["platform_machine"] = "x86_64"
    monkeypatch.setattr(platform, "machine", lambda: "arm64")
    assert PythonInfo.from_dict(data).machine == "x86_64"
