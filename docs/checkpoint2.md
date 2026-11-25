# Checkpoint 2 — Reprodução em LLMs grandes

**Disciplina:** Tópicos Avançados em PLN, 2026.2. **Data:** 25/11/2026.
**Estado:** avaliação em execução; esta seção de resultados será preenchida ao final.

## Objetivo

Reproduzir o experimento do CLadder em dois LLMs grandes, com acurácia geral e por degrau, e comparar com os números de Jin et al. (2023). Seguindo Carvalho et al., também avaliamos o grafo causal gerado no passo 1 do CausalCoT e o cruzamos com a resposta final (matriz grafo × resposta).

## Configuração

| | GLM-5.3 | DeepSeek-V4-Pro |
|---|---|---|
| Acesso | API Z.ai (`glm-5.3`) | API DeepSeek (`deepseek-v4-pro`) |
| Porte | 753B totais, ~40B ativos | 1,6T totais, 49B ativos |
| Temperatura | 0 (`do_sample=false`) | 0 |
| Raciocínio interno | ligado, `reasoning_effort=low` (não pode ser desligado) | desligado |
| Limite de saída (direta / CausalCoT / final) | 4.096 / 8.192 / 4.096 | 32 / 4.096 / 32 |

- **Dados:** os 900 itens de teste do Checkpoint 1, com 300 por degrau e 100 por combinação de degrau e tipo de história (senso comum, anti-senso comum e sem sentido). Os grupos história–grafo são disjuntos do treino.
- **Prompts:** pergunta direta e CausalCoT original de seis passos (Apêndice B.1 do CLadder). No CausalCoT, uma segunda chamada pede só "Yes" ou "No".
- **Pontuação:** uma resposta só é válida se for exatamente "Yes" ou "No". Respostas fora desse formato, cortadas ou recusadas contam como erro, com a mesma regra para os dois modelos.
- **Grafo:** é considerado correto quando há igualdade de nós e de arestas dirigidas e o resultado é um DAG (SHD = 0). O parser e os aliases foram congelados na validação.

## Resultados

*Em execução. As tabelas de acurácia geral, por degrau e por tipo de história, as métricas de grafo e consulta e a matriz grafo × resposta serão inseridas aqui, junto com a comparação com o GPT-4 do artigo (62,03% sem CausalCoT; 70,40% com CausalCoT, caindo de 83,35% no degrau 1 para 62,05% no degrau 3).*

## Diferenças em relação ao artigo CLadder

- **Subconjunto:** usamos 900 itens deduplicados e balanceados, e o artigo usa as 10.112 questões. As distribuições de tipo de consulta e de grafo diferem.
- **Modelos:** o artigo avaliou o GPT-4, e nós avaliamos GLM-5.3 e DeepSeek-V4-Pro, modelos de 2026.
- **Raciocínio interno assimétrico:** o GLM-5.3 raciocina internamente antes de responder, inclusive na pergunta direta. O DeepSeek e o GPT-4 do artigo não fazem isso.

## Reprodutibilidade

- **Registros:** todas as requisições e respostas brutas ficam em JSONL, com tokens, custo estimado, modelo retornado e horários. O plano congela, por SHA-256, código, prompts, configuração, aliases e entradas.
- **Teto de custo:** antes de cada chamada, o executor reserva o custo máximo possível; um teto compartilhado entre os provedores interrompe a execução antes de excedê-lo. Não há retentativas automáticas.
- **Raciocínio oculto do GLM-5.3:** no GLM-5.3, o `max_tokens` não limita de forma confiável o raciocínio oculto. Na primeira execução, uma pergunta direta com limite de 4.096 tokens retornou 4.982 tokens de saída, e o executor parou ao detectar custo acima da reserva. O controle de custo passou a usar uma folga de 16.384 tokens de saída na reserva desse modelo. As requisições não mudaram. A execução foi reiniciada com um plano novo, e a tentativa interrompida (756 avaliações, US$ 1,67) foi preservada como registro.
- **Tokens de template:** em algumas respostas, o GLM-5.3 deixou vazar tokens do template de chat (por exemplo, `<|assistant|>`). Esses tokens são removidos do texto avaliado, e a resposta bruta é mantida. A regra foi definida no piloto de validação, antes do teste.
- **Piloto de validação do GLM-5.3:** 36 questões, US$ 0,31. Serviu para verificar o protocolo; não ajustou prompts nem parser.
- **Determinismo:** temperatura zero não garante determinismo absoluto dos serviços.
