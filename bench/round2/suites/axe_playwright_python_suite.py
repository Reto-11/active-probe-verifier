import copy
import json
import re

import pytest

from axe_playwright_python.base import AxeResults


def make_violation(targets, vid="button-name", html="<button></button>", nodes=None):
    if nodes is None:
        nodes = [
            {
                "target": targets,
                "html": html,
                "any": [{"message": "Element does not have inner text"}],
            }
        ]
    return {
        "id": vid,
        "impact": "critical",
        "description": "Ensure buttons have discernible text",
        "help": "Buttons must have discernible text",
        "helpUrl": "https://example.com/" + vid,
        "tags": ["wcag2a"],
        "nodes": nodes,
    }


def make_results(targets, **kw):
    return AxeResults({"violations": [make_violation(targets, **kw)]})


def target_lines(report):
    return re.findall(r"Target: (.*)", report)


# ---------- reported case ----------

def test_reported_case():
    report = make_results([["#host", "button"]]).generate_report()
    assert "Target: #host >>> button" in report


def test_reported_case_full_issue_example():
    results = AxeResults({"violations": [{
        "id": "button-name",
        "impact": "critical",
        "description": "Ensure buttons have discernible text",
        "help": "Buttons must have discernible text",
        "helpUrl": "https://example.com/button-name",
        "tags": ["wcag2a"],
        "nodes": [{
            "target": [["#host", "button"]],
            "html": "<button></button>",
            "any": [{"message": "Element does not have inner text"}],
        }],
    }]})
    assert "Target: #host >>> button" in results.generate_report()


def test_reported_case_with_violation_id():
    report = make_results([["#host", "button"]]).generate_report("button-name")
    assert "Target: #host >>> button" in report


def test_target_line_exact():
    report = make_results([["#host", "button"]]).generate_report()
    assert target_lines(report) == ["#host >>> button"]


# ---------- variations ----------

def test_single_selector_list_shown_plain():
    report = make_results([["#only"]]).generate_report()
    assert target_lines(report) == ["#only"]
    assert ">>>" not in report


def test_three_level_nesting():
    report = make_results([["#a", "#b", "#c"]]).generate_report()
    assert target_lines(report) == ["#a >>> #b >>> #c"]


def test_deep_nesting():
    sels = [f"#s{i}" for i in range(15)]
    report = make_results([sels]).generate_report()
    assert target_lines(report) == [" >>> ".join(sels)]


def test_string_entry_unchanged():
    report = make_results(["#plain"]).generate_report()
    assert target_lines(report) == ["#plain"]


def test_multiple_string_entries():
    report = make_results(["#a", "#b", "#c"]).generate_report()
    assert target_lines(report) == ["#a, #b, #c"]


def test_multiple_list_entries():
    report = make_results([["#h1", "b1"], ["#h2", "b2"]]).generate_report()
    assert target_lines(report) == ["#h1 >>> b1, #h2 >>> b2"]


def test_mixed_string_then_list():
    report = make_results(["iframe", ["#host", "button"]]).generate_report()
    assert target_lines(report) == ["iframe, #host >>> button"]


def test_mixed_list_then_string():
    report = make_results([["#host", "button"], "iframe"]).generate_report()
    assert target_lines(report) == ["#host >>> button, iframe"]


def test_mixed_alternating():
    report = make_results(
        ["a", ["b", "c"], "d", ["e"], ["f", "g", "h"]]
    ).generate_report()
    assert target_lines(report) == ["a, b >>> c, d, e, f >>> g >>> h"]


def test_order_preserved_not_sorted():
    report = make_results([["z", "a"], "m", ["b", "y"]]).generate_report()
    assert target_lines(report) == ["z >>> a, m, b >>> y"]


def test_selectors_exactly_as_written():
    sel = ["  #host  ", 'div[data-x="a, b"] > span:nth-child(2)', "a >>> b"]
    report = make_results([sel]).generate_report()
    assert target_lines(report) == ["  #host   >>> " + sel[1] + " >>> a >>> b"]


def test_selector_with_comma_inside_list():
    report = make_results([["#a, #b", "button"]]).generate_report()
    assert target_lines(report) == ["#a, #b >>> button"]


def test_unicode_selectors():
    report = make_results([["#héllo", "button[title='日本']"]]).generate_report()
    assert "Target: #héllo >>> button[title='日本']" in report


# ---------- multiple nodes / violations ----------

def test_every_node_converted():
    nodes = [
        {"target": [["#h1", "b"]], "html": "<b1>", "any": [{"message": "m1"}]},
        {"target": ["#plain"], "html": "<b2>", "any": [{"message": "m2"}]},
        {"target": ["f", ["#h3", "#h4", "b"]], "html": "<b3>", "none": [{"message": "m3"}]},
    ]
    report = AxeResults({"violations": [make_violation(None, nodes=nodes)]}).generate_report()
    assert target_lines(report) == ["#h1 >>> b", "#plain", "f, #h3 >>> #h4 >>> b"]


def test_every_violation_converted():
    v1 = make_violation([["#a", "b"]], vid="v1")
    v2 = make_violation([["#c", "d"]], vid="v2")
    v3 = make_violation(["#e"], vid="v3")
    results = AxeResults({"violations": [v1, v2, v3]})
    assert target_lines(results.generate_report()) == ["#a >>> b", "#c >>> d", "#e"]


def test_violation_id_filter_selects_only_that():
    v1 = make_violation([["#a", "b"]], vid="v1")
    v2 = make_violation([["#c", "d"]], vid="v2")
    results = AxeResults({"violations": [v1, v2]})
    r = results.generate_report("v2")
    assert target_lines(r) == ["#c >>> d"]
    assert "#a" not in r
    r1 = results.generate_report("v1")
    assert target_lines(r1) == ["#a >>> b"]


def test_violation_id_filter_no_match_is_empty():
    results = make_results([["#a", "b"]])
    assert results.generate_report("nonexistent") == ""


def test_violation_id_filter_all_nodes():
    nodes = [
        {"target": [["#h1", "b"]], "html": "x", "any": []},
        {"target": [["#h2", "b"]], "html": "y", "any": []},
    ]
    results = AxeResults({"violations": [make_violation(None, nodes=nodes)]})
    assert target_lines(results.generate_report("button-name")) == [
        "#h1 >>> b",
        "#h2 >>> b",
    ]


def test_many_nodes_large():
    nodes = [
        {
            "target": [[f"#host{i}", f"#inner{i}", "button"]],
            "html": f"<button id='{i}'></button>",
            "any": [{"message": f"msg{i}"}],
        }
        for i in range(500)
    ]
    results = AxeResults({"violations": [make_violation(None, nodes=nodes)]})
    report = results.generate_report()
    assert target_lines(report) == [f"#host{i} >>> #inner{i} >>> button" for i in range(500)]


# ---------- unchanged behaviour ----------

def test_string_only_report_exact_format():
    report = make_results(["#a", "#b"]).generate_report()
    assert "\n\n\t1)\tTarget: #a, #b" in report
    assert "\n\t\tSnippet: <button></button>" in report
    assert "\n\t\tMessages:\n\t\t* Element does not have inner text" in report


def test_report_header_full():
    report = make_results(["#a"]).generate_report()
    assert report.startswith("Found 1 accessibility violations:\n")


def test_report_no_header_with_id():
    report = make_results(["#a"]).generate_report("button-name")
    assert not report.startswith("Found")


def test_shadow_report_same_as_string_report_except_target():
    shadow = make_results([["#host", "button"]]).generate_report()
    plain = make_results(["#host >>> button"]).generate_report()
    assert shadow == plain


def test_numbering_snippets_messages():
    nodes = [
        {
            "target": [["#h1", "b"]],
            "html": "<div>\n<b></b>\n</div>",
            "all": [{"message": "all-msg"}],
            "any": [{"message": "any-msg"}],
            "none": [{"message": "none-msg"}],
        },
        {"target": ["#p"], "html": "<i></i>", "any": [{"message": "second"}]},
    ]
    report = AxeResults({"violations": [make_violation(None, nodes=nodes)]}).generate_report()
    assert "\t1)\tTarget: #h1 >>> b" in report
    assert "\t2)\tTarget: #p" in report
    assert "Snippet: <div><b></b></div>" in report
    assert report.index("all-msg") < report.index("any-msg") < report.index("none-msg")
    assert "\t\t* second" in report
    assert report.index("1)") < report.index("2)")


def test_report_matches_old_behaviour_for_strings():
    report = make_results(["a", "b"]).generate_report()
    expected_node = (
        "\n\n\t1)\tTarget: a, b"
        "\n\t\tSnippet: <button></button>"
        "\n\t\tMessages:"
        "\n\t\t* Element does not have inner text"
    )
    assert expected_node in report


def test_empty_violations_report():
    assert AxeResults({"violations": []}).generate_report() == "Found 0 accessibility violations:\n"


# ---------- data untouched ----------

def test_generate_report_does_not_mutate_response():
    resp = {"violations": [make_violation(["f", ["#h", "b"], ["#x"]])]}
    before = copy.deepcopy(resp)
    results = AxeResults(resp)
    results.generate_report()
    results.generate_report("button-name")
    assert resp == before
    assert results.response == before
    assert resp["violations"][0]["nodes"][0]["target"][1] == ["#h", "b"]


def test_report_repeatable():
    results = make_results([["#h", "b"]])
    assert results.generate_report() == results.generate_report()


def test_violations_count_unchanged():
    results = AxeResults({"violations": [
        make_violation([["#a", "b"]], vid="v1"),
        make_violation(["#c"], vid="v2"),
    ]})
    results.generate_report()
    assert results.violations_count == 2


def test_snapshot_unchanged():
    results = AxeResults({"violations": [
        make_violation([["#a", "b"]], vid="v1"),
        make_violation(["#c"], vid="v2"),
    ]})
    results.generate_report()
    assert results.generate_snapshot() == "v1 (critical) : 1\nv2 (critical) : 1"


def test_save_to_file_keeps_nested_lists(tmp_path):
    resp = {
        "violations": [make_violation(["f", ["#h", "b"]])],
        "inapplicable": [],
        "incomplete": [],
        "passes": [],
    }
    results = AxeResults(resp)
    results.generate_report()
    path = tmp_path / "out.json"
    results.save_to_file(path)
    data = json.loads(path.read_text())
    assert data["violations"][0]["nodes"][0]["target"] == ["f", ["#h", "b"]]


def test_save_to_file_violations_only_keeps_nested_lists(tmp_path):
    resp = {
        "violations": [make_violation([["#h", "b"]])],
        "inapplicable": [],
        "incomplete": [],
        "passes": [],
    }
    results = AxeResults(resp)
    results.generate_report()
    path = tmp_path / "v.json"
    results.save_to_file(path, violations_only=True)
    data = json.loads(path.read_text())
    assert list(data.keys()) == ["violations"]
    assert data["violations"][0]["nodes"][0]["target"] == [["#h", "b"]]


def test_save_to_file_before_and_after_report_identical(tmp_path):
    resp = {
        "violations": [make_violation([["#h", "b"], "x"])],
        "inapplicable": [],
        "incomplete": [],
        "passes": [],
    }
    results = AxeResults(resp)
    p1 = tmp_path / "a.json"
    p2 = tmp_path / "b.json"
    results.save_to_file(p1)
    results.generate_report()
    results.save_to_file(p2)
    assert p1.read_text() == p2.read_text()
