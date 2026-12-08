# Modelos e recursos

Estes são os modelos do Checkpoint 1 entregue ([checkpoint1.pdf](references/checkpoint1.pdf)), registrados no repositório em 25/11/2026. Os modelos grandes da avaliação do teste estão em [models.json](../config/models.json) e o aluno em [student-local.json](../config/student-local.json). O snapshot [experiment-plan.json](../config/experiment-plan.json) registra os modelos do piloto de validação (GPT-5.4 e DeepSeek-V4-Pro) e não é alterado.

## Modelos grandes

**GLM-5.3 (Z.ai):** modelo `glm-5.3`, Chat Completions em `https://api.z.ai/api/paas/v4/chat/completions`, `temperature=0`, `do_sample=false`, `thinking={"type":"enabled"}` e `reasoning_effort="low"`. Os pesos são abertos. Pelo card da NVIDIA, o modelo tem 753B parâmetros no total e cerca de 40B ativos. Tarifas: US$ 1,40 por milhão de tokens de entrada, US$ 0,26 de entrada em cache e US$ 4,40 de saída. [Modelo](https://docs.z.ai/guides/llm/glm-5.3) · [API](https://docs.z.ai/api-reference/llm/chat-completion) · [Thinking](https://docs.z.ai/guides/capabilities/thinking) · [Preços](https://docs.z.ai/guides/overview/pricing) · [Pesos](https://huggingface.co/zai-org/GLM-5.3).

**O GLM-5.3 sempre raciocina.** A API recusa `thinking: disabled`. `low` é o menor esforço aceito; as outras opções são `high` e `max`, e o padrão é `max`. Como o DeepSeek roda sem thinking, a comparação é assimétrica, e isso deve ser declarado no artigo. A Z.ai não informa se `max_tokens` inclui o raciocínio, nem como ele é cobrado. Por isso o GLM tem limites de saída maiores e a projeção de custo presume 1.000 tokens de raciocínio por chamada. Detalhes no [protocolo da etapa 2](avaliacao-etapa2.md).

O GLM ainda não rodou em nenhum piloto. Antes do teste, uma execução curta na validação deve medir o raciocínio oculto e confirmar três pontos: o identificador retornado (`glm-5.3`), o comportamento quando o limite é atingido durante o raciocínio e a leitura dos grafos pelo parser v3.

**DeepSeek-V4-Pro:** alias `deepseek-v4-pro`, versão documentada `DeepSeek-V4-Pro-0813`, Chat Completions, `temperature=0`, `thinking={"type":"disabled"}` e `reasoning_effort="none"`. Como o alias pode mudar, o executor registra o modelo retornado, o fingerprint e a data de cada chamada. O cartão informa 1,6 trilhão de parâmetros no total e 49 bilhões ativos; o critério de porte considera o total. [API](https://api-docs.deepseek.com/api/create-chat-completion/) · [Modelo](https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro).

Os dois modelos registram parâmetros, respostas brutas, tokens e custos. Temperatura zero não garante determinismo absoluto dos serviços.

## Professor

O professor será o modelo grande com melhor resultado na etapa 2: a maior acurácia com CausalCoT nos 900 itens de teste. Em caso de empate técnico, vence quem tiver mais grafos corretos (SHD = 0). Só para planejamento, o candidato provisório é o DeepSeek-V4-Pro, o único com resultado de piloto: 29/36 respostas e 35/36 grafos corretos com CausalCoT.

## Aluno

**Gemma 3 4B Instruct:** `google/gemma-3-4b-it`, revisão `093f9f388b31de276ce2de164bdc2081324b9767`, com 4.300.079.472 parâmetros, incluindo o codificador de imagem. Fica dentro do limite de até 8B e substitui o Qwen2.5-1.5B-Instruct. O treino usa QLoRA e a avaliação, decodificação gulosa (`do_sample=False`). [Modelo](https://huggingface.co/google/gemma-3-4b-it).

O modelo é restrito: é preciso aceitar a licença no Hugging Face e fazer login em cada máquina que for baixá-lo. As bibliotecas fixadas (Transformers 4.57.3) suportam o Gemma 3, cuja arquitetura é `Gemma3ForConditionalGeneration` (texto e imagem).

**Máquinas:**

- **RTX 3050 Laptop (6 GB):** não comporta o treino do Gemma 3 4B. O teste curto exigiu 9,9 GB, e na placa de 6 GB o treino usa a RAM compartilhada e levaria dias.
- **RunPod, RTX 4090 (24 GB), alugada por hora:** treino QLoRA em NF4 e avaliações do aluno, usados em 29/11/2026. O treino completo leva 48 min. As duas avaliações levam 45 min com `student_baseline --backend vllm`, com vLLM 0.11.0 num ambiente separado e `transformers` 4.57.3. O adaptador é incorporado aos pesos BF16 antes da inferência. Detalhes e resultados em [estado do projeto](estado-do-projeto.md).
- **MacBook Pro M4 Pro (24 GB de memória unificada):** inferência em bf16 pela GPU do Mac (MPS), sem quantização. Serve para testar prompts e para as avaliações que não envolvem treino. Como o motor e a precisão diferem da GPU NVIDIA, cada resultado deve registrar em que máquina rodou, e comparações entre variantes do aluno devem usar a mesma máquina.

**Teste de carregamento no Mac (26/11/2026):** revisão `093f9f38…` baixada para `.cache/huggingface` (8,6 GB, SHA-256 dos pesos conferido). `AutoModelForCausalLM` carrega o modelo como `Gemma3ForConditionalGeneration` com 4.300.079.472 parâmetros, em bf16 no MPS, em cerca de 15 s. Com o prompt direto, decodificação gulosa e três questões do piloto, o modelo respondeu "Yes"/"No" no formato pedido, em cerca de 1 s por questão após a primeira. Ambiente: Python 3.11, `torch` 2.9.1, `transformers` 4.57.3, `accelerate` 1.12.0. No modo offline (`HF_HUB_OFFLINE=1`), o tokenizador do `transformers` 4.57.3 falha ao tentar consultar o Hub; usar `local_files_only=True` sem essa variável.

## Orçamento e explicabilidade

O piloto de 36 questões foi concluído dentro do teto de US$ 10. Novas chamadas exigem orçamento específico. Os limites e a projeção da avaliação principal estão no [protocolo da etapa 2](avaliacao-etapa2.md).

Técnicas planejadas: perturbações controladas de entrada, alterando nomes de variáveis e a ordem das informações, e probing das representações do aluno, para verificar se o degrau causal e os papéis das variáveis são identificáveis. As hipóteses são H1 (associação versus intervenção) e H2 (dependência do vocabulário). Os procedimentos são desenvolvidos na validação. Ao alterar uma entrada, preservar a resposta ou recalcular o gabarito.
