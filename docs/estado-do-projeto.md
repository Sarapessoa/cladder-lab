# Estado do projeto

Atualizado em 07/12/2026.

- **Etapa 1 concluída:** 4.779 questões de treino, 180 de validação e 900 de teste, com grupos história–grafo disjuntos. Estatísticas e hashes publicados. Falta preencher os integrantes e finalizar a apresentação do checkpoint de uma página.
- **Etapa 2 concluída (avaliação automática):** avaliação dos 900 itens de teste em 25/11/2026 (`runs/test-v2`, 3.600 avaliações, US$ 10,58). Com CausalCoT: GLM-5.3 85,6% e DeepSeek-V4-Pro 84,4%, sem diferença significativa (McNemar, p = 0,47). Resultados, comparação com o artigo e escolha do professor em [checkpoint2.md](checkpoint2.md), [checkpoint2.pdf](checkpoint2.pdf) e [slides](checkpoint2-slides.pdf). Faltam as análises manuais (amostra de 100 erros e passos intermediários). O piloto de validação usou GPT-5.4 e DeepSeek-V4-Pro (36 questões); o GLM-5.3 teve piloto próprio (`runs/glm-pilot`, US$ 0,31). A tentativa interrompida (`runs/test`, US$ 1,67) foi preservada.
- **Etapa 3, destilação com o professor (02/12/2026):** `python -m cladder_lab.stage3` gerou os racionais do DeepSeek-V4-Pro nas 4.779 questões de treino (8 chamadas em paralelo, 1h40, teto de US$ 20; custo estimado pelo script com preço de pico US$ 17,15, cobrado de fato US$ 10,23 pela diferença de saldo). O professor deixou 4 raciocínios no limite de 4.096 tokens, que ficaram fora de todas as variantes. A questão 18739 (raciocínio de 3.771 tokens) passou do `max_length` de 4.096 do treino e foi excluída da variante sem filtro; desde então, `train_student` exclui a questão inteira nesse caso, só nas variantes do professor, e registra os IDs em `plan.json` (`excluded_over_max_length_question_ids`). A variante `original` continua recusando exemplos longos. Cada variante foi treinada e avaliada num pod RTX 4090 próprio (mesma imagem, versões e backend vLLM 0.11.0):

  | Aluno (CausalCoT, 900 questões) | Questões de treino | Geral | Válidas | Acerto nas válidas | Grafos certos |
  |---|---:|---:|---:|---:|---:|
  | Sem treino | — | 50,2% | 846 | 53,4% | 61 |
  | CLadder original | 4.568 | 57,4% | 815 | 63,4% | 522 |
  | Professor, sem filtro | 4.774 | **58,4%** | 801 | 65,7% | 417 |
  | Professor, resposta certa | 4.103 | 52,6% | 757 | 62,5% | 406 |
  | Professor, resposta e grafo certos | 3.533 | 54,4% | 758 | 64,6% | 451 |

  Na pergunta direta, todas as variantes ficam entre 47,7% e 52,4%. Com CausalCoT, só a sem filtro supera o aluno sem treino com significância (+8,2 p.p., McNemar exato p = 0,0003), mas não difere do aluno treinado no CLadder original (+1,0 p.p., p = 0,68). A variante "resposta certa" fica abaixo da original (−4,9 p.p., p = 0,04) e da sem filtro (−5,9 p.p., p = 0,008). Todas as respostas inválidas são laços de repetição sob decodificação gulosa ("Final Answer: The natural direct effect is…" ou a mesma aresta repetida) que batem no limite de 4.096 tokens: 99 na sem filtro e cerca de 142 nas filtradas, contra 85 na original. Entre as respostas válidas, as variantes acertam de 62,5% a 65,7%, perto da original (63,4%). O gargalo principal é a degeneração em laço, não o raciocínio. Treino: 1,89 h (sem filtro), 1,74 h (resposta certa) e 1,42 h (resposta e grafo). Avaliação: cerca de 10 min por variante. Relatório completo em `runs/stage3/stage3_report.md`; artefatos fora do Git, em `runs/stage3/` e `runs/runpod-stage3/`. A linha do professor no relatório depende de `runs/test-v2`, que não está nesta máquina.
- **Checkpoint 3 apresentado (02/12/2026):** [documento](checkpoint3.pdf) e [slides](checkpoint3-slides.pdf) na versão apresentada (5 e 17 páginas), com o código-fonte em `checkpoint3.tex` e `checkpoint3-slides.tex`. Orientação da professora na apresentação: treinar o aluno com 500, 1.500 e 2.500 questões para ver se os laços crescem com a quantidade de dados, e montar a matriz G×A completa do aluno sem treino, do melhor aluno e do professor. Detalhes em [proximas-fases.md](proximas-fases.md).
- **Curva de tamanho do treino (07/12/2026):** aluno sem filtro com 500, 1.500 e 2.500 questões (subconjuntos aninhados), em 2 pods RTX 4090 com a mesma imagem e o mesmo protocolo, a US$ 2,09. Com CausalCoT: 48,8%, 47,9% e 52,9% de acerto, com 129, 144 e 146 laços, contra 58,4% e 99 laços com as 4.774 questões. Os laços não crescem com a quantidade de dados: aparecem com qualquer treino e só diminuem com o conjunto completo. Detalhes e leitura em [proximas-fases.md](proximas-fases.md); relatório em `runs/stage3/stage3_report.md`.
- **Etapa 3, linhas de base do aluno (29/11/2026):** dados originais preparados e filtros das três variantes implementados. Em 29/11/2026, o Gemma 3 4B Instruct passou no teste curto e concluiu o treino completo da variante `original` (571/571 atualizações, 48 min numa RTX 4090 alugada no RunPod, perda final 0,067). O pico de memória foi de 9,9 GB, acima dos 6 GB da RTX 3050 Laptop; nessa placa o treino usa a RAM compartilhada e levaria dias. O aluno sem treino e o treinado foram avaliados nas 900 questões de teste, na mesma máquina e com o mesmo protocolo da etapa 2 (vLLM, decodificação gulosa):

  | Aluno | Pergunta direta | CausalCoT |
  |---|---|---|
  | Gemma 3 4B sem treino (`runs/student-base-4b`) | 49,4% | 50,2% |
  | Gemma 3 4B treinado, variante `original` (`runs/student-original-4b`) | 50,2% | **57,4%** |

  Sempre responder "Yes" dá 51,3%. O ganho com CausalCoT é significativo (McNemar exato, p = 0,003); na pergunta direta, não (p = 0,83). O treinado acerta o grafo em 522/900 questões (sem treino: 61) e o tipo de consulta em 467/900 (sem treino: 91). Em 85 questões (9%), ele repete passos ("Step90, Step91…") até o limite de 4.096 tokens, e essas questões contam como erro. Os artefatos estão fora do Git, em `runs/runpod-gemma3-4b/`. Falta o aluno pequeno de referência pedido pela professora.
- **Etapa 4 planejada:** perturbações controladas e probing para H1/H2. Anotações de pelo menos 100 erros, experimentos, artigo e slides ainda pendentes.

## Decisões vigentes

- Modelos grandes: GLM-5.3 e DeepSeek-V4-Pro, configurados em `config/models.json`, como no Checkpoint 1 entregue (`docs/references/checkpoint1.pdf`). O GLM-5.3 roda com thinking em esforço `low`, porque não permite desligá-lo; o DeepSeek roda sem thinking. Essa assimetria será declarada. Aluno: Gemma 3 4B Instruct, configurado em `config/student-local.json`. GPT-5.4 e Qwen (7B e 1.5B) são históricos; o GPT-5.4 permanece somente no piloto.
- **Professor: DeepSeek-V4-Pro.** Empate técnico com o GLM-5.3 no CausalCoT (p = 0,47), desfeito pelo critério prévio de mais grafos corretos (754 contra 603). `config/models.json` não foi alterado, porque está congelado no plano da avaliação.
- A especificação anuncia quatro prompts, mas descreve apenas dois. As condições adicionais precisam de esclarecimento com a professora.
- Gasto com APIs até 25/11/2026: piloto original US$ 0,55; piloto do GLM-5.3 US$ 0,31; tentativa interrompida US$ 1,67; avaliação do teste US$ 10,58. Novas chamadas pagas, como a geração de racionais do professor, exigem um teto específico.
- Racionais do professor para o treino (02/12/2026): teto de US$ 20, custo estimado US$ 17,15, cobrado US$ 10,23.
- Aluguel de GPU (RunPod, RTX 4090, US$ 0,89/h) em 29/11/2026: treino da variante `original` US$ 0,85; as duas avaliações do aluno US$ 1,41. Em 02/12/2026, as três variantes do professor (3 pods em paralelo, treino e avaliação): US$ 6,02.
- Treinos e avaliações do aluno precisam de GPU NVIDIA com 16 GB ou mais e suporte a BF16. Para avaliar, usar `student_baseline --backend vllm`: com `transformers.generate`, a GPU ficou em cerca de 10% de uso e a avaliação levaria horas. Comparações entre variantes do aluno devem usar a mesma máquina e o mesmo backend.
- O template do Gemma termina cada resposta com `<end_of_turn>` seguido de `\n`, e o treino supervisiona esse `\n`. Isso explica a perda inicial alta nas respostas "Yes/No". O efeito prático é pequeno, porque a geração para no `<end_of_turn>`. Mascarar esse token mudaria o protocolo; a decisão está pendente.
- Orientação da professora (25/11/2026): rodar a menor versão do aluno, com o mesmo prompt, como referência de modelo fraco. Detalhes em [proximas-fases.md](proximas-fases.md).

Relatórios antigos registram o estado de suas execuções. Para instalação, consultar [primeiros passos](primeiros-passos.md); para regras de alteração, [CONTRIBUTING.md](../CONTRIBUTING.md).
