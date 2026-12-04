#!/bin/bash
# Serve each frozen model with vLLM in turn and run its 532-run grid. Run from project root.
set -u
VENV=$HOME/venvs/vllm-final/bin
MODELS=$HOME/models
LOG=results/final/logs
complete() {  # all shards named in the safetensors index (or the single file) are present
  local d=$MODELS/$1
  if [ -f $d/model.safetensors.index.json ]; then
    python -c "import json,os,sys;m=json.load(open('$d/model.safetensors.index.json'))['weight_map'];sys.exit(0 if all(os.path.exists('$d/'+f) for f in set(m.values())) else 1)"
  else [ -f $d/model.safetensors ]; fi
}
for spec in "Qwen2.5-7B-Instruct-AWQ qwen25-7b-awq" "Qwen2.5-7B-Instruct-BF16 qwen25-7b-bf16" \
            "Qwen2.5-14B-Instruct-AWQ qwen25-14b-awq" "HuatuoGPT-o1-7B-BF16 huatuo-o1-7b-bf16" \
            "Qwen2.5-32B-Instruct-AWQ qwen25-32b-awq"; do
  set -- $spec
  until complete $2 && ! pgrep -f "hf download.*$2" >/dev/null; do sleep 30; done
  for MAXLEN in 32768 24576; do
    $VENV/vllm serve $MODELS/$2 --served-model-name $1 --host 127.0.0.1 --port 8031 --max-model-len $MAXLEN \
        --gpu-memory-utilization 0.9 --seed 0 > $LOG/$1-server.log 2>&1 &
    PID=$!; ok=0
    for i in $(seq 1 180); do
      curl -s --noproxy '*' http://127.0.0.1:8031/v1/models >/dev/null && { ok=1; break; }
      kill -0 $PID 2>/dev/null || break; sleep 5
    done
    [ $ok = 1 ] && break
    echo "SERVER_FAIL $1 max_model_len=$MAXLEN"; kill $PID 2>/dev/null; wait $PID 2>/dev/null; sleep 5
  done
  [ $ok = 1 ] || { echo "SKIP $1"; continue; }
  echo "READY $1 max_model_len=$MAXLEN $(date +%H:%M)"
  echo "$1 $MAXLEN" >> $LOG/max_model_len.txt
  python scripts/run_final.py --alias $1 --port 8031 2>&1 | tee -a $LOG/$1-client.log | grep -E --line-buffered "to run|/|Traceback|Error"
  echo "DONE $1 $(date +%H:%M)"
  kill $PID; wait $PID 2>/dev/null; sleep 10
done
echo ALL_DONE
