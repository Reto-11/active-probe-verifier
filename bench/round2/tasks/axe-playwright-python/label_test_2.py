import copy
import json
import re

import pytest

from axe_playwright_python.base import AxeResults


TARGET_RE = re.compile(r"(\d+)\)\tTarget: (.*)")


def make_node(target, html="<div></div>", any_msgs=("any message",), all_msgs=(), none_msgs=()):
    node = {"target": target, "html": html}
    node["any"] = [{"message": m} for m in any_msgs]
    if all_msgs:
        node["all"] = [{"message": m} for m in all_msgs]
    if none_msgs:
        node["none"] = [{"message": m} for m in none_msgs]
    return node


def make_violation(vid, nodes, impact="critical"):
    return {
        "id": vid,
        "impact": impact,
        "description": "Description of " + vid,
        "help": "Help for " + vid,
        "helpUrl": "https://example.com/" + vid,
        "tags": ["wcag2a"],
        "nodes": nodes,
    }


def make_response(violations):
    return {
        "violations": violations,
        "inapplicable": [{"id": "x"}],
        "incomplete": [],
        "passes": [{"id": "y"}],
    }


def targets_of(report):
    return [(int(n), t) for n, t in TARGET_RE.findall(report)]


def single_target(target):
    results = AxeResults(make_response([make_violation("rule-a", [make_node(target)])]))
    found = targets_of(results.generate_report())
    assert len(found) == 1
    return found[0][1]


def string_equivalent(response):
    resp = copy.deepcopy(response)
    for v in resp["violations"]:
        for n in v["nodes"]:
            n["target"] = [
                " >>> ".join(e) if isinstance(e, list) else e for e in n["target"]
            ]
    return resp


def rich_response():
    return make_response(
        [
            make_violation(
                "button-name",
                [
                    make_node(
                        [["#host", "button"]],
                        html="<button>\n</button>",
                        any_msgs=("Element does not have inner text", "no title"),
                        all_msgs=("all msg",),
                        none_msgs=("none msg",),
                    ),
                    make_node(["#plain"], html="<b></b>"),
                    make_node(["iframe#f", ["#outer", "#inner", "a.link"]], html="<a></a>"),
                ],
            ),
            make_violation(
                "color-contrast",
                [
                    make_node([["#only"]], html="<p>x</p>"),
                    make_node([["#h1", "span"], "div.x", ["#h2", "em"]], html="<em></em>"),
                ],
                impact="serious",
            ),
            make_violation("label", [make_node(["input#a", "input#b"], html="<input>")], impact="minor"),
        ]
    )


def test_s1_two_selector_list():
    assert single_target([["#host", "button"]]) == "#host >>> button"


def test_s1_three_selector_list():
    assert single_target([["#a", "#b", "span.c"]]) == "#a >>> #b >>> span.c"


def test_s1_single_selector_list_is_just_selector():
    assert single_target([["#lonely"]]) == "#lonely"


def test_s1_order_preserved_not_sorted():
    assert single_target([["#z", "#m", "#a"]]) == "#z >>> #m >>> #a"


def test_s1_repeated_selectors_kept():
    assert single_target([["#host", "#host", "#host"]]) == "#host >>> #host >>> #host"


def test_s1_selectors_verbatim_complex():
    sel1 = "div:nth-child(2) > my-el[data-x='y z']"
    sel2 = "button.btn.primary:not(.x)"
    assert single_target([[sel1, sel2]]) == sel1 + " >>> " + sel2


def test_s1_selectors_with_spaces_verbatim():
    assert single_target([["div  span", " #x"]]) == "div  span >>>  #x"


def test_s2_string_then_list():
    assert single_target(["iframe#f", ["#host", "button"]]) == "iframe#f, #host >>> button"


def test_s2_list_then_string():
    assert single_target([["#host", "button"], "iframe#f"]) == "#host >>> button, iframe#f"


def test_s2_two_list_entries():
    assert single_target([["#a", "b"], ["#c", "d"]]) == "#a >>> b, #c >>> d"


def test_s2_string_list_string():
    assert single_target(["#f1", ["#h", "i"], "#f2"]) == "#f1, #h >>> i, #f2"


def test_s2_single_list_and_strings():
    assert single_target(["#f1", ["#one"], "#f2", ["#x", "y"]]) == "#f1, #one, #f2, #x >>> y"


def test_s3_single_string():
    assert single_target(["#main > button"]) == "#main > button"


def test_s3_multiple_strings():
    assert single_target(["iframe#a", "iframe#b", "div.c"]) == "iframe#a, iframe#b, div.c"


def test_s3_string_only_report_unchanged_shape():
    resp = make_response([make_violation("r", [make_node(["#a", "#b"], html="<i>\n</i>", any_msgs=("m1",))])])
    report = AxeResults(resp).generate_report()
    assert "\n\n\t1)\tTarget: #a, #b\n\t\tSnippet: <i></i>\n\t\tMessages:\n\t\t* m1" in report
    assert report.startswith("Found 1 accessibility violations:\n")


def test_s4_full_report_equals_string_equivalent():
    resp = rich_response()
    expected = AxeResults(string_equivalent(resp)).generate_report()
    assert AxeResults(resp).generate_report() == expected


def test_s4_filtered_reports_equal_string_equivalent():
    resp = rich_response()
    for vid in ("button-name", "color-contrast", "label"):
        expected = AxeResults(string_equivalent(resp)).generate_report(vid)
        assert AxeResults(resp).generate_report(vid) == expected


def test_s4_every_node_every_violation_full():
    report = AxeResults(rich_response()).generate_report()
    assert targets_of(report) == [
        (1, "#host >>> button"),
        (2, "#plain"),
        (3, "iframe#f, #outer >>> #inner >>> a.link"),
        (1, "#only"),
        (2, "#h1 >>> span, div.x, #h2 >>> em"),
        (1, "input#a, input#b"),
    ]


def test_s4_filtered_by_id_second_violation():
    report = AxeResults(rich_response()).generate_report("color-contrast")
    assert targets_of(report) == [(1, "#only"), (2, "#h1 >>> span, div.x, #h2 >>> em")]
    assert "Found" not in report


def test_s4_filtered_by_id_first_violation():
    report = AxeResults(rich_response()).generate_report(violation_id="button-name")
    assert targets_of(report) == [
        (1, "#host >>> button"),
        (2, "#plain"),
        (3, "iframe#f, #outer >>> #inner >>> a.link"),
    ]


def test_s4_unknown_id_gives_empty_report():
    assert AxeResults(rich_response()).generate_report("nope") == ""


def test_s4_header_count_and_messages_kept():
    report = AxeResults(rich_response()).generate_report()
    assert report.startswith("Found 3 accessibility violations:\n")
    assert "\n\t1)\tTarget: #host >>> button\n\t\tSnippet: <button></button>\n\t\tMessages:\n\t\t* all msg\n\t\t* Element does not have inner text\n\t\t* no title\n\t\t* none msg" in report


def test_s4_repeated_generation_stable():
    results = AxeResults(rich_response())
    first = results.generate_report()
    filtered = results.generate_report("label")
    assert results.generate_report() == first
    assert results.generate_report("label") == filtered
    assert results.generate_report("color-contrast") == AxeResults(rich_response()).generate_report("color-contrast")


def test_s4_shadow_node_among_many_nodes_numbering():
    nodes = [make_node(["#n%d" % i]) for i in range(1, 5)]
    nodes.insert(2, make_node([["#sh", "x"]]))
    report = AxeResults(make_response([make_violation("r", nodes)])).generate_report()
    assert targets_of(report) == [(1, "#n1"), (2, "#n2"), (3, "#sh >>> x"), (4, "#n3"), (5, "#n4")]


def test_s5_response_not_modified():
    resp = rich_response()
    before = copy.deepcopy(resp)
    results = AxeResults(resp)
    results.generate_report()
    results.generate_report("color-contrast")
    assert resp == before
    assert results.response == before
    t = resp["violations"][0]["nodes"][0]["target"]
    assert type(t) is list and type(t[0]) is list
    assert t[0] == ["#host", "button"]


def test_s5_violations_count_and_snapshot():
    results = AxeResults(rich_response())
    results.generate_report()
    assert results.violations_count == 3
    assert results.generate_snapshot() == "button-name (critical) : 3\ncolor-contrast (serious) : 2\nlabel (minor) : 1"


def test_s5_saved_json_keeps_nested_lists(tmp_path):
    resp = rich_response()
    before = copy.deepcopy(resp)
    results = AxeResults(resp)
    results.generate_report()
    path = tmp_path / "out.json"
    results.save_to_file(path)
    data = json.loads(path.read_text())
    assert data == before
    assert data["violations"][1]["nodes"][1]["target"] == [["#h1", "span"], "div.x", ["#h2", "em"]]


def test_s5_saved_json_violations_only(tmp_path):
    resp = rich_response()
    before = copy.deepcopy(resp)
    results = AxeResults(resp)
    results.generate_report("button-name")
    path = tmp_path / "v.json"
    results.save_to_file(str(path), violations_only=True)
    data = json.loads(path.read_text())
    assert data == {"violations": before["violations"]}
    assert data["violations"][0]["nodes"][0]["target"] == [["#host", "button"]]
    assert resp == before


def test_s5_report_after_save_unchanged(tmp_path):
    results = AxeResults(rich_response())
    first = results.generate_report()
    results.save_to_file(tmp_path / "r.json")
    assert results.generate_report() == first
