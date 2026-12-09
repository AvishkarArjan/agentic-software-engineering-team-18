"""Focused tests for the Task 1 sliding-window context policy."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from mini_agent.policies import FullReplay, Message, POLICIES
from task1_short_term.policies import SlidingWindow


ROOT = Path(__file__).resolve().parents[1]


def make_policy(keep_last: int | None = None):
    events: list[dict] = []
    ctx = SimpleNamespace(log=events.append)
    policy = SlidingWindow(ctx) if keep_last is None else SlidingWindow(ctx, keep_last=keep_last)
    return policy, events


def history_with_steps(count: int) -> list[Message]:
    messages = [
        Message(role="system", content="system prompt", kind="system"),
        Message(role="user", content="original task", kind="task"),
        Message(role="user", content="remembered context", kind="memory"),
    ]
    for number in range(1, count + 1):
        messages.extend(
            [
                Message(role="assistant", content=f"answer {number}", kind="assistant", step=number),
                Message(role="tool", content=f"result {number}", kind="observation",
                        tool_call_id=f"call-{number}", step=number),
            ]
        )
    return messages


def test_system_task_and_memory_are_always_preserved():
    policy, _ = make_policy(keep_last=1)
    history = history_with_steps(3)

    prepared = policy.prepare(history, step=4)

    assert [m for m in prepared if m.kind in {"system", "task", "memory"}] == history[:3]


def test_default_keeps_exactly_latest_six_distinct_steps():
    policy, _ = make_policy()
    history = history_with_steps(8)

    prepared = policy.prepare(history, step=9)

    assert policy.keep_last == 6
    assert {m.step for m in prepared if m.kind not in {"system", "task", "memory"}} == {
        3, 4, 5, 6, 7, 8
    }


def test_custom_keep_last_value_is_respected():
    policy, _ = make_policy(keep_last=2)

    prepared = policy.prepare(history_with_steps(4), step=5)

    assert {m.step for m in prepared if m.kind not in {"system", "task", "memory"}} == {3, 4}


@pytest.mark.parametrize("value", [0, -1, True, 1.5, "2"])
def test_keep_last_rejects_invalid_values(value):
    policy, _ = make_policy()
    with pytest.raises(ValueError, match="keep_last must be a positive integer"):
        SlidingWindow(policy.ctx, keep_last=value)


def test_step_is_kept_or_dropped_as_a_whole_including_tool_pairs_and_nudge():
    policy, _ = make_policy(keep_last=1)
    older_calls = [
        {"id": "old-a", "type": "function", "function": {"name": "read", "arguments": "{}"}},
        {"id": "old-b", "type": "function", "function": {"name": "search", "arguments": "{}"}},
    ]
    newest_calls = [
        {"id": "new-a", "type": "function", "function": {"name": "read", "arguments": "{}"}},
        {"id": "new-b", "type": "function", "function": {"name": "search", "arguments": "{}"}},
    ]
    history = [
        Message("system", "sys", "system"),
        Message("user", "task", "task"),
        Message("assistant", kind="assistant", tool_calls=older_calls, step=1),
        Message("tool", "old result a", "observation", tool_call_id="old-a", step=1),
        Message("tool", "old result b", "observation", tool_call_id="old-b", step=1),
        Message("user", "old nudge", "observation", step=1),
        Message("assistant", kind="assistant", tool_calls=newest_calls, step=2),
        Message("tool", "new result a", "observation", tool_call_id="new-a", step=2),
        Message("tool", "new result b", "observation", tool_call_id="new-b", step=2),
        Message("user", "new nudge", "observation", step=2),
    ]

    prepared = policy.prepare(history, step=3)
    retained_interaction = [m for m in prepared if m.kind not in {"system", "task", "memory"}]

    assert retained_interaction == history[6:]
    assert [call["id"] for call in retained_interaction[0].tool_calls] == ["new-a", "new-b"]
    assert {m.tool_call_id for m in retained_interaction if m.role == "tool"} == {"new-a", "new-b"}
    assert retained_interaction[-1].content == "new nudge"
    assert all(m.step != 1 for m in retained_interaction)


def test_fewer_than_k_steps_are_all_kept_and_no_interaction_steps_is_valid():
    policy, events = make_policy(keep_last=4)
    history = history_with_steps(2)
    prepared = policy.prepare(history, step=3)
    assert prepared == history

    anchors_only = history[:3]
    assert policy.prepare(anchors_only, step=1) == anchors_only
    assert events[-1]["dropped_steps"] == []
    assert events[-1]["dropped_messages"] == []


def test_output_order_content_and_input_history_are_unchanged():
    policy, _ = make_policy(keep_last=2)
    history = history_with_steps(4)
    original_snapshot = [
        (m.role, m.content, m.kind, list(m.tool_calls), m.tool_call_id, m.step) for m in history
    ]

    prepared = policy.prepare(history, step=5)

    assert prepared == history[:3] + history[7:]
    assert [(m.role, m.content, m.kind, list(m.tool_calls), m.tool_call_id, m.step) for m in history] == original_snapshot
    assert all(m.kind != "summary" for m in prepared)
    assert len(prepared) == len(history[:3]) + 4


def test_drop_reporting_is_per_call_and_stats_are_cumulative():
    policy, events = make_policy(keep_last=1)
    history = history_with_steps(3)

    policy.prepare(history, step=4)
    policy.prepare(history, step=5)

    assert len(events) == 2
    for event, call_step in zip(events, (4, 5)):
        assert event["type"] == "policy_window"
        assert event["reporting_scope"] == "this_prepare_call_only"
        assert event["prepare_step"] == call_step
        assert event["dropped_steps"] == [1, 2]
        assert len(event["dropped_messages"]) == 4
    stats = policy.stats()
    assert stats["total_dropped_messages_across_calls"] == 8
    assert stats["unique_dropped_steps"] == [1, 2]
    assert stats["last_call_dropped_steps"] == [1, 2]


def test_registration_and_runner_extra_module_smoke_test(tmp_path: Path):
    assert POLICIES["sliding_window"] is SlidingWindow

    run_dir = tmp_path / "smoke-runs"
    result_path = tmp_path / "smoke-results.json"
    command = [
        sys.executable,
        "-m",
        "mini_agent.runner",
        "explore",
        "--policy",
        "sliding_window",
        "--extra-modules",
        "task1_short_term/policies.py",
        "--policy-options",
        json.dumps({"keep_last": 2}),
        "--model",
        "fake",
        "--runs",
        "1",
        "--limit",
        "1",
        "--cache-mode",
        "off",
        "--run-dir",
        str(run_dir),
        "--out",
        str(result_path),
    ]
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)

    assert completed.returncode == 0, completed.stdout + completed.stderr
    results = json.loads(result_path.read_text(encoding="utf-8"))
    assert results["config"]["policy"] == "sliding_window"
    assert json.loads(results["config"]["policy_options"]) == {"keep_last": 2}
    assert results["summary"]["rows"] == 1
    assert results["rows"][0]["policy_stats"]["keep_last"] == 2
    task_dir = next(run_dir.glob("*_run1")) / results["rows"][0]["task_id"]
    logged_events = [
        json.loads(line)
        for line in (task_dir / "llm.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    policy_events = [event for event in logged_events if event.get("type") == "policy_window"]
    assert policy_events
    assert all(event["keep_last"] == 2 for event in policy_events)


def test_p0_full_replay_remains_registered_and_sends_full_history():
    history = history_with_steps(3)
    policy, _ = make_policy()
    p0 = FullReplay(policy.ctx)

    prepared = p0.prepare(history, step=4)

    assert POLICIES["full_replay"] is FullReplay
    assert prepared == history
    assert prepared is not history
