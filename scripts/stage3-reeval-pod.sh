#!/usr/bin/env bash
# Reavaliação da etapa 3 no RunPod com o vLLM corrigido (08/12/2026).
# Diagnóstico: nas avaliações completas, o Gemma 3 no vLLM 0.11 muda o estilo das respostas conforme o lote
# (14–25% começam com "Okay, let's", contra 97% na execução pareada e 8/8 no transformers). Suspeita: cache de prefixo.
# 1) Aluno sem treino, só CausalCoT, sem cache de prefixo; se ≥ 90% das respostas tiverem o estilo do transformers,
#    a correção vale. Senão, tenta também enforce_eager. Se nenhuma corrigir, para sem reavaliar.
# 2) Reavalia as variantes em runs/stage3-v2 (pergunta direta e CausalCoT, 900 questões), com a opção escolhida.
# Uso: export HF_TOKEN=...; bash scripts/stage3-reeval-pod.sh
#      SPECS="original:" VLLM_OPTIONS='{"enable_prefix_caching": false}' bash scripts/stage3-reeval-pod.sh   # só uma variante
set -euo pipefail
cd "$(dirname "$0")/.."
: "${HF_TOKEN:?Defina HF_TOKEN (licença do google/gemma-3-4b-it aceita)}"
mkdir -p runs/stage3-v2
LOG=runs/stage3-v2/pod-pipeline.log
stamp() { echo "=== $1 $(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee -a "$LOG"; }
COT=causal_cot_original_six_steps

stamp "SETUP START"
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
TORCH_INDEX=(--extra-index-url https://download.pytorch.org/whl/cu128 --index-strategy unsafe-best-match)
[ -x .venv-vllm/bin/python ] || { uv venv --python 3.11 .venv-vllm; uv pip install --python .venv-vllm/bin/python "${TORCH_INDEX[@]}" -r requirements/pod-vllm-py311.txt; }
.venv-vllm/bin/python -m cladder_lab.bootstrap
.venv-vllm/bin/python - <<'EOF'
import json
from huggingface_hub import snapshot_download
cfg = json.load(open("config/student-local.json", encoding="utf-8"))
snapshot_download(cfg["model"], revision=cfg["revision"], cache_dir=".cache/huggingface")
print("WEIGHTS_OK")
EOF
nvidia-smi > runs/stage3-v2/pod-nvidia-smi.txt
uv pip freeze --python .venv-vllm/bin/python > runs/stage3-v2/pod-vllm-freeze.txt
stamp "SETUP OK"

okay_share() {  # fração das respostas CausalCoT que começam como no transformers
  .venv-vllm/bin/python - "$1" <<'EOF'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
rows = [r for r in rows if r["condition"] == "causal_cot_original_six_steps"]
ok = sum(((r.get("reasoning") or {}).get("text") or "").lstrip().startswith("Okay") for r in rows)
print(f"{ok / max(len(rows), 1):.3f}")
EOF
}

CHOSEN="${VLLM_OPTIONS:-}"  # já validado: pula o diagnóstico (ex.: VLLM_OPTIONS='{"enable_prefix_caching": false}')
i=0
[ -n "$CHOSEN" ] || for opts in '{"enable_prefix_caching": false}' '{"enable_prefix_caching": false, "enforce_eager": true}'; do
  i=$((i + 1))
  stamp "DIAG START $i $opts"
  CLADDER_VLLM_OPTIONS="$opts" .venv-vllm/bin/python -u -m cladder_lab.stage3 eval --work-dir "runs/stage3-diag$i" \
    --variant base --condition "$COT" --backend vllm >> "runs/stage3-v2/diag$i.log" 2>&1 || true
  share=$(okay_share "runs/stage3-diag$i/eval-base/results.jsonl" 2>/dev/null || echo 0)
  stamp "DIAG EXIT $i okay_share=$share"
  if .venv-vllm/bin/python -c "import sys; sys.exit(0 if float('$share') >= 0.9 else 1)"; then CHOSEN="$opts"; break; fi
done
if [ -z "$CHOSEN" ]; then
  tar czf runs/stage3-v2-results.tgz runs/stage3-v2 $(ls -d runs/stage3-diag* 2>/dev/null)
  stamp "ALL DONE SEM CORREÇÃO (baixar runs/stage3-v2-results.tgz)"
  exit 0
fi
echo "$CHOSEN" > runs/stage3-v2/vllm-options.json
stamp "CHOSEN $CHOSEN"

export CLADDER_VLLM_OPTIONS="$CHOSEN"
until [ -f runs/stage3-v2/.adapters-ready ]; do sleep 30; done  # adaptadores enviados em paralelo ao setup
SPECS=${SPECS:-"base: unfiltered: unfiltered:500 unfiltered:1500 unfiltered:2500 answer_correct: answer_and_graph_correct:"}
for spec in $SPECS; do
  v=${spec%%:*}; n=${spec#*:}
  args=(--work-dir runs/stage3-v2 --variant "$v" --backend vllm)
  [ -n "$n" ] && args+=(--train-size "$n")
  name=$v${n:+-n$n}
  stamp "EVAL START $name"
  .venv-vllm/bin/python -u -m cladder_lab.stage3 eval "${args[@]}" >> "runs/stage3-v2/eval-$name.log" 2>&1 || stamp "EVAL FAIL $name"
  rm -rf "runs/stage3-v2/eval-$name/merged-model"
  stamp "EVAL EXIT $name"
  tar czf runs/stage3-v2-results.tgz --exclude=adapter --exclude=merged-model runs/stage3-v2 $(ls -d runs/stage3-diag* 2>/dev/null)
done
stamp "ALL DONE (baixar runs/stage3-v2-results.tgz)"
