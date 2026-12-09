# Etapa 4 — Explicabilidade: onde e por que os modelos erram

Atualizado em 08/12/2026. Código em `cladder_lab/stage4.py` (análises e perturbações) e `cladder_lab/probing.py` (probing); saídas em `runs/stage4/` e, para os alunos reavaliados, `runs/stage4-v2/`.

**Números dos alunos corrigidos.** As avaliações do aluno feitas com o vLLM e o cache de prefixo padrão estavam distorcidas (ver [estado-do-projeto.md](estado-do-projeto.md)). As análises abaixo usam a reavaliação sem o cache (`runs/stage3-v2`), feita com `python -m cladder_lab.stage4 analyze --student-evals runs/stage3-v2 --out runs/stage4-v2`. O aluno treinado no CLadder original também foi reavaliado (mesmo protocolo) e tem uma seção própria, abaixo. Professor e GLM-5.3 não mudam (API).

## O que a especificação pede e como atendemos

| Requisito | Como | Estado |
|---|---|---|
| Onde erra: etapa do CausalCoT de cada erro, com a matriz G×A | Pré-classificação determinística de todos os erros (professor, GLM e alunos) | Feito |
| Amostra anotada manualmente com ≥ 100 erros | `runs/stage4/annotation-sample.jsonl`: 50 do professor e 50 do aluno sem filtro, revisados pelo grupo (90 por mais de uma pessoa) | Feito |
| ≥ 2 técnicas, ≥ 1 com acesso interno ao aluno | Perturbações contrafactuais de entrada (professor e alunos) e probing das camadas do aluno | Feito |
| ≥ 2 hipóteses | H1 (associação × intervenção), H2 (vocabulário de senso comum) e H3 (aritmética) | Feito |
| Comparar professor e aluno | Distribuição dos erros por etapa e sobreposição das questões erradas | Feito |

Modelo fraco de referência: Gemma 3 4B sem treino (decisão de 08/12/2026), avaliado na etapa 3.

## Comandos

```bash
python -m cladder_lab.stage4 analyze            # onde erra, H1, H3, professor × aluno, amostra de anotação (sem custo)
python -m cladder_lab.stage4 analyze --student-evals runs/stage3-v2 --out runs/stage4-v2   # o mesmo, com os alunos reavaliados
python -m cladder_lab.stage4 perturb            # gera runs/stage4/perturbations.jsonl (sem custo)
python -m cladder_lab.stage4 teacher --budget-usd 4 --authorization-note "..." --workers 8   # professor (API paga)
bash scripts/stage4-pod.sh                      # pod: alunos nas perturbações + extração e ajuste das sondas
python -m cladder_lab.stage4 perturb-report     # relatório pareado das perturbações
```

## Onde erra (pré-classificação automática)

Cada resposta errada com CausalCoT recebe a **primeira** etapa com erro, na ordem do CausalCoT: (1) laço ou corte no limite de tokens; (2) grafo não extraível; (3) grafo errado (passo 1); (4) tipo de consulta errado (passo 2); depois disso, nas consultas numéricas, o valor final do modelo é comparado com o valor causal do CLadder (tolerância 0,02): valor certo e resposta errada (decisão), sinal invertido, valor igual ao contraste associacional (H1), erro aritmético literal (passo 6) ou outro valor (passos 3–5: formalização, dados ou estimando). Consultas sem valor numérico (backdoor, colisor, contrafactual determinístico) ficam como "pós-grafo".

| Primeira etapa com erro | Professor | GLM-5.3 | Aluno sem treino | Aluno sem filtro | Aluno filtro R | Aluno filtro G+R |
|---|---:|---:|---:|---:|---:|---:|
| Laço ou corte | 0 | 44 | 5 | 3 | 4 | 2 |
| Grafo não extraível | 1 | 1 | 32 | 1 | 2 | 1 |
| Passo 1: grafo | 5 | 0 | 153 | 11 | 7 | 8 |
| Passo 2: tipo de consulta | 48 | 19 | 98 | 51 | 63 | 71 |
| Valor certo, resposta errada | 21 | 3 | 1 | 19 | 22 | 30 |
| Sinal invertido | 10 | 4 | 0 | 13 | 15 | 11 |
| Valor = associação | 3 | 1 | 0 | 5 | 2 | 3 |
| Passo 6: aritmética | 0 | 0 | 0 | 0 | 2 | 1 |
| Passos 3–5 | 14 | 32 | 14 | 43 | 53 | 50 |
| Pós-grafo (outros) | 38 | 26 | 25 | 65 | 41 | 50 |
| **Total** | **140** | **130** | **328** | **211** | **211** | **227** |

Filtro R: só racionais com resposta certa; filtro G+R: resposta e grafo certos. Grafos lidos pela v3 e, quando ela falha, pela releitura v4 (seção "Releitura dos grafos (v4)"). Com a v3 sozinha, 21 a 101 erros por modelo caíam em "grafo não extraível"; com a v4, sobram de 1 a 2 nos modelos treinados e 32 no aluno sem treino.

Leitura:

- **Professor:** quase nunca erra o grafo (5). Os erros se concentram no **tipo de consulta** (48: 25 ETT lidas como probabilidade condicional, contrafactual ou ATE, 21 perguntas de backdoor lidas como ATE ou NDE, a dificuldade com backdoor já vista no Checkpoint 2, e 2 de colisor) e **depois do grafo** (86). Ele acerta só 53,6% das ETT, contra 77,3% do GLM.
- **Aluno sem treino:** erra o próprio grafo (153) e o formato (32 grafos não extraíveis, quase sempre com uma variável que não existe na história); quase não chega às contas.
- **Aluno destilado (sem filtro):** herda o grafo (11 erros de grafo, contra 153 do aluno sem treino). Como no professor, a maior parte dos erros vem **depois do grafo** (145 de 211, 69%) e no tipo de consulta (51). Formato e laços quase não existem (1 grafo não extraível e 3 laços). Com a v3, 59 desses erros apareciam como "grafo não extraível": eram sinônimos e símbolos que o leitor não reconhecia, não falhas do aluno. Acerta 71,1% das ETT, acima do professor (53,6%).
- **Alunos filtrados:** a mesma distribuição, com mais erros nos passos 3–5 (50–53) e quase nenhum de aritmética (1–2).

### Enunciados ETT defeituosos no CLadder

Ao revisar os erros de "decisão" do professor, encontramos questões ETT em que o enunciado repete o fato no contrafactual: "For managers who sign termination letters, would it be more likely to see employee being fired if the manager **had signed** the termination letter?" e "For people getting the vaccine, … if the person **had not refused** the vaccine?". O gabarito supõe X = 0, mas o texto descreve X = 1. São **18 das 97 ETT do teste** (64 das 1.263 ETT do CLadder v1.5).

| | Professor | GLM-5.3 | Aluno sem treino | Aluno sem filtro | Aluno filtro R | Aluno filtro G+R |
|---|---:|---:|---:|---:|---:|---:|
| Acerto nesses 18 | 1/18 | 2/18 | 11/18 | 9/18 | 12/18 | 5/18 |
| Acerto geral sem eles | 86,05% | 87,07% | 63,61% | 77,10% | 76,76% | 75,74% |

A anotação manual achou mais três questões com gabarito errado (seção "Resultados da anotação"). Os modelos grandes calculam o ETT corretamente e respondem ao texto literal. Para o artigo: reportar o acerto oficial (com os 18) e, à parte, o efeito do defeito. Os 18 itens ficam fora da análise de H1.

## Grafo × resposta por degrau

Matriz G×A quebrada por degrau (300 questões por degrau, CausalCoT). Cada célula é condicional: das questões com grafo certo, quantas terminam com resposta errada; das com grafo errado, quantas terminam com resposta certa (atalho). A última coluna conta as questões sem grafo avaliável em cada degrau. Leitura v3 + v4; no professor, os 4 grafos que nenhuma das duas leu foram lidos à mão (`runs/graph-reread-v4/teacher-manual-review.json`).

| Modelo | Grafo certo → resposta errada: degrau 1 | degrau 2 | degrau 3 | Grafo errado → resposta certa: degrau 1 | degrau 2 | degrau 3 | Sem grafo (1/2/3) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Professor | 10/300 (3%) | 39/299 (13%) | 85/293 (29%) | — | 1/1 (100%) | 0/6 (0%) | 0/0/1 |
| GLM-5.3 | 11/293 (4%) | 14/282 (5%) | 60/260 (23%) | — | — | 3/3 (100%) | 7/18/37 |
| Aluno sem treino | 39/105 (37%) | 49/131 (37%) | 50/136 (37%) | 112/176 (64%) | 113/156 (72%) | 60/106 (57%) | 19/13/58 |
| Aluno CLadder original | 119/294 (40%) | 54/290 (19%) | 75/281 (27%) | 2/6 (33%) | 5/10 (50%) | 12/17 (71%) | 0/0/2 |
| Aluno sem filtro | 29/273 (11%) | 69/277 (25%) | 98/273 (36%) | 25/26 (96%) | 17/22 (77%) | 19/24 (79%) | 1/1/3 |
| Aluno filtro R | 37/289 (13%) | 60/289 (21%) | 101/288 (35%) | 10/11 (91%) | 6/8 (75%) | 2/6 (33%) | 0/3/6 |
| Aluno filtro G+R | 56/287 (20%) | 65/296 (22%) | 95/285 (33%) | 10/11 (91%) | 3/4 (75%) | 6/12 (50%) | 2/0/3 |

- **Grafo certo → resposta errada cresce com o degrau** em todos os modelos treinados: no professor, 3% → 13% → 29%; no aluno sem filtro, 11% → 25% → 36%. No degrau 3 (contrafactuais), acertar o grafo garante menos: o erro migra para o estimando e a decisão. No aluno sem treino, a taxa é alta e plana (~37%) em todos os degraus.
- **Grafo errado → resposta certa** quase não existe nos modelos grandes (no professor, 1 caso no degrau 2, a questão 312, e 6 no degrau 3, todos com resposta errada). Nos alunos destilados, os casos são poucos (4–26 por degrau) e a maioria acerta mesmo assim; com respostas sim/não, parte disso é sorte. No aluno sem treino, é o padrão mais comum (176, 156 e 106 questões), o que confirma o atalho: ele acerta sem montar o grafo certo.

## Releitura dos grafos (v4)

O leitor de grafos da etapa 2 (v3, `graph_parser.parse_graph`) só reconhece o nome exato da variável ou um alias revisado. Nas avaliações completas, ele não leu 141 grafos do professor (16%) e de 63 a 283 grafos de cada aluno. Ao abrir esses casos, quase todos eram grafos legíveis: "citrus" no lugar de "eating citrus", "vitaminC", "Confounder" para "unobserved confounders", símbolos do próprio modelo ("S = Smoking", "Let X = eating citrus; V2 = vitamin C") e setas em LaTeX (`\to`, `\rightarrow`). A contagem de "grafo não extraível" media o leitor, não o modelo.

A releitura v4 (`cladder_lab/graph_reread.py`) entra só quando a v3 falha e segue as mesmas restrições da v3: não consulta as arestas gold nem a resposta. Ela usa os nomes das variáveis do enunciado e as declarações do próprio modelo, e aceita o grafo só quando todo nome casa com **uma única** variável (palavras iguais, contidas, erro de digitação ou uma palavra em comum). Um nome que não casa com nenhuma variável, ou que casa com mais de uma, deixa o grafo sem leitura. Variáveis a mais não são descartadas em silêncio. As regras são genéricas, sem aliases por história, e têm testes em `tests/test_graph_reread.py`.

A v4 foi escrita depois de ver os grafos ilegíveis do teste. Por isso é uma análise post-hoc, e a v3 continua congelada no protocolo da etapa 2 (`runs/test-v2/report.json` não muda). Os relatórios das etapas 3 e 4 (`runs/stage3-v2`, `runs/stage4-v2`) passam a usar v3 + v4. A comparação das duas leituras fica em `runs/graph-reread-v4/graph-reread-v4.md`:

| Execução (CausalCoT, 900) | Grafo certo, v3 → v4 | Sem grafo, v3 → v4 | Grafo errado / resposta certa, v3 → v4 |
|---|---:|---:|---:|
| Professor | 754 → 891 | 141 → 4 | 0 → 0 |
| Aluno sem treino | 280 → 372 | 283 → 90 | 219 → 285 |
| Aluno CLadder original | 804 → 865 | 63 → 2 | 19 → 19 |
| Aluno sem filtro | 617 → 823 | 227 → 5 | 48 → 61 |
| Aluno filtro R | 693 → 866 | 183 → 9 | 18 → 18 |
| Aluno filtro G+R | 698 → 868 | 182 → 5 | 16 → 19 |

Conferência: antes da v4, os 141 grafos do professor que a v3 não leu passaram por uma releitura exploratória (um script de teste e 12 casos lidos à mão). A v4 concorda com essa leitura em 135 dos 137 que resolve. Os 2 que divergem (questões 19974 e 19975) usam nomes como "Director signing termination letter" para a variável director, e a v4 os conta como certos. Os 4 que a v4 não lê foram lidos à mão (`runs/graph-reread-v4/teacher-manual-review.json`): 1 certo, 2 errados (um deles a questão 312, o único atalho do professor) e 1 ambíguo. Nos alunos, amostras dos grafos resgatados, certos e errados, foram conferidas no texto e estavam bem lidas. Os grafos errados resgatados são grafos de fato incompletos, por exemplo sem a aresta do confundidor. O que sobra sem leitura no aluno sem treino são, na maioria, grafos com uma variável que não existe na história ("Recovery", "death", "Termination Letter").

Consequências:

- **Matriz do professor (v3 + v4 + 4 à mão):** 758 grafo certo e resposta certa, 134 grafo certo e resposta errada, 1 grafo errado e resposta certa (q. 312), 6 grafo errado e resposta errada, 1 sem como avaliar.
- **Atalhos do aluno sem filtro:** 61 questões com grafo errado e resposta certa (eram 48 com a v3). Com 2.500 questões de treino, o mesmo aluno tem só 3. O aumento vem de grafos antes ilegíveis, não de uma mudança no aluno.
- **O filtro G+R descartou grafos ilegíveis, não errados.** Das 4.103 explicações do professor com resposta certa no treino, a v3 marcou 3.533 com grafo certo, 1 com grafo errado e 569 sem leitura. A v4 lê 531 dessas 569 como certas e 7 como erradas; 31 continuam sem leitura. O filtro G+R tirou 570 explicações, das quais só 8 tinham grafo errado. Com a v4, o filtro G+R ficaria com cerca de 4.064 explicações, quase o mesmo conjunto do filtro R (4.103). Por isso as duas variantes não se separam no acerto, e retreinar com a v4 não mudaria a comparação. O professor quase nunca erra o grafo, então o filtro de grafo não tinha o que filtrar.
- **As conclusões sobre H1, H2 e H3 não mudam.** H1 não depende do grafo. Na H3, o número de erros pós-grafo cresce, mas a aritmética continua quase ausente nos alunos do professor (0 a 2) e dominante no aluno do CLadder original.

## H1: associação no lugar de intervenção

Os modelos causais completos do CLadder trazem, para cada questão, o efeito causal e o contraste associacional P(Y=1|X=1) − P(Y=1|X=0). Nas questões **divergentes** (sinais opostos), quem usa a associação erra; nas **convergentes**, acerta de qualquer jeito. Consultas ATE, ETT, NDE e NIE, sem os 18 enunciados defeituosos; Fisher no agregado e Cochran–Mantel–Haenszel estratificado por tipo de consulta × gabarito (controla o viés de "Yes"/"No" dos alunos).

| Modelo | Convergentes (317) | Divergentes (71) | Δ | p (CMH) |
|---|---:|---:|---:|---:|
| Professor | 87,4% | 81,7% | −5,7 p.p. | 0,24 |
| GLM-5.3 | 89,9% | 67,6% | −22,3 p.p. | **0,0001** |
| Aluno sem treino | 68,5% | 57,7% | −10,7 p.p. | **0,048** |
| Aluno sem filtro | 77,9% | 71,8% | −6,1 p.p. | 0,46 |
| Aluno filtro R | 76,3% | 64,8% | −11,6 p.p. | 0,058 |
| Aluno filtro G+R | 78,5% | 73,2% | −5,3 p.p. | 0,43 |

- **H1 se confirma no GLM-5.3**, concentrada em NIE (32/44 convergentes contra 3/17 divergentes) e ETT (67/70 contra 6/9).
- **No professor, não há evidência significativa** depois de retirar os enunciados defeituosos. Antes de retirá-los, a diferença parecia significativa (−11,2 p.p., p = 0,02): metade das ETT divergentes eram os enunciados da vacina. A mesma armadilha vale para outros grupos.
- **No aluno sem treino, H1 se confirma por pouco** (−10,7 p.p., p = 0,048). Nos alunos destilados, a direção é a mesma, sem significância; o filtro R fica no limite (p = 0,058). Com 71 divergentes, o poder é limitado.
- Evidência direta (valor final igual ao contraste associacional): 3 erros do professor e 5 do aluno sem filtro.

## H3: o erro está na aritmética?

Entre os erros com grafo e tipo de consulta corretos, em consultas numéricas:

| Modelo | Erros pós-grafo | Com erro aritmético literal | Valor final certo (erro na decisão) |
|---|---:|---:|---:|
| Professor | 48 | 0 | 21 |
| GLM-5.3 | 40 | 0 | 3 |
| Aluno sem treino | 15 | 0 | 1 |
| Aluno sem filtro | 80 | 0 | 19 |
| Aluno filtro R | 94 | 2 | 22 |
| Aluno filtro G+R | 95 | 1 | 30 |

**H3 é rejeitada no professor, no GLM-5.3 e nos alunos destilados**: os erros depois do grafo vêm do estimando, da formalização ou da decisão final, não das contas. **H3 se confirma no aluno treinado no CLadder original** (seção abaixo).

## Professor × aluno

| Modelo | P(erra \| professor erra) | P(erra \| professor acerta) |
|---|---:|---:|
| GLM-5.3 | 41,4% | 9,5% |
| Aluno sem treino | 58,6% | 32,4% |
| Aluno sem filtro | 52,9% | 18,0% |
| Aluno filtro R | 49,3% | 18,7% |
| Aluno filtro G+R | 50,0% | 20,7% |

Os alunos destilados erram cerca de três vezes mais onde o professor erra (50–53% contra 18–21%). O aluno sem treino também erra mais nessas questões, mas com a diferença menor (59% contra 32%): parte da dificuldade é da própria questão.

## Aluno treinado no CLadder original (controle sem professor)

Mesmo Gemma 3 4B e mesmo treino, mas com as explicações que vêm no próprio CLadder (4.568 questões), em vez dos raciocínios do professor. Reavaliado sem o cache de prefixo (`runs/stage3-v2/eval-original`, RTX 4090).

- **Acerto com CausalCoT: 70,8%** (pergunta direta: 58,1%). Supera o aluno sem treino (+7,2 p.p., p = 0,001), mas fica abaixo de todos os alunos destilados do professor: sem filtro +5,8 p.p. (p = 0,004), filtro R +5,8 (p = 0,006), filtro G+R +4,0 (p = 0,047). **O raciocínio do professor ensina mais que as explicações do dataset.**
- Acerta o grafo em 865 de 900 questões (no nível dos alunos filtrados, 866 e 868) e o tipo de consulta com F1 de 77,0%; o problema está depois.
- **H3 se confirma:** 263 erros, dos quais 103 têm a aritmética como primeira etapa com erro; entre os 181 erros pós-grafo numéricos, 162 têm uma igualdade literal falsa. As explicações do CLadder dão o resultado sem as contas intermediárias (e algumas têm contas erradas); o aluno copia o formato sem aprender a calcular. Os alunos do professor, que mostra as contas, quase não erram aritmética (0 a 2).
- **H1 também se confirma:** 83,9% nas convergentes contra 67,6% nas divergentes (−16,3 p.p., CMH p = 0,0095).
- Depende pouco das dificuldades do professor: erra 37,1% das questões que o professor erra e 27,8% das que ele acerta.

## Técnica 1: perturbações contrafactuais de entrada (H2)

Dois conjuntos, gerados por `stage4 perturb` (`runs/stage4/perturbations.jsonl`, 812 questões novas):

- **Troca de história (H2):** para cada uma das 600 questões de senso comum e anti-senso comum do teste, o **gêmeo oficial do CLadder** no outro tipo de história, com os mesmos parâmetros do modelo causal, o mesmo grafo, os mesmos números e o mesmo gabarito; só o vocabulário muda. 82 gêmeos já estão no teste e reutilizam a resposta existente; 518 são novos. Não há edição manual de texto.
- **Ordem dos dados:** 294 questões (34 por estrato degrau × história, semente 42) com as frases de probabilidade em outra ordem.

Um modelo que raciocina sobre grafo e números deveria manter a resposta. Medimos o acerto pareado (McNemar exato) e a taxa de troca de resposta, por direção (senso comum → anti-senso comum e o inverso).

**Controle de reteste:** as 294 questões da permutação foram reenviadas ao professor **sem nenhuma alteração**, para medir a instabilidade da própria API (temperatura 0).

Professor (DeepSeek-V4-Pro, 08/12/2026; US$ 2,87 nas perturbações e US$ 1,05 no reteste, estimados):

| Perturbação | n | Acerto original | Acerto perturbado | Δ | p (McNemar) | Resposta mudou |
|---|---:|---:|---:|---:|---:|---:|
| Reteste (mesmo enunciado) | 294 | 85,7% | 85,7% | 0,0 p.p. | 1,00 | 11,6% |
| Ordem dos dados | 294 | 85,7% | 84,7% | −1,0 p.p. | 0,74 | 12,6% |
| Senso comum → anti-senso comum | 300 | 83,7% | 88,3% | +4,7 p.p. | 0,03 | 12,0% |
| Anti-senso comum → senso comum | 300 | 86,0% | 86,7% | +0,7 p.p. | 0,88 | 14,7% |

- **O professor não é determinístico:** com o mesmo enunciado e temperatura 0, 11,6% das respostas mudam, nos dois sentidos, sem mudar o acerto. As trocas de resposta nas perturbações (12–15%) estão nesse mesmo nível, ou seja, a taxa de troca não mede sensibilidade à perturbação neste modelo. A comparação válida é o acerto pareado.
- **H2 não se confirma no professor:** trocar o vocabulário de senso comum por um anti-senso comum não piora o acerto. Ele até sobe (+4,7 p.p., p = 0,03; sem as ETT defeituosas, 217 → 228 de 251). O inverso não muda nada. Ele não depende do vocabulário de senso comum; se há algum efeito, histórias que contrariam o senso comum o fazem seguir os números com mais cuidado.
- **A ordem dos dados não importa** (−1,0 p.p., p = 0,74).
- Para o artigo: a não determinística da API com temperatura 0 também afeta a reprodutibilidade da etapa 2. Uma repetição da avaliação troca cerca de uma em cada nove respostas; neste reteste, o acerto médio não mudou.

Alunos (vLLM, decodificação gulosa): a primeira execução avaliou só as perturbadas e comparou com a avaliação da etapa 3, mas essas duas execuções diferiam também pelo efeito do cache de prefixo. O controle válido é a **execução pareada** (`stage4 students --paired`, `runs/stage4/student-*-paired`), com originais e perturbadas no mesmo lote; nela, 97% das respostas têm o estilo da referência transformers.

| Aluno | Troca de história (600) | Ordem dos dados (294) |
|---|---:|---:|
| Sem treino | −3,7 p.p. (p = 0,13) | +0,7 p.p. (p = 0,91) |
| Sem filtro | −0,8 p.p. (p = 0,73) | +2,0 p.p. (p = 0,55) |
| CLadder original | −2,2 p.p. (p = 0,17) | −7,5 p.p. (**p = 0,003**) |

- **H2 não se confirma em nenhum aluno:** trocar o vocabulário não muda o acerto de forma significativa.
- A ordem dos dados só afeta o aluno treinado no CLadder original (−7,5 p.p.), que fica fora das conclusões principais.

## Técnica 2: probing das representações do aluno (acesso interno)

`cladder_lab/probing.py` extrai o estado oculto do último token do prompt CausalCoT, antes de qualquer geração, em todas as camadas, para os alunos sem treino, original e sem filtro. Sondas lineares (regressão logística L2) com validação cruzada em 5 partes agrupadas por história–grafo:

1. **Degrau e tipo de consulta por camada.** O saco de palavras do enunciado já decodifica o degrau (99,7%) e o tipo de consulta (98,6%). Portanto, o interessante é **em que camada** a informação fica linearmente disponível e se a destilação muda isso. Controle: rótulos permutados.
2. **H1 interna:** sonda da resposta correta nas consultas causais. Comparamos o acerto nas questões convergentes e divergentes. Se a sonda acerta as convergentes e erra as divergentes, a representação codifica a associação e não o efeito causal.

Resultados (`runs/stage4/probing_report.md`; extração no transformers, sem o vLLM, logo sem o problema do cache):

- **Degrau:** a sonda passa de 93% a partir da camada 7 nos três alunos (controle com rótulos permutados: 29–37%). Tipo de consulta: 95% ou mais a partir da camada 7 (94,9% no aluno sem treino).
- **Mas o saco de palavras do enunciado já chega a 99,7% (degrau) e 98,6% (consulta):** a informação está no texto, e a sonda não prova raciocínio.
- **Resposta causal:** a sonda fica entre 48% e 62% em todas as camadas, perto do chute. Não há sinal linear de que a representação codifique a associação no lugar do efeito causal (H1 interna inconclusiva).
- Nas camadas 31–33 do aluno CLadder original, ativações acima do limite do float16 viravam ±inf na extração antiga; agora são salvas em float32, e os valores antigos são saturados em ±65504 antes do ajuste.

## Anotação manual (≥ 100 erros) — tarefa do grupo

Arquivo atual: `runs/stage4-v2/annotation-sample.jsonl` (100 casos: os 50 do professor e 50 do aluno sem filtro sorteados da avaliação corrigida, sem laços; ordem SHA-256 com a semente `stage4-annotation-v1`). Os casos do aluno reavaliado têm `case_id` `unfiltered2/<questão>`, para não se misturarem às anotações da primeira amostra do aluno, que foi sorteada da avaliação distorcida pelo cache e continua guardada em `runs/stage4/annotation-sample.jsonl`. Cada caso traz o enunciado, o raciocínio de referência do CLadder, o raciocínio do modelo, a sugestão automática (`suggested_category`, `suggested_evidence`) e a marcação `defective_verbalization`.

**Página de anotação:** https://cladder-anotacao.vercel.app. A página mostra o enunciado, o raciocínio do modelo, a referência do CLadder e a sugestão automática, e grava cada anotação num banco compartilhado (Vercel Blob). Não há exportação: o que uma pessoa salva aparece para as outras em até um minuto, e a régua de 100 casos no topo mostra o que você revisou, o que só outra pessoa revisou e onde os revisores divergem.

- Código: `tools/anotacao/` (`index.html`, função `api/annotations.js`, `package.json`). `python -m cladder_lab.stage4 annotation-site` monta `build/anotacao/` (código + `cases.json`), que é publicado no projeto Vercel `cladder-anotacao`.
- Acesso: nome de quem anota e um código de acesso do grupo (variável `ANNOTATION_CODE` do projeto Vercel; sem ele a API responde 401). Cada pessoa tem um voto por caso; salvar de novo substitui o voto anterior.
- Atalhos: teclas 1 a 8 escolhem a etapa, Ctrl+Enter salva como revisado e abre o próximo caso pendente, J/K andam na fila. Sem conexão, a anotação fica no navegador e é reenviada depois.

Fluxo (concluído em 08/12/2026):

1. Dividir os casos entre os integrantes (filtros por modelo e situação na lateral). Para medir concordância, uma parte pode ser anotada por duas pessoas.
2. Anotar na página.
3. Trazer para o repositório: `ANNOTATION_CODE=<código> python -m cladder_lab.stage4 pull-annotations --out runs/stage4-v2` (ou `--code-file`). O comando grava a cópia bruta em `annotations-remote.jsonl`, ignora anotações de casos fora da amostra (`ignored_other_sample`) e reconstrói `annotation-sample.jsonl`: a revisão mais antiga de cada caso é a principal, as demais ficam em `second_annotations`, e `annotation-summary.json` traz concordância e divergências (`conflicts`). O comando é idempotente; `merge-annotations <arquivos.jsonl>` aplica a mesma regra a cópias em arquivo.

Para cada caso, preencher:

- `first_error_step`: uma de `graph`, `query_type`, `formalization`, `data`, `estimand`, `arithmetic`, `final_decision` ou `gold_or_question` (o modelo está certo e o enunciado ou o gabarito é defeituoso; explicar em `notes`);
- `hypothesis_tags`: subconjunto de `H1`, `H2`, `H3`, só com evidência no texto;
- `notes`, `reviewer` e `review_status: "reviewed"`.

A sugestão automática é só um ponto de partida; as análises devem ser do grupo (regra de integridade da especificação). Depois da revisão, medir a concordância entre a sugestão e a anotação e reportar a distribuição anotada.

## Resultados da anotação (08/12/2026, atualizados em 09/12)

`python -m cladder_lab.stage4 pull-annotations --out runs/stage4-v2` reúne as 100 revisões principais; as revisões adicionais cobrem 90 casos (115 comparações, etapa coincidente em 99, 86%). Como os rascunhos de Thiago contam (ver abaixo), o arquivo final sai de `python -m cladder_lab.stage4 merge-annotations runs/stage4-v2/annotations-remote.jsonl runs/stage4-v2/annotations-promoted.jsonl --out runs/stage4-v2`; rodar só o `pull-annotations` os descarta. Resumo em `runs/stage4-v2/annotation-summary.json`.

- **Professor (50):** Thiago revisou os 50 e Gabriela 40 deles. Nos 40 com duas revisões, a primeira etapa com erro coincide em 33 (82,5%) e as hipóteses em 38 (95%); os 7 desacordos ficam em `conflicts`, e prevalece a revisão mais antiga.
- **Aluno sem filtro (50, avaliação corrigida):** Sara revisou os 50, Thiago também os 50 e Bruna 25 deles. Thiago salvou as dele como rascunho na página; por decisão do grupo (09/12/2026) elas contam como revisões e estão em `runs/stage4-v2/annotations-promoted.jsonl`. Nos 75 pares, a primeira etapa com erro coincide em 66 (88%: Thiago 45 de 50, Bruna 21 de 25) e as hipóteses em 70 (93%); prevalece a revisão de Sara, a mais antiga. Em três dos quatro desacordos de etapa (questões 17895, 2695 e 13052), Bruna marca formalização com H1: no passo 3 o modelo testa independência entre os hospitalizados, P(B | H, R) = P(B | H), em vez do efeito causal, e a hospitalização é um colisor. Na primeira amostra do aluno (avaliação distorcida), Thiago tinha marcado 23 erros de grafo; dessas 50 questões, só 15 continuam erradas depois da correção.

**Primeira etapa com erro, segundo o grupo:**

| Etapa | Professor (50) | Aluno sem filtro (50) |
|---|---:|---:|
| Grafo | 0 | 1 |
| Tipo de consulta | 13 | 3 |
| Formalização | 7 | 7 |
| Dados | 5 | 9 |
| Estimando | 3 | 8 |
| Aritmética | 1 | 2 |
| Decisão final | 11 | 17 |
| Erro no enunciado ou no gabarito | 10 | 3 |

- **Professor:** 10 dos 50 erros (20%) não são do modelo. Sete são os enunciados ETT defeituosos já conhecidos. Três são novos:
  - questão 22290 (marginal): pela lei da probabilidade total, P(xevu) = 0,54×0,64 + 0,76×0,36 = 0,62 > 0,5, logo "yes"; o gabarito "no" vem de um 0,49 da referência que não sai dos dados;
  - questão 5966 (NIE): a pergunta é sobre a sobrevivência do pinguim, mas os dados e a referência tratam Y = 1 como morte; o gabarito aplica o sinal da morte à sobrevivência;
  - questão 9574 (contrafactual determinístico): o texto diz que a assinatura do diretor basta para a demissão, mas as equações da referência (X = V1, V3 = não X) contradizem o enunciado; pelo texto, a resposta é "yes".

  Entre os erros reais, o professor erra mais o **tipo de consulta** (13, sobretudo ETT lida como probabilidade condicional, ATE ou contrafactual comum) e a **decisão final** (11: calcula o valor certo e responde o contrário).
- **Aluno sem filtro:** quase não erra o grafo (1) nem o tipo de consulta (3). Os erros ficam **depois do grafo**: a decisão final (17: por exemplo, calcula 0,6722 e escreve "0,6722 < 0,5", ou acha um efeito positivo e responde que diminui), e dados, estimando e formalização (24 juntos). Três itens são do dataset: 15514 e 5081 (enunciados ETT defeituosos) e 27140 (com os números arredondados do enunciado, o estimando por variável instrumental dá 0; o gabarito depende do valor não arredondado).
- **Professor e aluno erram parecido:** os dois quase sempre acertam o grafo, e a decisão final é a etapa mais frequente de erro real nos dois.
- **Hipóteses marcadas:** no professor, H1 em 4 casos (ETT lida como probabilidade condicional, colisor formalizado como independência), H2 em 2 (decisão sobre "morte" e "sobrevivência" invertida pelo vocabulário) e H3 em 1. No aluno, H3 em 3 (contas ou comparações numéricas erradas), H1 em 1 (27536: usa a associação observada no lugar do efeito indireto) e H2 em 1 (20390: segue o senso comum contra a regra da história).
- **Sugestão automática × grupo:** nas questões em que a categoria automática tem equivalente direto, ela coincide com o grupo em 15 de 39 no professor e 15 de 41 no aluno. A regra automática não detecta erros de gabarito e confunde formalização, dados e decisão. Por isso, as conclusões sobre onde os modelos erram usam a anotação manual.

## Custos

- Professor nas perturbações: US$ 2,87 estimados (teto de US$ 4); reteste: US$ 1,05 estimados (teto de US$ 1,50).
- Pods dos alunos e do probing (RTX 4090 e RTX 3090): US$ 1,48 e US$ 0,72.
- Reavaliação sem o cache de prefixo (RTX 3090 Ti, cerca de 1h55): US$ 0,52.
- Reavaliação do aluno CLadder original: cerca de US$ 0,16 (um pod RTX 4090 comunitário veio com a GPU defeituosa e foi desligado sem resultado; a avaliação rodou num RTX 4090 seguro).
- Teto total autorizado para a etapa 4: US$ 10.
