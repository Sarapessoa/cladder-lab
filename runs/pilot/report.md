# Piloto de validação

Estado: concluído. Avaliações concluídas: 144/144.
Custo estimado com usage: US$ 0.552779. Reserva de custo desconhecido: US$ 0.000000. Teto: US$ 10.00.

| Modelo / condição | Concluídas | Corretas | Acurácia | Respostas inválidas |
|---|---:|---:|---:|---:|
| openai/direct | 36 | 28 | 77.8% | 0 |
| openai/causal_cot_original_six_steps | 36 | 31 | 86.1% | 0 |
| deepseek/direct | 36 | 24 | 66.7% | 0 |
| deepseek/causal_cot_original_six_steps | 36 | 29 | 80.6% | 0 |

## Limitações

- Resultados são da validação, não do teste.
- Saídas inválidas/truncadas contam como incorretas entre avaliações concluídas; pendentes são reportadas separadamente.
- SHD e F1 de grafo são condicionados ao alinhamento explícito dos nós; falhas de parsing têm categoria própria.
- SID e a normalização específica de graph edit distance do artigo ainda não estão implementados.
- Custos são estimativas pelos tokens e preços fixados, não a fatura final. DeepSeek usa conservadoramente tarifas de pico.
