"""P2 context policy: shape tool observations without dropping conversation steps.

Load with::

    python -m mini_agent.runner explore --policy observation_shaping \
        --extra-modules task1_short_term/observation_shaping.py

Caps apply to optional result payloads. Status, errors, paths, line metadata,
counts, command exit codes, and explicit omission metadata are not discarded to
meet a payload cap. Exact repeated successful ``read_file`` results are replaced
by references to their first observation in this outgoing view only.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import replace
from typing import Any

from common.llm_client import count_tokens
from mini_agent.policies import POLICIES, ContextPolicy, Message


DEFAULT_CAPS = {
    "search_max_matches": 40,
    "search_match_max_chars": 160,
    "list_files_max_paths": 40,
    "read_file_max_chars": 1_200,
    "run_command_max_chars": 2_000,
}


def _positive_int(name: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _omission_marker(label: str, count: int, unit: str) -> str:
    return f"\n... [P2 omitted {count} {unit}]"


def _truncate_match(match: str, limit: int) -> tuple[str, int]:
    """Shorten a search match after its path and line prefix, if recognizable."""
    parsed = re.match(r"^(.*):(\d+):", match)
    if parsed is None or not parsed.group(1):
        return match, 0
    prefix = parsed.group(0)
    body = match[len(prefix) :]
    if len(match) <= limit:
        return match, 0
    if not body:
        return match, 0

    # Path and line are protected, even when that makes the configured cap soft.
    body_budget = max(0, limit - len(prefix) - len(_omission_marker("match", 0, "characters")))
    while body_budget > 0:
        omitted = len(body) - body_budget
        if len(prefix) + body_budget + len(_omission_marker("match", omitted, "characters")) <= limit:
            break
        body_budget -= 1
    retained_body = body[:body_budget]
    omitted = len(body) - len(retained_body)
    if omitted <= 0:
        return match, 0
    return prefix + retained_body + _omission_marker("match", omitted, "characters"), omitted


def _truncate_numbered_content(content: str, limit: int) -> tuple[str, int, int]:
    """Keep complete numbered lines where possible and never lose their line labels."""
    if len(content) <= limit:
        return content, 0, 0

    lines = content.splitlines(keepends=True)
    kept: list[str] = []
    kept_source_chars = 0
    partial_line_kept = False
    for line in lines:
        if kept_source_chars + len(line) <= limit:
            kept.append(line)
            kept_source_chars += len(line)
            continue

        if not kept:
            # A single long first line: keep its numbered prefix and as much code
            # as fits. The marker below makes the partial line explicit.
            separator = line.find(" | ")
            prefix_end = separator + 3 if separator >= 0 else 0
            protected_prefix = line[:prefix_end]
            budget = max(0, limit - len(protected_prefix))
            body = line[prefix_end : prefix_end + budget]
            kept.append(protected_prefix + body)
            kept_source_chars += len(protected_prefix) + len(body)
            partial_line_kept = True
        break

    omitted_chars = len(content) - kept_source_chars
    if omitted_chars <= 0:
        return content, 0, 0
    omitted_lines = len(lines) - len(kept) + int(partial_line_kept)
    marker = _omission_marker("file content", omitted_chars, "characters")
    return "".join(kept) + marker, omitted_chars, omitted_lines


def _truncate_text(text: str, limit: int) -> tuple[str, int]:
    """Cap command output at a line boundary when possible, marking exact loss."""
    if len(text) <= limit:
        return text, 0
    boundary = text.rfind("\n", 0, limit + 1)
    end = boundary + 1 if boundary > 0 else limit
    retained = text[:end]
    omitted = len(text) - end
    return retained + _omission_marker("command output", omitted, "characters"), omitted


class ObservationShaping(ContextPolicy):
    """Keep all messages while shaping recognized successful tool observations."""

    name = "observation_shaping"

    def __init__(
        self,
        ctx,
        search_max_matches: int = DEFAULT_CAPS["search_max_matches"],
        search_match_max_chars: int = DEFAULT_CAPS["search_match_max_chars"],
        list_files_max_paths: int = DEFAULT_CAPS["list_files_max_paths"],
        read_file_max_chars: int = DEFAULT_CAPS["read_file_max_chars"],
        run_command_max_chars: int = DEFAULT_CAPS["run_command_max_chars"],
    ) -> None:
        caps = {
            "search_max_matches": search_max_matches,
            "search_match_max_chars": search_match_max_chars,
            "list_files_max_paths": list_files_max_paths,
            "read_file_max_chars": read_file_max_chars,
            "run_command_max_chars": run_command_max_chars,
        }
        for key, value in caps.items():
            _positive_int(key, value)
        super().__init__(ctx, **caps)
        self.caps = caps
        self.prepare_calls = 0
        self._cumulative: defaultdict[str, int] = defaultdict(int)
        self._last_call: dict[str, Any] = {}

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        """Return a same-length ordered view; only recognized tool content can differ."""
        call_ids: dict[str, list[tuple[str, dict[str, Any] | None]]] = defaultdict(list)
        for message in messages:
            if message.role != "assistant":
                continue
            for tool_call in message.tool_calls:
                call_id = tool_call.get("id")
                function = tool_call.get("function")
                name = function.get("name") if isinstance(function, dict) else None
                if isinstance(call_id, str) and isinstance(name, str):
                    raw_arguments = function.get("arguments")
                    try:
                        arguments = json.loads(raw_arguments) if isinstance(raw_arguments, str) else raw_arguments
                    except (TypeError, json.JSONDecodeError):
                        arguments = None
                    call_ids[call_id].append((name, arguments if isinstance(arguments, dict) else None))

        per_call: defaultdict[str, int] = defaultdict(int)
        shaped_messages: list[Message] = []
        # The first raw, exact read observation is the stable target for all
        # later duplicates, avoiding chains of references.
        first_reads: dict[tuple[Any, ...], dict[str, Any]] = {}

        for index, message in enumerate(messages):
            tool_name = None
            tool_arguments = None
            if message.role == "tool" and message.kind == "observation" and message.tool_call_id:
                matches = call_ids.get(message.tool_call_id, [])
                if len(matches) == 1:
                    tool_name, tool_arguments = matches[0]

            if message.role != "tool" or message.kind != "observation":
                shaped_messages.append(message)
                continue

            original = message.content or ""
            per_call["observations_seen"] += 1
            per_call["original_observation_characters"] += len(original)
            per_call["original_observation_tokens"] += count_tokens(original)
            shaped_content = original

            if tool_name not in {"search_code", "list_files", "read_file", "run_command"}:
                shaped_messages.append(message)
                per_call["shaped_observation_characters"] += len(original)
                per_call["shaped_observation_tokens"] += count_tokens(original)
                continue

            try:
                payload = json.loads(original)
            except (TypeError, json.JSONDecodeError):
                payload = None

            # Unknown/malformed shapes and all errors are kept byte-for-byte.
            if isinstance(payload, dict) and payload.get("ok") is True and isinstance(payload.get("output"), dict):
                output = payload["output"]
                changed = False
                if tool_name == "search_code":
                    changed = self._shape_search(output, payload, per_call)
                elif tool_name == "list_files":
                    changed = self._shape_list_files(output, payload, per_call)
                elif tool_name == "read_file":
                    duplicate_key = self._read_identity(output, tool_arguments)
                    if duplicate_key is not None:
                        earlier = first_reads.get(duplicate_key)
                        if earlier is None:
                            first_reads[duplicate_key] = {
                                "step": message.step,
                                "message_index": index,
                                "tool_call_id": message.tool_call_id,
                                "path": output["path"],
                            }
                        else:
                            output["content"] = (
                                f"[Exact duplicate of read_file observation at step {earlier['step']}, "
                                f"message index {earlier['message_index']}, tool_call_id "
                                f"{earlier['tool_call_id']!r}, path {earlier['path']!r}.]"
                            )
                            output["deduplicated_reference"] = dict(earlier)
                            per_call["duplicate_observations_replaced"] += 1
                            per_call["observations_shaped"] += 1
                            changed = True
                    if not (isinstance(output.get("deduplicated_reference"), dict)):
                        changed = self._shape_read_file(output, payload, per_call) or changed
                elif tool_name == "run_command":
                    changed = self._shape_run_command(output, payload, per_call)

                if changed:
                    shaped_content = json.dumps(payload, ensure_ascii=False)
                    # Duplicate replacement already increments at the point of
                    # replacement so combined (rare) cap+dedupe changes count once.
                    if not (tool_name == "read_file" and isinstance(payload, dict)
                            and isinstance(payload.get("output"), dict)
                            and isinstance(payload["output"].get("deduplicated_reference"), dict)):
                        per_call["observations_shaped"] += 1

            per_call["shaped_observation_characters"] += len(shaped_content)
            per_call["shaped_observation_tokens"] += count_tokens(shaped_content)
            if shaped_content != original:
                shaped_messages.append(replace(message, content=shaped_content))
            else:
                shaped_messages.append(message)

        per_call["characters_saved"] = (
            per_call["original_observation_characters"] - per_call["shaped_observation_characters"]
        )
        per_call["tokens_saved"] = (
            per_call["original_observation_tokens"] - per_call["shaped_observation_tokens"]
        )
        self.prepare_calls += 1
        for key, value in per_call.items():
            if isinstance(value, int):
                self._cumulative[key] += value
        self._last_call = dict(per_call)
        event = {
            "type": "policy_observation_shaping",
            "policy": self.name,
            "prepare_step": step,
            "reporting_scope": "this_prepare_call_only",
            "cumulative_scope": "sum_across_prepare_calls_not_unique_observations",
            **dict(per_call),
        }
        self.ctx.log(event)
        return shaped_messages

    def _shape_search(self, output: dict, payload: dict, counts: defaultdict[str, int]) -> bool:
        matches = output.get("matches")
        if not isinstance(matches, list):
            return False
        changed = False
        original_count = len(matches)
        kept = matches[: self.caps["search_max_matches"]]
        omitted_matches = original_count - len(kept)
        if omitted_matches:
            output["matches"] = kept
            output["matches_shown"] = len(kept)
            output["matches_omitted_by_policy"] = omitted_matches
            output["matches_omission_marker"] = _omission_marker("search matches", omitted_matches, "matches").strip()
            counts["truncated_matches"] += omitted_matches
            changed = True
        omitted_chars = 0
        shortened = []
        for match in kept:
            if isinstance(match, str):
                shaped, omitted = _truncate_match(match, self.caps["search_match_max_chars"])
                shortened.append(shaped)
                omitted_chars += omitted
                if omitted:
                    counts["truncated_match_content_sections"] += 1
            else:
                shortened.append(match)
        if shortened != kept:
            output["matches"] = shortened
            output["match_content_omitted_chars"] = omitted_chars
            changed = True
        if changed:
            payload["truncated"] = True
        return changed

    def _shape_list_files(self, output: dict, payload: dict, counts: defaultdict[str, int]) -> bool:
        files = output.get("files")
        if not isinstance(files, list):
            return False
        omitted = max(0, len(files) - self.caps["list_files_max_paths"])
        if not omitted:
            return False
        output["files"] = files[: self.caps["list_files_max_paths"]]
        output["files_shown"] = len(output["files"])
        output["files_omitted_by_policy"] = omitted
        output["files_omission_marker"] = _omission_marker("file paths", omitted, "paths").strip()
        payload["truncated"] = True
        counts["truncated_paths"] += omitted
        return True

    @staticmethod
    def _read_identity(output: dict, arguments: dict[str, Any] | None) -> tuple[Any, ...] | None:
        path, content = output.get("path"), output.get("content")
        start_line = output.get("start_line")
        if not isinstance(path, str) or not isinstance(content, str):
            return None
        if isinstance(start_line, bool) or not isinstance(start_line, int):
            return None
        if arguments is None:
            return None
        requested_path = arguments.get("path")
        if not isinstance(requested_path, str) or requested_path != path:
            return None
        requested_start = arguments.get("start_line", 1)
        if isinstance(requested_start, bool) or not isinstance(requested_start, int):
            return None
        if requested_start != start_line:
            return None
        # Content is exact and numbered; explicit end_line is included when a
        # producer supplies it. Different range metadata can never collide.
        requested_end_line = arguments.get("end_line")
        return path, start_line, requested_end_line, output.get("end_line"), output.get("note"), content

    def _shape_read_file(self, output: dict, payload: dict, counts: defaultdict[str, int]) -> bool:
        content = output.get("content")
        if not isinstance(content, str) or len(content) <= self.caps["read_file_max_chars"]:
            return False
        shaped, omitted_chars, omitted_lines = _truncate_numbered_content(
            content, self.caps["read_file_max_chars"]
        )
        if omitted_chars <= 0:
            return False
        output["content"] = shaped
        output["content_omitted_chars"] = omitted_chars
        output["content_omitted_lines"] = omitted_lines
        output["content_omission_marker"] = _omission_marker(
            "file content", omitted_chars, "characters"
        ).strip()
        payload["truncated"] = True
        counts["truncated_content_sections"] += 1
        counts["truncated_content_characters"] += omitted_chars
        return True

    def _shape_run_command(self, output: dict, payload: dict, counts: defaultdict[str, int]) -> bool:
        text = output.get("output")
        if not isinstance(text, str) or len(text) <= self.caps["run_command_max_chars"]:
            return False
        shaped, omitted = _truncate_text(text, self.caps["run_command_max_chars"])
        output["output"] = shaped
        output["output_omitted_chars"] = omitted
        output["output_omission_marker"] = _omission_marker(
            "command output", omitted, "characters"
        ).strip()
        payload["truncated"] = True
        counts["truncated_content_sections"] += 1
        counts["truncated_content_characters"] += omitted
        return True

    def stats(self) -> dict[str, Any]:
        return {
            "policy": self.name,
            "caps": dict(self.caps),
            "prepare_calls": self.prepare_calls,
            "last_prepare_call": dict(self._last_call),
            "cumulative_scope": "sum_across_prepare_calls_not_unique_observations",
            "cumulative_totals_across_prepare_calls": dict(self._cumulative),
        }


POLICIES[ObservationShaping.name] = ObservationShaping
