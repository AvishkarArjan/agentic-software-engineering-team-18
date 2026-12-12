#!/usr/bin/env python3
"""Context-budget breakdown for one long trajectory (Task 1, deliverable 2).

Reads the agent's own call logs (`llm.jsonl`, written by the provided client)
and reports how many tokens go to each component of the context at the first
and at the last model call of one trajectory:

    system_prompt, task_prompt, tool_schemas, conversation_history,
    tool_observations, scratchpad_notes

The trajectory is selected as the one with the highest task-level
`wall_clock_s` in `result.json` inside the given log root, so the selection
is reproducible and does not depend on a hand-picked path.

Usage (from the group-18 folder):

    python task1_short_term/budget_breakdown.py                       # P0 completed run
    python task1_short_term/budget_breakdown.py \
        --root task1_short_term/logs/p3_compaction_7500_baseline_20261209 \
        --out  task1_short_term/results/budget_breakdown_p3.csv

Nothing here calls the gateway; it only re-reads committed logs.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

DEFAULT_ROOT = "task1_short_term/logs/p0_fullreplay_20261202_150350"
DEFAULT_OUT = "task1_short_term/results/budget_breakdown.csv"

# component <- the `kind` field the client records on every message entry
COMPONENTS = [
    ("system_prompt", {"system"}),
    ("task_prompt", {"task"}),
    ("conversation_history", {"assistant"}),
    ("tool_observations", {"observation"}),
    ("scratchpad_notes", {"notes", "scratchpad", "summary", "memory"}),
]
ALL_KINDS = {k for _, kinds in COMPONENTS for k in kinds}


def pick_trajectory(root: Path) -> Path:
    """Return the llm.jsonl of the trajectory with the highest wall_clock_s."""
    best: tuple[float, Path] | None = None
    for result in sorted(root.glob("*/*/result.json")):
        data = json.loads(result.read_text(encoding="utf-8"))
        wall = float(data.get("wall_clock_s") or 0.0)
        log = result.with_name("llm.jsonl")
        if log.exists() and (best is None or wall > best[0]):
            best = (wall, log)
    if best is None:
        raise SystemExit(f"no trajectory with llm.jsonl under {root}")
    print(f"selected trajectory (wall_clock_s={best[0]:.2f}): {best[1]}")
    return best[1]


def component_totals(message_tokens: list[dict], tools_tokens: int) -> dict[str, int]:
    totals = {name: 0 for name, _ in COMPONENTS}
    totals["other"] = 0
    totals["tool_schemas"] = int(tools_tokens or 0)
    for entry in message_tokens:
        kind = entry.get("kind") or entry.get("role") or ""
        tokens = int(entry.get("tokens") or 0)
        for name, kinds in COMPONENTS:
            if kind in kinds:
                totals[name] += tokens
                break
        else:
            if kind not in ALL_KINDS:
                totals["other"] += tokens
    return totals


def breakdown(log: Path, root: Path) -> list[dict]:
    calls = []
    for line in log.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get("type") == "call" and "message_tokens" in event:
            calls.append(event)
    if not calls:
        raise SystemExit(f"no model calls recorded in {log}")

    rows = []
    for position, call in (("start", calls[0]), ("end", calls[-1])):
        totals = component_totals(call["message_tokens"], call.get("tools_tokens", 0))
        total = sum(totals.values())
        for component, tokens in totals.items():
            rows.append(
                {
                    "trajectory": str(log.relative_to(root)),
                    "call_tag": call.get("tag", ""),
                    "position": position,
                    "component": component,
                    "tokens": tokens,
                }
            )
        rows.append(
            {
                "trajectory": str(log.relative_to(root)),
                "call_tag": call.get("tag", ""),
                "position": position,
                "component": "TOTAL",
                "tokens": total,
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=DEFAULT_ROOT, help="log root to search")
    parser.add_argument("--out", default=DEFAULT_OUT, help="csv to write")
    args = parser.parse_args()

    root = Path(args.root)
    log = pick_trajectory(root)
    rows = breakdown(log, root)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["trajectory", "call_tag", "position", "component", "tokens"]
        )
        writer.writeheader()
        writer.writerows(rows)

    start = {r["component"]: r["tokens"] for r in rows if r["position"] == "start"}
    end = {r["component"]: r["tokens"] for r in rows if r["position"] == "end"}
    print(f"wrote {out}")
    order = [name for name, _ in COMPONENTS] + ["tool_schemas", "other", "TOTAL"]
    for component in order:
        print(f"  {component:<22} start={start.get(component, 0):>6}  end={end.get(component, 0):>6}")


if __name__ == "__main__":
    main()
