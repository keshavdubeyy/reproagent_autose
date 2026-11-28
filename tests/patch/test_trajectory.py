"""The tool mode's trajectory: every turn and tool call is recorded with its outcome, and recording
it changes nothing the model sees or the loop keeps."""
from autose.patch import trajectory
from autose.patch.loop import patch_instance
from autose.repo_index import build_index

from tests.patch.test_enforce import AGENT, CAUSE, REPORT, TRACE, Scripted, _call, _prof, repo  # noqa: F401

SCRIPT = [
    _call("view_code", function="total"),                                       # code already in the prompt
    _call("replace", function="total", old="return s - 1", new="return s"),      # no cause yet: refused
    _call("state_cause", **CAUSE),
    _call("replace", function="total", old="return s - 9", new="return s"),      # old does not match
    "I think the fix is easy.",                                                  # no tool call: nudged
    _call("replace", function="total", old="return s - 1", new="return s - 2"),  # wrong fix
    _call("view_code", function="total"),
    _call("view_code", function="total"),                                        # same code again
    _call("submit"),                                                             # checked, then refused
    _call("run_check"),                                                          # nothing new to check
    _call("replace", function="total", old="return s - 2", new="return s"),
    _call("run_check"),                                                          # confirmed: stops here
]


def _run(repo):
    llm = Scripted(list(SCRIPT))
    res = patch_instance("toy/toy", REPORT, AGENT, build_index(repo, "x"), repo, llm, TRACE, log=lambda m: None,
                         profile=_prof(tool_steps=18))
    return res, llm


def test_every_turn_is_recorded_with_its_outcome(repo):
    res, _ = _run(repo)
    tr = res["trajectory"]
    assert tr["stop"] == "fixed_at_check" and tr["tool_steps"] == 18 and len(tr["turns"]) == len(SCRIPT)
    outcomes = [c["outcome"] for t in tr["turns"] for c in t["calls"]]
    assert outcomes == ["view_in_prompt", "edit_refused_no_cause", "cause_recorded", "edit_error", "edit_applied",
                        "view", "view_repeat", "submit_refused", "check_nothing_new", "edit_applied", "check_ran"]
    assert tr["turns"][4]["nudged"] and not tr["turns"][4]["calls"]
    submit = tr["turns"][8]["calls"][0]
    assert submit["check"]["bug_rows_fixed"] == 0 and submit["check"]["became_best"]
    last = tr["turns"][-1]["calls"][0]
    assert last["check"]["confirmed"] and last["check"]["became_best"] and last["code_changed"] is False
    assert tr["turns"][5]["calls"][0]["code_changed"] and tr["turns"][5]["calls"][0]["args"]["new"] == "return s - 2"


def test_the_reader_groups_turns_into_buckets(repo):
    res, _ = _run(repo)
    c = trajectory.counts(res)
    assert c["turns"] == 12 and c["checks"] == 2 and c["edits_applied"] == 2 and c["edits_failed"] == 2
    assert c["buckets"] == {"understanding": 4, "implementation": 4, "control": 2, "feedback": 2}
    assert c["first_edit_turn"] == 5
    assert any("check_ran -> 1/1 bug lines" in l for l in trajectory.turn_lines(res))


def test_recording_does_not_change_the_result(repo):
    res, llm = _run(repo)
    assert res["confirmed"] and res["best"] == 1 and "+    return s\n" in res["diff"]
    assert res["enforcement"]["submits_refused"] == 1 and res["enforcement"]["edits_refused_no_cause"] == 1
    assert len(llm.replies) == 0
