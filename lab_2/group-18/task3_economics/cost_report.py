"""Reproduce Task 3 costs from starter-runner or Task 3 logs using pricing.json."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path
from statistics import median


INPUT = ("system", "tool_schemas", "memory_notes", "tool_observations", "history")
COMPONENTS = (*INPUT, "output")
CACHE_COUNTS = (
    "local_hit_calls", "local_miss_calls", "gateway_prefix_hit_calls",
    "gateway_prefix_miss_calls", "gateway_header_hit_calls", "gateway_header_miss_calls",
    "prefix_hit_tokens", "prefix_miss_tokens", "transport_retries", "refused_calls",
)


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_events(path):
    with path.open(encoding="utf-8-sig") as source:
        for line_number, line in enumerate(source, 1):
            if line.strip():
                yield line_number, json.loads(line)


def allocated_tokens(total, weights):
    """Allocate exactly total integer tokens using largest remainders."""
    weight_sum = sum(weights.values())
    if weight_sum == 0:
        weights = {"history": 1}
        weight_sum = 1
    divisions = [divmod(total * weights.get(name, 0), weight_sum) for name in INPUT]
    tokens = {name: divisions[index][0] for index, name in enumerate(INPUT)}
    by_remainder = sorted(range(len(INPUT)), key=lambda index: -divisions[index][1])
    for index in by_remainder[:total - sum(tokens.values())]:
        tokens[INPUT[index]] += 1
    return tokens


def prompt_weights(event, source):
    weights = dict.fromkeys(INPUT, 0)
    weights["tool_schemas"] = event.get("tools_tokens", 0)
    messages = event.get("messages", [])
    notes_calls = {
        call.get("id")
        for message in messages
        for call in message.get("tool_calls", [])
        if call.get("function", {}).get("name") == "notes_read"
    }
    for index, meta in enumerate(event.get("message_tokens", [])):
        role, kind = meta.get("role"), meta.get("kind")
        message = messages[index] if index < len(messages) else {}
        if role == "system" or kind == "system":
            component = "system"
        elif (kind in {"memory", "summary", "notes", "scratchpad"}
              or role == "tool" and message.get("tool_call_id") in notes_calls
              or source == "memory"):
            component = "memory_notes"
        elif role == "tool":
            component = "tool_observations"
        else:
            component = "history"
        weights[component] += meta["tokens"]
    return weights


def price_call(event, pricing, source="agent", allow_debug=False):
    usage = event["usage"]
    model = event["model"]
    local = bool(event.get("from_cache"))
    fake = model.startswith("fake")
    if (local or fake) and not allow_debug:
        raise ValueError(f"{model}: fake calls and local cache replays cannot enter measurements")
    prompt = usage["prompt_tokens"]
    output = usage["completion_tokens"]
    cached = usage.get("cached_prompt_tokens", 0) or 0
    if not 0 <= cached <= prompt or output < 0:
        raise ValueError(f"Invalid prompt/cache/output counts in {event['run_id']}")
    rates = pricing["models"][model]
    weights = prompt_weights(event, source)
    billed = allocated_tokens(prompt, weights)
    cache_split = allocated_tokens(cached, billed)
    dollars = {
        name: (
            (billed[name] - cache_split[name]) * rates["input_per_1m"]
            + cache_split[name] * rates["cached_input_per_1m"]
        ) / 1_000_000 for name in INPUT
    }
    dollars["output"] = output * rates["output_per_1m"] / 1_000_000
    if local or fake:
        dollars = dict.fromkeys(COMPONENTS, 0.0)
    return {
        "tag": event.get("tag"),
        "source": source,
        "model": model,
        "duration_s": event.get("duration_s"),
        "prompt_tokens": prompt,
        "completion_tokens": output,
        "cached_tokens": 0 if local or fake else cached,
        "local_hit": local,
        "gateway_header_hit": None if local or fake else usage.get("gateway_cache_hit"),
        "gateway_reported_usd": None if local or fake else usage.get("cost_usd"),
        "debug": local or fake,
        "estimated_input": weights,
        "billed_tokens": {**billed, "output": output},
        "cached_input_allocation": cache_split if not (local or fake) else dict.fromkeys(INPUT, 0),
        "component_usd": dollars,
        "model_usd": math.fsum(dollars.values()),
    }


def call_records(events, log_path, pricing, allow_debug, source="agent"):
    calls = []
    counts = dict.fromkeys(CACHE_COUNTS, 0)
    for line, event in events:
        if event["type"] == "retry":
            counts["transport_retries"] += 1
        if event["type"] == "refused":
            counts["refused_calls"] += 1
        if event["type"] != "call":
            continue
        record = price_call(event, pricing, source, allow_debug)
        calls.append({**record, "log": log_path, "line": line})
        counts["local_hit_calls" if record["local_hit"] else "local_miss_calls"] += 1
        if not record["debug"]:
            cached = record["cached_tokens"]
            counts["gateway_prefix_hit_calls" if cached else "gateway_prefix_miss_calls"] += 1
            counts["prefix_hit_tokens"] += cached
            counts["prefix_miss_tokens"] += record["prompt_tokens"] - cached
            header_hit = record["gateway_header_hit"]
            if header_hit is not None:
                counts["gateway_header_hit_calls" if header_hit else "gateway_header_miss_calls"] += 1
    return calls, counts


def total_maps(records, field, keys):
    return {key: sum(record[field][key] for record in records) for key in keys}


def price_attempt(root, folder, row, pricing, allow_debug, memory_events=()):
    log = folder / "llm.jsonl"
    calls, counts = call_records(read_events(log), log.relative_to(root).as_posix(), pricing, allow_debug)
    checks = {
        "calls": len(calls),
        "prompt_tokens": sum(call["prompt_tokens"] for call in calls),
        "completion_tokens": sum(call["completion_tokens"] for call in calls),
    }
    for key, actual in checks.items():
        if key in row and row[key] != actual:
            raise ValueError(f"{log}: {key} totals do not match result.json ({actual} vs {row[key]})")
    if memory_events:
        events, memory_log = memory_events
        additional, memory_counts = call_records(
            events, memory_log.relative_to(root).as_posix(), pricing, allow_debug, "memory"
        )
        calls.extend(additional)
        counts = {key: counts[key] + memory_counts[key] for key in counts}
    memory_seconds = sum(call["duration_s"] or 0 for call in calls if call["source"] == "memory")
    return {
        "attempt": row.get("attempt", 1),
        "success": row["success"],
        "stop_reason": row["stop_reason"],
        "steps": row["steps"],
        "wall_clock_s": row.get("attempt_wall_s", row["wall_clock_s"]) + memory_seconds,
        "model": row.get("model", calls[0]["model"] if calls else None),
        "visible_gate": row.get("visible_gate"),
        "cache": counts,
        "calls": calls,
    }


def memory_by_task(run_dir):
    """Use M2's cumulative task-boundary call counters to assign write calls."""
    log = run_dir / "memory_llm.jsonl"
    if not log.exists():
        return {}
    events = list(read_events(log))
    if not events:
        return {}
    history = run_dir / "memory" / "history.jsonl"
    if not history.is_file():
        raise ValueError(f"{log}: memory task boundaries are required for per-trajectory accounting")
    task_calls = {}
    cursor = cumulative = 0
    for _, state in read_events(history):
        begin = cursor
        boundary = state["memory_llm_usage"]["calls"]
        while cumulative < boundary and cursor < len(events):
            cumulative += events[cursor][1]["type"] == "call"
            cursor += 1
        if cumulative != boundary:
            raise ValueError(f"{log}: inconsistent memory task boundary for {state['task']}")
        task_calls[state["task"]] = (events[begin:cursor], log)
    if cursor != len(events):
        raise ValueError(f"{log}: memory events remain beyond the final task boundary")
    return task_calls


def source_rows(root, aggregate):
    data = load_json(aggregate)
    if "planned" in data:
        if not data["finished"] or len(data["rows"]) != data["planned"]:
            raise ValueError(f"{aggregate}: the experiment is incomplete")
        for row in data["rows"]:
            attempts = []
            for entry in row["attempts"]:
                folder = root / entry["path"]
                result = load_json(folder / "result.json")
                if result != {key: value for key, value in entry.items() if key != "path"}:
                    raise ValueError(f"{folder}: aggregate and attempt result disagree")
                attempts.append((folder, result, ()))
            yield row, attempts
        return
    if not data["summary"]["finished"]:
        raise ValueError(f"{aggregate}: the course runner has not finished")
    if len(data["rows"]) != data["summary"]["rows"]:
        raise ValueError(f"{aggregate}: aggregate row count disagrees with its summary")
    runs = {}
    for result in root.rglob("result.json"):
        match = re.search(r"_run(\d+)$", result.parent.parent.name)
        if match:
            key = int(match.group(1)), result.parent.name
            if key in runs:
                raise ValueError(f"{root}: more than one log for run/task {key}")
            runs[key] = result.parent
    memory = {run_dir: memory_by_task(run_dir) for run_dir in {folder.parent for folder in runs.values()}}
    for row in data["rows"]:
        folder = runs.get((row["run"], row["task_id"]))
        if folder is None:
            raise ValueError(f"{root}: log missing for run {row['run']} task {row['task_id']}")
        result = load_json(folder / "result.json")
        for field in ("success", "stop_reason", "steps", "prompt_tokens", "completion_tokens"):
            if result[field] != row[field]:
                raise ValueError(f"{folder}: aggregate disagrees with result.json on {field}")
        yield {**row, "arm": data["summary"]["label"]}, [
            (folder, result, memory[folder.parent].get(row["task_id"], ()))
        ]


def price_trajectory(row, attempts, pricing, review):
    infrastructure = pricing["infrastructure"]
    calls = [call for attempt in attempts for call in attempt["calls"]]
    wall = row["wall_clock_s"] if "attempts" in row else attempts[0]["wall_clock_s"]
    model = math.fsum(call["model_usd"] for call in calls)
    compute = wall * infrastructure["compute_per_hour"] / 3600
    phase_one_model = math.fsum(call["model_usd"] for call in attempts[0]["calls"])
    phase_one_compute = attempts[0]["wall_clock_s"] * infrastructure["compute_per_hour"] / 3600
    # First-attempt plus retry costs reconcile to automated cost, including shared setup overhead.
    retry_model = model - phase_one_model
    retry_compute = sum(attempt["wall_clock_s"] for attempt in attempts[1:]) * infrastructure["compute_per_hour"] / 3600
    review_count = {"all": len(attempts), "final": 1, "none": 0}[review]
    hourly = infrastructure["engineer_per_hour"]
    review_usd = review_count * infrastructure["review_minutes_per_attempt"] * hourly / 60
    rework_usd = 0.0 if row["success"] else infrastructure["rework_minutes_per_failed_task"] * hourly / 60
    header = [call["gateway_reported_usd"] for call in calls if call["gateway_reported_usd"] is not None]
    return {
        "arm": row["arm"], "task_id": row["task_id"], "run": row["run"], "success": row["success"],
        "stop_reason": row["stop_reason"], "feedback": row.get("feedback"),
        "route_feature": row.get("route_feature"),
        "escalated": row.get("escalated", False),
        "wall_clock_s": wall, "steps": sum(attempt["steps"] for attempt in attempts),
        "peak_input_estimate": max((sum(call["estimated_input"].values()) for call in calls), default=0),
        "component_tokens": total_maps(calls, "billed_tokens", COMPONENTS),
        "component_usd": total_maps(calls, "component_usd", COMPONENTS),
        "cache": total_maps(attempts, "cache", CACHE_COUNTS),
        "gateway_header_cost_calls": len(header),
        "gateway_reported_usd": math.fsum(header) if header else None,
        "model_usd": model,
        "compute_estimated_usd": compute,
        "first_attempt_compute_estimated_usd": phase_one_compute,
        "shared_compute_estimated_usd": compute - retry_compute - phase_one_compute,
        "retry_model_usd": retry_model,
        "retry_compute_estimated_usd": retry_compute,
        "retry_automated_usd": retry_model + retry_compute,
        "automated_usd": model + compute,
        "reviewed_attempts_assumed": review_count,
        "review_estimated_usd": review_usd,
        "rework_estimated_usd": rework_usd,
        "total_estimated_usd": model + compute + review_usd + rework_usd,
        "attempts": attempts,
    }


def summarize(rows):
    count = len(rows)
    successes = sum(row["success"] for row in rows)
    submitted = sum(row["stop_reason"] == "submitted" for row in rows)
    attempts = sum(len(row["attempts"]) for row in rows)
    result = {
        "completed": count, "successful": successes, "submitted": submitted, "attempts": attempts,
        "success_rate": successes / count,
        "escalations": sum(row["escalated"] for row in rows),
        "retried_tasks": sum(len(row["attempts"]) > 1 for row in rows),
        "recovered_on_later_attempt": sum(row["success"] and not row["attempts"][0]["success"] for row in rows),
        "median_wall_s": median(row["wall_clock_s"] for row in rows),
        "mean_wall_s": sum(row["wall_clock_s"] for row in rows) / count,
        "p95_wall_s": sorted(row["wall_clock_s"] for row in rows)[math.ceil(count * .95) - 1],
        "mean_steps": sum(row["steps"] for row in rows) / count,
        "token_budget_stops": sum(attempt["stop_reason"] == "token_budget"
                                  for row in rows for attempt in row["attempts"]),
        "max_steps_stops": sum(attempt["stop_reason"] == "max_steps"
                               for row in rows for attempt in row["attempts"]),
        "component_tokens": total_maps(rows, "component_tokens", COMPONENTS),
        "component_usd": total_maps(rows, "component_usd", COMPONENTS),
        "cache": total_maps(rows, "cache", CACHE_COUNTS),
    }
    headers = [row["gateway_reported_usd"] for row in rows if row["gateway_reported_usd"] is not None]
    result["gateway_reported_usd"] = math.fsum(headers) if headers else None
    result["gateway_header_cost_calls"] = sum(row["gateway_header_cost_calls"] for row in rows)
    result["reviewed_attempts_assumed"] = sum(row["reviewed_attempts_assumed"] for row in rows)
    for key in ("model_usd", "compute_estimated_usd", "retry_model_usd", "retry_compute_estimated_usd",
                "retry_automated_usd", "review_estimated_usd", "rework_estimated_usd", "automated_usd",
                "total_estimated_usd"):
        result[key] = math.fsum(row[key] for row in rows)
    for prefix, field in (("model", "model_usd"), ("automated", "automated_usd"),
                          ("total", "total_estimated_usd")):
        result[f"{prefix}_usd_per_completed"] = result[field] / count
        result[f"{prefix}_usd_per_success"] = result[field] / successes if successes else None
    return result


def make_report(root, aggregate, pricing, review="final", allow_debug=False):
    trajectories = []
    for row, inputs in source_rows(root, aggregate):
        attempts = [
            price_attempt(root, folder, attempt, pricing, allow_debug, memory_events)
            for folder, attempt, memory_events in inputs
        ]
        trajectories.append(price_trajectory(row, attempts, pricing, review))
    if not trajectories:
        raise ValueError("No complete trajectories found")
    arms = sorted({row["arm"] for row in trajectories})
    return {
        "review_policy": review,
        "source_config": load_json(aggregate)["config"],
        "includes_debug_data": any(call["debug"] for row in trajectories
                                    for attempt in row["attempts"] for call in attempt["calls"]),
        "suite": summarize(trajectories),
        "arms": {arm: summarize([row for row in trajectories if row["arm"] == arm]) for arm in arms},
        "trajectories": trajectories,
    }


def write_report(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\r\n")


def write_csv(path, rows):
    if not rows:
        raise ValueError("Cannot write an empty CSV without column names")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path)
    parser.add_argument("--aggregate", required=True, type=Path)
    parser.add_argument("--pricing", type=Path, default=Path("pricing.json"))
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--review", choices=("final", "all", "none"), default="final")
    parser.add_argument("--allow-debug", action="store_true", help="Permit zero-charge fake or local replay logs")
    args = parser.parse_args()
    report = make_report(args.logs, args.aggregate, load_json(args.pricing), args.review, args.allow_debug)
    write_report(args.output, report)
    print(json.dumps(report["arms"], indent=2))


if __name__ == "__main__":
    main()
