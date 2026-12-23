from axe_playwright_python.base import AxeResults


def test_report_shadow_dom_target():
    results = AxeResults(
        {
            "violations": [
                {
                    "id": "button-name",
                    "impact": "critical",
                    "description": "Ensure buttons have discernible text",
                    "help": "Buttons must have discernible text",
                    "helpUrl": "https://example.com/button-name",
                    "tags": ["wcag2a"],
                    "nodes": [
                        {
                            "target": [["#host", "button"]],
                            "html": "<button></button>",
                            "any": [{"message": "Element does not have inner text"}],
                        }
                    ],
                }
            ]
        }
    )
    report = results.generate_report()
    assert "Target: #host >>> button" in report
