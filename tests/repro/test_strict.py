"""The strict reproduction stage: values shown on failure, only the report's values, no weak checks, and a failure on
the buggy code that looks like the reported one."""
from autose.repo_index import build_index
from autose.repro import reproduce
from autose.repro.strict import kinds, symptom, with_values

from tests.patch.test_enforce import SHAPE_AGENT, SHAPE_REPORT, SHAPE_TRACE, Scripted, _tests, repo  # noqa: F401


def test_asserts_are_rewritten_to_show_their_values():
    code = with_values("x = 2\nassert x + 1 == 4\nassert x")
    assert "'got %r, expected %r' % (_v0, _v1)" in code and "'got %r' % (_v2,)" in code
    ns = {}
    try:
        exec(code, ns)
    except AssertionError as e:
        assert str(e) == "got 3, expected 4"
    assert with_values("assert x == 1, 'kept'") == "assert x == 1, 'kept'"      # an existing message stays


def test_each_assert_is_classified_against_the_report():
    report = "area() returns 5 instead of 6"
    assert kinds("assert a.area() == 6", report) == ["value_from_report"]
    assert kinds("assert a.area() == 20", report) == ["invented_value"]
    assert kinds("assert a.area() is not None\nassert 6 in xs\nassert isinstance(a, int)", report) == ["weak"] * 3
    assert kinds("a.area()", report) == ["no_assert"]
    rewritten = with_values("assert a.area() == 6\nassert a.area() == 20\nassert isinstance(a, int)")
    assert kinds(rewritten, report) == ["value_from_report", "invented_value", "weak"]   # same kinds once rewritten


def test_a_failure_must_look_like_the_reported_one():
    report = "Shape(2, 3).area() returns 5; expected 6. It can also raise ZeroDivisionError."
    assert symptom({"error": "AssertionError: got 5, expected 6"}, "5", report) == "reported_value"
    assert symptom({"error": "AssertionError: got 7, expected 6"}, "5", report) is None
    assert symptom({"error": "ZeroDivisionError: division by zero", "frames": ["pkg/shape.py"]}, "5", report) == "reported_error"
    assert symptom({"error": "KeyError: 'w'", "frames": ["pkg/shape.py"]}, "5", report) is None


def test_the_strict_stage_keeps_only_tests_that_state_the_reports_values(repo):
    good = "from pkg.shape import Shape\nassert Shape(2, 3).area() == 6"
    llm = Scripted([
        _tests(("report_case", good),
               ("invented", "from pkg.shape import Shape\nassert Shape(4, 5).area() == 20"),
               ("weak", "from pkg.shape import Shape\nassert isinstance(Shape(2, 3).area(), str)")),
        _tests(("again", good), ("split", "from pkg.shape import Shape\ns = Shape(2, 3)\nassert s.area() == 6")),
    ])
    res = reproduce("toy/toy", SHAPE_REPORT, SHAPE_AGENT, build_index(repo, "x"), repo, llm, SHAPE_TRACE,
                    log=lambda m: None, strict=True)
    assert [t["name"] for t in res["kept"]] == ["report_case", "split"] and res["strict"]
    assert res["rejected_by_reason"] == {"asserts a value the report does not state": 1, "weak check": 1, "duplicate": 1}
    assert all(t["symptom"] == "reported_value" and "got %r" in t["code"] for t in res["kept"])
    assert res["kept"][0]["before"].startswith("AssertionError: got 5, expected 6")
    assert "Assert only values the report itself states" in llm.seen[0][0]["content"]
    assert "assert only values the report states" in llm.seen[1][-1]["content"]
