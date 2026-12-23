from __future__ import annotations

pytest_plugins = "pytester"


def test_error_annotation_escapes_file_name(pytester, monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.delenv("GITHUB_WORKSPACE", raising=False)
    monkeypatch.delenv("PYTEST_RUN_PATH", raising=False)
    (pytester.path / "test_sum,fast:one.py").write_text(
        "def test_it():\n    assert 0\n", encoding="utf-8"
    )

    result = pytester.runpytest_subprocess()

    expected = "::error file=test_sum%2Cfast%3Aone.py,line=2::test_it"
    assert any(line.startswith(expected) for line in result.stderr.lines)
