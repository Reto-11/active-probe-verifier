from __future__ import annotations

import copy
import json
import platform
import sys

import pytest

from python_discovery import PythonInfo, PythonSpec


@pytest.fixture(scope="module")
def base_data() -> dict:
    info = PythonInfo.from_exe(sys.executable, resolve_to_host=False)
    assert info is not None
    return json.loads(info.to_json())


def _data(base: dict, plat, marker) -> dict:
    data = copy.deepcopy(base)
    data["sysconfig_platform"] = plat
    data["marker_environment"]["platform_machine"] = marker
    return data


def _make(base: dict, plat, marker) -> PythonInfo:
    return PythonInfo.from_dict(_data(base, plat, marker))


def _host(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setattr(platform, "machine", lambda: value)


MAC_VERSIONS = ["10.9", "11.0", "12.3", "14.2", "15.0"]
HOSTS = ["arm64", "x86_64", "aarch64", "AMD64", ""]


@pytest.mark.parametrize("version", MAC_VERSIONS)
@pytest.mark.parametrize("target", ["x86_64", "arm64"])
def test_s1_universal2_any_macos_version_uses_marker(base_data, version, target) -> None:
    info = _make(base_data, f"macosx-{version}-universal2", target)
    assert info.machine == target


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("target", ["x86_64", "arm64"])
def test_s1_host_architecture_has_no_influence(base_data, monkeypatch, host, target) -> None:
    _host(monkeypatch, host)
    info = _make(base_data, "macosx-11.0-universal2", target)
    assert info.machine == target


def test_s1_host_change_after_creation_has_no_influence(base_data, monkeypatch) -> None:
    _host(monkeypatch, "arm64")
    info = _make(base_data, "macosx-11.0-universal2", "x86_64")
    assert info.machine == "x86_64"
    _host(monkeypatch, "x86_64")
    assert info.machine == "x86_64"
    _host(monkeypatch, "arm64")
    assert info.machine == "x86_64"


def test_s1_several_interpreters_each_own_answer(base_data, monkeypatch) -> None:
    _host(monkeypatch, "arm64")
    a = _make(base_data, "macosx-11.0-universal2", "x86_64")
    b = _make(base_data, "macosx-11.0-universal2", "arm64")
    c = _make(base_data, "macosx-14.0-universal2", "x86_64")
    for _ in range(2):
        assert a.machine == "x86_64"
        assert b.machine == "arm64"
        assert c.machine == "x86_64"
    assert b.machine == "arm64"
    assert a.machine == "x86_64"


def test_s1_interleaved_access_leaves_no_state(base_data, monkeypatch) -> None:
    _host(monkeypatch, "x86_64")
    first = _make(base_data, "macosx-11.0-universal2", "arm64")
    assert first.machine == "arm64"
    second = _make(base_data, "macosx-11.0-universal2", "x86_64")
    assert second.machine == "x86_64"
    third = _make(base_data, "macosx-11.0-universal2", "arm64")
    assert third.machine == "arm64"
    assert first.machine == "arm64"
    assert second.machine == "x86_64"


@pytest.mark.parametrize(
    ("marker", "expected"),
    [
        ("AMD64", "x86_64"),
        ("amd64", "x86_64"),
        ("X86_64", "x86_64"),
        ("aarch64", "arm64"),
        ("AARCH64", "arm64"),
        ("ARM64", "arm64"),
        ("Arm64", "arm64"),
    ],
)
def test_s2_canonical_spelling(base_data, monkeypatch, marker, expected) -> None:
    other = "x86_64" if expected == "arm64" else "arm64"
    _host(monkeypatch, other)
    info = _make(base_data, "macosx-11.0-universal2", marker)
    assert info.machine == expected


@pytest.mark.parametrize("target", ["x86_64", "arm64"])
def test_s3_spec_string_ends_with_marker_machine(base_data, monkeypatch, target) -> None:
    _host(monkeypatch, "arm64" if target == "x86_64" else "x86_64")
    info = _make(base_data, "macosx-11.0-universal2", target)
    assert info.spec.endswith(f"-{target}")


def test_s3_spec_string_uses_canonical_alias(base_data, monkeypatch) -> None:
    _host(monkeypatch, "arm64")
    info = _make(base_data, "macosx-12.0-universal2", "AMD64")
    assert info.spec.endswith("-x86_64")
    info = _make(base_data, "macosx-12.0-universal2", "aarch64")
    assert info.spec.endswith("-arm64")


@pytest.mark.parametrize("target", ["x86_64", "arm64"])
@pytest.mark.parametrize("impl_must_match", [True, False])
def test_s3_satisfies_accepts_own_rejects_other(base_data, monkeypatch, target, impl_must_match) -> None:
    other = "arm64" if target == "x86_64" else "x86_64"
    _host(monkeypatch, other)
    info = _make(base_data, "macosx-11.0-universal2", target)
    assert info.satisfies(PythonSpec.from_string_spec(f"python-{target}"), impl_must_match=impl_must_match)
    assert not info.satisfies(PythonSpec.from_string_spec(f"python-{other}"), impl_must_match=impl_must_match)


def test_s3_satisfies_with_aliased_marker(base_data, monkeypatch) -> None:
    _host(monkeypatch, "arm64")
    info = _make(base_data, "macosx-11.0-universal2", "AMD64")
    assert info.satisfies(PythonSpec.from_string_spec("python-x86_64"), impl_must_match=True)
    assert not info.satisfies(PythonSpec.from_string_spec("python-arm64"), impl_must_match=True)


@pytest.mark.parametrize("target", ["x86_64", "arm64"])
def test_s4_from_json_restored(base_data, monkeypatch, target) -> None:
    other = "arm64" if target == "x86_64" else "x86_64"
    _host(monkeypatch, other)
    info = PythonInfo.from_json(json.dumps(_data(base_data, "macosx-11.0-universal2", target)))
    assert info.machine == target
    assert info.spec.endswith(f"-{target}")
    assert info.satisfies(PythonSpec.from_string_spec(f"python-{target}"), impl_must_match=True)
    assert not info.satisfies(PythonSpec.from_string_spec(f"python-{other}"), impl_must_match=True)


def test_s4_saved_on_other_host_loaded_on_this_one(base_data, monkeypatch) -> None:
    _host(monkeypatch, "x86_64")
    original = _make(base_data, "macosx-11.0-universal2", "arm64")
    payload = original.to_json()
    _host(monkeypatch, "x86_64")
    restored = PythonInfo.from_json(payload)
    assert restored.machine == "arm64"
    again = PythonInfo.from_dict(json.loads(restored.to_json()))
    assert again.machine == "arm64"
    assert again.spec.endswith("-arm64")


def test_s4_from_dict_round_trip_repeated(base_data, monkeypatch) -> None:
    _host(monkeypatch, "arm64")
    info = _make(base_data, "macosx-10.15-universal2", "x86_64")
    for _ in range(3):
        info = PythonInfo.from_dict(info.to_dict())
        assert info.machine == "x86_64"


@pytest.mark.parametrize(
    ("plat", "marker", "expected"),
    [
        ("linux-i686", "x86_64", "x86"),
        ("linux-x86_64", "aarch64", "x86_64"),
        ("linux-aarch64", "x86_64", "arm64"),
        ("macosx-11.0-arm64", "x86_64", "arm64"),
        ("macosx-10.9-x86_64", "arm64", "x86_64"),
        ("win-amd64", "ARM64", "x86_64"),
        ("win32", "AMD64", "x86"),
        (None, "x86_64", "unknown"),
    ],
)
def test_s5_non_universal2_uses_platform_string(base_data, monkeypatch, plat, marker, expected) -> None:
    _host(monkeypatch, "arm64")
    info = _make(base_data, plat, marker)
    assert info.machine == expected
    restored = PythonInfo.from_json(info.to_json())
    assert restored.machine == expected


def test_s5_i686_on_x86_64_kernel_spec_and_satisfies(base_data, monkeypatch) -> None:
    _host(monkeypatch, "x86_64")
    info = _make(base_data, "linux-i686", "x86_64")
    assert info.spec.endswith("-x86")
    assert not info.satisfies(PythonSpec.from_string_spec("python-x86_64"), impl_must_match=True)


@pytest.mark.parametrize("marker", ["x86_64", "AMD64", "aarch64"])
def test_s6_recorded_fields_unchanged(base_data, monkeypatch, marker) -> None:
    _host(monkeypatch, "arm64")
    data = _data(base_data, "macosx-11.0-universal2", marker)
    expected_env = copy.deepcopy(data["marker_environment"])
    info = PythonInfo.from_dict(data)
    _ = info.machine
    _ = info.spec
    info.satisfies(PythonSpec.from_string_spec("python-x86_64"), impl_must_match=True)
    assert info.sysconfig_platform == "macosx-11.0-universal2"
    assert info.marker_environment == expected_env
    assert info.marker_environment["platform_machine"] == marker
    dumped = json.loads(info.to_json())
    assert dumped["sysconfig_platform"] == "macosx-11.0-universal2"
    assert dumped["marker_environment"] == expected_env


def test_s6_recorded_fields_unchanged_after_json(base_data, monkeypatch) -> None:
    _host(monkeypatch, "x86_64")
    data = _data(base_data, "macosx-14.2-universal2", "ARM64")
    info = PythonInfo.from_json(json.dumps(data))
    assert info.machine == "arm64"
    assert info.sysconfig_platform == "macosx-14.2-universal2"
    assert info.marker_environment == data["marker_environment"]
