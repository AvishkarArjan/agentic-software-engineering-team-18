"""Deterministic tests for P2 observation shaping; no gateway calls are used."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from mini_agent.policies import FullReplay, Message, POLICIES
from task1_short_term.observation_shaping import ObservationShaping
from task1_short_term.policies import SlidingWindow


ROOT = Path(__file__).resolve().parents[1]


def make_policy(**options):
    events: list[dict] = []
    context = SimpleNamespace(log=events.append)
    return ObservationShaping(context, **options), events


def call(call_id: str, name: str, step: int = 1, arguments: dict | None = None) -> Message:
    return Message(
        role="assistant",
        kind="assistant",
        tool_calls=[{
            "id": call_id,
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments or {})},
        }],
        step=step,
    )


def observation(call_id: str, output: dict, *, step: int = 1, ok: bool = True, **extra) -> Message:
    payload = {"ok": ok}
    payload["output" if ok else "error"] = output
    payload.update(extra)
    return Message(
        role="tool",
        kind="observation",
        content=json.dumps(payload, ensure_ascii=False),
        tool_call_id=call_id,
        step=step,
    )


def decode(message: Message) -> dict:
    return json.loads(message.content or "")


def test_all_messages_steps_order_and_tool_pair_ids_are_preserved():
    policy, _ = make_policy(search_max_matches=1)
    messages = [
        Message("system", "system", "system"),
        Message("user", "task", "task"),
        call("search-1", "search_code", step=4),
        observation("search-1", {"matches": ["a.py:1: one", "b.py:2: two"], "total_matches": 2}, step=4),
        Message("user", "nudge", "observation", step=4),
        Message("assistant", "done", "assistant", step=5),
    ]

    prepared = policy.prepare(messages, step=6)

    assert len(prepared) == len(messages)
    assert [(m.role, m.kind, m.step, m.tool_call_id) for m in prepared] == [
        (m.role, m.kind, m.step, m.tool_call_id) for m in messages
    ]
    assert [m.content for m in prepared[:3]] == [m.content for m in messages[:3]]
    assert prepared[4:] == messages[4:]
    assert decode(prepared[3])["output"]["matches"] == ["a.py:1: one"]


def test_search_results_are_capped_with_counts_and_match_content_markers():
    policy, _ = make_policy(search_max_matches=2, search_match_max_chars=12)
    original_matches = ["src/a.py:10: a long useful line", "src/b.py:20: another long line", "src/c.py:30: third"]
    messages = [call("s", "search_code"), observation(
        "s", {"matches": original_matches, "total_matches": 17, "matches_shown": 3}
    )]

    shaped = decode(policy.prepare(messages, 2)[1])
    output = shaped["output"]

    assert len(output["matches"]) == 2
    assert output["matches"][0].startswith("src/a.py:10:")
    assert "P2 omitted" in output["matches"][0]
    assert output["matches_shown"] == 2
    assert output["matches_omitted_by_policy"] == 1
    assert output["total_matches"] == 17
    assert output["match_content_omitted_chars"] > 0
    assert shaped["truncated"] is True


def test_list_files_caps_paths_and_retains_reported_total():
    policy, _ = make_policy(list_files_max_paths=2)
    messages = [call("l", "list_files"), observation(
        "l", {"files": ["a.py", "b.py", "c.py", "d.py"], "count": 42}
    )]

    payload = decode(policy.prepare(messages, 2)[1])

    assert payload["output"]["files"] == ["a.py", "b.py"]
    assert payload["output"]["count"] == 42
    assert payload["output"]["files_shown"] == 2
    assert payload["output"]["files_omitted_by_policy"] == 2
    assert payload["truncated"] is True


def test_read_file_caps_at_line_boundary_and_preserves_path_range_and_note():
    policy, _ = make_policy(read_file_max_chars=35)
    content = "    1 | first line\n    2 | second line\n    3 | third line\n    4 | fourth line\n"
    messages = [call("r", "read_file"), observation(
        "r", {"path": "src/example.py", "start_line": 1, "content": content,
              "note": "file continues, call read_file again with a higher start_line"}, truncated=True
    )]

    payload = decode(policy.prepare(messages, 2)[1])
    output = payload["output"]
    retained_body = output["content"].split("\n... [P2 omitted", 1)[0]

    assert output["path"] == "src/example.py"
    assert output["start_line"] == 1
    assert output["note"].startswith("file continues")
    assert "    1 | first line" in retained_body
    assert "P2 omitted" in output["content"]
    assert output["content_omitted_chars"] == len(content) - len(retained_body)
    assert output["content_omitted_lines"] >= 1
    assert payload["truncated"] is True


def test_run_command_caps_output_but_preserves_exit_code_and_exact_omission_count():
    policy, _ = make_policy(run_command_max_chars=14)
    command_output = "line one\nline two\nline three\n"
    messages = [call("cmd", "run_command"), observation(
        "cmd", {"exit_code": 7, "output": command_output}
    )]

    payload = decode(policy.prepare(messages, 2)[1])
    output = payload["output"]
    retained = output["output"].split("\n... [P2 omitted", 1)[0]

    assert output["exit_code"] == 7
    assert retained == "line one\n"
    assert output["output_omitted_chars"] == len(command_output) - len(retained)
    assert "P2 omitted" in output["output"]
    assert payload["truncated"] is True


def test_short_observation_is_unchanged_and_errors_are_preserved_completely():
    policy, _ = make_policy()
    short = observation("r", {"path": "x.py", "start_line": 1, "content": "    1 | x"})
    error = observation("bad", "no shell features allowed; give one plain command", ok=False)
    messages = [call("r", "read_file"), short, call("bad", "run_command"), error]

    prepared = policy.prepare(messages, 3)

    assert prepared[1] is short
    assert prepared[3] is error
    assert prepared[3].content == error.content
    assert decode(prepared[1]) == decode(short)


def test_exact_duplicate_read_is_referenced_but_result_message_metadata_remains():
    policy, _ = make_policy()
    file_output = {"path": "src/core.py", "start_line": 8, "content": "    8 | value = 1\n"}
    messages = [
        call("read-a", "read_file", 2, {"path": "src/core.py", "start_line": 8}),
        observation("read-a", file_output, step=2),
        call("read-b", "read_file", 5, {"path": "src/core.py", "start_line": 8}),
        observation("read-b", file_output, step=5),
    ]

    prepared = policy.prepare(messages, 6)
    duplicate = prepared[3]
    duplicate_payload = decode(duplicate)

    assert len(prepared) == len(messages)
    assert duplicate.role == "tool" and duplicate.kind == "observation"
    assert duplicate.step == 5 and duplicate.tool_call_id == "read-b"
    assert duplicate_payload["output"]["path"] == "src/core.py"
    assert "Exact duplicate" in duplicate_payload["output"]["content"]
    assert duplicate_payload["output"]["deduplicated_reference"] == {
        "step": 2,
        "message_index": 1,
        "tool_call_id": "read-a",
        "path": "src/core.py",
    }
    assert "value = 1" in decode(prepared[1])["output"]["content"]


@pytest.mark.parametrize(
    "second_output",
    [
        {"path": "src/other.py", "start_line": 8, "content": "    8 | value = 1\n"},
        {"path": "src/core.py", "start_line": 8, "content": "    8 | value = 2\n"},
        {"path": "src/core.py", "start_line": 9, "content": "    9 | value = 1\n"},
        {"path": "src/core.py", "start_line": 8, "end_line": 8, "content": "    8 | value = 1\n"},
    ],
)
def test_nonidentical_file_path_range_or_content_is_not_deduplicated(second_output):
    policy, _ = make_policy()
    first = {"path": "src/core.py", "start_line": 8, "content": "    8 | value = 1\n"}
    messages = [
        call("a", "read_file", 1, {"path": "src/core.py", "start_line": 8}), observation("a", first, step=1),
        call("b", "read_file", 2, {"path": second_output["path"], "start_line": second_output["start_line"]}),
        observation("b", second_output, step=2),
    ]

    prepared = policy.prepare(messages, 3)

    assert "deduplicated_reference" not in decode(prepared[3])["output"]


def test_different_requested_read_end_ranges_are_not_deduplicated():
    policy, _ = make_policy()
    exact_output = {"path": "src/core.py", "start_line": 8, "content": "    8 | value = 1\n"}
    messages = [
        call("a", "read_file", 1, {"path": "src/core.py", "start_line": 8, "end_line": 8}),
        observation("a", exact_output, step=1),
        call("b", "read_file", 2, {"path": "src/core.py", "start_line": 8, "end_line": 9}),
        observation("b", exact_output, step=2),
    ]

    prepared = policy.prepare(messages, 3)

    assert "deduplicated_reference" not in decode(prepared[3])["output"]


def test_deduplication_requires_unambiguous_range_arguments():
    policy, _ = make_policy()
    same = {"path": "src/core.py", "start_line": 1, "content": "    1 | value = 1\n"}
    messages = [
        call("a", "read_file", 1), observation("a", same, step=1),
        call("b", "read_file", 2, {"path": "src/core.py", "start_line": 1}), observation("b", same, step=2),
    ]

    prepared = policy.prepare(messages, 3)

    assert "deduplicated_reference" not in decode(prepared[3])["output"]


def test_malformed_json_and_unidentified_tool_observations_are_unchanged():
    policy, _ = make_policy()
    malformed = Message("tool", "{not-json", "observation", tool_call_id="known", step=1)
    unidentified = observation("missing-call", {"matches": ["x" * 300], "total_matches": 1})
    messages = [call("known", "search_code"), malformed, unidentified]

    prepared = policy.prepare(messages, 2)

    assert prepared[1] is malformed and prepared[1].content == "{not-json"
    assert prepared[2] is unidentified and prepared[2].content == unidentified.content


def test_original_messages_and_nested_tool_call_data_are_not_mutated():
    policy, _ = make_policy(search_max_matches=1)
    messages = [
        call("s", "search_code"),
        observation("s", {"matches": ["a.py:1: one", "b.py:2: two"], "total_matches": 2}),
    ]
    before = copy.deepcopy(messages)

    prepared = policy.prepare(messages, 2)

    assert messages == before
    assert messages[0].tool_calls == before[0].tool_calls
    assert prepared[0] is messages[0]
    assert prepared[1] is not messages[1]
    assert prepared[1].tool_calls is messages[1].tool_calls


def test_per_call_and_cumulative_savings_match_character_and_token_deltas():
    policy, events = make_policy(list_files_max_paths=1)
    messages = [
        call("l", "list_files"),
        observation("l", {"files": ["a.py", "b.py", "c.py"], "count": 3}, step=1),
    ]
    original = messages[1].content

    prepared = policy.prepare(messages, 2)
    first_event = events[-1]
    expected_chars = len(original) - len(prepared[1].content)

    assert first_event["original_observation_characters"] == len(original)
    assert first_event["shaped_observation_characters"] == len(prepared[1].content)
    assert first_event["characters_saved"] == expected_chars
    assert first_event["tokens_saved"] == first_event["original_observation_tokens"] - first_event[
        "shaped_observation_tokens"
    ]
    assert first_event["observations_shaped"] == 1
    assert first_event["truncated_paths"] == 2

    policy.prepare(messages, 3)
    stats = policy.stats()
    assert stats["prepare_calls"] == 2
    assert stats["cumulative_scope"] == "sum_across_prepare_calls_not_unique_observations"
    assert stats["cumulative_totals_across_prepare_calls"]["characters_saved"] == expected_chars * 2
    assert stats["cumulative_totals_across_prepare_calls"]["tokens_saved"] == first_event["tokens_saved"] * 2
    assert events[-1]["reporting_scope"] == "this_prepare_call_only"


def test_invalid_caps_are_rejected():
    for value in (0, -1, True, 1.5, "4"):
        with pytest.raises(ValueError, match="search_max_matches must be a positive integer"):
            make_policy(search_max_matches=value)


def test_p0_and_p1_remain_registered_and_keep_their_existing_semantics():
    history = [
        Message("system", "sys", "system"),
        Message("assistant", "step one", "assistant", step=1),
        Message("tool", "obs one", "observation", tool_call_id="a", step=1),
        Message("assistant", "step two", "assistant", step=2),
        Message("tool", "obs two", "observation", tool_call_id="b", step=2),
    ]
    context = SimpleNamespace(log=lambda event: None)

    assert POLICIES["full_replay"] is FullReplay
    assert POLICIES["sliding_window"] is SlidingWindow
    assert FullReplay(context).prepare(history, 3) == history
    assert SlidingWindow(context, keep_last=1).prepare(history, 3) == history[0:1] + history[3:]


def test_runner_extra_module_smoke_with_fake_model_and_temporary_outputs(tmp_path: Path):
    assert POLICIES["observation_shaping"] is ObservationShaping
    run_dir = tmp_path / "p2-smoke-runs"
    result_path = tmp_path / "p2-smoke-results.json"
    caps = {"search_max_matches": 3, "list_files_max_paths": 3}
    command = [
        sys.executable, "-m", "mini_agent.runner", "explore",
        "--policy", "observation_shaping",
        "--extra-modules", "task1_short_term/observation_shaping.py",
        "--policy-options", json.dumps(caps),
        "--model", "fake", "--runs", "1", "--limit", "1",
        "--cache-mode", "off", "--run-dir", str(run_dir), "--out", str(result_path),
    ]
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)

    assert completed.returncode == 0, completed.stdout + completed.stderr
    results = json.loads(result_path.read_text(encoding="utf-8"))
    assert results["config"]["policy"] == "observation_shaping"
    assert json.loads(results["config"]["policy_options"]) == caps
    assert results["summary"]["rows"] == 1
    assert results["rows"][0]["policy_stats"]["policy"] == "observation_shaping"
    task_dir = next(run_dir.glob("*_run1")) / results["rows"][0]["task_id"]
    logged = [json.loads(line) for line in (task_dir / "llm.jsonl").read_text().splitlines() if line.strip()]
    shaping_events = [event for event in logged if event.get("type") == "policy_observation_shaping"]
    assert shaping_events
    assert all(event["policy"] == "observation_shaping" for event in shaping_events)
