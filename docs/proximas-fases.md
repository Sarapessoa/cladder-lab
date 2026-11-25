# Próximas fases — diretrizes

Registro das orientações recebidas e das decisões para as etapas 3 e 4. Estado atual das entregas: [estado-do-projeto.md](estado-do-projeto.md).

## Modelo fraco de referência (orientação da professora, 25/11/2026)

**Orientação:** rodar o aluno na versão **menor**, com **o mesmo prompt**, como referência de modelo fraco.

**Como vamos aplicar:**

- **Modelo:** a menor versão da família do aluno (Gemma 3), sem nenhum treino. Candidatos: `google/gemma-3-270m-it` ou `google/gemma-3-1b-it`. *A confirmar com a equipe e, se preciso, com a professora; registrar aqui a versão escolhida, a revisão e o número de parâmetros.*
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
