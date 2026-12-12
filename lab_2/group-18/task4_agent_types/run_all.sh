#!/usr/bin/env bash
# Task 4 – full measurement (everything the numbers in results/ are based on).
#
#   bash -ic 'task4_agent_types/run_all.sh'
#
# Needs the UPB AI Gateway key (UPB_AI_GATEWAY_KEY) and the university VPN.
# 3 loops x 10 bench tasks: 4o-mini x 3 runs (90) + luna x 2 runs (60) = 150 task-runs,
# launched in 6 parallel processes. Wall clock ≈ 1 h on a healthy gateway
# (wave 1 ≈ 33 min, wave 2 ≈ 28 min; reflexion sets the pace at ~60-85 s/task),
# cost ≈ $0.50.
# Then it builds results/table.{csv,md} and results/per_task.csv.
set -euo pipefail

cd "$(dirname "$0")/.."
PY=.venv/bin/python
RAW=task4_agent_types/results/raw
LOOPS=(react_thought act_only reflexion)

if [[ -z "${UPB_AI_GATEWAY_KEY:-}" ]]; then
  echo "UPB_AI_GATEWAY_KEY is not set – run me through:  bash -ic 'task4_agent_types/run_all.sh'" >&2
  exit 1
fi

mkdir -p "$RAW" task4_agent_types/logs
pids=()

echo "== wave 1/2: openai.gpt-4o-mini, 3 runs per loop (the comparison that has failures to differ on)"
for loop in "${LOOPS[@]}"; do
  PYTHONDONTWRITEBYTECODE=1 "$PY" -m mini_agent.runner bench \
    --loop "$loop" --model openai.gpt-4o-mini --runs 3 \
    --cache-mode off --extra-modules task4_agent_types/loops.py \
    --run-dir task4_agent_types/logs \
    --out "$RAW/bench_${loop}_4o-mini.json" &
  pids+=($!)
done
status=0; wait "${pids[@]}" || status=$?
[[ $status -ne 0 ]] && echo "!! wave 1 had a failed process (exit $status) – continuing anyway" >&2
pids=()

echo "== wave 2/2: openai.gpt-6-luna, 2 runs per loop (the ceiling)"
for loop in "${LOOPS[@]}"; do
  PYTHONDONTWRITEBYTECODE=1 "$PY" -m mini_agent.runner bench \
    --loop "$loop" --model openai.gpt-6-luna --runs 2 \
    --cache-mode off --extra-modules task4_agent_types/loops.py \
    --run-dir task4_agent_types/logs \
    --out "$RAW/bench_${loop}_luna.json" &
  pids+=($!)
done
status=0; wait "${pids[@]}" || status=$?
[[ $status -ne 0 ]] && echo "!! wave 2 had a failed process (exit $status)" >&2

echo "== building the results table"
"$PY" task4_agent_types/evaluate.py
