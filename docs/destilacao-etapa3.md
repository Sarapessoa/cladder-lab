# Preparação e treino local do aluno

Para instalar a partir de um clone, seguir [primeiros-passos.md](primeiros-passos.md) e executar `python -m cladder_lab.bootstrap` antes dos comandos abaixo. O [estado atual](estado-do-projeto.md) registra a interrupção do treino na máquina de origem e a mudança planejada para a máquina do Thiago.

## Decisão de recursos

O usuário confirmou a **RTX 3050 Laptop de 6 GB** deste computador. A configuração local escolhe **Qwen2.5-1.5B-Instruct**, revisão `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`, com 1.543.714.304 parâmetros conforme os metadados oficiais. Continua dentro do limite de até 8B da disciplina. A escolha reduz a necessidade de memória; o funcionamento precisa ser comprovado no teste de GPU, não inferido apenas do tamanho dos pesos.

`config/student-local.json` é a configuração efetiva das execuções locais. O candidato Qwen2.5-7B registrado em `config/experiment-plan.json` e no snapshot de preparação anterior é histórico. Esses arquivos não são alterados porque estão vinculados aos hashes do piloto e do protocolo da etapa 2. Documentar essa mudança ao comparar os resultados.

O professor ainda não foi escolhido. A especificação exige o melhor LLM grande após a etapa 2; o piloto não substitui essa avaliação. Preparar a linha de base com as explicações originais pode ser feito antes disso. Os modelos grandes continuam sendo OpenAI e DeepSeek.

## Dados preparados

```powershell
python -m cladder_lab.distillation prepare
python -m cladder_lab.distillation verify
python -m cladder_lab.distillation resources
```

Esses comandos não chamam APIs e não treinam modelos. O manifesto de dados e os hashes são conferidos. A saída padrão é `runs/student-data/`, ignorada pelo Git; os resumos ficam em `reports/student_data_preparation.json` e `reports/student_resources.json`.

Das 4.779 questões de treino, 4.568 têm explicações originais. Elas geram **9.136 linhas**, duas por questão. Os 211 itens sem explicação ficam registrados separadamente, sem explicações inventadas. Nenhum item de validação, teste ou grupo reservado entra nos alvos de treino. A linha de base original não contém a consulta `backadj`, pois são esses 211 itens sem explicação. Essa diferença de cobertura deverá ser declarada nas comparações.

Cada linha tem `prompt` e `completion` em formato conversacional, além de metadados para auditoria. Na primeira, a entrada é o prompt CausalCoT e o alvo são os seis passos. Na segunda, a entrada inclui a explicação anterior e o pedido de Yes/No; o alvo é a resposta final. A perda é calculada somente sobre a conclusão do assistente. A explicação incluída no contexto da segunda linha não recebe supervisão duas vezes.

A serialização reorganiza os campos originais, preservando seu conteúdo: `step0` e `step1` formam o passo 1; o tipo de consulta do metadado forma o passo 2; `step2` vai para o passo 3; `step4` para o passo 4; `step3` para o passo 5; `step5` e `end` para o passo 6. A resposta final vem do gabarito de treino. Isso é uma linha de base com explicações originais reformatadas, não uma reprodução byte a byte do texto inteiro nem uma correção de suas contas.

## Auditoria das explicações originais

A auditoria examina apenas linhas que são igualdades numéricas explícitas, com operações `+`, `-`, `*`, `/` e parênteses. Usa frações exatas, sem `eval`, chamadas de função ou execução de código do dataset. Tolera arredondamento do resultado à precisão decimal escrita. Expressões simbólicas, funções e formatos não suportados ficam sem julgamento.

No treino, foram verificadas **3.765 igualdades literais**, com **2.608 candidatos a inconsistência**; 28.204 outras igualdades não foram analisadas por esse verificador. Há também 74 explicações com campo de dados vazio. Os candidatos não equivalem a 2.608 gabaritos errados: a comparação usa valores textuais arredondados, não os parâmetros internos do gerador, e não decide se a expressão causal é válida.

Por exemplo, a questão 4 escreve `0.74 * (0.86 - 0.41) + 0.24 * (0.54 - 0.08) = 0.32`; o lado esquerdo escrito resulta em `0.4434`. Cada ocorrência conserva o texto, campo, cálculo exato e tolerância em `original/arithmetic-audit.jsonl`. Nenhuma ocorrência foi reparada ou removida silenciosamente. Uma futura variante corrigida deve ser separada da linha de base exigida e ter revisão rastreável pelo grupo.

## Três variantes do professor

O importador já implementa as variantes obrigatórias: sem filtro de qualidade semântica; resposta correta; resposta e grafo corretos. Todas exigem uma explicação completa e resposta binária válida como condição mínima de serialização. Saídas truncadas ou inválidas são registradas como inelegíveis, sem gerar alvos fictícios.

Na variante sem filtro, preservar respostas erradas do professor; não substituí-las pelo gabarito. Na terceira variante, exigir resposta correta, mesmos nós, DAG e SHD dirigido zero. SID zero sozinho não certifica grafo correto. Falha de parsing impede entrar na variante mais restrita e fica registrada para auditar viés de seleção.

O importador recusa IDs externos ao treino, duplicatas, enunciados divergentes, outros modelos e outros prompts. Os JSONL do piloto não podem ser reutilizados como exemplos de treino. Para importar um bundle real já gerado:

```powershell
python -m cladder_lab.distillation prepare --teacher-dir runs/teacher --output-dir runs/student-data-with-teacher
```

O bundle deve conter `manifest.json` com `phase: teacher_train`, `model` igual a um candidato configurado, SHA-256 do manifesto do dataset, hashes de `causal_cot_original.txt` e `causal_cot_final.txt` em `prompt_sha256` e `results_sha256`. `results.jsonl` contém uma avaliação CausalCoT por questão, no esquema de resultados existente, acrescida do `input_sha256` da entrada oficial. Preservar as respostas completas normalizadas e os modelos retornados. O executor que gerar esse bundle também deverá preservar chamadas e respostas brutas, datas e custos; a importação não autoriza chamadas nem escolhe o professor.

O importador publica quantidades e distribuições de cada variante, a auditoria de filtros e IDs de suporte comum com a linha de base. Não força os conjuntos a terem o mesmo tamanho. Comparar desempenho considerando tamanho, distribuição e número de atualizações; uma ablação em suporte comum pode separar esses efeitos da qualidade da explicação.

## Ambiente e execução local

Criar um ambiente isolado Python 3.11 e instalar as versões de `config/student-local.json`. O ambiente global Python 3.14 usado para preparar os dados permanece separado. Instalação de referência:

```powershell
uv venv --python 3.11 .venv
uv pip install --python .venv/Scripts/python.exe torch==2.9.1 --index-url https://download.pytorch.org/whl/cu128
uv pip install --python .venv/Scripts/python.exe transformers==4.57.3 peft==0.18.0 accelerate==1.12.0 bitsandbytes==0.48.2
```

O treinador exige as versões fixadas, CUDA e suporte a BF16. Usa pesos safetensors na revisão indicada, sem código remoto personalizado; NF4 com dupla quantização e computação BF16, LoRA em camadas lineares, checkpointing de gradientes e lote unitário. Tokeniza todos os exemplos antes do treino, aplica o template real do modelo e verifica que o prompt é prefixo da sequência completa. Prompts e padding recebem rótulo `-100`. Sequências longas demais interrompem a preparação com identificação do exemplo; não há truncamento silencioso dos passos ou da resposta.

```powershell
.venv/Scripts/python.exe -m cladder_lab.train_student --mode smoke
```

O teste curto usa as quatro sequências mais longas de cada etapa, com oito atualizações. Verifica perda finita, atualização efetiva dos adaptadores, gravação e uso de memória; **não é resultado científico de destilação**. O diretório mantém plano, código-fonte, IDs, revisões, hashes, tempos, memória e adaptador de teste. Falhas ficam registradas em `failure.json`. Um diretório não vazio não é sobrescrito. A primeira tentativa, em `runs/student-smoke/`, encontrou gradiente não finito em FP16 e foi interrompida. A configuração passou a BF16, cujo suporte foi confirmado na GPU; a repetição usa `--output-dir runs/student-smoke-bf16`.

O modo `full` está disponível para uma época da variante preparada, com acumulação de 16 exemplos por atualização. Deve começar dos pesos originais, em diretório separado do teste curto:

```powershell
.venv/Scripts/python.exe -m cladder_lab.train_student --mode full --variant original --output-dir runs/student-original-full
```

O comando não publica pesos e não chama APIs pagas. Um treino completo ainda exige avaliação do aluno no protocolo congelado, incluindo sua linha de base sem treino. Não misturar resultados do teste de funcionamento com essas comparações. As três variantes do professor dependem de suas saídas reais no treino; os testes automatizados usam apenas fixtures em diretórios temporários.

O teste BF16 concluiu oito atualizações em aproximadamente 25 segundos, com pico alocado de 4.362 MiB, pico reservado de 5.042 MiB e alteração não nula dos adaptadores. Todas as 9.136 linhas cabem no limite: máximo observado de 1.121 tokens. A projeção por tokens indica cerca de 5,3 horas por época completa; é uma estimativa inicial, sujeita a acumulação de gradientes, temperatura e carga do computador.

O treino completo registra cada atualização no log e salva checkpoints a cada 50 atualizações, conservando os dois mais recentes. Se interrompido, confirmar que não há outro processo treinando e retomar com `--resume runs/student-original-full/checkpoints/checkpoint-N`, usando o mesmo `--output-dir`. Código, modelo, dados e template devem continuar compatíveis com o plano original. `sessions.jsonl` e `failures.jsonl` preservam as sessões e falhas; tempos do relatório dizem respeito à sessão concluída, não substituem a soma de todas as sessões ao reportar horas de GPU.

Um lock externo ao diretório impede dois escritores simultâneos, inclusive em retomadas. Após encerramento abrupto, só remover o lock depois de confirmar que o PID registrado não está ativo. Em 03/11/2026, o treino da linha de base foi iniciado com uma época, 9.136 linhas e 571 atualizações previstas, e depois **interrompido a pedido do usuário após 13 atualizações**, sem checkpoint. O [registro da execução](../reports/student_execution_status.json) é um snapshot, não um monitor. Logs permanecem na máquina de origem em `runs/student-original-full.stdout.log` e `runs/student-original-full.stderr.log`, ignorados pelo Git. Não há relatório de conclusão dessa execução. Na máquina do Thiago, iniciar um diretório novo e treinar a partir do modelo original. O início teve um aviso de decodificação de saída de subprocesso do Windows; em seguida foram observados perda e gradiente finitos no treino.

## Fontes de implementação

- [Modelo Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct).
- [Formato prompt–completion do TRL](https://huggingface.co/docs/trl/dataset_formats); o treinador local usa Transformers diretamente.
- [Templates de chat, Transformers 4.57.3](https://huggingface.co/docs/transformers/v4.57.3/en/chat_templating).
- [Trainer, Transformers 4.57.3](https://huggingface.co/docs/transformers/v4.57.3/en/main_classes/trainer).
- [Quantização e LoRA, PEFT 0.18.0](https://huggingface.co/docs/peft/v0.18.0/developer_guides/quantization).

Pendências científicas: avaliação completa dos dois modelos grandes; escolha justificada do professor; racionais reais no treino; três variantes treinadas e avaliadas; comparação com aluno sem treino e linha de base original; anotações humanas e explicabilidade. A preparação e o teste de GPU não substituem essas etapas.
