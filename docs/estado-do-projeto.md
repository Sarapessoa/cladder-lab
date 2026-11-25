# Estado do projeto

Atualizado em 25/11/2026.

- **Etapa 1 concluída:** 4.779 questões de treino, 180 de validação e 900 de teste, com grupos história–grafo disjuntos. Estatísticas e hashes publicados. Falta preencher os integrantes e finalizar a apresentação do checkpoint de uma página.
- **Etapa 2 parcial:** piloto concluído com GPT-5.4 e DeepSeek-V4-Pro, com 36 questões e 144 avaliações. A revisão estrutural atual é a v3. A avaliação principal foi adaptada para GLM-5.3 e DeepSeek-V4-Pro, mas não foi executada e não tem orçamento autorizado. O GLM ainda não passou por piloto. Faltam a tabela de acurácia (Checkpoint 2), as análises manuais, a comparação com o artigo e a escolha do professor.
- **Etapa 3 parcial:** dados originais preparados, filtros das três variantes implementados e teste técnico QLoRA concluído. O treino completo foi interrompido após 13/571 atualizações, sem checkpoint. O aluno passou a ser o Gemma 3 4B Instruct, ainda sem teste curto na GPU. Faltam aceitar a licença no Hugging Face e rodar o teste curto, além do gerador de racionais do professor, dos treinos completos e da inferência/avaliação local do aluno.
- **Etapa 4 planejada:** perturbações controladas e probing para H1/H2. Anotações de pelo menos 100 erros, experimentos, artigo e slides ainda pendentes.

## Decisões vigentes

- Modelos grandes: GLM-5.3 e DeepSeek-V4-Pro, configurados em `config/models.json`, como no Checkpoint 1 entregue (`docs/references/checkpoint1.pdf`). O GLM-5.3 roda com thinking em esforço `low`, porque não permite desligá-lo; o DeepSeek roda sem thinking. Essa assimetria será declarada. Aluno: Gemma 3 4B Instruct, configurado em `config/student-local.json`. GPT-5.4 e Qwen (7B e 1.5B) são históricos; o GPT-5.4 permanece somente no piloto.
- Professor: o melhor modelo grande na etapa 2. O DeepSeek-V4-Pro é apenas o candidato provisório para planejamento.
- A especificação anuncia quatro prompts, mas descreve apenas dois. As condições adicionais precisam de esclarecimento com a professora.
- O orçamento de US$ 10 foi exclusivo do piloto. Novas chamadas pagas exigem um teto específico. A projeção do teste é de cerca de US$ 20 (GLM US$ 16,75 e DeepSeek US$ 3,24). O valor do GLM supõe 1.000 tokens de raciocínio oculto por chamada.
- A linha de base deve começar do modelo original; não há checkpoint do treino interrompido para retomar.

Relatórios antigos registram o estado de suas execuções. Para instalação, consultar [primeiros passos](primeiros-passos.md); para regras de alteração, [CONTRIBUTING.md](../CONTRIBUTING.md).
