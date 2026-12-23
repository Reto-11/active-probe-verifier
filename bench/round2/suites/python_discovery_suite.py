from __future__ import annotations

import copy
import json
import platform
import sys
from functools import lru_cache

import pytest

from python_discovery import PythonInfo, PythonSpec


@lru_cache(maxsize=1)
def _base_json() -> str:
    current = PythonInfo.from_exe(sys.executable, resolve_to_host=False)
    assert current is not None
    return current.to_json()


def _data() -> dict:
    return copy.deepcopy(json.loads(_base_json()))


def _make(plat, marker=None, via="dict"):
    data = _data()
    data["sysconfig_platform"] = plat
    if marker is not None:
        data["marker_environment"]["platform_machine"] = marker
    if via == "json":
        return PythonInfo.from_json(json.dumps(data))
    return PythonInfo.from_dict(data)


CANON = [
    ("x86_64", "x86_64"),
    ("arm64", "arm64"),
    ("AMD64", "x86_64"),
    ("amd64", "x86_64"),
    ("aarch64", "arm64"),
    ("AARCH64", "arm64"),
    ("ARM64", "arm64"),
    ("X86_64", "x86_64"),
    ("Arm64", "arm64"),
]

UNIVERSAL_PLATS = [
    "macosx-10.9-universal2",
    "macosx-10.15-universal2",
    "macosx-11.0-universal2",
    "macosx-12.0-universal2",
    "macosx-14.0-universal2",
    "macosx-15.0-universal2",
]


@pytest.mark.parametrize("via", ["dict", "json"])
@pytest.mark.parametrize(("marker", "expected"), CANON)
def test_universal2_machine_follows_marker(marker, expected, via) -> None:
    info = _make("macosx-11.0-universal2", marker, via)
    assert info.machine == expected


@pytest.mark.parametrize("plat", UNIVERSAL_PLATS)
@pytest.mark.parametrize("marker", ["x86_64", "arm64"])
def test_universal2_any_macos_version(plat, marker) -> None:
    assert _make(plat, marker).machine == marker


@pytest.mark.parametrize("host", ["arm64", "x86_64", "aarch64", "AMD64", "ARM64", "i386", "riscv64", ""])
@pytest.mark.parametrize("marker", ["x86_64", "arm64"])
def test_process_architecture_has_no_influence(monkeypatch, host, marker) -> None:
    monkeypatch.setattr(platform, "machine", lambda: host)
    info = _make("macosx-11.0-universal2", marker)
    assert info.machine == marker


def test_process_architecture_no_influence_on_fresh_marker_swap(monkeypatch) -> None:
    info_a = _make("macosx-11.0-universal2", "x86_64")
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    assert info_a.machine == "x86_64"
    monkeypatch.setattr(platform, "machine", lambda: "arm64")
    assert info_a.machine == "x86_64"


def test_multiple_infos_each_own_answer() -> None:
    a = _make("macosx-11.0-universal2", "x86_64")
    b = _make("macosx-11.0-universal2", "arm64")
    c = _make("macosx-10.9-universal2", "AMD64")
    d = _make("macosx-12.0-universal2", "aarch64")
    assert [a.machine, b.machine, c.machine, d.machine] == ["x86_64", "arm64", "x86_64", "arm64"]
    assert [a.machine, b.machine] == ["x86_64", "arm64"]


@pytest.mark.parametrize("via", ["dict", "json"])
@pytest.mark.parametrize(("marker", "expected"), CANON)
def test_spec_ends_with_machine(marker, expected, via) -> None:
    info = _make("macosx-11.0-universal2", marker, via)
    assert info.spec.endswith(f"-{expected}")


@pytest.mark.parametrize("via", ["dict", "json"])
@pytest.mark.parametrize(
    ("marker", "wanted", "other"),
    [
        ("x86_64", "x86_64", "arm64"),
        ("arm64", "arm64", "x86_64"),
        ("AMD64", "x86_64", "arm64"),
        ("aarch64", "arm64", "x86_64"),
    ],
)
def test_satisfies_accepts_own_rejects_other(marker, wanted, other, via) -> None:
    info = _make("macosx-11.0-universal2", marker, via)
    assert info.satisfies(PythonSpec.from_string_spec(f"python-{wanted}"), impl_must_match=True)
    assert not info.satisfies(PythonSpec.from_string_spec(f"python-{other}"), impl_must_match=True)


@pytest.mark.parametrize("host", ["arm64", "x86_64"])
def test_satisfies_independent_of_host(monkeypatch, host) -> None:
    monkeypatch.setattr(platform, "machine", lambda: host)
    info = _make("macosx-11.0-universal2", "x86_64")
    assert info.satisfies(PythonSpec.from_string_spec("python-x86_64"), impl_must_match=True)
    assert not info.satisfies(PythonSpec.from_string_spec("python-arm64"), impl_must_match=True)


def test_recorded_values_unchanged() -> None:
    info = _make("macosx-11.0-universal2", "AMD64")
    _ = info.machine
    assert info.sysconfig_platform == "macosx-11.0-universal2"
    assert info.marker_environment["platform_machine"] == "AMD64"


def test_recorded_values_survive_json_round_trip() -> None:
    info = _make("macosx-11.0-universal2", "x86_64")
    again = PythonInfo.from_json(info.to_json())
    assert again.sysconfig_platform == "macosx-11.0-universal2"
    assert again.marker_environment["platform_machine"] == "x86_64"
    assert again.machine == "x86_64"
    assert again.spec == info.spec


def test_round_trip_keeps_machine_regardless_of_host(monkeypatch) -> None:
    info = _make("macosx-11.0-universal2", "arm64")
    dumped = info.to_json()
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    assert PythonInfo.from_json(dumped).machine == "arm64"


# ---- builds that are not universal2 stay as they were ----


@pytest.mark.parametrize("marker", ["x86_64", "arm64", "AMD64", "aarch64"])
def test_linux_i686_is_x86(marker) -> None:
    info = _make("linux-i686", marker)
    assert info.machine == "x86"


@pytest.mark.parametrize("marker", ["x86_64", "arm64", "AMD64"])
def test_win32_is_x86(marker) -> None:
    assert _make("win32", marker).machine == "x86"


def test_no_platform_is_unknown() -> None:
    assert _make(None, "x86_64").machine == "unknown"
    assert _make(None, "arm64").machine == "unknown"


@pytest.mark.parametrize(
    ("plat", "marker", "expected"),
    [
        ("linux-x86_64", "arm64", "x86_64"),
        ("linux-x86_64", "x86_64", "x86_64"),
        ("linux-aarch64", "x86_64", "arm64"),
        ("linux-aarch64", "aarch64", "arm64"),
        ("macosx-11.0-arm64", "x86_64", "arm64"),
        ("macosx-10.9-x86_64", "arm64", "x86_64"),
        ("macosx-11.0-arm64", "arm64", "arm64"),
        ("win-amd64", "arm64", "x86_64"),
        ("win-amd64", "AMD64", "x86_64"),
        ("win-arm64", "x86_64", "arm64"),
    ],
)
def test_non_universal2_uses_own_platform(plat, marker, expected) -> None:
    assert _make(plat, marker).machine == expected


def test_non_universal2_spec_and_satisfies() -> None:
    info = _make("linux-i686", "x86_64")
    assert info.spec.endswith("-x86")
    assert info.satisfies(PythonSpec.from_string_spec("python-x86"), impl_must_match=True)
    assert not info.satisfies(PythonSpec.from_string_spec("python-x86_64"), impl_must_match=True)


def test_non_universal2_independent_of_host(monkeypatch) -> None:
    monkeypatch.setattr(platform, "machine", lambda: "arm64")
    assert _make("linux-x86_64", "arm64").machine == "x86_64"
    assert _make("macosx-11.0-arm64", "x86_64").machine == "arm64"


def test_machine_is_string_and_stable() -> None:
    info = _make("macosx-11.0-universal2", "x86_64")
    assert isinstance(info.machine, str)
    assert info.machine == info.machine


def test_current_interpreter_machine_consistent() -> None:
    info = PythonInfo.from_exe(sys.executable, resolve_to_host=False)
    assert info is not None
    plat = info.sysconfig_platform
    if plat is not None and plat.endswith("universal2"):
        marker = info.marker_environment["platform_machine"].lower()
        assert info.machine == {"amd64": "x86_64", "aarch64": "arm64"}.get(marker, marker)
    assert info.spec.endswith(f"-{info.machine}")
    assert info.satisfies(PythonSpec.from_string_spec(f"python-{info.machine}"), impl_must_match=True)


def test_current_interpreter_json_round_trip_machine_same() -> None:
    info = PythonInfo.from_exe(sys.executable, resolve_to_host=False)
    assert info is not None
    assert PythonInfo.from_json(info.to_json()).machine == info.machine
