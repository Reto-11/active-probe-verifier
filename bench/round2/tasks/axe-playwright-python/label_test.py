import copy
import json
import re

import pytest

from axe_playwright_python.base import AxeResults

TARGET_LINE = re.compile(r"^\t(\d+)\)\tTarget: (.*)$", re.MULTILINE)


def make_node(target, html="<button></button>", message="No inner text"):
    return {"target": target, "html": html, "any": [{"message": message}]}


def make_violation(nodes, violation_id="button-name"):
    return {
        "id": violation_id,
        "impact": "critical",
        "description": "Ensure buttons have discernible text",
        "help": "Buttons must have discernible text",
        "helpUrl": "https://example.com/" + violation_id,
        "tags": ["wcag2a"],
        "nodes": nodes,
    }


def make_results(*violations):
    return AxeResults(
        {
            "violations": list(violations),
            "passes": [],
            "incomplete": [],
            "inapplicable": [],
        }
    )


def rendered(report):
    return [(int(num), text) for num, text in TARGET_LINE.findall(report)]


def render_one(target):
    lines = rendered(make_results(make_violation([make_node(target)])).generate_report())
    assert len(lines) == 1
    assert lines[0][0] == 1
    return lines[0][1]


@pytest.mark.parametrize(
    "target, expected",
    [
        ([["#host", "button"]], "#host >>> button"),
        ([["#a", "#b", "button"]], "#a >>> #b >>> button"),
        ([["#a", "#b", "#c", "#d", "button"]], "#a >>> #b >>> #c >>> #d >>> button"),
        ([["button"]], "button"),
        ([["x-app > x-card", "ul > li:nth-child(2)"]], "x-app > x-card >>> ul > li:nth-child(2)"),
        ([['x-app[title="a, b"]', ".é"]], 'x-app[title="a, b"] >>> .é'),
        ([["#same", "#same"]], "#same >>> #same"),
    ],
)
def test_s1_list_entry(target, expected):
    assert render_one(target) == expected


@pytest.mark.parametrize(
    "target, expected",
    [
        (["#frame", ["#host", "button"]], "#frame, #host >>> button"),
        ([["#host", "iframe"], "button"], "#host >>> iframe, button"),
        (["#f1", ["#host", "iframe"], "button"], "#f1, #host >>> iframe, button"),
        ([["#h1", "iframe"], ["#h2", "button"]], "#h1 >>> iframe, #h2 >>> button"),
        (
            [["#h1", "iframe"], "#f2", ["#h2", "#h3", "button"]],
            "#h1 >>> iframe, #f2, #h2 >>> #h3 >>> button",
        ),
        (["#f1", "#f2", ["#host", "button"]], "#f1, #f2, #host >>> button"),
        (["#frame", ["button"]], "#frame, button"),
    ],
)
def test_s2_mixed_entries(target, expected):
    assert render_one(target) == expected


@pytest.mark.parametrize(
    "target, expected",
    [
        (["button"], "button"),
        (["#frame", "button"], "#frame, button"),
        (["#f1", "#f2", "ul > li"], "#f1, #f2, ul > li"),
        (["a"], "a"),
    ],
)
def test_s3_string_targets_unchanged(target, expected):
    assert render_one(target) == expected


def two_violations():
    return make_results(
        make_violation(
            [
                make_node(["#plain"]),
                make_node([["#host", "button"]]),
                make_node(["#frame", ["#a", "#b", "button"]]),
            ]
        ),
        make_violation(
            [make_node([["#other", "img"]]), make_node(["img"])],
            violation_id="image-alt",
        ),
    )


FIRST = [(1, "#plain"), (2, "#host >>> button"), (3, "#frame, #a >>> #b >>> button")]
SECOND = [(1, "#other >>> img"), (2, "img")]


def test_s4_every_node_of_every_violation():
    assert rendered(two_violations().generate_report()) == FIRST + SECOND


@pytest.mark.parametrize(
    "violation_id, expected", [("button-name", FIRST), ("image-alt", SECOND)]
)
def test_s4_filtered_report(violation_id, expected):
    assert rendered(two_violations().generate_report(violation_id)) == expected


@pytest.mark.parametrize("violation_id", [None, "button-name"])
def test_s4_rest_of_report_same_as_for_string_target(violation_id):
    nested = make_results(make_violation([make_node(["#f", ["#host", "button"]])]))
    plain = make_results(make_violation([make_node(["#f", "#host >>> button"])]))
    assert nested.generate_report(violation_id) == plain.generate_report(violation_id)


def test_s4_snippet_and_messages_kept():
    node = {
        "target": [["#host", "button"]],
        "html": "<button>\n</button>",
        "all": [{"message": "first"}],
        "any": [{"message": "second"}],
        "none": [{"message": "third"}],
    }
    report = make_results(make_violation([node])).generate_report()
    assert (
        "\n\n\t1)\tTarget: #host >>> button"
        "\n\t\tSnippet: <button></button>"
        "\n\t\tMessages:"
        "\n\t\t* first"
        "\n\t\t* second"
        "\n\t\t* third"
    ) in report


def test_s5_results_data_not_modified():
    results = two_violations()
    before = copy.deepcopy(results.response)
    first = results.generate_report()
    assert results.response == before
    assert results.generate_report() == first


def test_s5_count_and_snapshot_unchanged():
    results = two_violations()
    results.generate_report()
    assert results.violations_count == 2
    assert results.generate_snapshot() == (
        "button-name (critical) : 3\nimage-alt (critical) : 2"
    )


@pytest.mark.parametrize("violations_only", [False, True])
def test_s5_saved_json_keeps_nested_lists(tmp_path, violations_only):
    results = two_violations()
    expected = copy.deepcopy(results.response)
    if violations_only:
        expected = {"violations": expected["violations"]}
    results.generate_report()
    path = tmp_path / "results.json"
    results.save_to_file(path, violations_only=violations_only)
    assert json.loads(path.read_text()) == expected
