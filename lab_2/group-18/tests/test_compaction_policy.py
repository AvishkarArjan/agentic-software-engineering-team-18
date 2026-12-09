"""Deterministic tests for P3 compaction; no Gateway access is required."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from mini_agent.policies import Message, POLICIES, PolicyContext
from task1_short_term.compaction import Compaction, REQUIRED_SECTIONS


ROOT = Path(__file__).resolve().parents[1]
VALID_SUMMARY = (
    "## Current State\nA concrete current state.\n\n"
    "## Next Steps\nA concrete next step.\n\n"
    "## Important Learnings\nA concrete learning."
)


class FakeLLM:
    def __init__(self, answer: str = VALID_SUMMARY):
        self.answer = answer
        self.calls: list[dict] = []

    def chat(self, messages, **kwargs):
        self.calls.append({"messages": copy.deepcopy(messages), **kwargs})
        if isinstance(self.answer, Exception):
            raise self.answer
        return SimpleNamespace(content=self.answer, tool_calls=[], finish_reason="stop")


class FakeNotes:
    def __init__(self, initial: str = ""):
        self.value = initial
        self.writes: list[str] = []
        self.read_count = 0
        self.on_write = None

    def read(self):
        self.read_count += 1
        return self.value

    def write(self, value: str):
        self.writes.append(value)
        self.value = self.on_write(value) if self.on_write else value


def make_policy(*, answer=VALID_SUMMARY, notes: FakeNotes | None = None, **options):
    llm = FakeLLM(answer)
    notes = notes or FakeNotes()
    events: list[dict] = []
    ctx = PolicyContext(llm=llm, notes_read=notes.read, notes_write=notes.write, log=events.append)
    defaults = {"token_threshold": 1, "context_limit": 8000}
    defaults.update(options)
    return Compaction(ctx, **defaults), llm, notes, events


def history(*, count: int = 4, text_size: int = 20) -> list[Message]:
    messages = [
        Message("system", "system prompt", "system"),
        Message("user", "original task", "task"),
        Message("user", "memory retained", "memory"),
    ]
    for step in range(1, count + 1):
        detail = " ".join(f"token{index}" for index in range(text_size))
        messages.extend([
            Message("assistant", f"step {step} {detail}", "assistant", step=step),
            Message("user", f"observation {step}", "observation", step=step),
        ])
    return messages


def step_ids(messages):
    return {message.step for message in messages if message.kind not in {"system", "task", "memory", "summary"}}


def test_registered_and_defaults_match_approved_configuration():
    policy, _, _, _ = make_policy(token_threshold=7500, context_limit=8000)
    assert POLICIES["compaction"] is Compaction
    assert (policy.token_threshold, policy.context_limit, policy.keep_recent_steps) == (7500, 8000, 2)
    assert (policy.summary_max_tokens, policy.summary_input_budget) == (1000, 6500)
    default_policy = Compaction(policy.ctx)
    assert (default_policy.token_threshold, default_policy.context_limit) == (7500, 8000)
    assert default_policy.summary_input_budget == 6500


@pytest.mark.parametrize("value", [0, -1, True, 1.5, "7500"])
def test_invalid_numeric_options_are_rejected(value):
    with pytest.raises(ValueError):
        make_policy(token_threshold=value)


def test_below_threshold_does_not_attempt_compaction_and_returns_same_messages():
    messages = history(count=3)
    policy, llm, _, events = make_policy(token_threshold=100000)
    result = policy.prepare(messages, step=4)
    assert result == messages and result is not messages
    assert llm.calls == [] and events == []
    assert policy.stats()["compaction_attempts"] == 0


def test_threshold_is_based_on_message_estimate_plus_tool_allowance():
    messages = history(count=3, text_size=400)
    estimate = sum(message.tokens for message in messages) + 900
    below, llm_below, *_ = make_policy(token_threshold=estimate + 1)
    below.prepare(messages, step=4)
    assert not llm_below.calls
    at_threshold, llm_at, _, events = make_policy(token_threshold=estimate - 899)
    at_threshold.prepare(messages, step=4)
    assert len(llm_at.calls) == 1
    assert events[-1]["estimated_agent_context_tokens_before"] >= estimate


def test_summary_receives_only_older_steps_plus_instructions_and_keeps_stable_recent_context():
    messages = history(count=4)
    before = copy.deepcopy(messages)
    policy, llm, notes, events = make_policy(token_threshold=1)
    outgoing = policy.prepare(messages, step=5)

    assert len(llm.calls) == 1
    request = llm.calls[0]["messages"]
    assert len(request) == 2 and {message["role"] for message in request} == {"system", "user"}
    payload = json.loads(request[1]["content"].split("\n", 1)[1])
    assert [group["step"] for group in payload] == [1, 2]
    assert "system prompt" not in request[1]["content"]
    assert "original task" not in request[1]["content"]
    assert "memory retained" not in request[1]["content"]
    assert [message for message in outgoing if message.kind in {"system", "task", "memory"}] == messages[:3]
    assert step_ids(outgoing) == {3, 4}
    summary = next(message for message in outgoing if message.kind == "summary")
    assert summary.content == notes.value == VALID_SUMMARY
    assert messages == before
    assert events[-1]["success"] is True
    assert events[-1]["retained_steps"] == [3, 4]
    assert events[-1]["removed_steps"] == [1, 2]
    assert events[-1]["exact_readback_used"] is True


def test_summary_request_budget_counts_exact_request_and_fails_closed_over_6500():
    messages = history(count=4, text_size=8000)
    policy, llm, notes, events = make_policy(token_threshold=1, context_limit=8000)
    source = copy.deepcopy(messages)
    outgoing = policy.prepare(messages, step=5)
    event = events[-1]
    assert outgoing == messages and messages == source
    assert event["summary_input_tokens"] > 6500
    assert "exceeds budget" in event["failure_reason"]
    assert "threshold was not lowered" in event["failure_reason"]
    assert not llm.calls and not notes.writes
    assert policy.stats()["compaction_failures"] == 1


def test_summary_request_budget_uses_sent_instructions_and_serialized_group_data():
    policy, *_ = make_policy()
    groups = [{"step": 9, "messages": [{"role": "assistant", "content": "old"}]}]
    request = policy._summary_request(groups)
    expected = policy._request_tokens(request)
    assert policy._request_tokens(request) == expected
    assert "Current State" in request[0]["content"]
    assert json.loads(request[1]["content"].split("\n", 1)[1]) == groups


@pytest.mark.parametrize("summary", [
    "## Current State\nstate\n## Next Steps\nnext",
    "## Next Steps\nnext\n## Current State\nstate\n## Important Learnings\nlearned",
    "## Current State\n\n## Next Steps\nnext\n## Important Learnings\nlearned",
    "## Current State\nstate\n## Next Steps\nnext\n## Important Learnings\nlearned\n## Extra\nno",
    "## Current State\nstate\n## Current State\ndup\n## Next Steps\nnext\n## Important Learnings\nlearned",
])
def test_malformed_or_incomplete_summary_fails_closed(summary):
    messages = history(count=4)
    policy, llm, notes, events = make_policy(answer=summary)
    original = copy.deepcopy(messages)
    assert policy.prepare(messages, 5) == messages
    assert messages == original and len(llm.calls) == 1
    assert not notes.writes
    assert "summary validation failed" in events[-1]["failure_reason"]


def test_legacy_fake_model_sections_are_normalized_to_exact_required_names():
    legacy = "STATE: state\nNEXT STEPS: next\nLEARNINGS: learning"
    messages = history(count=4)
    policy, _, notes, _ = make_policy(answer=legacy)
    outgoing = policy.prepare(messages, 5)
    text = next(message.content for message in outgoing if message.kind == "summary")
    assert [line[3:] for line in text.splitlines() if line.startswith("## ")] == list(REQUIRED_SECTIONS)
    assert notes.value == text


def test_old_tool_call_and_all_results_are_summarized_as_one_complete_step():
    calls = [
        {"id": "old-a", "type": "function", "function": {"name": "read_file", "arguments": "{}"}},
        {"id": "old-b", "type": "function", "function": {"name": "search_code", "arguments": "{}"}},
    ]
    messages = [Message("system", "sys", "system"), Message("user", "task", "task")]
    messages.extend([
        Message("assistant", kind="assistant", tool_calls=calls, step=1),
        Message("tool", "result a", "observation", tool_call_id="old-a", step=1),
        Message("tool", "result b", "observation", tool_call_id="old-b", step=1),
    ])
    for step in (2, 3):
        messages.append(Message("assistant", f"recent {step}", "assistant", step=step))
    policy, llm, _, _ = make_policy()
    policy.prepare(messages, 4)
    serialized = llm.calls[0]["messages"][1]["content"]
    assert "old-a" in serialized and "old-b" in serialized
    assert "result a" in serialized and "result b" in serialized


@pytest.mark.parametrize("bad_history", [
    [Message("tool", "orphan", "observation", tool_call_id="x", step=1)],
    [Message("assistant", kind="assistant", tool_calls=[{"id": "x", "function": {"name": "f", "arguments": "{}"}}], step=1)],
    [
        Message("assistant", kind="assistant", tool_calls=[{"id": "x", "function": {"name": "f", "arguments": "{}"}}], step=1),
        Message("tool", "result", "observation", tool_call_id="x", step=2),
    ],
])
def test_invalid_tool_groups_fail_closed(bad_history):
    messages = [Message("system", "sys", "system"), Message("user", "task", "task")] + bad_history
    policy, llm, notes, events = make_policy()
    original = copy.deepcopy(messages)
    assert policy.prepare(messages, 2) == messages
    assert messages == original and not llm.calls and not notes.writes
    assert "tool-call/result grouping" in events[-1]["failure_reason"]


def test_unknown_existing_notes_are_never_overwritten():
    notes = FakeNotes("existing user notes")
    messages = history(count=4)
    policy, llm, _, events = make_policy(notes=notes)
    assert policy.prepare(messages, 5) == messages
    assert notes.value == "existing user notes" and notes.writes == [] and llm.calls == []
    assert "unknown or externally changed" in events[-1]["failure_reason"]


def test_externally_changed_owned_notes_fail_closed_on_later_compaction():
    notes = FakeNotes()
    policy, llm, _, events = make_policy(notes=notes)
    first = history(count=4)
    policy.prepare(first, 5)
    calls_after_first = len(llm.calls)
    notes.value = "external edit"
    changed = history(count=5)
    assert policy.prepare(changed, 6) == changed
    assert len(llm.calls) == calls_after_first
    assert "unknown or externally changed" in events[-1]["failure_reason"]


def test_readback_is_verified_and_exact_text_is_used():
    notes = FakeNotes()
    notes.on_write = lambda value: value + "\nexternal alteration"
    messages = history(count=4)
    policy, _, _, events = make_policy(notes=notes)
    assert policy.prepare(messages, 5) == messages
    assert "read-back differs" in events[-1]["failure_reason"]


def test_summary_generation_and_notes_callback_failures_preserve_original_history():
    messages = history(count=4)
    policy, _, notes, events = make_policy(answer=RuntimeError("model down"))
    original = copy.deepcopy(messages)
    assert policy.prepare(messages, 5) == messages and messages == original
    assert "summary generation failed" in events[-1]["failure_reason"]

    notes = FakeNotes()
    notes.write = lambda _value: (_ for _ in ()).throw(OSError("disk full"))
    policy, _, _, events = make_policy(notes=notes)
    assert policy.prepare(messages, 5) == messages
    assert "scratchpad write/read-back failed" in events[-1]["failure_reason"]


def test_summary_output_cap_and_final_agent_context_budget_fail_closed():
    long_summary = VALID_SUMMARY + "\n" + ("extra " * 2000)
    messages = history(count=4)
    policy, _, notes, events = make_policy(
        answer=long_summary, summary_max_tokens=10, summary_completion_reserve=10,
    )
    assert policy.prepare(messages, 5) == messages
    assert "exceeds summary_max_tokens" in events[-1]["failure_reason"]
    assert not notes.writes

    messages = history(count=4, text_size=500)
    policy, _, notes, events = make_policy(context_limit=8000, tool_schema_allowance=7000)
    assert policy.prepare(messages, 5) == messages
    assert "final outgoing context exceeds" in events[-1]["failure_reason"]
    assert not notes.writes


def test_failed_attempt_is_logged_once_and_stats_report_counts_and_reason():
    messages = history(count=4, text_size=8000)
    policy, _, _, events = make_policy(context_limit=8000)
    policy.prepare(messages, 5)
    policy.prepare(messages, 6)
    stats = policy.stats()
    assert len(events) == 1
    assert stats["compaction_attempts"] == stats["compaction_failures"] == 1
    assert stats["compaction_successes"] == 0
    assert stats["last_compaction"]["failure_reason"]


def test_success_stats_and_event_include_token_estimates_and_step_counts():
    messages = history(count=4)
    policy, _, _, events = make_policy()
    policy.prepare(messages, 5)
    event, stats = events[-1], policy.stats()
    assert event["type"] == "policy_compaction" and event["success"]
    assert event["summary_input_tokens"] is not None
    assert event["context_message_tokens_before"] != event["context_message_tokens_after"]
    assert stats["compaction_attempts"] == stats["compaction_successes"] == 1
    assert stats["compaction_failures"] == 0


def test_repeated_prepare_does_not_resummarize_old_source_history():
    messages = history(count=4)
    policy, llm, _, _ = make_policy()
    first = policy.prepare(messages, 5)
    extended = messages + [Message("assistant", "new step", "assistant", step=5)]
    second = policy.prepare(extended, 6)
    assert len(llm.calls) == 2
    assert step_ids(second) == {4, 5}
    assert any(message.kind == "summary" for message in second)
    assert first[0] is messages[0]
    assert len(messages) == 11


def test_owned_summary_is_reused_without_recompacting_when_no_older_steps_remain():
    messages = history(count=4)
    policy, llm, _, _ = make_policy()
    first = policy.prepare(messages, 5)
    outgoing_with_two_steps = first + [Message("assistant", "step 5", "assistant", step=5)]
    second = policy.prepare(outgoing_with_two_steps, 6)
    calls_after_second = len(llm.calls)
    outgoing_with_only_two = [message for message in second if message.step in {4, 5} or message.kind in {"system", "task", "memory", "summary"}]
    third = policy.prepare(outgoing_with_only_two, 7)
    assert len(llm.calls) == calls_after_second
    assert any(message.kind == "summary" for message in third)
    assert step_ids(third) == {4, 5}


def test_runner_extra_module_smoke_with_fake_model_and_compaction(tmp_path: Path):
    run_dir = tmp_path / "p3-smoke-runs"
    result_path = tmp_path / "p3-smoke-results.json"
    options = {"token_threshold": 1, "context_limit": 8000}
    command = [
        sys.executable, "-m", "mini_agent.runner", "explore",
        "--policy", "compaction", "--extra-modules", "task1_short_term/compaction.py",
        "--policy-options", json.dumps(options), "--model", "fake", "--runs", "1", "--limit", "1",
        "--cache-mode", "off", "--run-dir", str(run_dir), "--out", str(result_path),
    ]
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    results = json.loads(result_path.read_text(encoding="utf-8"))
    assert results["config"]["policy"] == "compaction"
    assert json.loads(results["config"]["policy_options"]) == options
    assert results["rows"]
    assert results["rows"][0]["policy_stats"]["policy"] == "compaction"
    task_dir = next(run_dir.glob("*_run1")) / results["rows"][0]["task_id"]
    log = [json.loads(line) for line in (task_dir / "llm.jsonl").read_text().splitlines() if line.strip()]
    assert any(event.get("type") == "policy_compaction" for event in log)
