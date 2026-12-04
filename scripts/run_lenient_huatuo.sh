#!/bin/bash
set -u
VENV=$HOME/venvs/vllm-final/bin; LOG=results/final/logs
until grep -q POS_ALL_DONE $LOG/positive-driver.log; do sleep 30; done
$VENV/vllm serve $HOME/models/huatuo-o1-7b-bf16 --served-model-name HuatuoGPT-o1-7B-BF16 --host 127.0.0.1 --port 8031 \
    --max-model-len 32768 --gpu-memory-utilization 0.9 --seed 0 > $LOG/huatuo-lenient-server.log 2>&1 &
PID=$!
for i in $(seq 1 180); do curl -s --noproxy '*' http://127.0.0.1:8031/v1/models >/dev/null && break; sleep 5; done
echo "READY_LENIENT $(date +%H:%M)"
python scripts/run_final.py --alias HuatuoGPT-o1-7B-BF16 --config configs/final-huatuo-lenient-2026-12-03.json 2>&1 | tee -a $LOG/huatuo-lenient-client.log | grep -E --line-buffered "to run|[0-9]00/|Traceback|Error"
kill $PID; wait $PID 2>/dev/null
echo LENIENT_DONE
