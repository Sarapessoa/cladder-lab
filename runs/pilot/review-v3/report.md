# Piloto: revisão estrutural v3

Revisados 18 casos antes não interpretáveis. Pendências de parsing: 0.
Revisão assistida por IA, autorizada pelo usuário; não é uma anotação humana independente.
Novas chamadas: 0. Custo adicional: US$ 0. O custo estimado do piloto continua US$ 0.552779.

## Métricas de grafo (36 respostas CausalCoT por modelo)

| Modelo | Interpretáveis | Grafos corretos | SHD média | SID média | GED direcionado médio | Distância pública CLadder média |
|---|---:|---:|---:|---:|---:|---:|
| openai | 36 | 36 | 0.000000 | 0.000000 | 0.000000 | 0.000000 |
| deepseek | 36 | 35 | 0.027778 | 0.000000 | 0.027778 | 0.333333 |

## Achado principal

No item 2746, o DeepSeek acrescentou `Personality -> Appearance`, embora o enunciado só forneça as relações de ambas as variáveis com `relationship status`. O próprio texto justifica a aresta por probabilidades condicionais. A revisão mantém essa aresta: SHD=1 e grafo incorreto. A resposta final desse item está correta.
Nesse caso SID=0 porque o grafo estimado é um supergrafo acíclico do verdadeiro. Isso é uma propriedade da SID, não um erro de cálculo. Para classificar grafo correto, usamos igualdade de nós/arestas (SHD=0), nunca SID=0 isoladamente.

## Matriz grafo × resposta

| Modelo | Grafo certo / resposta certa | Grafo certo / resposta errada | Grafo errado / resposta certa | Grafo errado / resposta errada |
|---|---:|---:|---:|---:|
| openai | 31 | 5 | 0 | 0 |
| deepseek | 28 | 7 | 1 | 0 |

## Auditoria dos 18 casos

| Provedor | ID | Status v2 | Revisão v3 | SHD | SID |
|---|---:|---|---|---:|---:|
| deepseek | 2746 | unresolved_nodes_or_format | grafo incorreto | 1 | 0 |
| openai | 3452 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| openai | 5581 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| deepseek | 5581 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| openai | 5646 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| deepseek | 9636 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| openai | 11169 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| deepseek | 11169 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| openai | 11652 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| deepseek | 11652 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| openai | 16040 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| openai | 16364 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| deepseek | 16364 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| openai | 16435 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| openai | 16444 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| openai | 18641 | unresolved_nodes_or_format | grafo correto | 0 | 0 |
| openai | 23470 | missing_step_1 | grafo correto | 0 | 0 |
| deepseek | 27847 | unresolved_nodes_or_format | grafo correto | 0 | 0 |

## Definições e limites

- SID: implementação exata do critério de ajuste da Proposição 2 de Peters & Bühlmann (2015), para DAGs com até oito nós. Assimétrica; contabiliza pares ordenados de intervenção/resultado incorretos. Inclui os nós latentes explicitamente presentes no DAG de referência.
- SHD: reversão custa uma operação. GED com identidades fixas: inserir/remover nó ou aresta custa um; reversão custa dois. Não há renomeação livre por isomorfismo.
- Correção do relatório anterior: o avaliador público CLadder não define GED normalizado. Ele ordena as pontas das arestas (perdendo direção) e usa Levenshtein nas listas convertidas em texto. Reproduzimos essa implementação histórica, separadamente, sobre rótulos canônicos alinhados. Não afirmamos reproduzir exatamente o valor 1,69 do artigo, cuja amostra e alinhamento lexical diferem.
- Nenhum grafo foi corrigido para coincidir com o gabarito. O parser recebe somente o passo 1, nomes de variáveis e aliases auditados; as arestas de referência entram apenas na pontuação posterior.
- O parser prefere títulos explícitos `Step N` e o grafo final declarado pelo modelo, registrando o trecho escolhido. Declarações de letras e abreviações têm evidência por item em `case_audit.jsonl`.
- Acurácias das respostas permanecem inalteradas. O parsing correto dos passos também recupera a classificação de consulta do item 23470.
- A presença de grafo correto não prova fidelidade da explicação nem identifica a causa de um erro posterior. A análise é de validação; não houve execução nos 900 itens de teste.

## Fontes

- [Peters & Bühlmann (2015), seção 2.2](https://people.math.ethz.ch/~peterbu/Files/Manuscripts/SID-final.pdf).
- [Implementação pública CLadder](https://github.com/causalNLP/cladder/blob/3d2d1169b4b939a09048a6a75956c8972a93cc38/causalbenchmark/eval/run_gpt_v1.5.py#L500).
- [efficiency, versão de 06/06/2023](https://github.com/zhijing-jin/efficiency/blob/017f73d85c9787c12a127c54210de50368c126d5/efficiency/function.py).
