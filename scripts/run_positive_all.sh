#!/bin/bash
# After the main driver finishes, run the positive-control set (43 cases x 2 arms) for every model.
set -u
VENV=$HOME/venvs/vllm-final/bin; MODELS=$HOME/models; LOG=results/final/logs
until grep -q ALL_DONE $LOG/driver.log; do sleep 30; done
for spec in "Qwen2.5-7B-Instruct-AWQ qwen25-7b-awq" "Qwen2.5-7B-Instruct-BF16 qwen25-7b-bf16" \
            "Qwen2.5-14B-Instruct-AWQ qwen25-14b-awq" "HuatuoGPT-o1-7B-BF16 huatuo-o1-7b-bf16" \
            "Qwen2.5-32B-Instruct-AWQ qwen25-32b-awq"; do
  set -- $spec
  MAXLEN=$(awk -v m=$1 '$1==m{print $2}' $LOG/max_model_len.txt | tail -1); MAXLEN=${MAXLEN:-32768}
  $VENV/vllm serve $MODELS/$2 --served-model-name $1 --host 127.0.0.1 --port 8031 --max-model-len $MAXLEN \
      --gpu-memory-utilization 0.9 --seed 0 > $LOG/$1-positive-server.log 2>&1 &
  PID=$!; ok=0
  for i in $(seq 1 180); do curl -s --noproxy '*' http://127.0.0.1:8031/v1/models >/dev/null && { ok=1; break; }; kill -0 $PID 2>/dev/null || break; sleep 5; done
  [ $ok = 1 ] || { echo "SKIP_POS $1"; continue; }
  echo "READY_POS $1 $(date +%H:%M)"
  python scripts/run_final.py --alias $1 --port 8031 --config configs/final-positive-control-2026-12-03.json 2>&1 | tee -a $LOG/$1-positive-client.log | grep -E --line-buffered "to run|Traceback|Error"
  echo "DONE_POS $1 $(date +%H:%M)"
  kill $PID; wait $PID 2>/dev/null; sleep 10
done
echo POS_ALL_DONE
