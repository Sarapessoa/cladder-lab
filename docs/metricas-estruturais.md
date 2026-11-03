# Avaliação estrutural v3

## Escopo e reprodução

Executar `python -m cladder_lab.review_structural` após o piloto concluído. O comando lê respostas já salvas e produz `runs/pilot/review-v3/`, sem acesso às APIs. O plano original e os relatórios anteriores continuam intactos e têm hashes verificados antes/depois. A revisão é assistida por IA, não uma anotação humana independente para substituir a amostra manual da etapa 4.

O catálogo [node-aliases-v3.json](../config/node-aliases-v3.json) registra as abreviações, motivos e IDs de evidência. O parser recebe o passo 1 e os nomes das variáveis; não recebe arestas de referência nem respostas corretas. Aliases conflitantes ou não identificados não são adivinhados. As direções e arestas emitidas são preservadas, inclusive erros. Títulos explícitos `Step N` prevalecem sobre listas numeradas internas. Quando o modelo declara um grafo final, esse trecho é selecionado e registrado na auditoria.

As regras foram desenvolvidas na validação. Devem ser fixadas antes de avaliar o teste; novos ajustes após olhar o teste exigiriam declarar a mudança de protocolo.

## Contrato das métricas

| Medida | Definição | Cuidados |
|---|---|---|
| F1 de nós/arestas | Comparação entre conjuntos de identidades alinhadas; arestas dirigidas | Publicar cobertura de parsing |
| SHD | Inserção, remoção ou reversão de aresta, custo unitário | Uma reversão custa 1 |
| SID(G,H) | Quantidade de pares intervenção–resultado incorretos pelo ajuste por pais de H quando G é verdadeiro | Assimétrica; zero não implica G=H |
| GED com identidades fixas | Inserir/remover nó ou aresta custa 1, sem renomeação livre | Reversão custa 2; sem normalização |
| Distância do avaliador público CLadder | Levenshtein entre strings das listas ordenadas de arestas cujas pontas também foram ordenadas | Descarta direção; depende dos rótulos; não é GED estrutural |

A SID segue a Proposição 2 e o Lema 1 de [Peters & Bühlmann (2015)](references/SID_Peters_Buhlmann_2015.pdf), pp. 777–778. Para cada par, verifica os pais estimados como conjunto de ajuste: descendentes proibidos em caminhos causais e bloqueio de caminhos não causais. A implementação enumera caminhos simples e é limitada a oito nós, adequada aos pequenos grafos do CLadder. Exige DAGs com o mesmo conjunto de nós. Ciclos ou conjuntos de nós diferentes produzem SID não aplicável, nunca zero inventado. CPDAGs não são suportados.

O cálculo considera o DAG completo, incluindo variáveis explicitamente descritas como não observadas. Não certifica identificabilidade usando somente dados observados nem correção das contas do LLM. Um supergrafo acíclico pode ter SID=0; a classificação de grafo correto exige igualdade de nós e arestas, e não SID=0 isoladamente.

## Correção sobre a distância do CLadder

A referência anterior a um “GED normalizado do artigo” era imprecisa. No código público examinado, `txt2edges` ordena as duas pontas de cada aresta; `get_set_edit_distance` usa Levenshtein nas strings de listas ordenadas. Não há normalização. A função também foi conferida na revisão de `efficiency` datada de 06/06/2023.

Implementamos essa medida de compatibilidade separada do GED estrutural direcionado, sobre rótulos canônicos já alinhados. Não afirmamos reconstruir exatamente o 1,69 publicado no artigo: amostra, rótulos e alinhamento lexical diferem, e a versão original da dependência não foi fixada no repositório. URLs, revisões e hashes dos bytes das fontes estão em [structural-sources.json](../config/structural-sources.json).

## Verificações

- Exemplos publicados de SID: 0 para o supergrafo do exemplo e 8 para a reversão indicada pelos autores.
- Todos os 625 pares entre os 25 DAGs rotulados de três nós, comparados a um oráculo independente que enumera distribuições binárias positivas e calcula intervenções/ajustes com frações exatas. Foram usados três conjuntos de parâmetros por grafo. Esse teste empírico não substitui a caracterização matemática usada na implementação.
- Casos de assimetria, reversão, ajuste por descendente fora do caminho causal, abertura de colisor por descendente, ciclo e nó desconhecido.
- GED dirigido distingue uma reversão que a distância pública baseada em arestas não dirigidas considera zero.
- O teste do item real 2746 exige preservar a aresta indevida, com SHD=1, SID=0 e grafo incorreto.
- Reanálise byte a byte reproduzível, sem alterar respostas, custos, chamadas ou relatórios anteriores.

O código R de referência foi inspecionado, mas não executado nem traduzido. A implementação Python usa somente a biblioteca padrão e o critério matemático do artigo.

## Resultado no piloto

Os 18 casos pendentes foram resolvidos: 17 grafos corretos e um incorreto. No conjunto CausalCoT inteiro, os 72 grafos são interpretáveis. GPT-5.4: 36 corretos; DeepSeek-V4-Pro: 35 corretos. O item DeepSeek 2746 adiciona `Personality -> Appearance` por confundir a presença de probabilidades condicionais com evidência de uma aresta causal.

As respostas finais não mudaram. A matriz registra 12 respostas erradas com grafo correto e uma resposta correta com grafo errado. Isso descreve os artefatos gerados, sem provar quais relações o modelo efetivamente usou internamente. [Relatório e auditoria por caso](../runs/pilot/review-v3/report.md).
