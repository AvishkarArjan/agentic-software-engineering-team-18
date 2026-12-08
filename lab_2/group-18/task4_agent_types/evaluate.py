"""Builds the Task 4 results table from the runner's results files.

    python task4_agent_types/evaluate.py [path/to/results.json ...]

Default input: task4_agent_types/results/raw/*.json (the measured runs; fake-model rows are
skipped: they are not measurements). Writes task4_agent_types/results/table.csv and table.md.

Cost per pricing.json ("what the UPB gateway bills"), from the billed token counts in the rows:
    (prompt - cached) * input_per_1m + cached * cached_input_per_1m + completion * output_per_1m
"""
from __future__ import annotations

import csv
import glob
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PRICES = json.loads((ROOT / "pricing.json").read_text(encoding="utf-8"))["models"]
PRICES["default"] = PRICES["openai.gpt-6-luna"]  # rows record "default" when --model is not given
FEEDBACK = {t["id"]: t["feedback"] for t in json.loads(
    (ROOT / "environment/suites/bench/tasks.json").read_text(encoding="utf-8"))}

COLUMNS = ["model", "loop", "runs", "n", "success_rate", "mean_steps", "mean_tokens", "mean_wall_s",
           "cost_usd_total", "cost_per_task", "cost_per_success",
           "success_rate_failing_test", "success_rate_issue_only", "success_rate_misleading",
           "refl_solved_attempt2plus", "refl_attempt1_max_steps", "refl_attempt1_submitted_failed"]


def row_cost(row: dict) -> float:
    price = PRICES[row.get("model", "default")]
    prompt = row.get("prompt_tokens", 0)
    cached = row.get("cached_prompt_tokens", 0) or 0
    completion = row.get("completion_tokens", 0)
    return ((prompt - cached) * price["input_per_1m"] + cached * price["cached_input_per_1m"]
            + completion * price["output_per_1m"]) / 1e6


def aggregate(rows: list[dict], runs: int) -> dict:
    successes = [r for r in rows if r.get("success")]
    by_feedback: dict[str, list] = defaultdict(list)
    for row in rows:
        by_feedback[FEEDBACK.get(row["task_id"], "?")].append(row)
    solved_late = budget_exhausted = rework = 0
    for row in rows:
        attempts = (row.get("policy_stats") or {}).get("attempts") or []
        first_ok = next((a for a in attempts if a.get("grounded_ok")), None)
        if first_ok and first_ok["attempt"] >= 2:
            solved_late += 1
            first = attempts[0]
            if first.get("stop_reason") == "max_steps":      # attempt 1 simply ran out of budget
                budget_exhausted += 1
            elif first.get("stop_reason") == "submitted":    # attempt 1 submitted, checks failed
                rework += 1
    cost = sum(row_cost(r) for r in rows)
    stats = {
        "runs": runs,
        "n": len(rows),
        "success_rate": round(len(successes) / len(rows), 3) if rows else 0.0,
        "mean_steps": round(mean(r.get("steps", 0) for r in rows), 1) if rows else 0.0,
        "mean_tokens": round(mean(r.get("prompt_tokens", 0) + r.get("completion_tokens", 0)
                                  for r in rows)) if rows else 0,
        "mean_wall_s": round(mean(r.get("wall_clock_s", 0) for r in rows), 1) if rows else 0.0,
        "cost_usd_total": round(cost, 4),
        "cost_per_task": round(cost / len(rows), 4) if rows else 0.0,
        "cost_per_success": round(cost / len(successes), 4) if successes else None,
        "refl_solved_attempt2plus": solved_late,
        "refl_attempt1_max_steps": budget_exhausted,
        "refl_attempt1_submitted_failed": rework,
    }
    for column, feedback in [("success_rate_failing_test", "failing-test"),
                             ("success_rate_issue_only", "issue-only"),
                             ("success_rate_misleading", "misleading")]:
        subset = by_feedback.get(feedback, [])
        stats[column] = (round(mean(1 if r.get("success") else 0 for r in subset), 2)
                         if subset else None)
    return stats


def main(argv: list[str]) -> None:
    paths = argv[1:] or sorted(glob.glob(str(HERE / "results/raw/*.json")))
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    run_ids: dict[tuple[str, str], set] = defaultdict(set)  # (file, run index) = one invocation
    skipped = 0
    for path in paths:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        for row in data.get("rows", []):
            if row.get("model") == "fake":
                skipped += 1  # fake numbers are not measurements
                continue
            key = (row.get("model", "?"), row.get("loop", "?"))
            groups[key].append(row)
            run_ids[key].add((path, row.get("run")))
    table = [{**{"model": model, "loop": loop}, **aggregate(rows, len(run_ids[(model, loop)]))}
             for (model, loop), rows in sorted(groups.items())]
    (HERE / "results").mkdir(exist_ok=True)
    with (HERE / "results/table.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(table)
    lines = ["| " + " | ".join(COLUMNS) + " |",
             "|" + "|".join("---" for _ in COLUMNS) + "|"]
    lines += ["| " + " | ".join("" if row[c] is None else str(row[c]) for c in COLUMNS) + " |"
              for row in table]
    (HERE / "results/table.md").write_text("\n".join(lines)
                                           + f"\n\n{skipped} fake-model rows skipped (not measurements).\n",
                                           encoding="utf-8")
    print(f"{len(table)} configurations from {len(paths)} file(s), {skipped} fake rows skipped "
          f"-> results/table.csv, results/table.md")


if __name__ == "__main__":
    main(sys.argv)
