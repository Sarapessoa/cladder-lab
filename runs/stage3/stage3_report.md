# Etapa 3 — Avaliação da Destilação e Linhas de Base

## Acurácia (%)

| Variante | Prompt | n | Geral | Deg. 1 | Deg. 2 | Deg. 3 | Senso comum | Sem sentido | Anti-senso comum | Inválidas |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Aluno sem treino | Direta | 900 | 49.44 | 46.00 | 51.67 | 50.67 | 48.00 | 50.67 | 49.67 | 18 |
| Aluno sem treino | CausalCoT | 900 | 50.22 | 53.33 | 54.67 | 42.67 | 48.67 | 55.33 | 46.67 | 54 |
| Aluno (CLadder original) | Direta | 900 | 50.22 | 50.33 | 51.67 | 48.67 | 55.33 | 43.67 | 51.67 | 15 |
| Aluno (CLadder original) | CausalCoT | 900 | 57.44 | 51.67 | 63.67 | 57.00 | 64.33 | 42.33 | 65.67 | 85 |
| Aluno (prof. sem filtro) | Direta | 900 | 48.89 | 53.33 | 46.00 | 47.33 | 52.67 | 45.67 | 48.33 | 4 |
| Aluno (prof. sem filtro) | CausalCoT | 900 | 58.44 | 64.67 | 62.67 | 48.00 | 62.00 | 51.00 | 62.33 | 99 |
| Aluno (prof. resp. certa) | Direta | 900 | 47.67 | 46.00 | 48.00 | 49.00 | 45.33 | 49.33 | 48.33 | 2 |
| Aluno (prof. resp. certa) | CausalCoT | 900 | 52.56 | 53.00 | 60.33 | 44.33 | 52.00 | 50.00 | 55.67 | 143 |
| Aluno (prof. resp.+grafo) | Direta | 900 | 52.44 | 46.67 | 55.67 | 55.00 | 56.33 | 50.00 | 51.00 | 4 |
| Aluno (prof. resp.+grafo) | CausalCoT | 900 | 54.44 | 53.67 | 60.33 | 49.33 | 60.33 | 44.00 | 59.00 | 142 |

## CausalCoT: Estrutura, Atalho (G×A) e Transferência

| Variante | Grafos certos | SHD | SID | F1 arestas | F1 consulta | G✓R✓ | G✓R✗ | G✗R✓ (atalho) | Gap SC−Anti (p.p.) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Aluno sem treino | 61/900 | 1.65 | 0.76 | 68.13 | 12.08 | 33 | 28 | 83 | 2.00 |
| Aluno (CLadder original) | 522/900 | 0.17 | 0.08 | 97.62 | 48.72 | 350 | 172 | 36 | -1.33 |
| Aluno (prof. sem filtro) | 417/900 | 0.21 | 0.07 | 95.69 | 40.05 | 283 | 134 | 47 | -0.33 |
| Aluno (prof. resp. certa) | 406/900 | 0.14 | 0.01 | 97.55 | 37.80 | 258 | 148 | 17 | -3.67 |
| Aluno (prof. resp.+grafo) | 451/900 | 0.10 | 0.03 | 98.03 | 45.59 | 297 | 154 | 14 | 1.33 |

## Testes Exatos de McNemar (CausalCoT)

| Comparação (A vs B) | Δ Geral (p.p.) | p Geral | Δ Anti-senso (p.p.) | p Anti-senso | Δ Sem sentido (p.p.) | p Sem sentido |
|---|---:|---:|---:|---:|---:|---:|
| base_vs_original | +7.22 | 0.0032 | +19.00 | 0.0000 | -13.00 | 0.0032 |
| base_vs_unfiltered | +8.22 | 0.0003 | +15.67 | 0.0001 | -4.33 | 0.3122 |
| base_vs_answer_correct | +2.33 | 0.3030 | +9.00 | 0.0238 | -5.33 | 0.1881 |
| base_vs_answer_and_graph_correct | +4.22 | 0.0689 | +12.33 | 0.0013 | -11.33 | 0.0045 |
| original_vs_unfiltered | +1.00 | 0.6796 | -3.33 | 0.4264 | +8.67 | 0.0232 |
| original_vs_answer_correct | -4.89 | 0.0402 | -10.00 | 0.0147 | +7.67 | 0.0826 |
| original_vs_answer_and_graph_correct | -3.00 | 0.1885 | -6.67 | 0.0876 | +1.67 | 0.7269 |
| unfiltered_vs_answer_correct | -5.89 | 0.0081 | -6.67 | 0.0721 | -1.00 | 0.8682 |
| unfiltered_vs_answer_and_graph_correct | -4.00 | 0.0762 | -3.33 | 0.4153 | -7.00 | 0.0825 |
| answer_correct_vs_answer_and_graph_correct | +1.89 | 0.4482 | +3.33 | 0.4595 | -6.00 | 0.1621 |
