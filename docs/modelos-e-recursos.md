# Modelos e recursos

Escolha atual do grupo, registrada em 25/11/2026. Modelos grandes da avaliação do teste: [models.json](../config/models.json). Aluno: [student-local.json](../config/student-local.json). O snapshot [experiment-plan.json](../config/experiment-plan.json) registra os modelos do piloto de validação (GPT-5.4 e DeepSeek-V4-Pro) e não é alterado.

## Modelos grandes

**GLM-5.2 (Z.ai):** modelo `glm-5.2`, Chat Completions em `https://api.z.ai/api/paas/v4/chat/completions`, `temperature=0`, `do_sample=false` e `thinking={"type":"disabled"}`. Os pesos são abertos (licença MIT) e o Hugging Face informa 753B parâmetros no total. A Z.ai não informa quantos ficam ativos. Escolhemos o 5.2 em vez do 5.3 porque o GLM-5.3 não aceita mais desativar o thinking, o que deixaria a comparação com o DeepSeek desigual. Tarifas: US$ 1,40 por milhão de tokens de entrada, US$ 0,26 de entrada em cache e US$ 4,40 de saída. [Modelo](https://docs.z.ai/guides/llm/glm-5.2) · [API](https://docs.z.ai/api-reference/llm/chat-completion) · [Thinking](https://docs.z.ai/guides/capabilities/thinking) · [Preços](https://docs.z.ai/guides/overview/pricing) · [Pesos](https://huggingface.co/zai-org/GLM-5.2).

O GLM ainda não rodou em nenhum piloto. Antes do teste, uma execução curta na validação deve confirmar três pontos: o identificador de modelo retornado, que hoje esperamos ser `glm-5.2`; a ausência de `reasoning_content`; e a leitura dos grafos pelo parser v3. Se a resposta trouxer outro identificador ou raciocínio oculto, o executor interrompe a execução sem misturar resultados.

**DeepSeek-V4-Pro:** alias `deepseek-v4-pro`, versão documentada `DeepSeek-V4-Pro-0813`, Chat Completions, `temperature=0`, `thinking={"type":"disabled"}` e `reasoning_effort="none"`. Como o alias pode mudar, o executor registra o modelo retornado, o fingerprint e a data de cada chamada. O cartão informa 1,6 trilhão de parâmetros no total e 49 bilhões ativos; o critério de porte considera o total. [API](https://api-docs.deepseek.com/api/create-chat-completion/) · [Modelo](https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro).

Os dois modelos registram parâmetros, respostas brutas, tokens e custos. Temperatura zero não garante determinismo absoluto dos serviços.

## Professor

A especificação manda usar como professor o modelo grande com melhor resultado na etapa 2. O critério é a maior acurácia com CausalCoT nos 900 itens de teste; em caso de empate técnico, vence quem tiver mais grafos corretos (SHD = 0). Só para planejamento, o candidato provisório é o DeepSeek-V4-Pro, o único com resultado de piloto: 29/36 respostas e 35/36 grafos corretos com CausalCoT.

## Aluno

**Gemma 4 E4B-it:** `google/gemma-4-E4B-it`, revisão `4ecc2ba63bcac23ba4a767fc87025b1450f84c9c`. Tem 4,5B de parâmetros efetivos e 7.996.156.490 no total, contando os embeddings por camada e os codificadores de áudio e imagem. Fica dentro do limite de até 8B; o artigo deve declarar os dois números. Substitui o Qwen2.5-1.5B-Instruct. [Modelo](https://huggingface.co/google/gemma-4-E4B-it) · [Card](https://ai.google.dev/gemma/docs/core/model_card_4).

Se o teste curto não couber na RTX 3050 Laptop de 6 GB, a alternativa é o `google/gemma-4-E2B-it`, com 2,3B efetivos e 5B no total. O treino continua com QLoRA e a avaliação com decodificação gulosa (`do_sample=False`).

**O ambiente do aluno ainda não está validado para o Gemma 4.** O Gemma 4 exige Transformers 5.5 ou superior, mas as bibliotecas fixadas em `student-local.json` (Transformers 4.57.3) são anteriores a ele. A arquitetura é `Gemma4ForConditionalGeneration`, multimodal, e o treinador carrega com `AutoModelForCausalLM`. Antes de qualquer treino é preciso atualizar as versões fixadas e o lock do Windows, confirmar como carregar o modelo só com texto e rodar o teste curto na GPU.

## Orçamento e explicabilidade

O piloto de 36 questões foi concluído dentro do teto de US$ 10. Novas chamadas exigem orçamento específico. Os limites e a projeção da avaliação principal estão no [protocolo da etapa 2](avaliacao-etapa2.md).

Técnicas planejadas: perturbações controladas de entrada e probing das representações do aluno, para H1 (associação versus intervenção) e H2 (dependência do vocabulário). Os procedimentos são desenvolvidos na validação. Ao alterar uma entrada, preservar a resposta ou recalcular o gabarito.
