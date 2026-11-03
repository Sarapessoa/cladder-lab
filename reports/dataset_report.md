# Etapa 1: relatório dos dados

Gerado por `python -m cladder_lab prepare`. Fontes fixadas em [config/dataset.json](../config/dataset.json).

## Partições

| Conjunto | Itens | Grupos história–grafo | Explicação presente | Sim | Não |
|---|---:|---:|---:|---:|---:|
| original | 10112 | 137 | 8532 | 5056 | 5056 |
| deduplicated | 8917 | 137 | 8518 | 4459 | 4458 |
| train | 4779 | 73 | 4568 | 2393 | 2386 |
| validation | 180 | 26 | 168 | 85 | 95 |
| test | 900 | 38 | 843 | 462 | 438 |
| reserved | 3058 | 64 | 2939 | 1519 | 1539 |

Os grupos de `reserved` já pertencem a teste ou validação: não são grupos adicionais e não podem alimentar o treino.
Explicação presente não significa explicação matematicamente validada.

## Estratificação

| Degrau | História | Treino | Validação | Teste |
|---|---|---:|---:|---:|
| 1 | commonsense | 482 | 20 | 100 |
| 1 | anticommonsense | 534 | 20 | 100 |
| 1 | nonsense | 627 | 20 | 100 |
| 2 | commonsense | 307 | 20 | 100 |
| 2 | anticommonsense | 320 | 20 | 100 |
| 2 | nonsense | 411 | 20 | 100 |
| 3 | commonsense | 629 | 20 | 100 |
| 3 | anticommonsense | 617 | 20 | 100 |
| 3 | nonsense | 852 | 20 | 100 |

## Tipos de consulta

| Tipo | Original | Após deduplicação | Treino | Validação | Teste |
|---|---:|---:|---:|---:|---:|
| ate | 1422 | 1419 | 753 | 42 | 221 |
| backadj | 1580 | 399 | 211 | 12 | 57 |
| collider_bias | 158 | 149 | 74 | 6 | 22 |
| correlation | 1422 | 1422 | 720 | 27 | 139 |
| det-counterfactual | 1422 | 1422 | 726 | 28 | 115 |
| ett | 1264 | 1263 | 691 | 23 | 97 |
| exp_away | 158 | 158 | 82 | 4 | 14 |
| marginal | 1580 | 1579 | 841 | 29 | 147 |
| nde | 316 | 316 | 193 | 2 | 27 |
| nie | 790 | 790 | 488 | 7 | 61 |

## Tipos de grafo

| Tipo | Original | Após deduplicação | Treino | Validação | Teste |
|---|---:|---:|---:|---:|---:|
| IV | 790 | 675 | 306 | 34 | 44 |
| arrowhead | 1264 | 1159 | 763 | 6 | 106 |
| chain | 1106 | 984 | 598 | 9 | 96 |
| collision | 632 | 509 | 262 | 17 | 54 |
| confounding | 948 | 831 | 306 | 29 | 132 |
| diamond | 1106 | 984 | 448 | 28 | 103 |
| diamondcut | 948 | 816 | 323 | 7 | 129 |
| fork | 948 | 830 | 404 | 33 | 41 |
| frontdoor | 1106 | 974 | 658 | 8 | 69 |
| mediation | 1264 | 1155 | 711 | 9 | 126 |

## Método e verificações

- Semente: 42. Primeira divisão viável encontrada na tentativa 1.
- CSV e JSON oficiais conciliados por ID, enunciado, gabarito e metadados. Não houve divergência.
- `easy`, `hard` e `commonsense` agrupados como senso comum, preservando as propriedades originais.
- Duplicatas definidas pelo enunciado completo após normalizar somente espaços; conserva-se o menor ID e todos os aliases.
- Conflitos de gabarito, categoria, consulta, grafo ou mapeamento entre duplicatas interrompem a preparação.
- Grupos definidos por `(story_id, graph_id)`, reunindo as variantes da mesma família de história.
- Reserva de grupos por tipo de grafo: 25% para teste e 15% para validação, arredondando para cima. Restante para treino.
- Dentro de cada estrato, cotas proporcionais aos tipos de consulta disponíveis, com ao menos um item por consulta presente.
- São exigidos os dez tipos de consulta e os dez tipos de grafo em cada partição. Nenhuma resposta de LLM foi usada na seleção.
- Verificados: cotas, conservação dos registros, ausência de sobreposição por ID/enunciado/grupo, DAGs e mapeamentos.
- Entradas exportadas por lista permitida de campos, sem gabarito, reasoning ou metadados de referência.
- O manifesto registra hashes dos artefatos e a versão do Python. Execute `verify` após transportar os arquivos.

## Limitações e pendências

- A deduplicação altera a distribuição original, principalmente de `backadj`. Comparações com artigos devem declarar esse protocolo.
- Presença de reasoning e correspondência do grafo não certificam a correção das fórmulas e cálculos originais.
- Rótulos V1–V3 são identidades oficiais de nós; não se impõe um papel causal universal a cada rótulo.
- Este é o subconjunto do projeto, não a reprodução literal dos 900 exemplos históricos da professora.
- Candidatos e configurações estão em [modelos e recursos](../docs/modelos-e-recursos.md). Faltam teto de orçamento, VRAM, piloto, integrantes e as condições de prompt não enumeradas.
