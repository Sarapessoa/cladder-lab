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
| Aluno (prof. sem filtro), n=500 | Direta | 900 | 50.78 | 46.00 | 53.67 | 52.67 | 48.67 | 52.00 | 51.67 | 8 |
| Aluno (prof. sem filtro), n=500 | CausalCoT | 900 | 48.78 | 45.00 | 54.00 | 47.33 | 50.33 | 44.00 | 52.00 | 129 |
| Aluno (prof. sem filtro), n=1500 | Direta | 900 | 28.11 | 24.00 | 31.33 | 29.00 | 29.67 | 25.33 | 29.33 | 381 |
| Aluno (prof. sem filtro), n=1500 | CausalCoT | 900 | 47.89 | 51.00 | 54.67 | 38.00 | 47.33 | 42.33 | 54.00 | 144 |
| Aluno (prof. sem filtro), n=2500 | Direta | 900 | 48.11 | 52.33 | 47.00 | 45.00 | 52.00 | 45.67 | 46.67 | 2 |
| Aluno (prof. sem filtro), n=2500 | CausalCoT | 900 | 52.89 | 60.33 | 52.33 | 46.00 | 53.33 | 52.67 | 52.67 | 146 |
| Professor (DeepSeek-V4-Pro) | Direta | 900 | 55.33 | 45.67 | 68.00 | 52.33 | 59.67 | 52.67 | 53.67 | 38 |
| Professor (DeepSeek-V4-Pro) | CausalCoT | 900 | 84.44 | 96.67 | 87.00 | 69.67 | 83.67 | 83.67 | 86.00 | 0 |

## CausalCoT: Estrutura, Atalho (G×A) e Transferência

| Variante | Grafos certos | SHD | SID | F1 arestas | F1 consulta | G✓R✓ | G✓R✗ | G✗R✓ (atalho) | G✗R✗ | Sem grafo R✓/R✗ | Gap SC−Anti (p.p.) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Aluno sem treino | 61/900 | 1.65 | 0.76 | 68.13 | 12.08 | 33 | 28 | 83 | 80 | 336/340 | 2.00 |
| Aluno (CLadder original) | 522/900 | 0.17 | 0.08 | 97.62 | 48.72 | 350 | 172 | 36 | 26 | 131/185 | -1.33 |
| Aluno (prof. sem filtro) | 417/900 | 0.21 | 0.07 | 95.69 | 40.05 | 283 | 134 | 47 | 14 | 196/226 | -0.33 |
| Aluno (prof. resp. certa) | 406/900 | 0.14 | 0.01 | 97.55 | 37.80 | 258 | 148 | 17 | 9 | 198/270 | -3.67 |
| Aluno (prof. resp.+grafo) | 451/900 | 0.10 | 0.03 | 98.03 | 45.59 | 297 | 154 | 14 | 15 | 179/241 | 1.33 |
| Aluno (prof. sem filtro), n=500 | 321/900 | 0.33 | 0.21 | 93.81 | 27.82 | 199 | 122 | 42 | 32 | 198/307 | -1.67 |
| Aluno (prof. sem filtro), n=1500 | 397/900 | 0.09 | 0.03 | 98.82 | 33.70 | 257 | 140 | 15 | 10 | 159/319 | -6.67 |
| Aluno (prof. sem filtro), n=2500 | 378/900 | 0.13 | 0.02 | 98.13 | 39.69 | 247 | 131 | 19 | 15 | 210/278 | 0.67 |
| Professor (DeepSeek-V4-Pro) | 754/900 | 0.01 | 0.00 | 99.93 | 67.13 | 640 | 114 | 0 | 5 | 120/21 | -2.33 |

## CausalCoT: Curva de Tamanho do Treino

Subconjuntos aninhados e estratificados por degrau × tipo de história; demais hiperparâmetros fixos (1 época, acumulação 16), logo menos questões também significam menos atualizações.

| Variante | Questões de treino | Geral | Inválidas | Cortadas no limite | Acerto nas válidas | Grafos certos | Horas de treino |
|---|---:|---:|---:|---:|---:|---:|---:|
| Aluno sem treino | 0 | 50.22 | 54 | 54 | 53.43 | 61/900 | — |
| Aluno (prof. sem filtro) | 500 | 48.78 | 129 | 129 | 56.94 | 321/900 | 0.16 |
| Aluno (prof. sem filtro) | 1500 | 47.89 | 144 | 144 | 57.01 | 397/900 | 0.49 |
| Aluno (prof. sem filtro) | 2500 | 52.89 | 146 | 146 | 63.13 | 378/900 | 0.95 |
| Aluno (prof. sem filtro) | 4774 | 58.44 | 99 | 99 | 65.67 | 417/900 | 1.89 |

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
| base_vs_unfiltered-n500 | -1.44 | 0.5398 | +5.33 | 0.1881 | -11.33 | 0.0036 |
| unfiltered-n500_vs_unfiltered | +9.67 | 0.0000 | +10.33 | 0.0070 | +7.00 | 0.0987 |
| base_vs_unfiltered-n1500 | -2.33 | 0.3081 | +7.33 | 0.0630 | -13.00 | 0.0008 |
| unfiltered-n1500_vs_unfiltered | +10.56 | 0.0000 | +8.33 | 0.0223 | +8.67 | 0.0279 |
| base_vs_unfiltered-n2500 | +2.67 | 0.2489 | +6.00 | 0.1476 | -2.67 | 0.5598 |
| unfiltered-n2500_vs_unfiltered | +5.56 | 0.0093 | +9.67 | 0.0093 | -1.67 | 0.7069 |
