# Perturbações controladas (CausalCoT)

Troca de história: gêmeo oficial do CLadder em outro tipo de história, com o mesmo grafo, os mesmos números e o mesmo gabarito (só o vocabulário muda). Ordem: as frases de dados do enunciado em outra ordem. Reteste: o mesmo enunciado reenviado, que mede a instabilidade da própria API com temperatura 0. Um modelo que raciocina sobre o grafo e os números não deveria mudar a resposta. McNemar exato pareado.

| Modelo | Perturbação | n | Acerto original | Acerto perturbado | Δ (p.p.) | p | Resposta mudou | Inválidas |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Professor (DeepSeek-V4-Pro) | order_permutation | 294 | 85.7% | 84.7% | -1.0 | 0.7428 | 12.6% | 0 |
| Professor (DeepSeek-V4-Pro) | retest (mesmo enunciado) | 294 | 85.7% | 85.7% | +0.0 | 1.0000 | 11.6% | 1 |
| Professor (DeepSeek-V4-Pro) | story_swap | 600 | 84.8% | 87.5% | +2.7 | 0.0929 | 13.3% | 0 |
| Professor (DeepSeek-V4-Pro) | story_swap anticommonsense->commonsense | 300 | 86.0% | 86.7% | +0.7 | 0.8804 | 14.7% | 0 |
| Professor (DeepSeek-V4-Pro) | story_swap commonsense->anticommonsense | 300 | 83.7% | 88.3% | +4.7 | 0.0288 | 12.0% | 0 |
