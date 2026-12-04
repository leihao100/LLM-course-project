#!/bin/bash
# Harness intervention (post hoc, 2026-12-04): 3 models x {main grid, positive control} x 2 harness arms.
set -u
VENV=$HOME/venvs/vllm-final/bin; MODELS=$HOME/models; LOG=results/final/logs
for spec in "Qwen2.5-7B-Instruct-BF16 qwen25-7b-bf16" "Qwen2.5-14B-Instruct-AWQ qwen25-14b-awq" \
            "Qwen2.5-32B-Instruct-AWQ qwen25-32b-awq"; do
  set -- $spec
  MAXLEN=$(awk -v m=$1 '$1==m{print $2}' $LOG/max_model_len.txt | tail -1); MAXLEN=${MAXLEN:-32768}
  $VENV/vllm serve $MODELS/$2 --served-model-name $1 --host 127.0.0.1 --port 8031 --max-model-len $MAXLEN \
      --gpu-memory-utilization 0.9 --seed 0 > $LOG/$1-harness-server.log 2>&1 &
  PID=$!; ok=0
  for i in $(seq 1 180); do curl -s --noproxy '*' http://127.0.0.1:8031/v1/models >/dev/null && { ok=1; break; }; kill -0 $PID 2>/dev/null || break; sleep 5; done
  [ $ok = 1 ] || { echo "SKIP_HARNESS $1"; continue; }
  echo "READY_HARNESS $1 $(date +%H:%M)"
  for cfg in configs/final-harness-2026-12-04.json configs/final-harness-positive-2026-12-04.json; do
    python scripts/run_final.py --alias $1 --port 8031 --config $cfg 2>&1 | tee -a $LOG/$1-harness-client.log | grep -E --line-buffered "to run|Traceback|Error| in .* min"
  done
  echo "DONE_HARNESS $1 $(date +%H:%M)"
  kill $PID; wait $PID 2>/dev/null; sleep 10
done
echo HARNESS_ALL_DONE
