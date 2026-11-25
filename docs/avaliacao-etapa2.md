# Avaliação dos 900 itens de teste

## Escopo

Este protocolo prepara a avaliação principal da etapa 2 com **GLM-5.3** (Z.ai) e **DeepSeek-V4-Pro**, os modelos do Checkpoint 1, configurados em `config/models.json`. O DeepSeek mantém os parâmetros do piloto. O GLM-5.3 substitui o GPT-5.4, que aparece somente no piloto. Os dois prompts são os mesmos do piloto. São os **900 itens já reservados**, 300 por degrau e 100 por combinação degrau × tipo de história. As quatro combinações de dois modelos × dois prompts produzem 3.600 avaliações e até 5.400 chamadas, sem retentativas automáticas.

A especificação menciona quatro condições de prompt, mas enumera apenas pergunta direta e CausalCoT original. Implementamos essas duas condições explícitas; não declaramos resolvido o escopo de quatro condições. O prompt de mapeamento fornecido pela professora continua arquivado como referência, sem ser inserido no CausalCoT original. Uma condição nova precisará de validação e protocolo próprios.

## Congelamento antes da execução

`config/evaluation.json` define o teste e `config/models.json`, os modelos. `config/experiment-plan.json` é o snapshot congelado do piloto e não deve ser alterado. O mesmo vale para `providers.py`: o GLM é atendido por `model_api.py`, para que o piloto continue verificável. O plano registra as configurações efetivas, IDs, solicitações iniciais e hashes dos dados, prompts, código, aliases e deste protocolo. O manifesto verifica a separação entre treino, validação e teste.

O parser v3 e `config/node-aliases-v3.json` foram desenvolvidos na validação. Não adicionar aliases ou alterar regras após observar respostas do teste na análise principal. Casos não interpretáveis entram como falhas de cobertura; uma eventual análise posterior deve ser identificada como exploratória e preservar a avaliação congelada. SID=0 não basta para considerar um grafo correto: exigir igualdade de nós e arestas dirigidas e um DAG.

As solicitações contêm exclusivamente enunciado, instrução de prompt e, na segunda chamada CausalCoT, a explicação gerada pelo próprio modelo. Não enviar resposta de referência, grafo, tipo de consulta, degrau ou explicação original. A geração usa `inputs.jsonl`; o gabarito entra no comando de relatório, depois da execução. A verificação local de integridade dos arquivos não constitui avaliação dos modelos no teste.

## Custo e autorização

O piloto concluído custou aproximadamente **US$ 0,552779**, conforme `usage` e tarifas registradas. A projeção para 900 itens é **US$ 19,994325**: DeepSeek US$ 3,243450, pelo custo do próprio piloto em escala, e GLM-5.3 US$ 16,750875. Como o GLM não passou por piloto, sua projeção usa os tokens do DeepSeek no piloto mais **1.000 tokens de raciocínio oculto por chamada, valor presumido**, às tarifas da Z.ai, sem desconto de cache. A Z.ai não informa como cobra o raciocínio; aqui ele é tratado como saída. Esse é o termo mais incerto da projeção. É uma estimativa, não uma cotação, limite ou autorização. Os comprimentos das respostas podem mudar. A tarifa DeepSeek de pico é mantida conservadoramente; impostos e câmbio não entram na estimativa.

**Instrução atual do usuário: apenas preparar, sem chamadas pagas.** Os US$ 10 autorizados anteriormente eram exclusivos do piloto. Não existe teto autorizado para esta execução. `plan` e `report` são locais; `run` exige uma autorização separada vinculada ao hash do plano. Não criar `authorization.json` sem uma nova instrução explícita do usuário. Os preços do DeepSeek foram registrados em 03/11/2026 e os da Z.ai em 25/11/2026. Conferir ambos antes de executar; se mudarem antes da primeira chamada, preparar um novo plano com as tarifas atualizadas.

O teto é compartilhado pelos dois provedores e todas as retomadas no mesmo diretório. Reservar custo conservador antes de cada chamada; substituir pela estimativa de `usage` depois da resposta. Uma falha ou custo indeterminado interrompe o executor e mantém a reserva, sem reenvio automático. Uma interrupção por saldo insuficiente não autoriza aumentar o teto nem abrir outra execução para contorná-lo. A estimativa não é garantia da fatura externa.

## GLM-5.3: thinking obrigatório e sem piloto

O GLM-5.3 não aceita `thinking: disabled`. Ele é chamado com `thinking: enabled`, `reasoning_effort: low` (o menor esforço aceito), `temperature: 0` e `do_sample: false`. O DeepSeek continua sem thinking, como no piloto. **A assimetria deve ser declarada no artigo:** o GLM raciocina internamente antes da resposta visível, inclusive na pergunta direta.

Como a Z.ai não informa se `max_tokens` inclui o raciocínio, o GLM tem limites próprios (`max_output_tokens_by_provider`): 4.096 tokens na resposta direta e na final e 8.192 no CausalCoT. O DeepSeek mantém 32/4.096/32. O raciocínio oculto (`reasoning_content`) fica registrado em `calls.jsonl` e `hidden_reasoning`, mas não é avaliado pelo parser nem enviado na segunda chamada. Uma resposta cortada durante o raciocínio, sem texto visível, conta como incompleta. `finish_reason: sensitive` é tratado como recusa, e o executor para se o modelo retornado não for `glm-5.3`. Como o parser v3 foi desenvolvido com respostas de GPT-5.4 e DeepSeek, recomenda-se uma execução curta na validação antes do teste. Essa execução precisa de autorização própria e não pode ajustar aliases com base em respostas do teste.

## Uso

```powershell
python -m cladder_lab.evaluation plan
python -m cladder_lab.evaluation report
```

O plano fica em `runs/test/`. Planejamento repetido é idempotente; divergências de código, protocolo ou entradas são rejeitadas. Se ainda não houve chamadas, uma revisão do protocolo pode usar outro diretório vazio, preservando o plano anterior. Não editar hashes manualmente.

Somente depois de autorização explícita, registrar o teto com `authorize --budget-usd VALOR --authorization-note "instrução recebida"` e executar `python -m cladder_lab.evaluation run`. Chaves vêm de `ZAI_API_KEY` e `DEEPSEEK_API_KEY` ou de `--zai-key-file` e `--deepseek-key-file`. No T3, usar os campos privados de credenciais; nunca salvar chaves no repositório.

`--provider zai` ou `--provider deepseek` restringe o provedor; `--max-jobs N` limita novas avaliações concluídas nessa invocação. Esses parâmetros não alteram o conjunto final nem o teto compartilhado. `run.lock` impede escritores simultâneos. Após encerramento abrupto, conferir o processo e o histórico antes de remover um lock remanescente. Não apagar logs para reiniciar o controle de custo.

O executor não consulta gabaritos para decidir continuar ou parar. Registra respostas e progresso, sem pontuar automaticamente os primeiros itens. Quando terminar, rodar `report`. Relatórios parciais são possíveis para auditoria, mas não servem para ajustar prompts, escolher professor ou interromper por desempenho. Respostas truncadas ou inválidas contam como incorretas entre avaliações concluídas; pendências permanecem separadas.

## Métricas e análise manual

O relatório inclui acurácia geral e por degrau, tipo de história, consulta e grafo; F1 macro da classificação de consulta; F1 de nós e arestas dirigidas; SHD; SID; GED com identidades fixas; distância histórica do avaliador CLadder; cobertura de parsing e matriz grafo × resposta. As definições e limites estão em [metricas-estruturais.md](metricas-estruturais.md). Médias estruturais são condicionadas à aplicabilidade, com denominadores publicados. O relatório vazio deixa métricas indisponíveis, sem inventar resultados zero.

Para a análise por etapas, seguir exatamente o prompt: (1) grafo causal, (2) tipo de consulta, (3) formalização matemática da consulta, (4) extração dos dados disponíveis, (5) dedução do estimando por inferência causal, (6) substituição dos dados, cálculo e resposta. Cada etapa recebe `correct`, `incorrect`, `uncertain` ou `not_applicable`, com evidência textual; registrar o primeiro erro verificável e os erros propagados. A segunda chamada solicita apenas Yes/No, não constitui um sétimo passo. As chaves `step0`–`step5` das explicações originais não devem ser equiparadas automaticamente a esses passos. Não inferir o estado interno do modelo apenas pela explicação.

O plano fixa também uma amostra de 100 questões, independente dos resultados, para avaliar os passos intermediários nos dois modelos (200 explicações). Essa amostra permite estimar as métricas manuais de estimando, extração de dados e aritmética; os julgamentos devem ser feitos e auditados antes de calcular essas métricas. Explicações originais ausentes ou suspeitas não são gabaritos infalíveis.

Separadamente, após concluir as 3.600 avaliações, selecionar até 100 erros CausalCoT por ordem determinística de SHA-256(semente/job_id). Cada par modelo–questão é um caso; a mesma questão pode aparecer para ambos os modelos. A amostra de erros atende à análise de falhas da etapa 4, mas **não estima taxas globais de acerto nos passos**. Caso haja menos de 100 erros elegíveis, sinalizar insuficiência e discutir a ampliação do escopo, sem fabricar casos. Falhas de parsing por si só não provam erro causal.

`annotation-candidates.jsonl` guarda todos os erros elegíveis. `annotation-template.jsonl` e `process-annotation-template.jsonl` são formulários gerados com julgamentos vazios. Copiar para nomes próprios antes de editar (por exemplo `annotations-reviewed.jsonl`). Reexecutar `report` regenera somente os formulários; não lê nem sobrescreve anotações humanas. Os arquivos de status informam a quantidade **preenchida automaticamente**, sempre zero; não são um contador das revisões humanas externas.

Anotar H1 (associação versus intervenção) e H2 (vocabulário/expectativas) apenas quando houver evidência; registrar também erros numéricos. Essas marcações não substituem as perturbações controladas e a técnica interna planejadas para a etapa 4. A escolha do professor e a destilação permanecem posteriores à avaliação completa, com orçamento próprio e confirmação da GPU/VRAM.

## Reprodutibilidade

`calls.jsonl` preserva solicitações sem autenticação, respostas brutas, tokens, horários, modelo retornado, fingerprint, latência e custo. `results.jsonl` associa as respostas às avaliações; o relatório verifica a correspondência com o histórico. O alias DeepSeek pode mudar no provedor; preservar versão retornada e fingerprint, sem troca automática de modelo.

O novo executor mantém o histórico em memória durante uma sessão sob lock e sincroniza cada evento com o disco. Isso evita reler um arquivo crescente a cada uma das 5.400 chamadas. Testes usam transportes simulados e diretórios temporários; não geram resultados experimentais nem custos de API. Os módulos e artefatos do piloto permanecem inalterados. Os artefatos do teste ficam ignorados pelo Git até consolidação explícita.
