"""Run matched Task 3 bench experiments with the provided loop and tool layer."""

from __future__ import annotations

import argparse
import json
import os
import platform
import random
import shutil
import sys
import tempfile
import time
import uuid
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse


ARMS = ("baseline", "weak", "routing", "cascade", "retry_same", "retry_fresh")
LUNA = "openai.gpt-6-luna"
WEAK = "openai.gpt-4o-mini"
DEFAULT_TASKS = (
    "bench01_to_str_none",
    "bench02_validation_index",
    "bench03_negative_amounts",
    "bench06_csv_delimiter",
    "bench07_parse_loose",
    "bench09_project_root",
)


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def model_schedule(arm, has_failing_test, attempts):
    if arm == "baseline":
        return [LUNA]
    if arm == "weak":
        return [WEAK]
    if arm == "routing":
        return [WEAK if has_failing_test else LUNA]
    if arm == "cascade":
        return [WEAK, LUNA]
    return [WEAK] * (attempts - 1) + [LUNA]


def has_failing_test_hint(prompt):
    """Look for the supplied standalone public test hint before the final instructions."""
    return prompt.rsplit("\n\n", 2)[-2:-1] == ["Some tests of the repository fail."]


def visible_gate(result, original, edited, public_check):
    if result.stop_reason != "submitted":
        return f"stop_{result.stop_reason}"
    if not any(original.get(path) != edited.get(path)
               for path in original.keys() | edited.keys() if path.startswith("src/")):
        return "no_src_change"
    if not public_check():
        return "public_tests_failed"
    return "accepted_by_visible_gate"


def attempt_agent(task, model, number, context, workspace, task_dir, options, identity):
    from common.llm_client import LLMClient
    from mini_agent.agent import Agent
    from mini_agent.policies import FullReplay, PolicyContext
    from mini_agent.tools import Tools
    from retry_context import ContinueAttempt

    folder = task_dir / f"attempt-{number:02}"
    folder.mkdir()
    llm = LLMClient(
        model="fake" if options["debug_fake"] else model,
        log_path=folder / "llm.jsonl",
        cache_dir=None,
        cache_mode="off",
        cache_salt=identity,
        run_id=f"{task_dir.parent.parent.name}/{task_dir.parent.name}/{task['id']}/{number}",
    )
    tools = Tools(workspace=workspace, notes_path=Path(workspace).parent / (
        "notes.md" if options["arm"] == "retry_same" else f"notes-{number}.md"
    ))
    policy = FullReplay(PolicyContext(
        llm=llm,
        notes_read=lambda: tools._notes_read().output["notes"],
        notes_write=tools._notes_write,
        log=llm.log,
    ))
    arguments = dict(
        llm=llm, tools=tools, policy=policy,
        max_steps=options["max_steps"], max_prompt_tokens=options["max_prompt_tokens"],
    )
    agent = ContinueAttempt(prior_messages=context, **arguments) if context else Agent(**arguments)
    if options["debug_fake"]:
        os.environ["LAB2_FAKE_WORKSPACE"] = str(workspace)
    return folder, agent.run(task), agent.messages


def run_trajectory(task, arm, run, options):
    from mini_agent import checks

    options = {**options, "arm": arm}
    task_dir = Path(options["output"]) / arm / f"run-{run:02}" / task["id"]
    task_dir.mkdir(parents=True)
    started = time.perf_counter()
    prior_messages = []
    records = []
    public_task = {"id": task["id"], "prompt": checks.bench_prompt(task)}
    route_feature = has_failing_test_hint(public_task["prompt"])
    schedule = model_schedule(arm, route_feature, options["attempts"])
    with tempfile.TemporaryDirectory(prefix="lab2-task3-") as work:
        workspace = checks.fresh_workspace(Path(work) / "lumen")
        checks.apply_bug(workspace, task["bug"])
        original = checks.snapshot_workspace(workspace)
        for number, model in enumerate(schedule, 1):
            elapsed = time.perf_counter()
            if number > 1 and arm != "retry_same":
                checks.restore_workspace(workspace, original)
            identity = f"{options['experiment_id']}:{arm}:{run}:{task['id']}:{number}"
            # The starter truncates the user routing field to 64 characters.
            identity = uuid.uuid5(uuid.NAMESPACE_URL, identity).hex
            folder, result, transcript = attempt_agent(
                public_task, model, number, prior_messages, workspace, task_dir, options, identity
            )
            reason = None
            if arm == "cascade" and number == 1:
                reason = visible_gate(
                    result, original, checks.snapshot_workspace(workspace),
                    lambda: checks._pytest(workspace)[0],
                )
            # Keep hidden tests and all artifacts from executing them in the scorer's temporary copy.
            with tempfile.TemporaryDirectory(prefix="score-", dir=work) as scoring_dir:
                scoring_workspace = Path(scoring_dir) / "lumen"
                shutil.copytree(workspace, scoring_workspace, ignore=checks.IGNORE)
                verification = checks.check_bench(task, scoring_workspace)
            check = {key: verification[key] for key in ("success", "hidden_ok", "project_tests_ok")}
            row = {
                **result.as_dict(),
                "attempt": number,
                "model": "fake" if options["debug_fake"] else model,
                "check": check,
                "success": check["success"],
                "visible_gate": reason,
                "retained_messages_at_start": len(prior_messages),
                "attempt_wall_s": time.perf_counter() - elapsed,
            }
            write_json(folder / "result.json", row)
            records.append({**row, "path": folder.relative_to(Path(options["output"])).as_posix()})
            if arm == "cascade" and reason == "accepted_by_visible_gate":
                break
            if arm.startswith("retry_") and check["success"]:
                break
            if arm == "retry_same":
                prior_messages = transcript
    return {
        "task_id": task["id"],
        "feedback": task["feedback"],
        "route_feature": route_feature if arm == "routing" else None,
        "arm": arm,
        "run": run,
        "success": records[-1]["success"],
        "stop_reason": records[-1]["stop_reason"],
        "wall_clock_s": time.perf_counter() - started,
        "attempts": records,
        "escalated": arm == "cascade" and len(records) > 1,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab-root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True, help="New directory for logs and suite results")
    parser.add_argument("--tasks", nargs="+", default=DEFAULT_TASKS)
    parser.add_argument("--arms", nargs="+", choices=ARMS, default=ARMS)
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--attempts", type=int, default=2, help="Retry cap; the final permitted attempt uses Luna")
    parser.add_argument("--max-steps", type=int, default=16, help="Per attempt")
    parser.add_argument("--max-prompt-tokens", type=int, default=160_000, help="Per attempt")
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--seed", type=int, default=18, help="Shuffle order of matched jobs")
    parser.add_argument("--debug-fake", action="store_true")
    args = parser.parse_args()
    if args.attempts < 2 or min(args.runs, args.max_steps, args.max_prompt_tokens, args.jobs) < 1:
        parser.error("Use a cap of at least two attempts and positive run, budget and worker counts.")
    if len(set(args.tasks)) != len(args.tasks) or len(set(args.arms)) != len(args.arms):
        parser.error("Each task and arm must appear once.")
    sys.path.insert(0, str(args.lab_root.resolve()))
    from mini_agent import checks

    if not args.debug_fake:
        if os.name == "nt" or not (checks.LUMEN / "run_checks.sh").stat().st_mode & 0o111:
            parser.error("Use Linux with an executable environment/lumen/run_checks.sh.")
        endpoint = urlparse(os.getenv("UPB_AI_GATEWAY_BASE_URL", ""))
        if (not os.getenv("UPB_AI_GATEWAY_KEY") or endpoint.scheme != "https"
                or endpoint.hostname not in {"ai-gateway.upb.de", "ai-gateway.uni-paderborn.de"}):
            parser.error("Configure a UPB Gateway key and HTTPS base URL in the lab .env.")
    tasks = {task["id"]: task for task in checks.load_tasks("bench")}
    if unknown := set(args.tasks) - tasks.keys():
        parser.error(f"Unknown bench tasks: {', '.join(sorted(unknown))}")
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    jobs = [(tasks[task], arm, run) for run in range(1, args.runs + 1)
            for task in args.tasks for arm in args.arms]
    random.Random(args.seed).shuffle(jobs)
    options = {
        **vars(args), "lab_root": str(args.lab_root.resolve()), "output": str(args.output),
        "suite": "bench", "cache_mode": "off", "experiment_id": uuid.uuid4().hex[:12],
        "python": platform.python_version(), "platform": platform.platform(),
        "execution_order": [[task["id"], arm, run] for task, arm, run in jobs],
    }
    aggregate = {"config": options, "finished": False, "planned": len(jobs), "rows": [], "errors": []}
    target = args.output / "suite_results.json"
    write_json(target, aggregate)
    started = time.perf_counter()
    with ProcessPoolExecutor(max_workers=args.jobs) as executor:
        futures = {executor.submit(run_trajectory, *job, options): job for job in jobs}
        for future in as_completed(futures):
            task, arm, run = futures[future]
            try:
                row = future.result()
            except Exception as exc:
                # Gateway exceptions can include response bodies. Keep the error type only.
                failure = {"task_id": task["id"], "arm": arm, "run": run, "error": type(exc).__name__}
                aggregate["errors"].append(failure)
                print(f"{arm} / {run} / {task['id']}: ERROR {type(exc).__name__}", flush=True)
            else:
                aggregate["rows"].append(row)
                aggregate["rows"].sort(key=lambda row: (row["arm"], row["run"], row["task_id"]))
                label = "PASS" if row["success"] else "FAIL"
                print(f"{arm} / {run} / {task['id']}: {label} ({len(row['attempts'])} attempts)", flush=True)
            aggregate["elapsed_s"] = time.perf_counter() - started
            write_json(target, aggregate)
    aggregate["finished"] = len(aggregate["rows"]) == len(jobs)
    write_json(target, aggregate)
    if aggregate["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
