# Instalação e execução

Para dados, métricas e testes sem GPU, seguir o [README](../README.md). Executar todos os comandos na raiz do clone. Acesso ao repositório privado deve ser concedido pelo responsável no GitHub.

## Ambiente GPU

Ambiente validado: Windows x64, Python 3.11, GPU NVIDIA com suporte a BF16 e driver compatível com CUDA 12.8. Instalar [uv](https://docs.astral.sh/uv/getting-started/installation/) e executar:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup-student.ps1
```

O script cria `.venv`, instala as dependências fixadas e prepara os dados. Não inicia treino. `Bypass` vale somente para esse processo. Ambiente e pesos exigem vários GB livres; os pesos são baixados na primeira execução do treinador.

Verificar CUDA e BF16; os dois valores devem ser `True`:

```powershell
.venv/Scripts/python.exe -c "import torch; print(torch.cuda.is_available()); print(torch.cuda.is_bf16_supported())"
```

## Treinar

Primeiro, executar o teste curto de oito atualizações:

```powershell
.venv/Scripts/python.exe -m cladder_lab.train_student --mode smoke --output-dir runs/gpu-smoke
```

Conferir `report.json`: `status: completed`, perda finita e atualização dos adaptadores. Em caso de falha, consultar `failure.json` e usar outro diretório para uma nova tentativa.

Depois, iniciar a linha de base a partir do modelo original:

```powershell
.venv/Scripts/python.exe -u -m cladder_lab.train_student --mode full --variant original --output-dir runs/original-full
```

Manter a máquina ligada, conectada à energia e sem suspensão. Não executar dois treinos simultâneos na mesma GPU. A conclusão produz `report.json` e `adapter/`; checkpoints ficam em `checkpoints/checkpoint-N`. O adaptador do teste curto não é o ponto de partida do treino completo.

Para retomar uma execução com checkpoint, acrescentar `--resume runs/original-full/checkpoints/checkpoint-N`, mantendo o mesmo `--output-dir`, código, dados e configuração. Confirmar antes que o processo anterior terminou. Sem checkpoint, iniciar uma execução nova.

## Comandos sem inferência

```powershell
python -m cladder_lab.experiment report
python -m cladder_lab.review_graphs
python -m cladder_lab.review_structural
python -m cladder_lab.evaluation plan
python -m cladder_lab.evaluation report
python -m cladder_lab.distillation prepare
python -m cladder_lab.distillation verify
```

Os três primeiros reproduzem as análises do piloto; os demais preparam a avaliação principal e os dados do aluno. Credenciais só são necessárias para chamadas pagas. Na avaliação do teste, usar `ZAI_API_KEY`/`DEEPSEEK_API_KEY` ou `--zai-key-file`/`--deepseek-key-file`; o piloto histórico usava `OPENAI_API_KEY`. `.env` não é lido automaticamente.

## Problemas frequentes

- **Módulo ou arquivo ausente:** conferir a raiz do clone, o Python utilizado e executar `bootstrap`.
- **Hash divergente:** revisar `git diff` e o protocolo; não recalcular hashes manualmente. `bootstrap` preserva o manifesto e recusa arquivos divergentes.
- **CUDA/BF16 indisponível:** conferir GPU, driver e instalação do wheel CUDA. O treinador não usa CPU como alternativa automática.
- **Diretório ocupado:** usar outro nome para um experimento novo; usar `--resume` somente para um checkpoint compatível.
- **Lock remanescente:** remover apenas após confirmar que o PID registrado não está ativo.
- **Troca de máquina:** recriar `.venv`; não copiar locks. Avisos de symlink no Windows indicam uso de cópias no cache, com maior consumo de disco.
