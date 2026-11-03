# Estado do projeto

Atualizado em 03/11/2026.

- **Etapa 1 concluída:** 4.779 questões de treino, 180 de validação e 900 de teste, com grupos história–grafo disjuntos. Estatísticas e hashes publicados. Falta preencher os integrantes e finalizar a apresentação do checkpoint de uma página.
- **Etapa 2 parcial:** piloto concluído em dois modelos, com 36 questões e 144 avaliações. A revisão estrutural atual é a v3. A avaliação principal está preparada, mas não foi executada e não tem orçamento autorizado. Faltam análises manuais, comparação com o artigo e escolha do professor.
- **Etapa 3 parcial:** dados originais preparados, filtros das três variantes implementados e teste técnico QLoRA concluído. O treino completo foi interrompido após 13/571 atualizações, sem checkpoint. Faltam o gerador de racionais do professor, os treinos completos e a inferência/avaliação local do aluno.
- **Etapa 4 planejada:** perturbações controladas e probing para H1/H2. Anotações de pelo menos 100 erros, experimentos, artigo e slides ainda pendentes.

## Decisões vigentes

- Modelos grandes: GPT-5.4 e DeepSeek-V4-Pro. Aluno: Qwen2.5-1.5B-Instruct, configurado em `config/student-local.json`. O candidato de 7B em arquivos anteriores é histórico.
- A especificação anuncia quatro prompts, mas descreve apenas dois. As condições adicionais precisam de esclarecimento com a professora.
- O orçamento de US$ 10 foi exclusivo do piloto. Novas chamadas pagas exigem um teto específico.
- A linha de base deve começar do modelo original; não há checkpoint do treino interrompido para retomar.

Relatórios antigos registram o estado de suas execuções. Para instalação, consultar [primeiros passos](primeiros-passos.md); para regras de alteração, [CONTRIBUTING.md](../CONTRIBUTING.md).
