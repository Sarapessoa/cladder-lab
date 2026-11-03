# Checkpoint 1 — Dataset e plano

**Disciplina:** Tópicos Avançados em PLN, 2026.2. **Data prevista:** 11/11/2026.
**Grupo:** a preencher. **Estado:** dados preparados e piloto de validação executado.

**Objetivo.** Investigar raciocínio causal formal no CLadder, distinguindo acerto de resposta e fidelidade do grafo. Preparar dados para reprodução em dois LLMs grandes, destilação para um aluno aberto de até 8B e explicabilidade.

**Dados.** CLadder v1.5, com 10.112 questões. O XLSX compartilhado pela turma coincide integralmente com o CSV oficial. Grafos, mapeamentos e textos segmentados foram recuperados dos metadados originais. Revisões e SHA-256 estão fixados na configuração. Foram preservados os textos em inglês e os gabaritos originais.

**Subconjuntos.** Após remover repetições de entrada, restam 8.917 exemplos únicos. Com semente 42, foram preparados:

| Partição | Itens | Grupos história–grafo |
|---|---:|---:|
| Treino | 4.779 | 73 |
| Validação | 180 | 26 |
| Teste | 900 | 38 |

O teste contém 300 questões por degrau, com 100 de cada tipo de história em cada degrau. A validação contém 20 por combinação. Todas as partições cobrem os dez tipos de consulta e os dez tipos de grafo. Os 3.058 exemplos restantes pertencem a grupos de teste/validação e ficam reservados, fora do treino. Não há sobreposição de IDs, enunciados ou grupos entre partições.

**Qualidade.** Explicações estão disponíveis em 4.568 itens de treino, 168 de validação e 843 de teste. Ausências foram preservadas. A deduplicação modifica a distribuição original e será declarada nas comparações. Presença de explicação não certifica correção matemática. As entradas para os modelos foram exportadas separadamente dos gabaritos e grafos de referência.

**Modelos e recursos.** Piloto com teto total de US$ 10. Candidatos: GPT-5.4 (`gpt-5.4-2026-03-05`, reasoning `none`) e DeepSeek-V4-Pro (`deepseek-v4-pro`, thinking desativado), ambos com temperatura zero. Aluno local: Qwen2.5-1.5B-Instruct, com QLoRA na RTX 3050 Laptop de 6 GB confirmada pelo usuário. O professor será escolhido na etapa 2. [Versões e justificativas](modelos-e-recursos.md). Novas chamadas pagas dependem de orçamento específico.

**Prompts.** Planejadas as duas condições enumeradas na especificação: pergunta direta e CausalCoT original de seis passos. A referência a quatro condições aguarda esclarecimento. O Mapping Rulebook foi arquivado, com divergências de papéis V1–V3 documentadas.

**Explicabilidade proposta.** Perturbações controladas das entradas e probing das representações internas do aluno. Hipóteses: H1, confusão entre associação e intervenção; H2, dependência do vocabulário de senso comum. A validação será usada para desenvolvimento; o teste permanecerá fixo.

**Piloto.** 36 questões de validação, 144 avaliações e custo estimado de US$ 0,553. Com CausalCoT: GPT-5.4 acertou 31/36 respostas e 36/36 grafos; DeepSeek-V4-Pro, 29/36 respostas e 35/36 grafos. Os 18 casos de alinhamento foram revisados, sem novas chamadas. Resultados exploratórios, sem avaliação do teste. [Relatório estrutural](../runs/pilot/review-v3/report.md).

**Reprodutibilidade.** Preparação e avaliação via API em Python sem dependências externas; treino em ambiente isolado com bibliotecas fixadas. Fontes, revisões, IDs e hashes preservados. Dados da linha de base e filtros das três variantes preparados; ainda não são resultados de destilação. Detalhes em [metodologia](metodologia-etapa1.md) e [protocolo local](destilacao-etapa3.md).
