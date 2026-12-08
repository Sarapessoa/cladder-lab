#!/usr/bin/env bash
# Etapa 4 no RunPod (RTX 4090, Ubuntu 22.04, Python 3.11): perturbações nos alunos e probing.
# Uso, na raiz do clone (branch com runs/stage4/perturbations.jsonl e os adaptadores via Git LFS):
#   export HF_TOKEN=...   # conta com a licença do Gemma aceita
#   bash scripts/stage4-pod.sh          # perturbações e probing
#   bash scripts/stage4-pod.sh paired   # controle: originais e perturbadas na mesma execução (students-paired.jsonl)
# Retomável: execuções concluídas são puladas pelos próprios comandos. Não chama APIs pagas.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${HF_TOKEN:?Defina HF_TOKEN (licença do google/gemma-3-4b-it aceita)}"
mkdir -p runs/stage4
LOG=runs/stage4/pod-pipeline.log
stamp() { echo "=== $1 $(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee -a "$LOG"; }

stamp "SETUP START"
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
if [ -d .git ]; then git lfs pull; fi  # sem .git: arquivos enviados já com o conteúdo dos adaptadores
TORCH_INDEX=(--extra-index-url https://download.pytorch.org/whl/cu128 --index-strategy unsafe-best-match)
[ -x .venv/bin/python ] || { uv venv --python 3.11 .venv; uv pip install --python .venv/bin/python "${TORCH_INDEX[@]}" -r requirements/pod-train-py311.txt; }
[ -x .venv-vllm/bin/python ] || { uv venv --python 3.11 .venv-vllm; uv pip install --python .venv-vllm/bin/python "${TORCH_INDEX[@]}" -r requirements/pod-vllm-py311.txt; }
.venv/bin/python -m cladder_lab.bootstrap
.venv/bin/python - <<'EOF'
import json
from huggingface_hub import snapshot_download
cfg = json.load(open("config/student-local.json", encoding="utf-8"))
snapshot_download(cfg["model"], revision=cfg["revision"], cache_dir=".cache/huggingface")
print("WEIGHTS_OK")
EOF
nvidia-smi > runs/stage4/pod-nvidia-smi.txt
.venv/bin/python -m pip freeze > runs/stage4/pod-pip-freeze.txt 2>/dev/null || uv pip freeze --python .venv/bin/python > runs/stage4/pod-pip-freeze.txt
uv pip freeze --python .venv-vllm/bin/python > runs/stage4/pod-vllm-freeze.txt
stamp "SETUP OK"

if [ "${1:-full}" = paired ]; then
  for v in base unfiltered original; do
    stamp "PAIRED START $v"
    .venv-vllm/bin/python -u -m cladder_lab.stage4 students --paired --variant "$v" --backend vllm >> "runs/stage4/students-paired-$v.log" 2>&1
    rm -rf "runs/stage4/student-$v-paired/merged-model"
    stamp "PAIRED EXIT $v"
  done
  tar czf runs/stage4-paired-results.tgz runs/stage4/student-*-paired runs/stage4/students-paired-*.log runs/stage4/pod-*.txt "$LOG"
  stamp "ALL DONE (baixar runs/stage4-paired-results.tgz)"
  exit 0
fi

for v in base unfiltered original; do
  stamp "PERTURB START $v"
  .venv-vllm/bin/python -u -m cladder_lab.stage4 students --variant "$v" --backend vllm >> "runs/stage4/students-$v.log" 2>&1
  rm -rf "runs/stage4/student-$v-perturb/merged-model"
  stamp "PERTURB EXIT $v"
done

for v in base unfiltered original; do
  stamp "PROBE EXTRACT START $v"
  .venv/bin/python -u -m cladder_lab.probing extract --variant "$v" >> "runs/stage4/probe-$v.log" 2>&1
  stamp "PROBE EXTRACT EXIT $v"
done
stamp "PROBE FIT START"
.venv/bin/python -u -m cladder_lab.probing fit --device cuda >> runs/stage4/probe-fit.log 2>&1
stamp "PROBE FIT EXIT"

tar czf runs/stage4-pod-results.tgz runs/stage4
stamp "ALL DONE (baixar runs/stage4-pod-results.tgz)"
