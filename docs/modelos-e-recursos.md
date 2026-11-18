# Modelos e recursos

Configurações dos modelos grandes: [experiment-plan.json](../config/experiment-plan.json). Configuração efetiva do aluno: [student-local.json](../config/student-local.json). Versões e documentação registradas em 03/11/2026.

## Modelos grandes

**GPT-5.4:** snapshot `gpt-5.4-2026-03-05`, Responses API, `temperature=0` e `reasoning.effort="none"`. O CausalCoT é solicitado na saída textual. [Modelo](https://developers.openai.com/api/docs/models/gpt-5.4) · [Compatibilidade](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-5.4).

**DeepSeek-V4-Pro:** alias `deepseek-v4-pro`, versão documentada `DeepSeek-V4-Pro-0813`, Chat Completions, `temperature=0`, `thinking={"type":"disabled"}` e `reasoning_effort="none"`. Como o alias pode mudar, registrar modelo retornado, fingerprint e data. O cartão informa 1,6 trilhão de parâmetros totais e 49 bilhões ativados; o critério de porte considera o total. [API](https://api-docs.deepseek.com/api/create-chat-completion/) · [Modelo](https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro).

Escolher o professor após a avaliação completa da etapa 2. Preservar parâmetros, respostas brutas, tokens e custos; temperatura zero não garante determinismo absoluto dos serviços.

## Aluno

**Decisão vigente, 18/11/2026: Gemma 2 9B.** O usuário confirmou a versão e o tamanho do aluno. A variante Base ou Instruct e a revisão exata do checkpoint permanecem pendentes. Antes da migração, reconciliar a escolha com o limite de parâmetros (até 8B no protocolo local; até 9B na conversa da turma) e verificar a viabilidade na GPU disponível. Gemma 3 4B PT foi apenas uma alternativa discutida e não foi escolhido.

**Configuração anterior, ainda presente em `config/student-local.json`: Qwen2.5-1.5B-Instruct**, revisão `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`, com 1.543.714.304 parâmetros. Preservada como registro do experimento anterior; a configuração Gemma ainda precisa ser preparada e validada. [Modelo anterior](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct).

Treino por QLoRA; avaliação prevista com decodificação gulosa (`do_sample=False`). O ambiente foi validado em RTX 3050 Laptop de 6 GB. Outra GPU deve passar pelo teste curto descrito no [guia de instalação](primeiros-passos.md).

## Orçamento e explicabilidade

O piloto de 36 questões foi concluído dentro do teto de US$ 10. Novas chamadas exigem orçamento específico. Limites, tarifas registradas e projeção da avaliação principal estão no [protocolo da etapa 2](avaliacao-etapa2.md).

Técnicas planejadas: perturbações controladas de entrada e probing das representações do aluno, para H1 (associação versus intervenção) e H2 (dependência do vocabulário). Desenvolver os procedimentos na validação; ao alterar uma entrada, preservar a resposta ou recalcular o gabarito.
