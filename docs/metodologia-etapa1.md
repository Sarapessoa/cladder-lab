# Protocolo da primeira etapa

## Escopo

Preparar dados para avaliação de raciocínio causal e futura destilação. Não executar modelos, gerar racionais de professor ou treinar o aluno nesta etapa. Requisitos: [especificação](Especificacao_Trabalho_TopAvancPLN_2026_resumido.pdf), pp. 2–3.

O subconjunto principal usa o CLadder v1.5 completo. Os 900 exemplos da professora são preservados como referência histórica, sem serem misturados às partições novas. Os artigos de referência são [Jin et al.](references/CLadder_2312.04350v3.pdf), especialmente A.4, A.8 e B.1, e [Carvalho et al.](references/Artigo_PLN_XAI.pdf), especialmente as seções 3–4.

## Fontes e identidade dos exemplos

O CSV `full_v1.5_default.csv` do Hugging Face contém os mesmos dez campos e 10.112 registros do XLSX enviado pela turma. O ZIP do repositório oficial contém `cladder-v1-q-balanced.json` e `cladder-v1-meta-models.json`, que permitem recuperar o enunciado segmentado e a estrutura causal. O nome `v1` do ZIP não implica incompatibilidade: os registros balanceados foram conciliados integralmente com o CSV v1.5.

URLs imutáveis, revisões e hashes ficam em [config/dataset.json](../config/dataset.json). O pipeline valida os hashes antes de usar as fontes, inclusive no modo offline. Arquivos existentes com hash diferente são rejeitados, nunca corrigidos ou substituídos silenciosamente.

A associação entre CSV e JSON exige igualdade de ID, texto completo normalizado, resposta, consulta, degrau, história, grafo e forma formal. A ligação com o modelo usa `model_id`, verificando história e grafo. Os IDs dos 900 exemplos anteriores não são intercambiáveis com os da base v1.5: 287 números coincidem, mas nenhum desses pares tem o mesmo enunciado.

## Normalização

- Os textos continuam em inglês. Não há tradução, arredondamento de probabilidades ou alteração de gabaritos.
- `easy`, `hard` e `commonsense` pertencem à categoria de senso comum; `anticommonsense` e `nonsense` permanecem categorias distintas. As propriedades originais são preservadas.
- `reasoning_available` representa presença de conteúdo, não correção. Células com apenas repetições de `nan` são ausências. O conjunto original tem 1.580 casos assim, todos `backadj`.
- O grafo vem de `structure` nos metadados, mesmo quando não há reasoning. O mapeamento vem das entradas `Xname`, `Yname` e `Vnname` do modelo original.
- Nós latentes explicitamente descritos nos dados são preservados. Valida-se a bijeção do mapeamento, a existência dos nós das arestas e a ausência de ciclos.

## Duplicatas

O hash da entrada é calculado sobre `background + given_info + question`, normalizando apenas espaços. Não se usa resposta, reasoning ou ID para distinguir entradas que o modelo veria como idênticas.

Conserva-se o menor ID de cada grupo, com sua explicação original. `source_question_ids` mantém todos os IDs associados e `source_question_properties` preserva propriedades como `easy` e `hard` que podem coexistir entre duplicatas. A preparação falha se entradas iguais tiverem gabarito, degrau, tipo de história, consulta, grupo, grafo ou mapeamento divergentes.

Os 10.112 registros resultam em 8.917 entradas únicas. Os 1.195 registros excedentes são rastreáveis em `duplicate_aliases.json`; os arquivos brutos não são alterados. A deduplicação reduz especialmente as questões `backadj`, portanto as métricas futuras devem ser comparadas às do artigo com essa diferença explicitada.

## Divisão dos dados

1. Agrupar por `(story_id, graph_id)`. Essa regra conservadora também mantém juntas variantes de senso comum e anti-senso comum da mesma família. Diferenças numéricas ou de consulta não autorizam separação entre treino e teste.
2. Em cada tipo de grafo, embaralhar uma lista ordenada de grupos usando semente 42. Reservar 25% dos grupos para teste e 15% para validação, com arredondamento para cima; os demais pertencem ao treino.
3. Selecionar 100 itens por degrau × tipo de história no teste e 20 na validação. Dentro de cada célula, distribuir as cotas proporcionalmente às consultas disponíveis, com mínimo de um por consulta presente.
4. Exigir todos os nove estratos, dez tipos de consulta e dez tipos de grafo em cada partição. Se não for viável, tentar nova divisão com o mesmo gerador determinístico; não relaxar os critérios. A configuração atual encontrou solução na primeira tentativa.
5. Manter fora do treino os itens não selecionados de grupos reservados. Eles ficam em `reserved.jsonl`, identificados por `reserved_for`.

As proporções por grupo são escolhas do projeto, não exigências da professora. O treino usa todos os itens únicos dos grupos restantes, sem forçar quotas iguais entre degraus. A validação servirá para desenvolvimento de prompts, parsing e hiperparâmetros. O teste deve permanecer fixo e não orientar esses ajustes.

## Contrato para os modelos

`data/processed/inputs/<partição>.jsonl` contém apenas `question_id`, `background`, `given_info` e `question`. O identificador serve ao controle da execução; a mensagem do modelo será composta pelos três campos textuais.

Os arquivos enriquecidos em `data/processed/<partição>.jsonl` também contêm resposta, grafo, mapeamento, reasoning e metadados. São referências para avaliação e preparação de treino; nunca devem ser serializados integralmente em uma mensagem de avaliação.

`model_input(record, with_mapping=True)` permite acrescentar somente `mapping_details` em uma condição que explicitamente forneça o mapeamento. Essa opção não foi incorporada aos arquivos de entrada padrão. O [prompt original da professora](references/prompt_mapeamento.txt) foi preservado literalmente, mas ainda não foi executado.

O Rulebook descreve papéis fixos para V1–V3 que não se aplicam a todos os exemplos. Por isso, o pipeline conserva as identidades dos nós oficiais e não reatribui rótulos por regras semânticas. Qualquer mudança no Rulebook precisa ser documentada como mudança de condição experimental.

As chaves `step0`–`step5` e `end` das explicações originais não correspondem automaticamente aos seis passos do prompt CausalCoT. A etapa 2 precisará de um esquema explícito para avaliar cada subtarefa.

## Validação e limites

O comando `verify` confere hashes, listas de IDs, quotas, conservação dos registros, disjunção de grupos e enunciados, integridade dos grafos e separação de entradas e referências. Os testes também simulam hash adulterado, entrada conflitante sob o mesmo ID, vazamento por grupo e exportação alterada. Duas execuções offline são comparadas byte a byte, incluindo os relatórios gerados.

As fórmulas e cálculos de todas as explicações não foram revalidados matematicamente. Há problemas visíveis nas referências: o item 23 dos arquivos históricos, por exemplo, escreve `0.77*0.76 - 0.23*0.26 = 0.64`, uma igualdade incorreta. Isso não deve ser reparado silenciosamente nem usado para afirmar que a resposta original é necessariamente errada. Antes da linha de base de destilação com explicações do CLadder, é necessária uma política de auditoria/correção com rastreabilidade.

A ausência de explicação não exclui questões do teste nem do futuro treino com professor. Ela limita a linha de base que usa explicações originais. Para comparar variantes de destilação, registrar IDs e tamanhos efetivos e considerar uma comparação adicional em suporte comum, sem remover casos do teste por falta de reasoning.

## Pendências do checkpoint (registro inicial)

Esta lista documenta o planejamento inicial. Recursos e execução avançaram desde então; consultar [estado atual do projeto](estado-do-projeto.md) e [primeiros passos](primeiros-passos.md). Para instalar o experimento em outro clone, usar `python -m cladder_lab.bootstrap`, preservando o manifesto histórico.

- Integrantes, teto de orçamento e modelo/VRAM da GPU. O usuário confirmou disponibilidade de APIs pagas e GPU.
- Candidatos definidos: GPT-5.4, DeepSeek-V4-Pro e aluno Qwen2.5-7B-Instruct. O piloto tem teto total de US$ 10; o professor definitivo será escolhido somente após a etapa 2. Ver [modelos e recursos](modelos-e-recursos.md).
- A especificação anuncia quatro condições de prompt, mas enumera apenas pergunta direta e CausalCoT. As duas condições adicionais não foram presumidas.
- Proposta de explicabilidade: perturbações controladas e probing de representações do aluno, para investigar H1 (associação versus intervenção) e H2 (dependência do vocabulário). Depende da escolha de um aluno com acesso às representações internas.

Os resultados atualizados ficam em [reports/dataset_report.md](../reports/dataset_report.md). A auditoria dos anexos está em [reports/provided_audit.json](../reports/provided_audit.json).
