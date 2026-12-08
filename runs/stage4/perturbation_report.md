# Perturbações controladas (CausalCoT)

Troca de história: gêmeo oficial do CLadder em outro tipo de história, com o mesmo grafo, os mesmos números e o mesmo gabarito (só o vocabulário muda). Ordem: as frases de dados do enunciado em outra ordem. Reteste: o mesmo enunciado reenviado, que mede a instabilidade da própria API com temperatura 0. Alunos: originais e perturbadas rodadas na mesma execução (vLLM, gulosa); a linha de reexecução compara a avaliação da etapa 3 com essa nova execução das mesmas questões. Um modelo que raciocina sobre o grafo e os números não deveria mudar a resposta. McNemar exato pareado.

| Modelo | Perturbação | n | Acerto original | Acerto perturbado | Δ (p.p.) | p | Resposta mudou | Inválidas |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Professor (DeepSeek-V4-Pro) | order_permutation | 294 | 85.7% | 84.7% | -1.0 | 0.7428 | 12.6% | 0 |
| Professor (DeepSeek-V4-Pro) | retest (mesmo enunciado) | 294 | 85.7% | 85.7% | +0.0 | 1.0000 | 11.6% | 1 |
| Professor (DeepSeek-V4-Pro) | story_swap | 600 | 84.8% | 87.5% | +2.7 | 0.0929 | 13.3% | 0 |
| Professor (DeepSeek-V4-Pro) | story_swap anticommonsense->commonsense | 300 | 86.0% | 86.7% | +0.7 | 0.8804 | 14.7% | 0 |
| Professor (DeepSeek-V4-Pro) | story_swap commonsense->anticommonsense | 300 | 83.7% | 88.3% | +4.7 | 0.0288 | 12.0% | 0 |
| Aluno sem treino | order_permutation | 294 | 64.3% | 65.0% | +0.7 | 0.9111 | 27.9% | 5 |
| Aluno sem treino | reexecução (mesmo enunciado, outra execução) | 696 | 48.9% | 62.1% | +13.2 | 0.0000 | 39.8% | 13 |
| Aluno sem treino | story_swap | 600 | 62.5% | 58.8% | -3.7 | 0.1294 | 33.0% | 9 |
| Aluno sem treino | story_swap anticommonsense->commonsense | 300 | 60.3% | 56.7% | -3.7 | 0.3149 | 33.7% | 6 |
| Aluno sem treino | story_swap commonsense->anticommonsense | 300 | 64.7% | 61.0% | -3.7 | 0.2997 | 32.3% | 3 |
| Aluno (CLadder original) | order_permutation | 294 | 72.4% | 65.0% | -7.5 | 0.0026 | 17.3% | 3 |
| Aluno (CLadder original) | reexecução (mesmo enunciado, outra execução) | 696 | 61.8% | 73.1% | +11.3 | 0.0000 | 27.3% | 3 |
| Aluno (CLadder original) | story_swap | 600 | 73.7% | 71.5% | -2.2 | 0.1654 | 12.5% | 4 |
| Aluno (CLadder original) | story_swap anticommonsense->commonsense | 300 | 74.7% | 71.0% | -3.7 | 0.0895 | 11.7% | 3 |
| Aluno (CLadder original) | story_swap commonsense->anticommonsense | 300 | 72.7% | 72.0% | -0.7 | 0.8746 | 13.3% | 1 |
| Aluno (prof. sem filtro) | order_permutation | 294 | 75.5% | 77.6% | +2.0 | 0.5504 | 24.1% | 5 |
| Aluno (prof. sem filtro) | reexecução (mesmo enunciado, outra execução) | 696 | 60.8% | 77.2% | +16.4 | 0.0000 | 42.4% | 12 |
| Aluno (prof. sem filtro) | story_swap | 600 | 77.8% | 77.0% | -0.8 | 0.7327 | 23.3% | 8 |
| Aluno (prof. sem filtro) | story_swap anticommonsense->commonsense | 300 | 78.3% | 77.0% | -1.3 | 0.7122 | 22.7% | 2 |
| Aluno (prof. sem filtro) | story_swap commonsense->anticommonsense | 300 | 77.3% | 77.0% | -0.3 | 1.0000 | 24.0% | 6 |
