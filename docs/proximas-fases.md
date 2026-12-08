# Próximas fases — diretrizes

Registro das orientações recebidas e das decisões para as etapas 3 e 4. Estado atual das entregas: [estado-do-projeto.md](estado-do-projeto.md).

## Curva de tamanho do treino (orientação da professora, Checkpoint 3, 02/12/2026)

**Orientação:** treinamos com todas as ~4.700 questões de uma vez. Antes de concluir algo sobre as variantes, treinar o mesmo aluno com **menos questões** (500, 1.500 e 2.500) e ver se as respostas inválidas (laços de repetição até 4.096 tokens) **crescem com a quantidade de dados**. A outra equipe destilou um Llama de 1B com só 500 exemplos e o aluno dela não entrou em laço. Se o Gemma com 500 também quase não travar e piorar com 1.500, 2.500 e 4.700, temos um comportamento coerente entre duas famílias de modelos pequenos, que vale investigar na literatura de destilação. Variar o tamanho do aluno dentro da família Gemma também ajuda, se der tempo.

**Como vamos aplicar:**

- **Subconjuntos aninhados** (500 ⊂ 1.500 ⊂ 2.500 ⊂ completo), estratificados por degrau × tipo de história, semente 42 (`train_student.nested_question_order`). A mesma ordem vale para todas as variantes; a seleção é feita depois de excluir questões acima do `max_length`. Os IDs ficam em `plan.json` (`selected_examples`, `subsample`).
- **Protocolo inalterado:** mesmos hiperparâmetros (1 época, acumulação 16, LR constante), mesma imagem do RunPod (RTX 4090), vLLM e decodificação gulosa. Menos questões também significam menos atualizações (500 questões → 62 atualizações); isso precisa ser declarado.
- **Prioridade 1:** variante sem filtro (a melhor). **Prioridade 2:** CLadder original, como controle sem professor. As variantes filtradas ficam por último (a resposta e grafo corretos tem só 3.533 questões).
- **Comandos** (em `runs/stage3`, depois do `distill` completo, que já preparou `data/`):

  ```bash
  python -m cladder_lab.stage3 distill --work-dir runs/stage3 --variant unfiltered --train-size 500
  python -m cladder_lab.stage3 eval --work-dir runs/stage3 --variant unfiltered --train-size 500 --backend vllm
  # repetir com 1500 e 2500; depois:
  python -m cladder_lab.stage3 report --work-dir runs/stage3 --run teacher=runs/test-v2:deepseek
  ```

  Saídas em `train-unfiltered-n500/` e `eval-unfiltered-n500/`. O relatório ganha a seção "Curva de tamanho do treino" (questões, acerto geral, inválidas, cortadas no limite, acerto nas válidas, grafos certos, horas) e McNemar de cada tamanho contra o aluno sem treino e contra a variante completa.

**Resultado (07/12/2026, variante sem filtro, CausalCoT, 900 questões; 2 pods RTX 4090, US$ 2,09):**

| Questões de treino | Atualizações | Acerto | Inválidas (laços) | Acerto nas válidas | Grafos certos |
|---:|---:|---:|---:|---:|---:|
| 0 (sem treino) | — | 50,2% | 54 | 53,4% | 61 |
| 500 | 63 | 48,8% | 129 | 56,9% | 321 |
| 1.500 | 188 | 47,9% | 144 | 57,0% | 397 |
| 2.500 | 313 | 52,9% | 146 | 63,1% | 378 |
| 4.774 | 597 | 58,4% | 99 | 65,7% | 417 |

- **A hipótese não se confirmou no Gemma.** Os laços não crescem com os dados: saltam com qualquer treino (54 → 129), ficam em torno de 130–146 até 2.500 questões e caem para 99 com o conjunto completo. Com 500 questões, ao contrário do Llama 1B da outra equipe, o Gemma trava bastante.
- O acerto só passa do aluno sem treino a partir de 2.500 questões; com 500 e 1.500 fica no chute. O acerto nas válidas sobe com os dados (56,9% → 65,7%).
- Com 2.500 questões (146 laços, 52,9%), a sem filtro fica no mesmo patamar das variantes filtradas, que têm 3.533 e 4.103 questões (142–143 laços, 52,6–54,4%). A piora atribuída ao filtro é compatível com um efeito de tamanho, mas isso ainda não está provado: há uma semente por ponto e o filtro também muda o conteúdo.
- Todas as respostas cortadas são degeneração (repetição ou caracteres sem sentido). Na pergunta direta, os alunos parciais colapsam numa resposta fixa: 889 "Yes" com 500 questões, 883 "No" com 2.500, e com 1.500 repetem "Yes⏎⏎Yes…" ou "No." (381 inválidas).
- Artefatos em `runs/stage3/train-unfiltered-n*/` e `eval-unfiltered-n*/`; brutos dos pods em `runs/runpod-stage3/curva-pod-a/` (500 e 1.500) e `curva-pod-b/` (2.500).

**Também pedido:** a matriz G×A completa (G✓R✓, G✓R✗, G✗R✓, G✗R✗ e grafo não extraível) para o aluno sem treino, o melhor aluno (sem filtro) e o professor DeepSeek. O relatório já mostra as cinco células; a linha do professor depende de `runs/test-v2`.

**Fica para depois do trabalho:** logit lens nas camadas do aluno destilado, para ver onde ele perde o grafo (artigo que a professora vai enviar); possível artigo com a outra equipe (Gemma × Llama).

## Modelo fraco de referência (orientação da professora, 25/11/2026)

**Orientação:** rodar o aluno na versão **menor**, com **o mesmo prompt**, como referência de modelo fraco.

**Como vamos aplicar:**

- **Modelo (decidido em 08/12/2026):** o próprio aluno, Gemma 3 4B Instruct (`google/gemma-3-4b-it`, revisão `093f9f38`), **sem nenhum treino**. Já avaliado nas 900 questões (`runs/stage3/eval-base`): 49,4% na pergunta direta e 50,2% com CausalCoT, abaixo de sempre responder "Yes" (51,3%). Não serão rodadas as versões de 270M ou 1B.
- **Prompts:** exatamente os mesmos da etapa 2, sem nenhuma adaptação: pergunta direta ([direct.txt](../prompts/direct.txt)) e CausalCoT original de seis passos ([causal_cot_original.txt](../prompts/causal_cot_original.txt)), seguido da resposta final ([causal_cot_final.txt](../prompts/causal_cot_final.txt)).
- **Questões:** as mesmas 900 do teste.
- **Pontuação:** a mesma regra. Só vale "Yes" ou "No" exato; respostas fora do formato, cortadas ou recusadas contam como erro. Grafo e tipo de pergunta avaliados com o mesmo parser congelado.
- **Decodificação:** gulosa (`do_sample=False`), como previsto para o aluno.

**Para que serve:** dar escala aos resultados, como o artigo do CLadder fez ao incluir LLaMa e Alpaca (cerca de 44%, abaixo do chute de 49%). A comparação mostra o quanto o tamanho do modelo e a destilação importam: Gemma 3 pequeno sem treino, Gemma 3 4B sem treino, Gemma 3 4B destilado e os modelos grandes.

**Referências sem modelo**, calculadas sobre as mesmas 900 questões, para incluir na mesma tabela:

- chute aleatório (50% esperado; 49,27% no artigo);
- sempre "Yes" e sempre a resposta mais comum.

**Cuidados:**

- Modelos muito pequenos costumam não seguir o formato dos seis passos. Muitas respostas devem ser inválidas; isso é parte do resultado e deve ser declarado, como foi feito na etapa 2.
- Ao usar o mesmo prompt, o modelo pequeno não recebe ajuda extra (exemplos, instruções adicionais). Não ajustar o prompt para "fazer funcionar".
- Registrar versão, revisão, parâmetros de geração, respostas completas e tempo de GPU, como no restante do projeto.

## Diferença em relação a outros grupos (~15 p.p. acima)

**Situação (25/11/2026):** nosso acerto ficou cerca de 15 p.p. acima do de outras pessoas que usaram o mesmo modelo. *A confirmar: qual modelo e qual forma de pergunta (direta ou CausalCoT).*

**Checagens já feitas do nosso lado:**

- **Correção:** recontagem independente, direto do gabarito, confere com o relatório (GLM-5.3 com CausalCoT 85,56%; DeepSeek-V4-Pro com CausalCoT 84,44%). O gabarito do teste é equilibrado (462 "sim" × 438 "não").
- **Vazamento do gabarito:** as 5.356 requisições enviadas na avaliação foram conferidas uma a uma. Todas são exatamente o template do prompt preenchido com o enunciado (contexto, dados e pergunta). Nenhuma contém resposta, grafo de referência ou mapeamento de variáveis.
- **Gabarito:** as 900 respostas de referência do teste são idênticas às do CSV oficial do CLadder v1.5.
- **Composição do teste:** reponderando nosso acerto pela distribuição de tipos de pergunta do CLadder completo (8.917 questões sem repetição, com mais contrafactuais), o resultado cai só 1 a 2 p.p. (GLM-5.3 com CausalCoT 83,8%; DeepSeek-V4-Pro com CausalCoT 82,8%). A composição não explica 15 p.p.

**Causas prováveis, a verificar com os outros grupos:**

| Possível causa | Efeito esperado |
|---|---|
| Extrair a resposta do meio do texto do CoT. Nós usamos uma segunda chamada que pede só "Yes"/"No". | Grande |
| Outra variante do modelo (por exemplo, GLM-5.3-Flash ou DeepSeek-V4 sem "Pro") | Grande |
| Limite de tamanho baixo, que gera respostas cortadas contadas como erro | Médio a grande |
| Temperatura acima de 0 ou configuração de *thinking* diferente | Médio |
| Prompt diferente (outra versão do CausalCoT, *system prompt*, Mapping Rulebook) | Médio |
| Conjunto completo, com repetições, em vez das 900 questões | Pequeno (1–2 p.p.) |

**A regra de correção também pesa.** Na pergunta direta do GLM-5.3, 60 respostas dizem exatamente "Yes" ou "No", mas a API sinalizou que o limite de tamanho foi atingido no raciocínio oculto. Pela nossa regra, contam como erro. Se contassem como válidas, o acerto do GLM-5.3 na forma direta subiria de 65,4% para 72,1%. Qualquer comparação entre grupos precisa explicitar essa regra.

**O que pedir aos outros grupos para comparar ponto a ponto:**

1. Modelo exato (identificador da API e variante) e data da execução.
2. Temperatura, *thinking*/esforço de raciocínio e limite de tokens.
3. Prompt usado e se a resposta final veio de uma chamada separada ou foi extraída do texto.
4. Regra para respostas fora do formato, cortadas ou recusadas.
5. Conjunto de questões (quantas, quais IDs ou que critério de amostragem).

**Para o artigo:** se a diferença se confirmar, reportar as nossas escolhas de protocolo (segunda chamada para a resposta, limites de tokens, regra de inválidas) como possíveis fontes de variação entre reproduções, com os números de sensibilidade acima.

## Decisões já tomadas que valem para as próximas fases

- **Professor:** DeepSeek-V4-Pro, escolhido no [Checkpoint 2](checkpoint2.md). Gera as explicações CausalCoT nas 4.779 questões de treino.
- **Aluno:** Gemma 3 4B Instruct (`google/gemma-3-4b-it`), com QLoRA. Modelo restrito: aceitar a licença no Hugging Face e fazer o teste curto na GPU antes do treino.
- **Comparações obrigatórias da etapa 3:** aluno sem ajuste; aluno com as explicações originais do CLadder; e as três variantes do professor (sem filtro, só resposta correta, resposta e grafo corretos).
- **Etapa 4:** probing das representações internas do aluno e perturbações controladas das entradas, para H1 e H2. Pontos levantados no Checkpoint 2 que valem investigar: erros com o grafo correto ("gargalo pós-grafo"), a dificuldade do DeepSeek com perguntas de *backdoor* e a queda do GLM-5.3 nas histórias com palavras sem sentido.
