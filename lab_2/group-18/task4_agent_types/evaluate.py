"""Builds the Task 4 results table from the runner's results files.

    python task4_agent_types/evaluate.py [path/to/results.json ...]

Default input: task4_agent_types/results/raw/*.json (the measured runs; fake-model rows are
skipped: they are not measurements). Writes results/table.csv, table.md and per_task.csv.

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
from statistics import mean, pstdev

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PRICES = json.loads((ROOT / "pricing.json").read_text(encoding="utf-8"))["models"]
PRICES["default"] = PRICES["openai.gpt-6-luna"]  # rows record "default" when --model is not given
FEEDBACK = {t["id"]: t["feedback"] for t in json.loads(
    (ROOT / "environment/suites/bench/tasks.json").read_text(encoding="utf-8"))}

COLUMNS = ["model", "loop", "runs", "n", "success_rate", "success_rate_sd", "mean_steps", "mean_tokens",
           "mean_wall_s", "cost_usd_total", "cost_per_task", "cost_per_success",
           "success_rate_failing_test", "success_rate_issue_only", "success_rate_misleading",
           "refl_solved_attempt2plus", "refl_attempt1_max_steps", "refl_attempt1_submitted_failed",
           "refl_repro_missing", "refl_never_green"]


def row_cost(row: dict) -> float:
    price = PRICES[row.get("model", "default")]
    prompt = row.get("prompt_tokens", 0)
    cached = row.get("cached_prompt_tokens", 0) or 0
    completion = row.get("completion_tokens", 0)
    return ((prompt - cached) * price["input_per_1m"] + cached * price["cached_input_per_1m"]
            + completion * price["output_per_1m"]) / 1e6


def rate(rows: list[dict]) -> float:
    return round(sum(1 for r in rows if r.get("success")) / len(rows), 3) if rows else 0.0


def aggregate(group: list[dict], runs: int) -> dict:
    successes = [r for r in group if r.get("success")]
    by_feedback: dict[str, list] = defaultdict(list)
    for row in group:
        by_feedback[FEEDBACK.get(row["task_id"], "?")].append(row)

    # Per-run success rates: the spread between runs is the noise a difference has to beat.
    per_run: dict[int, list] = defaultdict(list)
    for row in group:
        per_run[row.get("run", 1)].append(bool(row.get("success")))
    run_rates = [sum(v) / len(v) for v in per_run.values() if v]

    # Attempt-level counts use the GRADER's verdict (row["success"] = hidden tests), which is
    # what the sheet means by "solved only on attempt 2 or 3". Our own evaluator can disagree
    # with it, so that disagreement is counted separately instead of being hidden.
    solved_late = budget_exhausted = rework = repro_missing = never_green = 0
    for row in group:
        attempts = (row.get("policy_stats") or {}).get("attempts") or []
        if not attempts:
            continue
        if any(a.get("repro_exit_code") is None for a in attempts):
            repro_missing += 1
        if not row.get("success") or len(attempts) < 2:
            continue
        solved_late += 1                            # solved only on attempt 2 or 3
        first = attempts[0]
        if first.get("stop_reason") == "max_steps":     # attempt 1 ran out of budget
            budget_exhausted += 1
        elif first.get("stop_reason") == "submitted":   # attempt 1 handed in a fix that failed
            rework += 1
        if not any(a.get("grounded_ok") for a in attempts):
            never_green += 1                        # our evaluator never endorsed the final code

    cost = sum(row_cost(r) for r in group)
    return {
        "model": group[0].get("model", "default"),
        "loop": group[0]["loop"],
        "runs": runs,
        "n": len(group),
        "success_rate": rate(group),
        "success_rate_sd": round(pstdev(run_rates), 3) if len(run_rates) > 1 else 0.0,
        "mean_steps": round(mean(r.get("steps", 0) for r in group), 1),
        "mean_tokens": round(mean((r.get("prompt_tokens", 0) + r.get("completion_tokens", 0))
                                  for r in group)),
        "mean_wall_s": round(mean(r.get("wall_clock_s", 0) for r in group), 1),
        "cost_usd_total": round(cost, 4),
        "cost_per_task": round(cost / len(group), 4) if group else 0.0,
        "cost_per_success": round(cost / len(successes), 4) if successes else None,
        "success_rate_failing_test": rate(by_feedback["failing-test"]),
        "success_rate_issue_only": rate(by_feedback["issue-only"]),
        "success_rate_misleading": rate(by_feedback["misleading"]),
        "refl_solved_attempt2plus": solved_late,
        "refl_attempt1_max_steps": budget_exhausted,
        "refl_attempt1_submitted_failed": rework,
        "refl_repro_missing": repro_missing,
        "refl_never_green": never_green,
    }


def main(argv: list[str]) -> int:
    paths = argv or sorted(glob.glob(str(HERE / "results" / "raw" / "*.json")))
    if not paths:
        print("no results files"); return 1

    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    run_count: dict[tuple[str, str], set] = defaultdict(set)
    skipped = 0
    for path in paths:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        for row in data.get("rows", []):
            if row.get("model") == "fake" or data.get("config", {}).get("model") == "fake":
                skipped += 1
                continue
            key = (row.get("model", "default"), row["loop"])
            groups[key].append(row)
            run_count[key].add(row.get("run", 1))

    stats = [aggregate(rows, len(run_count[key])) for key, rows in sorted(groups.items())]

    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    with (out_dir / "table.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(stats)

    lines = ["| " + " | ".join(COLUMNS) + " |",
             "|" + "|".join("---" for _ in COLUMNS) + "|"]
    for stat in stats:
        lines.append("| " + " | ".join(str(stat[c]) for c in COLUMNS) + " |")
    lines.append("")
    lines.append(f"{skipped} fake-model rows skipped (not measurements).")
    (out_dir / "table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Per-task matrix: which tasks actually separate the loops.
    tasks = sorted({r["task_id"] for rows in groups.values() for r in rows})
    models = sorted({m for m, _ in groups})
    with (out_dir / "per_task.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["task_id", "feedback", "model", "loop", "runs", "successes", "success_rate"])
        for task in tasks:
            for model in models:
                for loop in sorted({l for m, l in groups if m == model}):
                    rows = [r for r in groups[(model, loop)] if r["task_id"] == task]
                    if not rows:
                        continue
                    ok = sum(1 for r in rows if r.get("success"))
                    writer.writerow([task, FEEDBACK.get(task, "?"), model, loop, len(rows), ok,
                                     round(ok / len(rows), 3)])

    print((out_dir / "table.md").read_text(encoding="utf-8"))
    print(f"wrote {out_dir/'table.csv'}, {out_dir/'per_task.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
