# Etapa 4 — Onde e por que erra (análises automáticas)

Pré-classificação determinística dos erros com CausalCoT nas 900 questões de teste. A primeira etapa com erro é atribuída na ordem do CausalCoT; depois do grafo e do tipo de consulta corretos, o valor final do modelo é comparado com o valor causal e o associacional do CLadder (tolerância 0.02).

## Onde erra: primeira etapa com erro (contagem de erros)

| Etapa | Professor (DeepSeek-V4-Pro) | GLM-5.3 | Aluno sem treino | Aluno (CLadder original) | Aluno (prof. sem filtro) | Aluno (prof. resp. certa) | Aluno (prof. resp.+grafo) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Laço ou corte no limite de tokens | 0 | 44 | 5 | 1 | 3 | 4 | 2 |
| Formato: grafo não extraível | 21 | 27 | 101 | 14 | 59 | 36 | 42 |
| Passo 1: grafo | 5 | 0 | 118 | 14 | 8 | 6 | 4 |
| Passo 2: tipo de consulta | 43 | 17 | 70 | 39 | 44 | 53 | 61 |
| Valor certo, resposta errada (decisão) | 20 | 2 | 1 | 45 | 18 | 17 | 23 |
| Valor com sinal invertido | 9 | 2 | 0 | 15 | 3 | 11 | 8 |
| Valor = associação (H1) | 3 | 0 | 0 | 5 | 5 | 2 | 3 |
| Passo 6: aritmética (H3) | 0 | 0 | 0 | 97 | 0 | 2 | 1 |
| Passos 3–5: formalização, dados ou estimando | 10 | 19 | 14 | 9 | 23 | 46 | 39 |
| Pós-grafo, valor não extraível | 2 | 0 | 0 | 0 | 8 | 0 | 2 |
| Pós-grafo, consulta sem valor numérico | 27 | 19 | 19 | 24 | 40 | 34 | 42 |
| **Total de erros** | **140** | **130** | **328** | **263** | **211** | **211** | **227** |

## Enunciados ETT defeituosos no CLadder

18 das 97 questões ETT do teste verbalizam o contrafactual igual ao fato do grupo tratado (terminam em “had signed the termination letter?” ou “had not refused the vaccine?”). O gabarito supõe X=0; o texto descreve X=1. Quem lê o texto literalmente responde contra o gabarito.

| Modelo | Acerto nos defeituosos | Acerto geral sem eles |
|---|---:|---:|
| Professor (DeepSeek-V4-Pro) | 1/18 | 86.05% |
| GLM-5.3 | 2/18 | 87.07% |
| Aluno sem treino | 11/18 | 63.61% |
| Aluno (CLadder original) | 11/18 | 70.98% |
| Aluno (prof. sem filtro) | 9/18 | 77.10% |
| Aluno (prof. resp. certa) | 12/18 | 76.76% |
| Aluno (prof. resp.+grafo) | 5/18 | 75.74% |

## H1: associação no lugar de intervenção

Consultas ATE, ETT, NDE e NIE, sem os enunciados defeituosos. Convergentes: o contraste associacional P(Y=1|X=1) − P(Y=1|X=0) tem o mesmo sinal do efeito causal; divergentes: sinais opostos. Quem usa a associação acerta as convergentes e erra as divergentes. Fisher exato bilateral no agregado; Cochran–Mantel–Haenszel estratificado por tipo de consulta × gabarito, que controla o viés de resposta (RC < 1: pior nas divergentes).

| Modelo | Convergentes | Divergentes | Δ (p.p.) | p Fisher | RC MH | p CMH | ATE conv./div. | ETT conv./div. | NDE conv./div. | NIE conv./div. |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Professor (DeepSeek-V4-Pro) | 87.4% (317) | 81.7% (71) | -5.7 | 0.2498 | 0.59 | 0.2399 | 181/182 · 36/39 | 48/70 · 3/9 | 19/21 · 5/6 | 29/44 · 14/17 |
| GLM-5.3 | 89.9% (317) | 67.6% (71) | -22.3 | 0.0000 | 0.26 | 0.0001 | 168/182 · 34/39 | 67/70 · 6/9 | 18/21 · 5/6 | 32/44 · 3/17 |
| Aluno sem treino | 68.5% (317) | 57.7% (71) | -10.7 | 0.0955 | 0.52 | 0.0481 | 134/182 · 29/39 | 36/70 · 4/9 | 14/21 · 1/6 | 33/44 · 7/17 |
| Aluno (CLadder original) | 83.9% (317) | 67.6% (71) | -16.3 | 0.0026 | 0.41 | 0.0095 | 164/182 · 33/39 | 57/70 · 7/9 | 13/21 · 4/6 | 32/44 · 4/17 |
| Aluno (prof. sem filtro) | 77.9% (317) | 71.8% (71) | -6.1 | 0.2787 | 0.76 | 0.4586 | 154/182 · 32/39 | 55/70 · 5/9 | 11/21 · 3/6 | 27/44 · 11/17 |
| Aluno (prof. resp. certa) | 76.3% (317) | 64.8% (71) | -11.6 | 0.0513 | 0.53 | 0.0575 | 155/182 · 29/39 | 43/70 · 4/9 | 18/21 · 3/6 | 26/44 · 10/17 |
| Aluno (prof. resp.+grafo) | 78.5% (317) | 73.2% (71) | -5.3 | 0.3466 | 0.74 | 0.4266 | 152/182 · 35/39 | 48/70 · 4/9 | 17/21 · 3/6 | 32/44 · 10/17 |

## H3: aritmética ou raciocínio causal

Erros com grafo e tipo de consulta corretos em consultas numéricas. Marcação aritmética: igualdade literal 'expressão = número' nos passos 5–6 com diferença acima do arredondamento declarado e de 0,005.

| Modelo | Erros pós-grafo numéricos | Com erro aritmético literal | Valor final correto |
|---|---:|---:|---:|
| Professor (DeepSeek-V4-Pro) | 42 | 0 | 20 |
| GLM-5.3 | 23 | 0 | 2 |
| Aluno sem treino | 15 | 0 | 1 |
| Aluno (CLadder original) | 171 | 154 | 45 |
| Aluno (prof. sem filtro) | 49 | 0 | 18 |
| Aluno (prof. resp. certa) | 78 | 2 | 17 |
| Aluno (prof. resp.+grafo) | 74 | 1 | 23 |

## Professor × aluno: sobreposição dos erros

| Modelo | P(erra \| professor erra) | P(erra \| professor acerta) | Erram ambos |
|---|---:|---:|---:|
| GLM-5.3 | 41.4% | 9.5% | 58 |
| Aluno sem treino | 58.6% | 32.4% | 82 |
| Aluno (CLadder original) | 37.1% | 27.8% | 52 |
| Aluno (prof. sem filtro) | 52.9% | 18.0% | 74 |
| Aluno (prof. resp. certa) | 49.3% | 18.7% | 69 |
| Aluno (prof. resp.+grafo) | 50.0% | 20.7% | 70 |

## Acerto por tipo de consulta (CausalCoT)

| Consulta | n | Professor (DeepSeek-V4-Pro) | GLM-5.3 | Aluno sem treino | Aluno (CLadder original) | Aluno (prof. sem filtro) | Aluno (prof. resp. certa) | Aluno (prof. resp.+grafo) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ate | 221 | 98.2 | 91.4 | 73.8 | 89.1 | 84.2 | 83.3 | 84.6 |
| backadj | 57 | 61.4 | 100.0 | 56.1 | 49.1 | 54.4 | 59.6 | 66.7 |
| collider_bias | 22 | 40.9 | 59.1 | 31.8 | 72.7 | 36.4 | 77.3 | 40.9 |
| correlation | 139 | 95.7 | 92.8 | 61.9 | 64.7 | 89.9 | 86.3 | 85.6 |
| det-counterfactual | 115 | 78.3 | 69.6 | 64.3 | 79.1 | 64.3 | 66.1 | 67.8 |
| ett | 97 | 53.6 | 77.3 | 52.6 | 77.3 | 71.1 | 60.8 | 58.8 |
| exp_away | 14 | 100.0 | 78.6 | 14.3 | 57.1 | 78.6 | 78.6 | 92.9 |
| marginal | 147 | 97.3 | 98.6 | 69.4 | 53.7 | 90.5 | 89.1 | 74.8 |
| nde | 27 | 88.9 | 85.2 | 55.6 | 63.0 | 51.9 | 77.8 | 74.1 |
| nie | 61 | 70.5 | 57.4 | 65.6 | 59.0 | 62.3 | 59.0 | 68.9 |

## Amostra para anotação manual

100 erros em `runs\stage4-v2\annotation-sample.jsonl` (50 do professor e 50 do aluno sem filtro, sem laços; ordem SHA-256 com a semente `stage4-annotation-v1`). Cada caso traz a sugestão automática (`suggested_category`) e campos vazios para o grupo: `first_error_step`, `hypothesis_tags`, `notes`, `reviewer`.
