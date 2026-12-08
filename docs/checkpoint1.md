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

**Modelos e destilação.** GLM-5.3 e DeepSeek-V4-Pro. O modelo com melhor resultado será o professor e gerará explicações CausalCoT no conjunto de treino. Aluno: Gemma 3 4B Instruct, com ajuste supervisionado por QLoRA. Três conjuntos de explicações do professor: sem filtro, apenas com resposta correta e com resposta e grafo corretos. Linhas de base: aluno sem ajuste e aluno treinado com as explicações originais do dataset. O piloto de validação, anterior a esta escolha, foi feito com GPT-5.4 e DeepSeek-V4-Pro. [Versões e parâmetros](modelos-e-recursos.md).

**Prompts.** Planejadas as duas condições enumeradas na especificação: pergunta direta e CausalCoT original de seis passos. A referência a quatro condições aguarda esclarecimento. O Mapping Rulebook foi arquivado, com divergências de papéis V1–V3 documentadas.

**Explicabilidade proposta.** Perturbações controladas das entradas, alterando nomes de variáveis e a ordem das informações sem mudar o problema causal, e probing das representações internas do aluno, para verificar se o degrau causal e os papéis das variáveis são identificáveis. Hipóteses: H1, confusão entre associação e intervenção; H2, dependência do vocabulário de senso comum. A validação será usada para desenvolvimento; o teste permanecerá fixo.

**Reprodutibilidade.** Preparação e avaliação via API em Python sem dependências externas; treino em ambiente isolado com bibliotecas fixadas. Fontes, revisões, IDs e hashes preservados. Dados da linha de base e filtros das três variantes preparados; ainda não são resultados de destilação. Detalhes em [metodologia](metodologia-etapa1.md) e [protocolo local](destilacao-etapa3.md).
