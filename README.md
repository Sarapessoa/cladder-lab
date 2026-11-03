# cladder-lab

Trabalho de Tópicos Avançados em Processamento de Linguagem Natural (2026.2).

Investigação do raciocínio causal de modelos de linguagem com o benchmark CLadder, incluindo avaliação de LLMs grandes, destilação para um modelo aberto menor e explicabilidade dos erros.

## Etapas

1. Preparar subconjuntos reprodutíveis do CLadder, com treino e teste disjuntos.
2. Reproduzir a avaliação com pergunta direta e CausalCoT em pelo menos dois LLMs grandes.
3. Destilar o raciocínio do professor para um modelo aberto de até 8B parâmetros.
4. Analisar onde e por que os modelos erram com técnicas de explicabilidade.

## Especificação

Consulte a [especificação do trabalho](docs/Especificacao_Trabalho_TopAvancPLN_2026_resumido.pdf) para requisitos, entregáveis e prazos.

## Estado do projeto

Etapa 1 implementada: fontes oficiais conciliadas com o XLSX da turma, auditoria dos anexos, deduplicação, divisão por grupos história–grafo e exportação de entradas sem gabaritos.

- Treino: 4.779 itens.
- Validação: 180 itens, 20 por degrau × tipo de história.
- Teste: 900 itens, 100 por degrau × tipo de história.
- Reserva: 3.058 itens de grupos de teste/validação, fora do treino.

Os três conjuntos não compartilham IDs, entradas textuais ou grupos história–grafo. Candidatos definidos: GPT-5.4 e DeepSeek-V4-Pro via API; Qwen2.5-7B-Instruct como aluno. APIs pagas e GPU estão disponíveis. O piloto tem teto conjunto de US$ 10; VRAM e orçamento das etapas seguintes ainda precisam ser definidos.

## Piloto da etapa 2

O piloto seleciona 36 questões da validação, quatro por degrau × tipo de história, e prepara 144 avaliações nos dois modelos e nas duas condições. O CausalCoT original usa duas chamadas, totalizando até 216 chamadas. Não usa itens do teste.

O piloto foi executado: **144 avaliações, 216 chamadas e custo estimado de US$ 0,552779**, sem erros de API ou saídas truncadas. A revisão estrutural v3 resolveu os 18 casos pendentes: os 72 grafos CausalCoT são interpretáveis, 71 corretos. SID, SHD, GED dirigido e a distância usada pelo avaliador público CLadder estão implementados. [Resultados estruturais atuais](runs/pilot/review-v3/report.md) e [custos e acurácias](runs/pilot/review-v2/report.md). Relatórios originais e respostas brutas foram preservados; reanálises não fazem chamadas pagas.

```powershell
python -m cladder_lab.experiment plan
python -m cladder_lab.experiment run
python -m cladder_lab.experiment report
python -m cladder_lab.review_graphs
python -m cladder_lab.review_structural
```

`plan` e `report` são locais. `run` exige `OPENAI_API_KEY` e `DEEPSEEK_API_KEY` no ambiente ou arquivos privados indicados por `--openai-key-file` e `--deepseek-key-file`. Não colocar chaves no repositório. No T3, usar os campos privados de credenciais.

As saídas ficam em `runs/pilot/`, incluindo plano, solicitações, respostas brutas, tokens, custos estimados e relatório. A execução retoma chamadas concluídas e não repete automaticamente chamadas cujo resultado seja indeterminado. O teto é compartilhado pelos dois provedores, incluindo retomadas. Consulte o [protocolo do piloto](docs/piloto-etapa2.md) antes de executar.

## Executar

Python 3.11 ou superior, sem dependências externas. A execução de referência usa **Python 3.14.5**; a versão é registrada no manifesto. Execute a partir da raiz do repositório:

```powershell
python -m cladder_lab prepare
python -m cladder_lab verify
python -m unittest discover -s tests -v
```

`prepare` baixa somente duas fontes públicas, fixadas por revisão e SHA-256 em [config/dataset.json](config/dataset.json). Fontes já presentes são verificadas e reutilizadas. Uma fonte com hash divergente interrompe a execução. Para reproduzir sem rede:

```powershell
python -m cladder_lab prepare --offline
```

Para repetir a auditoria dos anexos locais, mantenha `cladder_data_set.xlsx`, `cladder_900.json` e `cladder_900.csv` em `data/raw/provided/` e execute:

```powershell
python -m cladder_lab audit-provided
```

Os anexos não são necessários para regenerar as partições oficiais. Os testes de integração usam as fontes locais e são pulados se o ZIP ainda não tiver sido obtido; rode `prepare` antes da suíte para validação completa.

## Arquivos

| Caminho | Conteúdo |
|---|---|
| `config/dataset.json` | Fontes imutáveis, hashes, semente e cotas |
| `data/raw/` | Fontes originais e anexos, sem alterações |
| `data/processed/{train,validation,test}.jsonl` | Registros enriquecidos com referências de avaliação |
| `data/processed/inputs/` | Apenas IDs e campos textuais de entrada, sem gabaritos |
| `data/processed/reserved.jsonl` | Itens não selecionados de grupos reservados; não usar no treino |
| `data/processed/duplicate_aliases.json` | IDs e propriedades de todas as duplicatas |
| `data/processed/ids/` | IDs selecionados, em ordem estável |
| `data/processed/group_assignments.json` | Destinação de todos os grupos |
| `data/processed/manifest.json` | Configuração, versão do Python e hashes dos artefatos |
| `reports/` | Estatísticas, auditoria e validações |

Os arquivos volumosos em `data/raw/` e os JSONL gerados ficam fora do Git. Configuração, manifesto, listas de IDs, grupos e relatórios podem ser versionados. `prepare` regenera os artefatos; não executa commit ou push.

O piloto consolidado em `runs/pilot/` é versionado com suas respostas brutas, custos, plano e revisões. Outras execuções permanecem ignoradas. `.gitattributes` preserva os bytes dos arquivos para manter válidos os hashes dos manifestos após um clone.

## Documentação

- [Relatório dos dados](reports/dataset_report.md)
- [Protocolo e limitações da etapa 1](docs/metodologia-etapa1.md)
- [Rascunho do checkpoint 1](docs/checkpoint1.md)
- [Modelos e recursos planejados](docs/modelos-e-recursos.md)
- [Protocolo do piloto da etapa 2](docs/piloto-etapa2.md)
- [Definições e validação das métricas estruturais](docs/metricas-estruturais.md)
- [Auditoria do XLSX e dos 900 exemplos anteriores](reports/provided_audit.json)

O teste é um novo subconjunto estratificado, não a seleção histórica de 900 itens. A deduplicação altera sobretudo a frequência de `backadj`; essa diferença deve ser declarada ao comparar resultados com os artigos. Não usar explicações originais sem considerar sua ausência ou possíveis erros textuais/matemáticos.
