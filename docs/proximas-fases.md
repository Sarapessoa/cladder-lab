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

## Decisões já tomadas que valem para as próximas fases

- **Professor:** DeepSeek-V4-Pro, escolhido no [Checkpoint 2](checkpoint2.md). Gera as explicações CausalCoT nas 4.779 questões de treino.
- **Aluno:** Gemma 3 4B Instruct (`google/gemma-3-4b-it`), com QLoRA. Modelo restrito: aceitar a licença no Hugging Face e fazer o teste curto na GPU antes do treino.
- **Comparações obrigatórias da etapa 3:** aluno sem ajuste; aluno com as explicações originais do CLadder; e as três variantes do professor (sem filtro, só resposta correta, resposta e grafo corretos).
- **Etapa 4:** probing das representações internas do aluno e perturbações controladas das entradas, para H1 e H2. Pontos levantados no Checkpoint 2 que valem investigar: erros com o grafo correto ("gargalo pós-grafo"), a dificuldade do DeepSeek com perguntas de *backdoor* e a queda do GLM-5.3 nas histórias com palavras sem sentido.
