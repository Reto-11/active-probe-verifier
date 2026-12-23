from __future__ import annotations

import json
import os
import platform
import sys

import pytest

from python_discovery import PythonInfo, PythonSpec


@pytest.fixture(scope="module")
def payload() -> str:
    info = PythonInfo.from_exe(sys.executable, resolve_to_host=False)
    assert info is not None
    return info.to_json()


def make_data(payload: str, plat: str | None, marker: str) -> dict:
    data = json.loads(payload)
    data["sysconfig_platform"] = plat
    data["marker_environment"]["platform_machine"] = marker
    return data


def make_info(payload: str, plat: str | None, marker: str) -> PythonInfo:
    return PythonInfo.from_dict(make_data(payload, plat, marker))


def set_host(monkeypatch: pytest.MonkeyPatch, machine: str) -> None:
    monkeypatch.setattr(platform, "machine", lambda: machine)


def query(tmp_path, marker: str) -> PythonInfo:
    (tmp_path / "sitecustomize.py").write_text(
        "import platform, sysconfig\n"
        'sysconfig.get_platform = lambda: "macosx-11.0-universal2"\n'
        f"platform.machine = lambda: {marker!r}\n",
        encoding="utf-8",
    )
    info = PythonInfo.from_exe(
        sys.executable,
        ignore_cache=True,
        resolve_to_host=False,
        env={**os.environ, "PYTHONPATH": str(tmp_path)},
    )
    assert info is not None
    return info


@pytest.mark.parametrize("host", ["arm64", "x86_64"])
@pytest.mark.parametrize("target", ["arm64", "x86_64"])
@pytest.mark.parametrize("plat", ["macosx-10.9-universal2", "macosx-11.0-universal2", "macosx-14-universal2"])
def test_s1_machine_ignores_asking_process(monkeypatch, payload, host, target, plat) -> None:
    set_host(monkeypatch, host)
    assert make_info(payload, plat, target).machine == target


def test_s1_interpreters_side_by_side(payload) -> None:
    arm = make_info(payload, "macosx-11.0-universal2", "arm64")
    intel = make_info(payload, "macosx-11.0-universal2", "x86_64")
    assert [arm.machine, intel.machine, arm.machine] == ["arm64", "x86_64", "arm64"]


@pytest.mark.parametrize(
    ("marker", "host", "expected"),
    [
        ("AMD64", "arm64", "x86_64"),
        ("amd64", "arm64", "x86_64"),
        ("X86_64", "arm64", "x86_64"),
        ("aarch64", "x86_64", "arm64"),
        ("AARCH64", "x86_64", "arm64"),
        ("ARM64", "x86_64", "arm64"),
    ],
)
def test_s2_canonical_spelling(monkeypatch, payload, marker, host, expected) -> None:
    set_host(monkeypatch, host)
    info = make_info(payload, "macosx-11.0-universal2", marker)
    assert info.machine == expected
    assert info.satisfies(PythonSpec.from_string_spec(f"python-{expected}"), impl_must_match=True)


@pytest.mark.parametrize(("target", "other"), [("arm64", "x86_64"), ("x86_64", "arm64")])
def test_s3_spec_and_satisfies_agree(monkeypatch, payload, target, other) -> None:
    set_host(monkeypatch, other)
    info = make_info(payload, "macosx-11.0-universal2", target)
    assert info.spec.endswith(f"-{target}")
    for impl_must_match in (True, False):
        assert info.satisfies(PythonSpec.from_string_spec(f"python-{target}"), impl_must_match=impl_must_match)
        assert not info.satisfies(PythonSpec.from_string_spec(f"python-{other}"), impl_must_match=impl_must_match)


@pytest.mark.parametrize(
    ("marker", "target", "other"),
    [("arm64", "arm64", "x86_64"), ("x86_64", "x86_64", "arm64"), ("aarch64", "arm64", "x86_64")],
)
def test_s4_freshly_queried(monkeypatch, tmp_path, marker, target, other) -> None:
    set_host(monkeypatch, other)
    info = query(tmp_path, marker)
    assert info.sysconfig_platform == "macosx-11.0-universal2"
    assert info.machine == target
    assert info.satisfies(PythonSpec.from_string_spec(f"python-{target}"), impl_must_match=True)
    assert not info.satisfies(PythonSpec.from_string_spec(f"python-{other}"), impl_must_match=True)


@pytest.mark.parametrize(("target", "other"), [("arm64", "x86_64"), ("x86_64", "arm64")])
def test_s4_restored_information(monkeypatch, payload, target, other) -> None:
    set_host(monkeypatch, other)
    text = json.dumps(make_data(payload, "macosx-11.0-universal2", target))
    restored = PythonInfo.from_json(text)
    assert restored.machine == target
    assert PythonInfo.from_json(restored.to_json()).machine == target
    assert PythonInfo.from_dict(restored.to_dict()).machine == target


@pytest.mark.parametrize(
    ("plat", "marker", "expected"),
    [
        ("linux-x86_64", "aarch64", "x86_64"),
        ("linux-aarch64", "x86_64", "arm64"),
        ("linux-i686", "x86_64", "x86"),
        ("macosx-11.0-arm64", "x86_64", "arm64"),
        ("macosx-10.9-x86_64", "arm64", "x86_64"),
        ("win-amd64", "ARM64", "x86_64"),
        ("win-arm64", "AMD64", "arm64"),
        ("win32", "AMD64", "x86"),
        (None, "arm64", "unknown"),
    ],
)
def test_s5_other_builds_unchanged(payload, plat, marker, expected) -> None:
    info = make_info(payload, plat, marker)
    assert info.machine == expected
    assert info.spec.endswith(f"-{expected}")


@pytest.mark.parametrize("marker", ["x86_64", "arm64", "AMD64"])
def test_s6_recorded_fields_untouched(payload, marker) -> None:
    data = make_data(payload, "macosx-11.0-universal2", marker)
    expected_markers = dict(data["marker_environment"])
    info = PythonInfo.from_dict(data)
    _ = info.machine, info.spec
    assert info.sysconfig_platform == "macosx-11.0-universal2"
    assert info.marker_environment == expected_markers
    saved = json.loads(info.to_json())
    assert saved["sysconfig_platform"] == "macosx-11.0-universal2"
    assert saved["marker_environment"] == expected_markers


def test_s6_queried_fields_are_as_reported(tmp_path) -> None:
    info = query(tmp_path, "AMD64")
    assert info.sysconfig_platform == "macosx-11.0-universal2"
    assert info.marker_environment["platform_machine"] == "AMD64"
