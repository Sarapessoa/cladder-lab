# Estado do projeto

Atualizado em 25/11/2026.

- **Etapa 1 concluída:** 4.779 questões de treino, 180 de validação e 900 de teste, com grupos história–grafo disjuntos. Estatísticas e hashes publicados. Falta preencher os integrantes e finalizar a apresentação do checkpoint de uma página.
- **Etapa 2 concluída (avaliação automática):** avaliação dos 900 itens de teste em 25/11/2026 (`runs/test-v2`, 3.600 avaliações, US$ 10,58). Com CausalCoT: GLM-5.3 85,6% e DeepSeek-V4-Pro 84,4%, sem diferença significativa (McNemar, p = 0,47). Resultados, comparação com o artigo e escolha do professor em [checkpoint2.md](checkpoint2.md), [checkpoint2.pdf](checkpoint2.pdf) e [slides](checkpoint2-slides.pdf). Faltam as análises manuais (amostra de 100 erros e passos intermediários). O piloto de validação usou GPT-5.4 e DeepSeek-V4-Pro (36 questões); o GLM-5.3 teve piloto próprio (`runs/glm-pilot`, US$ 0,31). A tentativa interrompida (`runs/test`, US$ 1,67) foi preservada.
- **Etapa 3 parcial:** dados originais preparados, filtros das três variantes implementados e teste técnico QLoRA concluído. O treino completo foi interrompido após 13/571 atualizações, sem checkpoint. O aluno passou a ser o Gemma 3 4B Instruct, ainda sem teste curto na GPU. Faltam aceitar a licença no Hugging Face e rodar o teste curto, além do gerador de racionais do professor, dos treinos completos e da inferência/avaliação local do aluno.
- **Etapa 4 planejada:** perturbações controladas e probing para H1/H2. Anotações de pelo menos 100 erros, experimentos, artigo e slides ainda pendentes.

## Decisões vigentes

- Modelos grandes: GLM-5.3 e DeepSeek-V4-Pro, configurados em `config/models.json`, como no Checkpoint 1 entregue (`docs/references/checkpoint1.pdf`). O GLM-5.3 roda com thinking em esforço `low`, porque não permite desligá-lo; o DeepSeek roda sem thinking. Essa assimetria será declarada. Aluno: Gemma 3 4B Instruct, configurado em `config/student-local.json`. GPT-5.4 e Qwen (7B e 1.5B) são históricos; o GPT-5.4 permanece somente no piloto.
- **Professor: DeepSeek-V4-Pro.** Empate técnico com o GLM-5.3 no CausalCoT (p = 0,47), desfeito pelo critério prévio de mais grafos corretos (754 contra 603). `config/models.json` não foi alterado, porque está congelado no plano da avaliação.
- A especificação anuncia quatro prompts, mas descreve apenas dois. As condições adicionais precisam de esclarecimento com a professora.
- Gasto com APIs até 25/11/2026: piloto original US$ 0,55; piloto do GLM-5.3 US$ 0,31; tentativa interrompida US$ 1,67; avaliação do teste US$ 10,58. Novas chamadas pagas, como a geração de racionais do professor, exigem um teto específico.
- A linha de base deve começar do modelo original; não há checkpoint do treino interrompido para retomar.
- Orientação da professora (25/11/2026): rodar a menor versão do aluno, com o mesmo prompt, como referência de modelo fraco. Detalhes em [proximas-fases.md](proximas-fases.md).

Relatórios antigos registram o estado de suas execuções. Para instalação, consultar [primeiros passos](primeiros-passos.md); para regras de alteração, [CONTRIBUTING.md](../CONTRIBUTING.md).
