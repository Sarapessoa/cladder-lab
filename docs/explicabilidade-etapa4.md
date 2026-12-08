# Etapa 4 — Explicabilidade: onde e por que os modelos erram

Atualizado em 08/12/2026. Código em `cladder_lab/stage4.py` (análises e perturbações) e `cladder_lab/probing.py` (probing); saídas em `runs/stage4/`.

## O que a especificação pede e como atendemos

| Requisito | Como | Estado |
|---|---|---|
| Onde erra: etapa do CausalCoT de cada erro, com a matriz G×A | Pré-classificação determinística de todos os erros (professor, GLM e alunos) | Feito |
| Amostra anotada manualmente com ≥ 100 erros | `runs/stage4/annotation-sample.jsonl`: 50 do professor e 50 do aluno sem filtro, com sugestão automática | **Falta a revisão do grupo** |
| ≥ 2 técnicas, ≥ 1 com acesso interno ao aluno | Perturbações contrafactuais de entrada (professor e alunos) e probing das camadas do aluno | Professor: em execução; alunos e probing: pod |
| ≥ 2 hipóteses | H1 (associação × intervenção), H2 (vocabulário de senso comum) e H3 (aritmética) | H1 e H3 feitas; H2 depende das perturbações |
| Comparar professor e aluno | Distribuição dos erros por etapa e sobreposição das questões erradas | Feito |

Modelo fraco de referência: Gemma 3 4B sem treino (decisão de 08/12/2026), já avaliado na etapa 3.

## Comandos

```bash
python -m cladder_lab.stage4 analyze            # onde erra, H1, H3, professor × aluno, amostra de anotação (sem custo)
python -m cladder_lab.stage4 perturb            # gera runs/stage4/perturbations.jsonl (sem custo)
python -m cladder_lab.stage4 teacher --budget-usd 4 --authorization-note "..." --workers 8   # professor (API paga)
bash scripts/stage4-pod.sh                      # pod: alunos nas perturbações + extração e ajuste das sondas
python -m cladder_lab.stage4 perturb-report     # relatório pareado das perturbações
```

## Onde erra (pré-classificação automática)

Cada resposta errada com CausalCoT recebe a **primeira** etapa com erro, na ordem do CausalCoT: (1) laço ou corte no limite de tokens; (2) grafo não extraível; (3) grafo errado (passo 1); (4) tipo de consulta errado (passo 2); depois disso, nas consultas numéricas, o valor final do modelo é comparado com o valor causal do CLadder (tolerância 0,02): valor certo e resposta errada (decisão), sinal invertido, valor igual ao contraste associacional (H1), erro aritmético literal (passo 6) ou outro valor (passos 3–5: formalização, dados ou estimando). Consultas sem valor numérico (backdoor, colisor, contrafactual determinístico) ficam como "pós-grafo".

| Primeira etapa com erro | Professor | GLM-5.3 | Aluno sem treino | Aluno original | Aluno sem filtro |
|---|---:|---:|---:|---:|---:|
| Laço ou corte | 0 | 44 | 54 | 85 | 99 |
| Grafo não extraível | 21 | 27 | 286 | 100 | 127 |
| Passo 1: grafo | 5 | 0 | 80 | 26 | 14 |
| Passo 2: tipo de consulta | 43 | 17 | 26 | 56 | 49 |
| Valor certo, resposta errada | 20 | 2 | 0 | 24 | 2 |
| Sinal invertido | 9 | 2 | 0 | 15 | 4 |
| Valor = associação | 3 | 0 | 0 | 1 | 6 |
| Passo 6: aritmética | 0 | 0 | 0 | 47 | 4 |
| Passos 3–5 | 10 | 19 | 2 | 17 | 55 |
| Pós-grafo (outros) | 29 | 19 | 0 | 12 | 14 |
| **Total** | **140** | **130** | **448** | **383** | **374** |

Leitura:

- **Professor:** quase nunca erra o grafo (5). Os erros se concentram no **tipo de consulta** (43: 21 ETT lidas como probabilidade condicional, contrafactual ou ATE, e 20 perguntas de backdoor lidas como ATE ou NDE, a dificuldade com backdoor já vista no Checkpoint 2) e **depois do grafo** (71). Ele acerta só 53,6% das ETT, contra 77,3% do GLM.
- **Aluno destilado (sem filtro):** herda o grafo (14 erros de grafo, contra 80 do aluno sem treino), mas não o cálculo. 55 erros estão nos passos 3–5 (formalização ou estimando), contra 10 do professor. Os 99 laços e os 127 grafos não extraíveis são a maior parte dos erros.
- **Aluno com o CLadder original:** erra a **aritmética** (47 erros com igualdade literal falsa, como `0.40*0.58 - 0.60*0.16 = 0.28`). As explicações do CLadder dão o resultado sem as contas intermediárias; o aluno copia o formato sem saber calcular. Os alunos destilados do professor, que mostra as contas, quase não erram aritmética (3–4).

### Enunciados ETT defeituosos no CLadder

Ao revisar os erros de "decisão" do professor, encontramos questões ETT em que o enunciado repete o fato no contrafactual: "For managers who sign termination letters, would it be more likely to see employee being fired if the manager **had signed** the termination letter?" e "For people getting the vaccine, … if the person **had not refused** the vaccine?". O gabarito supõe X = 0, mas o texto descreve X = 1. São **18 das 97 ETT do teste** (64 das 1.263 ETT do CLadder v1.5).

| | Professor | GLM-5.3 | Aluno sem treino | Aluno original | Aluno sem filtro |
|---|---:|---:|---:|---:|---:|
| Acerto nesses 18 | 1/18 | 2/18 | 8/18 | 11/18 | 5/18 |
| Acerto geral sem eles | 86,05% | 87,07% | 50,34% | 57,37% | 59,07% |

Os modelos grandes calculam o ETT corretamente e respondem ao texto literal. Para o artigo: reportar o acerto oficial (com os 18) e, à parte, o efeito do defeito. Os 18 itens ficam fora da análise de H1.

## H1: associação no lugar de intervenção

Os modelos causais completos do CLadder trazem, para cada questão, o efeito causal e o contraste associacional P(Y=1|X=1) − P(Y=1|X=0). Nas questões **divergentes** (sinais opostos), quem usa a associação erra; nas **convergentes**, acerta de qualquer jeito. Consultas ATE, ETT, NDE e NIE, sem os 18 enunciados defeituosos; Fisher no agregado e Cochran–Mantel–Haenszel estratificado por tipo de consulta × gabarito (controla o viés de "Yes"/"No" dos alunos).

| Modelo | Convergentes (317) | Divergentes (71) | Δ | p (CMH) |
|---|---:|---:|---:|---:|
| Professor | 87,4% | 81,7% | −5,7 p.p. | 0,24 |
| GLM-5.3 | 89,9% | 67,6% | −22,3 p.p. | **0,0001** |
| Aluno sem treino | 49,8% | 62,0% | +12,1 p.p. | 0,046 |
| Aluno original | 63,7% | 64,8% | +1,1 p.p. | 0,69 |
| Aluno sem filtro | 61,5% | 53,5% | −8,0 p.p. | 0,25 |

- **H1 se confirma no GLM-5.3**, concentrada em NIE (32/44 convergentes contra 3/17 divergentes) e ETT (67/70 contra 6/9).
- **No professor, não há evidência significativa** depois de retirar os enunciados defeituosos. Antes de retirá-los, a diferença parecia significativa (−11,2 p.p., p = 0,02): metade das ETT divergentes eram os enunciados da vacina. A mesma armadilha vale para outros grupos.
- Nos alunos, o efeito não aparece. O aluno destilado tem a direção esperada (−8,0 p.p.), sem significância. O aluno sem treino acerta mais as divergentes, o que não indica raciocínio causal, porque ele fica no nível do chute. Com 71 divergentes, o poder é limitado.
- Evidência direta (valor final igual ao contraste associacional): 3 erros do professor e 6 do aluno sem filtro.

## H3: o erro está na aritmética?

Entre os erros com grafo e tipo de consulta corretos, em consultas numéricas:

| Modelo | Erros pós-grafo | Com erro aritmético literal | Valor final certo (erro na decisão) |
|---|---:|---:|---:|
| Professor | 42 | 0 | 20 |
| GLM-5.3 | 23 | 0 | 2 |
| Aluno original | 104 | 72 | 24 |
| Aluno sem filtro | 71 | 4 | 2 |

**H3 é rejeitada para o professor e para o aluno destilado**: os erros depois do grafo vêm do estimando ou da formalização (aluno) e da leitura da pergunta ou da decisão final (professor), não das contas. **H3 se confirma para o aluno treinado no CLadder original**: 72 dos 104 erros pós-grafo têm uma conta literal errada.

## Professor × aluno

| Modelo | P(erra \| professor erra) | P(erra \| professor acerta) |
|---|---:|---:|
| GLM-5.3 | 41,4% | 9,5% |
| Aluno sem treino | 66,4% | 46,7% |
| Aluno original | 47,1% | 41,7% |
| Aluno sem filtro | 65,0% | 37,2% |

O aluno destilado erra mais onde o professor erra (65% contra 37%). O aluno treinado no CLadder original quase não depende disso (47% contra 42%). A destilação transfere também o padrão de dificuldade do professor, não só o formato.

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

Alunos (sem treino, original e sem filtro; vLLM com decodificação gulosa, determinística): *pendentes do pod* (`scripts/stage4-pod.sh`).

## Técnica 2: probing das representações do aluno (acesso interno)

`cladder_lab/probing.py` extrai o estado oculto do último token do prompt CausalCoT, antes de qualquer geração, em todas as camadas, para os alunos sem treino, original e sem filtro. Sondas lineares (regressão logística L2) com validação cruzada em 5 partes agrupadas por história–grafo:

1. **Degrau e tipo de consulta por camada.** O saco de palavras do enunciado já decodifica o degrau (99,7%) e o tipo de consulta (98,6%). Portanto, o interessante é **em que camada** a informação fica linearmente disponível e se a destilação muda isso. Controle: rótulos permutados.
2. **H1 interna:** sonda da resposta correta nas consultas causais. Comparamos o acerto nas questões convergentes e divergentes. Se a sonda acerta as convergentes e erra as divergentes, a representação codifica a associação e não o efeito causal.

Resultados: *pendentes do pod*.

## Anotação manual (≥ 100 erros) — tarefa do grupo

Arquivo: `runs/stage4/annotation-sample.jsonl` (100 casos: 50 do professor e 50 do aluno sem filtro, sem laços; ordem SHA-256 com a semente `stage4-annotation-v1`). Cada caso traz o enunciado, o raciocínio de referência do CLadder, o raciocínio do modelo, a sugestão automática (`suggested_category`, `suggested_evidence`) e a marcação `defective_verbalization`.

**Página de anotação:** https://cladder-anotacao.vercel.app. A página mostra o enunciado, o raciocínio do modelo, a referência do CLadder e a sugestão automática, e grava cada anotação num banco compartilhado (Vercel Blob). Não há exportação: o que uma pessoa salva aparece para as outras em até um minuto, e a régua de 100 casos no topo mostra o que você revisou, o que só outra pessoa revisou e onde os revisores divergem.

- Código: `tools/anotacao/` (`index.html`, função `api/annotations.js`, `package.json`). `python -m cladder_lab.stage4 annotation-site` monta `build/anotacao/` (código + `cases.json`), que é publicado no projeto Vercel `cladder-anotacao`.
- Acesso: nome de quem anota e um código de acesso do grupo (variável `ANNOTATION_CODE` do projeto Vercel; sem ele a API responde 401). Cada pessoa tem um voto por caso; salvar de novo substitui o voto anterior.
- Atalhos: teclas 1 a 8 escolhem a etapa, Ctrl+Enter salva como revisado e abre o próximo caso pendente, J/K andam na fila. Sem conexão, a anotação fica no navegador e é reenviada depois.

Fluxo:

1. Dividir os casos entre os integrantes (filtros por modelo e situação na lateral). Para medir concordância, uma parte pode ser anotada por duas pessoas.
2. Anotar na página.
3. Trazer para o repositório: `ANNOTATION_CODE=<código> python -m cladder_lab.stage4 pull-annotations` (ou `--code-file`). O comando grava a cópia bruta em `runs/stage4/annotations-remote.jsonl` e reconstrói `annotation-sample.jsonl`: a revisão mais antiga de cada caso é a principal, as demais ficam em `second_annotations`, e `annotation-summary.json` traz concordância e divergências (`conflicts`). O comando é idempotente; `merge-annotations <arquivos.jsonl>` aplica a mesma regra a cópias em arquivo.

Para cada caso, preencher:

- `first_error_step`: uma de `graph`, `query_type`, `formalization`, `data`, `estimand`, `arithmetic`, `final_decision` ou `gold_or_question` (o modelo está certo e o enunciado ou o gabarito é defeituoso; explicar em `notes`);
- `hypothesis_tags`: subconjunto de `H1`, `H2`, `H3`, só com evidência no texto;
- `notes`, `reviewer` e `review_status: "reviewed"`.

A sugestão automática é só um ponto de partida; as análises devem ser do grupo (regra de integridade da especificação). Depois da revisão, medir a concordância entre a sugestão e a anotação e reportar a distribuição anotada.

## Custos

- Professor nas perturbações: US$ 2,87 estimados (teto de US$ 4); reteste: US$ 1,05 estimados (teto de US$ 1,50).
- Pod RTX 4090 para alunos e probing: cerca de 1,5 h (≈ US$ 1,40).
- Teto total autorizado para a etapa 4: US$ 10.
