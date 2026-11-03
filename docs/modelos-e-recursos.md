# Modelos e recursos para o checkpoint

O usuário confirmou disponibilidade de APIs pagas e GPU para treinar o aluno e autorizou até US$ 10 no piloto. O orçamento das demais etapas e o modelo/VRAM da GPU ainda não foram informados. A seleção abaixo é o plano experimental, não um resultado de execução. Configuração correspondente: [experiment-plan.json](../config/experiment-plan.json). Documentação consultada em 03/11/2026.

## Candidatos a professor

**GPT-5.4**, snapshot `gpt-5.4-2026-03-05`, via Responses API. Usar `temperature=0` e `reasoning.effort="none"`: a documentação admite temperatura configurável nesse modo. O CausalCoT será solicitado na saída textual pelos seis passos do artigo, em ambas as condições mantendo fixos os parâmetros do modelo. Fontes: [modelo](https://developers.openai.com/api/docs/models/gpt-5.4) e [compatibilidade de parâmetros](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-5.4).

**DeepSeek-V4-Pro**, identificador `deepseek-v4-pro`, via Chat Completions API do DeepSeek. Usar `temperature=0`, `thinking={"type":"disabled"}` e `reasoning_effort="none"`. A documentação informa que temperatura não tem efeito no modo thinking, portanto desativá-lo é parte do protocolo. A versão declarada pelo provedor na consulta é DeepSeek-V4-Pro-0813; o identificador de API é um alias, não um snapshot fixável. Registrar o modelo retornado, `system_fingerprint` e data de execução. Fontes: [API](https://api-docs.deepseek.com/api/create-chat-completion/) e [modelos e preços](https://api-docs.deepseek.com/quick_start/pricing/).

O cartão oficial do DeepSeek-V4-Pro informa 1,6 trilhão de parâmetros totais, 49 bilhões ativados por token. O critério de porte usa parâmetros totais, distinguindo explicitamente os dois números em arquitetura MoE. Fonte: [cartão oficial](https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro).

A escolha privilegia dois provedores e compatibilidade com o protocolo de temperatura zero. Não representa uma seleção dos modelos mais novos nem uma previsão de vencedor. O professor definitivo será escolhido após a avaliação da etapa 2. As explicações textuais emitidas pelo CausalCoT serão objetos de avaliação, não evidência automática de acesso ao processo interno do modelo. Temperatura zero também não implica determinismo absoluto de serviços remotos.

Antes da execução, verificar acesso efetivo nas contas e registrar modelo solicitado, modelo retornado, versão da API, configuração, data, uso de tokens e respostas brutas. Não substituir modelo ou remover temperatura após um erro sem registrar a mudança de protocolo.

## Aluno

**Qwen/Qwen2.5-7B-Instruct**, revisão `a09a35458c702b33eeacc393d103063234e8bc28`. O cartão oficial informa 7,61 bilhões de parâmetros, abaixo do limite de 8B, arquitetura Transformer e licença Apache 2.0. O acesso aos pesos e às representações permite fine-tuning e probing. Fonte: [cartão do modelo](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct).

Planejar fine-tuning supervisionado com QLoRA. Batch, comprimento máximo, precisão e memória deverão ser definidos a partir da GPU e de um piloto. Não há garantia de caber em uma GPU cujo modelo e VRAM ainda são desconhecidos. Na avaliação local, usar decodificação gulosa (`do_sample=False`) e registrar a configuração efetiva, em vez de presumir que `temperature=0` seja um valor válido de amostragem em qualquer biblioteca.

As cinco variantes previstas pela especificação são: aluno sem treino, aluno com explicações CLadder, e três variantes de racionais do professor (sem filtro, resposta correta, resposta e grafo corretos). O conjunto de treino possui 4.779 itens; 4.568 têm explicação original presente. Esse desnível deverá ser relatado e controlado ao comparar as variantes.

## Custos e próxima etapa

As duas condições enumeradas e os dois modelos produzem 3.600 avaliações no teste: `900 × 2 × 2`. Se o CausalCoT original usar uma chamada para os passos e uma segunda para a resposta final, serão 5.400 chamadas, antes de pilotos, retentativas e geração de treino. A geração para destilação acrescenta até 4.779 exemplos do professor, com número de chamadas dependente do mesmo protocolo.

O piloto usa 36 questões da validação nos dois modelos, com teto conjunto de US$ 10. Limites: 4.096 tokens para os seis passos e 32 para resposta direta/final. A contabilização inclui o histórico reenviado na segunda chamada. O DeepSeek tem preços de pico e fora de pico; o controle usa as tarifas de pico para não subestimar o consumo. A estimativa pode superar a fatura fora de pico. Preços fixados em [pilot.json](../config/pilot.json), com fontes oficiais. O piloto não autoriza executar toda a avaliação ou gerar dados de treino sem orçamento para essas etapas.

## Explicabilidade

Propor perturbações controladas de entrada e probing das representações do aluno. H1 investigará confusão entre associação e intervenção; H2, dependência do vocabulário de senso comum. Projetar perturbações que preservem a resposta ou recalcular o gabarito quando alterarem valores ou relações. Configurações e escolhas analíticas devem ser desenvolvidas na validação antes da análise final do teste.
