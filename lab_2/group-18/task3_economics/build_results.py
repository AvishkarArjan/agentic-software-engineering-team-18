"""Reproduce the submission tables from the team's original logs and optional new bench logs."""

from __future__ import annotations

import argparse
from pathlib import Path

from cost_report import COMPONENTS, INPUT, load_json, make_report, write_csv, write_report


TEAM_SOURCE = "e731ccf428d4b319770edc0f391391e34f21aad1"
EXPLORE = {
    "P0 full replay": "p0_fullreplay_20261202_150350",
    "P1 sliding window": "p1_sliding_window_20261206_163600",
    "P2 observation shaping": "p2_observation_shaping_20261209",
    "P3 compaction": "p3_compaction_7500_baseline_20261209",
}
SEQUENCE = ("M0", "M1", "M2", "M1_guarded")
COMPONENT_LABELS = {
    "system": "System prompt",
    "tool_schemas": "Tool schemas",
    "memory_notes": "Memory and notes",
    "tool_observations": "Tool observations",
    "history": "Replayed history",
    "output": "Output",
}


def historical_reports(team, pricing):
    for label, name in EXPLORE.items():
        root = team / "task1_short_term"
        yield "explore", label, make_report(root / "logs" / name, root / "results" / f"{name}.json", pricing)
    for name in SEQUENCE:
        root = team / "task2_long_term"
        yield "sequence", name, make_report(
            root / "logs" / name, root / "results" / f"{name}_results.json", pricing
        )


def cost_row(suite, name, summary):
    return {
        "suite": suite,
        "configuration": name,
        **{key: value for key, value in summary.items() if not isinstance(value, dict)},
        "prompt_tokens": sum(summary["component_tokens"][name] for name in INPUT),
        "completion_tokens": summary["component_tokens"]["output"],
        **summary["cache"],
    }


def call_row(selected, index, call):
    return {
        "call": index, "tag": call["tag"], "source": call["source"],
        "task_id": selected["task_id"], "run": selected["run"], "log_path": call["log"],
        "log_line": call["line"], "prompt_tokens": call["prompt_tokens"],
        "completion_tokens": call["completion_tokens"], "cached_tokens": call["cached_tokens"],
        "model_usd": call["model_usd"], "duration_s": call["duration_s"],
        **{f"{name}_tokens": call["billed_tokens"][name] for name in COMPONENTS},
        **{f"{name}_usd": call["component_usd"][name] for name in COMPONENTS},
    }


def component_growth_table(selected, first, last):
    component_table = [
        "| Component | Call 1 tokens | Final call tokens | Total tokens | Model cost (USD) |",
        "|---|---:|---:|---:|---:|",
    ]
    for name in COMPONENTS:
        component_table.append(
            f"| {COMPONENT_LABELS[name]} | {first[f'{name}_tokens']:,} | {last[f'{name}_tokens']:,} "
            f"| {selected['component_tokens'][name]:,} | {selected['component_usd'][name]:.9f} |"
        )
    return "\n".join(component_table)


def long_trajectory(report, output):
    selected = max(
        report["trajectories"],
        key=lambda trajectory: sum(trajectory["component_tokens"][name] for name in INPUT),
    )
    cases = [
        call_row(selected, index, call)
        for index, call in enumerate(selected["attempts"][0]["calls"], start=1)
    ]
    write_csv(output / "long_trajectory_calls.csv", cases)
    first, last = cases[0], cases[-1]
    largest_index = max(
        range(1, len(cases)),
        key=lambda i: cases[i]["tool_observations_tokens"] - cases[i - 1]["tool_observations_tokens"],
    )
    largest = cases[largest_index]
    delta = largest["tool_observations_tokens"] - cases[largest_index - 1]["tool_observations_tokens"]
    total_delta = largest["prompt_tokens"] - cases[largest_index - 1]["prompt_tokens"]
    text = (
        "# Long trajectory\n\n"
        f"The P0 trajectory with the largest cumulative billed input was run {selected['run']}, "
        f"`{selected['task_id']}`. It used {len(cases)} paid calls and ended "
        f"`{selected['stop_reason']}`, with success = {str(selected['success']).lower()}. "
        f"Input totaled {sum(selected['component_tokens'][name] for name in INPUT):,} tokens "
        f"and output totaled {selected['component_tokens']['output']:,} tokens. "
        f"Its model cost was ${selected['model_usd']:.6f}.\n\n"
        f"{component_growth_table(selected, first, last)}\n\n"
        f"Input grew from {first['prompt_tokens']:,} billed tokens in call 1 to "
        f"{last['prompt_tokens']:,} in call {last['call']}. The observation share grew from "
        f"{first['tool_observations_tokens']:,} to {last['tool_observations_tokens']:,} "
        f"allocated tokens. The observation share's largest single increase was {delta:+,} "
        f"allocated tokens at call {largest['call']} (`{largest['tag']}`). Total billed input "
        f"changed by {total_delta:+,} tokens in that call. Bill-based component estimates may vary "
        "even for locally unchanged prompt text because the per-call scaling ratio varies. "
        "See `long_trajectory_calls.csv` for component time series and original JSONL line numbers.\n\n"
        f"The log contains {selected['cache']['refused_calls']} refused call(s). "
        "A refused request contributes no gateway usage. Its local context estimate remains in the source log.\n"
    )
    (output / "long_trajectory.md").write_text(text, encoding="utf-8", newline="\r\n")


def bench_trajectory(report, output):
    selected = max(
        report["trajectories"],
        key=lambda trajectory: sum(trajectory["component_tokens"][name] for name in INPUT),
    )
    cases = []
    for attempt in selected["attempts"]:
        for call in attempt["calls"]:
            cases.append({
                **call_row(selected, len(cases) + 1, call),
                "attempt": attempt["attempt"],
                "model": call["model"],
            })
    path = output / "long_trajectory_bench_calls.csv"
    write_csv(path, cases)
    first, last = cases[0], cases[-1]
    peak = max(cases, key=lambda row: row["model_usd"])
    largest_growth = max(
        zip(cases, cases[1:]),
        key=lambda pair: pair[1]["tool_observations_tokens"] - pair[0]["tool_observations_tokens"],
        default=None,
    )
    sections = [
        "# Highest-input Bench trajectory",
        f"`{selected['arm']}`, `{selected['task_id']}`, run {selected['run']}, used "
        f"{len(cases)} calls over {len(selected['attempts'])} attempts. "
        f"The final success flag was `{str(selected['success']).lower()}`. "
        f"It had the largest cumulative billed input in Bench at "
        f"{sum(row['prompt_tokens'] for row in cases):,} tokens, including "
        f"{sum(row['cached_tokens'] for row in cases):,} prefix-cached tokens. "
        f"Model calls cost ${selected['model_usd']:.9f} at the course rates.",
        component_growth_table(selected, first, last),
    ]
    if largest_growth:
        before, after = largest_growth
        growth = after["tool_observations_tokens"] - before["tool_observations_tokens"]
        sections.append(
            f"Tool observations grew most at call {after['call']}, with {growth:+,} allocated tokens. "
            f"Total input grew from {first['prompt_tokens']:,} tokens in call 1 to "
            f"{last['prompt_tokens']:,} in call {last['call']}."
        )
    sections.append(
        f"Call {peak['call']} was the most expensive in this trajectory at ${peak['model_usd']:.9f}. "
        f"Attempt {peak['attempt']} used `{peak['model']}` with {peak['prompt_tokens']:,} input tokens, "
        f"including {peak['cached_tokens']:,} prefix-cached tokens. "
        f"[Original call](../logs/bench-main/{peak['log_path']}#L{peak['log_line']}) · "
        f"[Per-call component data]({path.name})"
    )
    (output / "long_trajectory_bench.md").write_text(
        "\n\n".join(sections) + "\n", encoding="utf-8", newline="\r\n",
    )


def write_component_comparison(output, configs):
    heading = "| Suite | Configuration | " + " | ".join(COMPONENT_LABELS.values()) + " |"
    separator = "|---|---|" + "---:|" * len(COMPONENTS)
    text = [
        "# Component breakdown by configuration",
        "",
        "The input split allocates billed tokens across components using local token counts. "
        "Model cost applies the course rates and the allocated prefix-cache discount.",
    ]
    for field, title, fmt in (
        ("component_tokens", "Allocated tokens", ","),
        ("component_usd", "Model cost in USD", ".9f"),
    ):
        text.extend(("", f"## {title}", "", heading, separator))
        for config in configs:
            parts = config["summary"][field]
            values = " | ".join(format(parts[name], fmt) for name in COMPONENTS)
            text.append(f"| {config['suite']} | {config['configuration']} | {values} |")
    (output / "configuration_components.md").write_text(
        "\n".join(text) + "\n", encoding="utf-8", newline="\r\n",
    )


def paired_results(report, baseline, candidates):
    def outcomes(arm):
        return {(row["run"], row["task_id"]): row for row in report["trajectories"] if row["arm"] == arm}

    reference = outcomes(baseline)
    rows = []
    for arm in candidates:
        comparison = outcomes(arm)
        if comparison.keys() != reference.keys():
            raise ValueError(f"{baseline} and {arm} have different task/run scope")
        for key, before in sorted(reference.items()):
            after = comparison[key]
            rows.append({
                "reference": baseline, "comparison": arm, "run": key[0], "task_id": key[1],
                "feedback": before["feedback"], "reference_success": before["success"],
                "comparison_success": after["success"], "reference_attempts": len(before["attempts"]),
                "comparison_attempts": len(after["attempts"]),
                "comparison_route_feature": after["route_feature"],
                "delta_model_usd": after["model_usd"] - before["model_usd"],
                "delta_wall_s": after["wall_clock_s"] - before["wall_clock_s"],
            })
    return rows


def write_bench(bench, pricing, output):
    report = make_report(bench, bench / "suite_results.json", pricing)
    review_all = make_report(bench, bench / "suite_results.json", pricing, review="all")["arms"]
    write_report(output / "bench_costs.json", report)
    write_csv(output / "bench_comparison.csv", [
        {
            **cost_row("bench", label, summary),
            "review_all_usd_per_success": review_all[label]["total_usd_per_success"],
            "review_all_usd_per_completed": review_all[label]["total_usd_per_completed"],
        }
        for label, summary in report["arms"].items()
    ])
    per_model = {}
    for row in report["trajectories"]:
        for attempt in row["attempts"]:
            for call in attempt["calls"]:
                key = row["arm"], call["model"]
                usage = per_model.setdefault(key, {
                    "arm": key[0], "model": key[1], "calls": 0, "prompt_tokens": 0, "cached_tokens": 0,
                    "completion_tokens": 0, "model_usd": 0.0,
                })
                usage["calls"] += 1
                for field in ("prompt_tokens", "cached_tokens", "completion_tokens", "model_usd"):
                    usage[field] += call[field]
    write_csv(output / "bench_model_usage.csv", [per_model[key] for key in sorted(per_model)])
    paired = paired_results(report, "baseline", ("weak", "routing", "cascade"))
    paired += paired_results(report, "retry_fresh", ("retry_same",))
    write_csv(output / "matched_bench_cases.csv", paired)
    write_csv(output / "cascade_decisions.csv", [
        {
            "run": row["run"], "task_id": row["task_id"], "feedback": row["feedback"],
            "first_visible_gate": row["attempts"][0]["visible_gate"], "escalated": row["escalated"],
            "first_external_success": row["attempts"][0]["success"], "final_external_success": row["success"],
            "weak_attempt_model_usd": sum(call["model_usd"] for call in row["attempts"][0]["calls"]),
        }
        for row in report["trajectories"] if row["arm"] == "cascade"
    ])
    bench_trajectory(report, output)
    return report["arms"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--team", type=Path, default=Path.cwd(), help="group-18 checkout, including Tasks 1 and 2")
    parser.add_argument("--bench", type=Path, help="Complete experiment directory containing suite_results.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    pricing = load_json(args.team / "pricing.json")
    args.output.mkdir(parents=True, exist_ok=True)
    summaries = []
    trajectories = []
    sources = []
    suite_keys = {}
    for suite, label, report in historical_reports(args.team, pricing):
        keys = {(row["run"], row["task_id"]) for row in report["trajectories"]}
        if len(keys) != len(report["trajectories"]) or suite_keys.setdefault(suite, keys) != keys:
            raise ValueError(f"{label} does not have the same unique run/task keys as its baseline")
        summaries.append(cost_row(suite, label, report["suite"]))
        sources.append({"suite": suite, "configuration": label, "summary": report["suite"]})
        for row in report["trajectories"]:
            trajectories.append({
                "suite": suite, "configuration": label, "task_id": row["task_id"],
                "run": row["run"], "success": row["success"], "stop_reason": row["stop_reason"],
                "wall_clock_s": row["wall_clock_s"], "steps": row["steps"], "model_usd": row["model_usd"],
                "automated_usd": row["automated_usd"], "total_estimated_usd": row["total_estimated_usd"],
                **{f"{name}_tokens": row["component_tokens"][name] for name in COMPONENTS},
                **{f"{name}_usd": row["component_usd"][name] for name in COMPONENTS},
                "prefix_hit_tokens": row["cache"]["prefix_hit_tokens"],
                "prefix_miss_tokens": row["cache"]["prefix_miss_tokens"],
            })
        if label == "P0 full replay":
            long_trajectory(report, args.output)
    write_csv(args.output / "historical_comparison.csv", summaries)
    write_csv(args.output / "historical_trajectories.csv", trajectories)
    write_report(args.output / "historical_suite_costs.json", {"reference_commit": TEAM_SOURCE, "suites": sources})
    if args.bench:
        sources.extend(
            {"suite": "bench", "configuration": label, "summary": summary}
            for label, summary in write_bench(args.bench, pricing, args.output).items()
        )
    write_component_comparison(args.output, sources)


if __name__ == "__main__":
    main()
