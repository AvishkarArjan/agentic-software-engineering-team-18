"""Task 1 context policies.

Load the sliding-window policy with::

    python -m mini_agent.runner explore --policy sliding_window \
        --extra-modules task1_short_term/policies.py \
        --policy-options '{"keep_last": 6}'

Drop reports are logged once per ``prepare`` call (one report per model-call
context). Policy stats also include cumulative totals for this policy instance;
message-drop totals count repeated drops on repeated calls, while unique dropped
step IDs are counted only once.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

from mini_agent.policies import POLICIES, ContextPolicy, Message, PolicyContext


class SlidingWindow(ContextPolicy):
    """Keep stable prompt messages and the latest k complete interaction steps.

    ``keep_last`` counts distinct ``Message.step`` values in first-seen
    chronological order, not messages or individual tool calls. The incoming
    history is never changed and messages are returned unmodified.

    Each call to :meth:`prepare` logs its dropped step IDs and dropped message
    descriptors. This is per-call reporting; ``stats`` additionally tracks
    cumulative counts for this policy instance.
    """

    name = "sliding_window"

    def __init__(self, ctx: PolicyContext, keep_last: int = 6) -> None:
        if isinstance(keep_last, bool) or not isinstance(keep_last, int) or keep_last <= 0:
            raise ValueError("keep_last must be a positive integer")
        super().__init__(ctx, keep_last=keep_last)
        self.keep_last = keep_last
        self.prepare_calls = 0
        self.total_dropped_messages = 0
        self._unique_dropped_steps: set[int] = set()
        self._last_dropped_steps: list[int] = []
        self._last_dropped_messages: list[dict[str, Any]] = []

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        # Stable prompt context is preserved independently of interaction-step
        # selection. Other message kinds are grouped by step as indivisible
        # units, so tool calls and their results cannot be split apart.
        stable_kinds = {"system", "task", "memory"}
        interaction_steps: OrderedDict[int, None] = OrderedDict()
        for message in messages:
            if message.kind not in stable_kinds:
                interaction_steps.setdefault(message.step, None)

        retained_steps = set(list(interaction_steps)[-self.keep_last :])
        retained = [
            message
            for message in messages
            if message.kind in stable_kinds or message.step in retained_steps
        ]

        dropped_steps = [s for s in interaction_steps if s not in retained_steps]
        dropped_messages = [
            {
                "index": index,
                "step": message.step,
                "role": message.role,
                "kind": message.kind,
                "tool_call_id": message.tool_call_id,
                "tool_call_ids": [call.get("id") for call in message.tool_calls],
            }
            for index, message in enumerate(messages)
            if message.kind not in stable_kinds and message.step not in retained_steps
        ]

        self.prepare_calls += 1
        self.total_dropped_messages += len(dropped_messages)
        self._unique_dropped_steps.update(dropped_steps)
        self._last_dropped_steps = dropped_steps
        self._last_dropped_messages = dropped_messages

        self.ctx.log(
            {
                "type": "policy_window",
                "policy": self.name,
                "prepare_step": step,
                "reporting_scope": "this_prepare_call_only",
                "keep_last": self.keep_last,
                "dropped_steps": dropped_steps,
                "dropped_messages": dropped_messages,
            }
        )
        return retained

    def stats(self) -> dict[str, Any]:
        """Return per-call last-drop details and cumulative instance counters."""
        return {
            "policy": self.name,
            "keep_last": self.keep_last,
            "drop_reporting_scope": "logged per prepare call; cumulative totals in these stats",
            "prepare_calls": self.prepare_calls,
            "total_dropped_messages_across_calls": self.total_dropped_messages,
            "unique_dropped_steps": sorted(self._unique_dropped_steps),
            "last_call_dropped_steps": list(self._last_dropped_steps),
            "last_call_dropped_messages": [dict(item) for item in self._last_dropped_messages],
        }


POLICIES[SlidingWindow.name] = SlidingWindow
