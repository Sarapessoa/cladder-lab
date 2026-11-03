# Piloto da etapa 2

## Escopo congelado

36 questões da validação, quatro por degrau × tipo de história, selecionadas com semente 20261103. Exigir cobertura dos dez tipos de consulta e dez tipos de grafo. As mesmas questões e prompts são usados por GPT-5.4 e DeepSeek-V4-Pro. Nenhum item do teste é consultado.

O usuário autorizou no máximo US$ 10 no total. A configuração está em [pilot.json](../config/pilot.json); os modelos em [experiment-plan.json](../config/experiment-plan.json).

## Condições

- [Pergunta direta](../prompts/direct.txt): enunciado e instrução de responder apenas Yes/No. Uma chamada.
- [CausalCoT original](../prompts/causal_cot_original.txt): transcrição dos seis passos do Apêndice B.1 do [artigo fornecido](references/CLadder_2312.04350v3.pdf), p. 22, com quebras de linha normalizadas. Uma chamada para os passos e [outra para a resposta final](../prompts/causal_cot_final.txt), reenviando o histórico textual.

Total: 144 avaliações e até 216 chamadas sem retentativas. Não há cabeçalho com degrau, mapeamento fornecido, exemplos resolvidos, ferramentas externas ou gabarito nos prompts. O Mapping Rulebook continua arquivado como referência; incorporá-lo seria uma condição adicional, não a reprodução literal do CausalCoT.

## Execução e preservação

`python -m cladder_lab.experiment plan` prepara `runs/pilot/plan.json`, `inputs.jsonl` e `request-preview.jsonl`. O plano fixa IDs, modelos, preços, limites, hashes de código/configuração/prompts e o manifesto dos dados. Reexecutar o planejamento com conteúdo diferente no mesmo diretório é rejeitado.

`python -m cladder_lab.experiment run` executa o plano. As chaves vêm do ambiente ou de arquivos privados; não são gravadas nos registros. No T3, fornecê-las pelos campos privados. A opção `--provider openai` ou `--provider deepseek` permite executar um provedor por vez, mantendo o mesmo orçamento conjunto e histórico.

Cada chamada escreve um evento `started` antes do envio e `finished` após a resposta, com horário UTC, solicitação sem autenticação, modelo solicitado/retornado, respostas brutas, tokens, latência e custo estimado. A gravação é sincronizada com o disco. O arquivo `run.lock` impede dois executores simultâneos sobre o mesmo histórico.

Retomadas reutilizam respostas já concluídas com a mesma solicitação. Timeout, resposta ilegível ou interrupção sem confirmação mantêm a reserva de custo e interrompem o processo; não há reenvio automático. Um lock remanescente após encerramento abrupto só deve ser removido após confirmar que não há processo ativo e revisar chamadas pendentes. Não apagar logs para reiniciar a contagem de gastos.

Antes de cada chamada, reserva-se um custo conservador: bytes UTF-8 do texto tratados como tokens de entrada, mais folga de envelope e saída máxima. Interromper se a reserva exceder o saldo. Após a resposta, substituir a reserva pelo custo estimado com `usage`; custos indeterminados permanecem reservados. Essa estimativa não é a fatura: câmbio, impostos e alterações do provedor não são calculados. As tarifas DeepSeek de pico são usadas inclusive fora de pico, produzindo uma estimativa conservadora.

O DeepSeek usa alias de modelo; por isso a versão documentada, o modelo retornado e o fingerprint são preservados. Não há troca automática de modelo ou remoção de parâmetros em caso de erro.

## Avaliação

`python -m cladder_lab.experiment report` gera `scores.jsonl`, `report.json` e `report.md` no diretório da execução.

- Acurácia geral, por degrau, história e consulta. Respostas inválidas ou truncadas contam como incorretas entre avaliações concluídas; avaliações pendentes têm contagem separada. Relatório sem respostas mantém métricas indisponíveis, não zero.
- Parsing de resposta aceita apenas Yes/No, admitindo caixa, aspas, Markdown e pontuação terminal simples. Não busca uma palavra Yes/No perdida em uma frase ambígua.
- Classificação da consulta extraída exclusivamente do passo 2; reportar F1 macro sobre dez classes e cobertura de parsing.
- Grafo extraído exclusivamente do passo 1. Os nós são alinhados por nomes textuais normalizados ou por aliases explicitamente declarados pelo modelo. Não presumir que X/Y/Vn produzidos sem declaração sejam os rótulos oficiais e não usar a topologia do gabarito para adivinhar o alinhamento.
- Reportar F1 de nós/arestas e SHD com custo 1 para uma reversão. Médias são condicionadas aos grafos interpretáveis; publicar também a cobertura. Grafo cíclico não é correto.
- Matriz grafo × resposta com categoria separada para grafo não interpretável. Uma falha de parsing não é apresentada como demonstração de raciocínio causal errado.

A revisão v3 implementa SID, GED com identidades fixas e a distância do avaliador público CLadder. A menção anterior a “GED normalizado” foi corrigida: o código público usa Levenshtein nas strings de arestas não dirigidas, sem normalização. Ver [contrato das métricas e testes](metricas-estruturais.md). O piloto não representa a reprodução completa da etapa 2; as regras são desenvolvidas na validação antes de serem congeladas para os 900 itens de teste. Explicações emitidas não certificam a fidelidade do raciocínio interno.

## Reanálise de formatação

No piloto apareceram nomes como `RelationshipStatus` que o alinhamento literal não reconhecia. Após concluir a execução, `python -m cladder_lab.review_graphs` produz a revisão `node_format_v2`, separando palavras em camelCase e snake_case tanto nas saídas como nos nomes de referência. Não infere sinônimos nem interpreta letras sem declaração.

A revisão fica em `runs/pilot/review-v2/`, com relatório, pontuação por item, gráfico de acurácia e CSV dos casos alterados. Preserva o relatório original e o hash do histórico de chamadas. Não consulta APIs, não altera respostas ou gabaritos e não muda a acurácia final. A regra foi desenvolvida sobre validação e deverá ser congelada antes de aplicar o protocolo ao teste.

## Revisão estrutural atual (v3)

Executar `python -m cladder_lab.review_structural` após a v2. A v3 resolve os 18 casos restantes por parsing dos títulos explícitos, seleção do grafo final declarado, aliases definidos pelo modelo e um catálogo de abreviações auditadas. Os aliases usam nomes e contexto, nunca arestas ou gabarito para decidir a identidade dos nós. A revisão mantém a aresta indevida do item DeepSeek 2746.

`runs/pilot/review-v3/` contém o relatório atual, métricas por item e `case_audit.jsonl` com a evidência das 18 revisões. Não é anotação humana independente. Relatórios v1/v2 permanecem como snapshots históricos, incluindo as limitações existentes naquelas versões.

## Verificação local

`python -m unittest discover -s tests -v` inclui testes com transportes simulados em diretórios temporários. Eles verificam controle de custo, retomada sem duplicar chamadas, rejeição de provedor não autorizado, ausência de referências nos prompts, modelos retornados, formatos de resposta e métricas. Esses testes não chamam APIs e seus dados simulados não são resultados experimentais.

O piloto consolidado em `runs/pilot/` é versionado com as respostas brutas, solicitações sem credenciais, custos e revisões. Novos diretórios de execução permanecem ignorados até serem consolidados. Um resumo sozinho não substitui as respostas brutas exigidas pela disciplina.
