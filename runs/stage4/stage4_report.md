# Etapa 4 — Onde e por que erra (análises automáticas)

Pré-classificação determinística dos erros com CausalCoT nas 900 questões de teste. A primeira etapa com erro é atribuída na ordem do CausalCoT; depois do grafo e do tipo de consulta corretos, o valor final do modelo é comparado com o valor causal e o associacional do CLadder (tolerância 0.02).

## Onde erra: primeira etapa com erro (contagem de erros)

| Etapa | Professor (DeepSeek-V4-Pro) | GLM-5.3 | Aluno sem treino | Aluno (CLadder original) | Aluno (prof. sem filtro) | Aluno (prof. resp. certa) | Aluno (prof. resp.+grafo) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Laço ou corte no limite de tokens | 0 | 44 | 54 | 85 | 99 | 143 | 142 |
| Formato: grafo não extraível | 21 | 27 | 286 | 100 | 127 | 127 | 99 |
| Passo 1: grafo | 5 | 0 | 80 | 26 | 14 | 9 | 15 |
| Passo 2: tipo de consulta | 43 | 17 | 26 | 56 | 49 | 58 | 51 |
| Valor certo, resposta errada (decisão) | 20 | 2 | 0 | 24 | 2 | 19 | 12 |
| Valor com sinal invertido | 9 | 2 | 0 | 15 | 4 | 3 | 2 |
| Valor = associação (H1) | 3 | 0 | 0 | 1 | 6 | 1 | 4 |
| Passo 6: aritmética (H3) | 0 | 0 | 0 | 47 | 4 | 3 | 4 |
| Passos 3–5: formalização, dados ou estimando | 10 | 19 | 2 | 17 | 55 | 55 | 62 |
| Pós-grafo, valor não extraível | 2 | 0 | 0 | 2 | 0 | 0 | 0 |
| Pós-grafo, consulta sem valor numérico | 27 | 19 | 0 | 10 | 14 | 9 | 19 |
| **Total de erros** | **140** | **130** | **448** | **383** | **374** | **427** | **410** |

## Enunciados ETT defeituosos no CLadder

18 das 97 questões ETT do teste verbalizam o contrafactual igual ao fato do grupo tratado (terminam em “had signed the termination letter?” ou “had not refused the vaccine?”). O gabarito supõe X=0; o texto descreve X=1. Quem lê o texto literalmente responde contra o gabarito.

| Modelo | Acerto nos defeituosos | Acerto geral sem eles |
|---|---:|---:|
| Professor (DeepSeek-V4-Pro) | 1/18 | 86.05% |
| GLM-5.3 | 2/18 | 87.07% |
| Aluno sem treino | 8/18 | 50.34% |
| Aluno (CLadder original) | 11/18 | 57.37% |
| Aluno (prof. sem filtro) | 5/18 | 59.07% |
| Aluno (prof. resp. certa) | 10/18 | 52.49% |
| Aluno (prof. resp.+grafo) | 7/18 | 54.76% |

## H1: associação no lugar de intervenção

Consultas ATE, ETT, NDE e NIE, sem os enunciados defeituosos. Convergentes: o contraste associacional P(Y=1|X=1) − P(Y=1|X=0) tem o mesmo sinal do efeito causal; divergentes: sinais opostos. Quem usa a associação acerta as convergentes e erra as divergentes. Fisher exato bilateral no agregado; Cochran–Mantel–Haenszel estratificado por tipo de consulta × gabarito, que controla o viés de resposta (RC < 1: pior nas divergentes).

| Modelo | Convergentes | Divergentes | Δ (p.p.) | p Fisher | RC MH | p CMH | ATE conv./div. | ETT conv./div. | NDE conv./div. | NIE conv./div. |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Professor (DeepSeek-V4-Pro) | 87.4% (317) | 81.7% (71) | -5.7 | 0.2498 | 0.59 | 0.2399 | 181/182 · 36/39 | 48/70 · 3/9 | 19/21 · 5/6 | 29/44 · 14/17 |
| GLM-5.3 | 89.9% (317) | 67.6% (71) | -22.3 | 0.0000 | 0.26 | 0.0001 | 168/182 · 34/39 | 67/70 · 6/9 | 18/21 · 5/6 | 32/44 · 3/17 |
| Aluno sem treino | 49.8% (317) | 62.0% (71) | +12.1 | 0.0673 | 1.88 | 0.0461 | 103/182 · 31/39 | 28/70 · 5/9 | 10/21 · 1/6 | 17/44 · 7/17 |
| Aluno (CLadder original) | 63.7% (317) | 64.8% (71) | +1.1 | 0.8922 | 1.16 | 0.6917 | 118/182 · 33/39 | 48/70 · 5/9 | 10/21 · 3/6 | 26/44 · 5/17 |
| Aluno (prof. sem filtro) | 61.5% (317) | 53.5% (71) | -8.0 | 0.2293 | 0.69 | 0.2465 | 123/182 · 27/39 | 34/70 · 4/9 | 15/21 · 1/6 | 23/44 · 6/17 |
| Aluno (prof. resp. certa) | 50.2% (317) | 66.2% (71) | +16.0 | 0.0176 | 2.06 | 0.0214 | 104/182 · 31/39 | 20/70 · 4/9 | 13/21 · 3/6 | 22/44 · 9/17 |
| Aluno (prof. resp.+grafo) | 64.0% (317) | 50.7% (71) | -13.3 | 0.0430 | 0.63 | 0.1310 | 121/182 · 25/39 | 49/70 · 3/9 | 13/21 · 3/6 | 20/44 · 5/17 |

## H3: aritmética ou raciocínio causal

Erros com grafo e tipo de consulta corretos em consultas numéricas. Marcação aritmética: igualdade literal 'expressão = número' nos passos 5–6 com diferença acima do arredondamento declarado e de 0,005.

| Modelo | Erros pós-grafo numéricos | Com erro aritmético literal | Valor final correto |
|---|---:|---:|---:|
| Professor (DeepSeek-V4-Pro) | 42 | 0 | 20 |
| GLM-5.3 | 23 | 0 | 2 |
| Aluno sem treino | 2 | 0 | 0 |
| Aluno (CLadder original) | 104 | 72 | 24 |
| Aluno (prof. sem filtro) | 71 | 4 | 2 |
| Aluno (prof. resp. certa) | 81 | 3 | 19 |
| Aluno (prof. resp.+grafo) | 84 | 4 | 12 |

## Professor × aluno: sobreposição dos erros

| Modelo | P(erra \| professor erra) | P(erra \| professor acerta) | Erram ambos |
|---|---:|---:|---:|
| GLM-5.3 | 41.4% | 9.5% | 58 |
| Aluno sem treino | 66.4% | 46.7% | 93 |
| Aluno (CLadder original) | 47.1% | 41.7% | 66 |
| Aluno (prof. sem filtro) | 65.0% | 37.2% | 91 |
| Aluno (prof. resp. certa) | 56.4% | 45.8% | 79 |
| Aluno (prof. resp.+grafo) | 60.7% | 42.8% | 85 |

## Acerto por tipo de consulta (CausalCoT)

| Consulta | n | Professor (DeepSeek-V4-Pro) | GLM-5.3 | Aluno sem treino | Aluno (CLadder original) | Aluno (prof. sem filtro) | Aluno (prof. resp. certa) | Aluno (prof. resp.+grafo) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ate | 221 | 98.2 | 91.4 | 60.6 | 68.3 | 67.9 | 61.1 | 66.1 |
| backadj | 57 | 61.4 | 100.0 | 42.1 | 54.4 | 54.4 | 61.4 | 54.4 |
| collider_bias | 22 | 40.9 | 59.1 | 27.3 | 40.9 | 31.8 | 50.0 | 18.2 |
| correlation | 139 | 95.7 | 92.8 | 48.9 | 54.0 | 52.5 | 46.0 | 51.1 |
| det-counterfactual | 115 | 78.3 | 69.6 | 45.2 | 54.8 | 48.7 | 45.2 | 41.7 |
| ett | 97 | 53.6 | 77.3 | 42.3 | 66.0 | 44.3 | 35.1 | 60.8 |
| exp_away | 14 | 100.0 | 78.6 | 35.7 | 78.6 | 85.7 | 57.1 | 78.6 |
| marginal | 147 | 97.3 | 98.6 | 59.2 | 46.9 | 74.1 | 59.2 | 53.7 |
| nde | 27 | 88.9 | 85.2 | 40.7 | 48.1 | 59.3 | 59.3 | 59.3 |
| nie | 61 | 70.5 | 57.4 | 39.3 | 50.8 | 47.5 | 50.8 | 41.0 |

## Amostra para anotação manual

100 erros em `runs\stage4\annotation-sample.jsonl` (50 do professor e 50 do aluno sem filtro, sem laços; ordem SHA-256 com a semente `stage4-annotation-v1`). Cada caso traz a sugestão automática (`suggested_category`) e campos vazios para o grupo: `first_error_step`, `hypothesis_tags`, `notes`, `reviewer`.
