"""Task 4 – Agent types: same task, different loops (bench suite).

Configurations (registered in LOOPS, loaded with --extra-modules task4_agent_types/loops.py):

    react_thought  A – ReAct: thought → action → observation. The thought is a required argument
                     on every tool call (the provided baseline hides the model's reasoning).
    act_only       The ablation: the same loop with the visible reasoning deleted (the argument
                   is optional and the prompt forbids it). This removes the forced visible
                   thought; it cannot remove the hidden reasoning of a model like gpt-6-luna.
    reflexion      B – up to 3 attempts that split the step budget. Whether an attempt failed is
                   decided by the project's own checks (./run_checks.sh, run through the agent's
                   own tool — a test result, not a model opinion). The self-critique of a failed
                   attempt is kept for the next attempt (in its system prompt).

    python -m mini_agent.runner bench --loop react_thought --extra-modules task4_agent_types/loops.py
"""

from __future__ import annotations

import json
import time

from mini_agent import checks
from mini_agent.agent import LOOPS, Agent, RunResult

THOUGHT_RULE = ("Every tool call must include a `thought` argument: one or two sentences on what you "
                "know, what you assume, and why you make exactly this call.")
NO_THOUGHT_RULE = ("Call tools directly and do not write out your reasoning. Do not add a `thought` "
                   "argument unless a schema requires it.")


class _ThoughtTools:
    """The same tool layer plus a `thought` argument on every tool call, stripped before execution."""

    def __init__(self, tools, require_thought: bool) -> None:
        self._tools = tools
        self._require = require_thought

    def schemas(self) -> list[dict]:
        out = []
        for schema in self._tools.schemas():
            function = schema["function"]
            parameters = function["parameters"]
            properties = {**parameters["properties"],
                          "thought": {"type": "string",
                                      "description": "One or two sentences: what you know, what you "
                                                     "assume, and why you make exactly this call."}}
            required = list(parameters["required"])
            if self._require:
                required.append("thought")
            out.append({**schema, "function": {**function, "parameters": {**parameters,
                                                                         "properties": properties,
                                                                         "required": required}}})
        return out

    def execute(self, name: str, arguments: str):
        try:
            args = json.loads(arguments) if isinstance(arguments, str) and arguments.strip() else {}
            if isinstance(args, dict) and "thought" in args:
                del args["thought"]
                arguments = json.dumps(args, ensure_ascii=False)
        except json.JSONDecodeError:
            pass  # the real tool layer reports bad arguments itself
        return self._tools.execute(name, arguments)

    @property
    def submitted(self):
        return self._tools.submitted

    @submitted.setter
    def submitted(self, value) -> None:
        self._tools.submitted = value

    def __getattr__(self, item):
        return getattr(self._tools, item)


class ReactThought(Agent):
    """A – ReAct with the thought explicit."""

    name = "react_thought"

    def __init__(self, *, require_thought: bool = True, **kwargs) -> None:
        super().__init__(**kwargs)
        self.require_thought = require_thought
        self.tools = _ThoughtTools(self.tools, require_thought)
        self.system_prompt += "\n\n" + (THOUGHT_RULE if require_thought else NO_THOUGHT_RULE)


class ActOnly(ReactThought):
    """The ablation: react_thought with the visible reasoning deleted."""

    name = "act_only"

    def __init__(self, **kwargs) -> None:
        super().__init__(require_thought=False, **kwargs)


class Reflexion(ReactThought):
    """B – Reflexion: attempts share the step budget; the project's own checks decide whether an
    attempt failed; the self-critique of a failed attempt is kept for the next attempt."""

    name = "reflexion"

    def __init__(self, *, attempts: int = 3, **kwargs) -> None:
        super().__init__(**kwargs)
        self.attempts = attempts

    def run(self, task: dict) -> RunResult:
        started = time.time()
        per_attempt = max(1, self.max_steps // self.attempts)
        snapshot = checks.snapshot_workspace(self.tools.root)
        self.base_prompt = self.system_prompt
        attempt_results: list[RunResult] = []
        attempt_log: list[dict] = []
        for attempt in range(1, self.attempts + 1):
            if attempt > 1:
                checks.restore_workspace(self.tools.root, snapshot)
            self.max_steps = per_attempt
            result = super().run(task)  # one attempt, fresh context
            attempt_results.append(result)
            grounded = self._project_checks()
            ok = result.stop_reason == "submitted" and grounded["exit_code"] == 0
            attempt_log.append({"attempt": attempt, "steps": result.steps,
                                "stop_reason": result.stop_reason,
                                "checks_exit_code": grounded["exit_code"], "grounded_ok": ok})
            if ok:
                break
            if attempt < self.attempts and self.llm.usage.prompt_tokens < self.max_prompt_tokens:
                self.system_prompt = self._critique(task, result, grounded)
        final = RunResult(task_id=task["id"])
        final.steps = sum(r.steps for r in attempt_results)
        final.stop_reason = attempt_log[-1]["stop_reason"]
        final.submitted = self.tools.submitted
        final.wall_clock_s = round(time.time() - started, 2)
        final.peak_context_tokens = max(r.peak_context_tokens for r in attempt_results)
        final.tool_calls = sum(r.tool_calls for r in attempt_results)
        final.tool_errors = sum(r.tool_errors for r in attempt_results)
        usage = self.llm.usage
        final.prompt_tokens = usage.prompt_tokens
        final.completion_tokens = usage.completion_tokens
        final.cached_prompt_tokens = usage.cached_prompt_tokens
        final.calls = usage.calls
        final.cache_hits = usage.cache_hits
        final.policy_stats = {"attempts": attempt_log, "require_thought": self.require_thought,
                              "per_attempt_steps": per_attempt}
        final.memory_stats = self.memory.stats()
        return final

    def _project_checks(self) -> dict:
        """Grounded evaluator: the project's own check runner, executed with the agent's own tool."""
        tool_result = self.tools.execute("run_command", json.dumps({"command": "./run_checks.sh"}))
        output = tool_result.output if isinstance(tool_result.output, dict) else {}
        return {"exit_code": output.get("exit_code", -1),
                "output": str(output.get("output") or tool_result.error or "")[-1200:]}

    def _critique(self, task: dict, result: RunResult, grounded: dict) -> str:
        tail = "\n".join(f"{m.role}: {(m.content or '')[:300]}" for m in self.messages[-10:])
        prompt = (f"A software engineering attempt failed.\n\nTask:\n{task['prompt'][:1500]}\n\n"
                  f"Last messages of the attempt:\n{tail}\n\n"
                  f"The project's checks (./run_checks.sh) exited with code {grounded['exit_code']}:\n"
                  f"{grounded['output']}\n\n"
                  "Critique this attempt: what went wrong, and what exactly should the next attempt do "
                  "differently? Ground the critique in the check output and the observations, not in opinions.")
        answer = self.llm.chat([{"role": "user", "content": prompt}], tag="critique")
        critique = (answer.content or "").strip() or ("No critique available. Be more careful: read before "
                                                      "you edit, and verify with the project's checks.")
        return self.base_prompt + ("\n\nCritique of your previous attempt (it failed the project's checks):\n"
                                   + critique)


# The registry. Loaded by the runner with --extra-modules task4_agent_types/loops.py
LOOPS[ReactThought.name] = ReactThought
LOOPS[ActOnly.name] = ActOnly
LOOPS[Reflexion.name] = Reflexion
