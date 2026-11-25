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

*Resultados parciais: DeepSeek-V4-Pro completo (900 itens nas duas condições); GLM-5.3 ainda em execução.*

### Acurácia (%)

| Modelo | Prompt | n | Geral | Degrau 1 | Degrau 2 | Degrau 3 | Senso comum | Sem sentido | Anti-senso comum |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| DeepSeek-V4-Pro | Direta | 900 | 55,33 | 45,67 | 68,00 | 52,33 | 59,67 | 52,67 | 53,67 |
| DeepSeek-V4-Pro | CausalCoT | 900 | **84,44** | 96,67 | 87,00 | 69,67 | 83,67 | 83,67 | 86,00 |
| GLM-5.3 | Direta | | *em execução* | | | | | | |
| GLM-5.3 | CausalCoT | | *em execução* | | | | | | |
| GPT-4 (Jin et al.) | Direta | 10.112 | 62,03 | 63,01 | 62,82 | 60,55 | 62,27 | 63,09 | 60,47 |
| GPT-4 + CausalCoT (Jin et al.) | CausalCoT | 10.112 | 70,40 | 83,35 | 67,47 | 62,05 | 69,25 | 71,58 | 70,12 |

### Grafo e consulta (CausalCoT)

| Modelo | Grafos avaliáveis | Grafos corretos | F1 nós | F1 arestas | SHD médio | SID médio | Distância CLadder | F1 macro consulta |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| DeepSeek-V4-Pro | 759/900 (84,3%) | 754 | 100,00 | 99,93 | 0,007 | 0,00 | 0,09 | 67,13 |
| GLM-5.3 | *em execução* | | | | | | | |
| GPT-4 + CausalCoT (Jin et al., Tab. 3) | — | — | 99,34 | 97,01 | — | — | 1,69 | 50,65 |

Métricas de grafo calculadas só sobre os grafos que o parser conseguiu ler. Os 141 restantes do DeepSeek ficaram em formato não reconhecido (135), sem todas as arestas (4) ou ambíguos (2).

### Matriz grafo × resposta (CausalCoT)

| Modelo | Grafo certo, resposta certa | Grafo certo, resposta errada | Grafo errado, resposta certa | Grafo errado, resposta errada | Grafo não avaliável |
|---|---:|---:|---:|---:|---:|
| DeepSeek-V4-Pro | 640 | 114 | 0 | 5 | 141 (120 certas, 21 erradas) |
| GLM-5.3 | *em execução* | | | | |

### Primeiras observações (DeepSeek-V4-Pro)

- **CausalCoT ajuda muito.** A acurácia sobe de 55,33% (direta) para 84,44% (CausalCoT), um ganho de 29 pontos. No artigo, o GPT-4 ganhou 8,4 pontos.
- **A queda por degrau se repete.** O padrão do artigo aparece: 96,67% no degrau 1, 87,00% no degrau 2 e 69,67% no degrau 3. Contrafactuais continuam sendo o mais difícil.
- **Sem dependência visível de senso comum.** Com CausalCoT, a acurácia é praticamente igual nos três tipos de história (83,67% a 86,00%). Isso não sustenta a hipótese H2 para o DeepSeek nessa condição.
- **O gargalo não é o grafo.** Dos grafos avaliáveis, 754 de 759 estão corretos, e ainda assim 114 desses casos têm resposta errada. É o "gargalo pós-grafo" de Carvalho et al.: o erro aparece depois do passo 1. Não houve nenhum caso de resposta certa com grafo errado entre os grafos avaliáveis.
- **Consultas mais difíceis:** acerto de 40,9% em *collider bias*, 53,6% em ATT (*ett*) e 61,4% em ajuste *backdoor*.
- **Respostas diretas inválidas:** 38 das 900 (4,2%). O DeepSeek começou a explicar ("Let's break this down…") e foi cortado no limite de 32 tokens. Essas respostas contam como erro.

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
