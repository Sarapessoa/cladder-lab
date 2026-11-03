# Piloto: reanálise de formatação dos grafos

Versão `node_format_v2`. As respostas, prompts e chamadas do piloto não foram alterados.
Esta reanálise separa palavras em camelCase e snake_case, tanto na saída como nos nomes de referência. Não infere sinônimos nem rótulos ausentes.
Novas chamadas na reanálise: 0. Casos com pontuação/status de grafo alterado: 22. Grafos ainda pendentes de revisão: 18.
O piloto original concluiu 144 avaliações em 216 chamadas, com custo estimado de US$ 0.552779 e teto de US$ 10.00.
A estimativa DeepSeek usa tarifas de pico; a cobrança efetiva fora de pico pode ser menor.

| Modelo / condição | Corretas | Total | Acurácia | Grafos interpretáveis |
|---|---:|---:|---:|---:|
| openai/direct | 28 | 36 | 77.8% | não solicitado |
| openai/causal_cot_original_six_steps | 31 | 36 | 86.1% | 25 |
| deepseek/direct | 24 | 36 | 66.7% | não solicitado |
| deepseek/causal_cot_original_six_steps | 29 | 36 | 80.6% | 29 |

## Custos estimados por provedor

| Provedor | Chamadas | US$ |
|---|---:|---:|
| openai | 108 | 0.423041 |
| deepseek | 108 | 0.129738 |

## Limites

- Amostra de validação, 36 questões por modelo/condição. Não é a avaliação dos 900 itens de teste.
- A regra de formatação foi desenvolvida com a validação; deve ser congelada antes da avaliação final.
- O relatório original permanece em `../report.json`; alterações por item estão em `graph_changes.csv`.
- Grafos não interpretáveis têm categoria própria, sem SHD inventado. SID e GED normalizado do artigo continuam pendentes.
- Temperatura zero não garante repetibilidade absoluta dos provedores. O alias DeepSeek pode mudar entre datas.
