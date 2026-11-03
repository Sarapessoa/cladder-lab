# cladder-lab

Trabalho de Tópicos Avançados em PLN (2026.2): raciocínio causal no CLadder, avaliação de LLMs grandes, destilação para um aluno aberto e explicabilidade dos erros.

**Comece por aqui:** [entrada de novos integrantes](docs/primeiros-passos.md) · [estado e pendências](docs/estado-do-projeto.md) · [como contribuir](CONTRIBUTING.md).

## Instalação mínima — sem GPU e sem chaves de API

Requisitos: Git, Python **3.11 ou superior** e acesso ao repositório privado. Execute a partir da raiz do clone. Não é necessário instalar bibliotecas para os dados, as métricas e os testes locais.

```powershell
git clone https://github.com/Sarapessoa/cladder-lab.git
cd cladder-lab
python -m cladder_lab.bootstrap
python -m cladder_lab verify
python -m unittest discover -s tests -v
```

`bootstrap` baixa as duas fontes públicas fixadas em [config/dataset.json](config/dataset.json), regenera os arquivos ignorados pelo Git e verifica seus hashes. **Preserva o manifesto histórico e os planos do piloto.** Não chama modelos nem inicia treino. Com fontes já disponíveis, use `python -m cladder_lab.bootstrap --offline`.

O comando legado `python -m cladder_lab prepare` continua disponível para desenvolver novas versões do dataset em diretórios separados. Não o use para instalar este experimento: ele regrava o manifesto com a versão do Python e os módulos presentes, invalidando os planos congelados. [Detalhes e solução de problemas](docs/primeiros-passos.md).

É normal um clone sem os anexos privados da professora pular o teste de auditoria do XLSX. Esses anexos não são necessários para reproduzir os dados oficiais. A suíte não usa chaves, APIs pagas ou GPU.

## O que já existe

- **Etapa 1 concluída:** 4.779 questões de treino, 180 de validação e 900 de teste, sem sobreposição de IDs, enunciados ou grupos história–grafo. O teste tem 300 itens por degrau e 100 por combinação degrau × tipo de história. Há 3.058 itens reservados fora do treino.
- **Etapa 2 parcial:** piloto concluído em GPT-5.4 e DeepSeek-V4-Pro, com 36 questões, 144 avaliações e custo estimado de US$ 0,552779. Avaliação dos 900 itens preparada, ainda sem execução ou orçamento autorizado.
- **Etapa 3 parcial:** dados da linha de base e importador das três variantes do professor implementados. Teste de QLoRA BF16 concluído na RTX 3050. Treino completo interrompido pelo usuário após 13/571 atualizações, sem checkpoint; deverá começar novamente na máquina do Thiago.
- **Etapa 4 planejada:** perturbações controladas e probing; anotações e experimentos ainda pendentes.

O aluno das novas execuções é **Qwen2.5-1.5B-Instruct**, fixado em [student-local.json](config/student-local.json). O candidato de 7B em `experiment-plan.json` é um snapshot histórico. A mudança do aluno não altera o protocolo dos dois modelos grandes. [Estado detalhado](docs/estado-do-projeto.md).

## Reproduzir as análises do piloto

Após `bootstrap`, estes comandos são locais e não fazem novas chamadas:

```powershell
python -m cladder_lab.experiment report
python -m cladder_lab.review_graphs
python -m cladder_lab.review_structural
```

O piloto consolidado está versionado em `runs/pilot/`: plano, solicitações sem autenticação, respostas brutas, custos e revisões. A **revisão v3** é a análise estrutural atual. V1/v2 são evidência histórica; suas limitações não representam o estado mais recente. [Resultados v3](runs/pilot/review-v3/report.md) · [definições das métricas](docs/metricas-estruturais.md).

## Preparar a avaliação principal

```powershell
python -m cladder_lab.evaluation plan
python -m cladder_lab.evaluation report
```

Esses comandos preparam 3.600 avaliações em dois modelos × duas condições de prompt, sem chamadas pagas. `run` exige orçamento próprio; os US$ 10 do piloto não se estendem ao teste. A projeção histórica é US$ 13,82, sujeita aos comprimentos das respostas e às tarifas vigentes. [Protocolo congelado](docs/avaliacao-etapa2.md).

A especificação anuncia quatro condições, mas enumera somente pergunta direta e CausalCoT. As duas restantes continuam sem definição. O executor de geração dos racionais do professor e a avaliação local do aluno ainda precisam ser implementados; não confundir o importador de dados e o treinador com a etapa 3 completa.

## Trabalhar com o aluno na GPU

O ambiente GPU validado usa Windows x64, Python 3.11, PyTorch CUDA 12.8 e as versões fixadas em `requirements/`. Com [uv instalado](https://docs.astral.sh/uv/getting-started/installation/), a partir da raiz:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup-student.ps1
```

O script prepara `.venv`, instala bibliotecas, restaura os dados e gera os exemplos da linha de base. **Não inicia treino nem chamadas pagas.** Downloads exigem vários GB livres. `-ExecutionPolicy Bypass` vale somente para esse processo de execução do script local.

Depois da instalação, use explicitamente o Python do ambiente:

```powershell
.venv/Scripts/python.exe -m cladder_lab.train_student --mode smoke --output-dir runs/thiago-smoke
```

O teste curto faz oito atualizações; não é avaliação científica. Após confirmar perda finita e memória suficiente, o treino completo da linha de base pode ser iniciado manualmente:

```powershell
.venv/Scripts/python.exe -m cladder_lab.train_student --mode full --variant original --output-dir runs/thiago-original-full
```

O treino ocupa a GPU por horas e salva checkpoints. Não execute duas instâncias na mesma GPU. Na máquina do Thiago, medir novamente o tempo; a estimativa de cinco horas foi obtida na RTX 3050. [Instalação, retomada e protocolo da etapa 3](docs/destilacao-etapa3.md).

## Organização do repositório

| Caminho | Responsabilidade |
|---|---|
| `cladder_lab/` | Preparação, executores, métricas, auditorias e treinador |
| `config/` | Fontes, sementes, modelos, limites e regras explícitas |
| `prompts/` | Prompts usados nos experimentos |
| `tests/` | Testes locais com dados simulados e verificações de reprodução |
| `data/processed/manifest.json`, `ids/`, `group_assignments.json` | Referências versionadas para reconstruir os dados |
| `data/raw/`, demais JSONL em `data/processed/` | Dados locais regenerados; ignorados pelo Git |
| `runs/pilot/` | Evidência experimental consolidada e versionada |
| Outros diretórios em `runs/` | Execuções locais, checkpoints e planos; ignorados até consolidação |
| `reports/` | Relatórios e snapshots históricos; não são monitores de processos |
| `docs/` | Especificação, metodologia, protocolos e instruções da equipe |
| `requirements/`, `scripts/` | Ambiente de treino e instalação |

Não versionar credenciais, `.venv`, caches de modelos ou checkpoints grandes. As chaves entram por variáveis de ambiente ou arquivos privados fora do clone. Arquivos `.env` não são carregados automaticamente. Não é preciso ter credenciais para revisar o trabalho.

## Documentos de referência

- [Especificação da disciplina](docs/Especificacao_Trabalho_TopAvancPLN_2026_resumido.pdf)
- [Relatório dos dados](reports/dataset_report.md) e [metodologia da etapa 1](docs/metodologia-etapa1.md)
- [Checkpoint 1 — rascunho](docs/checkpoint1.md)
- [Modelos e recursos](docs/modelos-e-recursos.md)
- [Piloto da etapa 2](docs/piloto-etapa2.md) e [avaliação principal](docs/avaliacao-etapa2.md)
- [Destilação e treino local](docs/destilacao-etapa3.md)

Relatórios gerados no início podem conter pendências antigas. Para o estado atual, consulte [estado-do-projeto.md](docs/estado-do-projeto.md). Explicações originais ausentes ou inconsistentes foram preservadas e auditadas; presença de explicação não certifica correção matemática. O suporte de treino de cada variante deve ser declarado nas comparações.
