# Etapa 3 — Dados e treino

Instalação e comandos de execução: [primeiros-passos.md](primeiros-passos.md). Estado das entregas: [estado-do-projeto.md](estado-do-projeto.md).

## Configuração

Aluno: Gemma 3 4B Instruct (`google/gemma-3-4b-it`), revisão `093f9f388b31de276ce2de164bdc2081324b9767`, com 4.300.079.472 parâmetros, incluindo o codificador de imagem. A configuração efetiva está em [student-local.json](../config/student-local.json). O Qwen2.5 (7B e 1.5B) é histórico.

**Ambiente pendente:** o modelo é restrito. Antes do primeiro uso, é preciso aceitar a licença Gemma no Hugging Face e fazer login na máquina da GPU (`HF_TOKEN` ou `hf auth login`). As bibliotecas fixadas (Transformers 4.57.3) suportam o Gemma 3. A arquitetura, porém, é `Gemma3ForConditionalGeneration` (texto e imagem), e o carregamento só com texto via `AutoModelForCausalLM` precisa ser confirmado no teste curto. O teste BF16 descrito nesta página foi feito com o Qwen2.5-1.5B.

O treinador usa QLoRA com NF4, dupla quantização, computação BF16, LoRA nas camadas lineares, lote unitário e checkpointing de gradientes. Exige as versões de bibliotecas fixadas e suporte CUDA/BF16. O professor será escolhido após a etapa 2.

## Linha de base com explicações originais

Após o bootstrap:

```powershell
python -m cladder_lab.distillation prepare
python -m cladder_lab.distillation verify
```

Saída: `runs/student-data/`. Das 4.779 questões de treino, 4.568 têm explicações e geram **9.136 linhas**, duas por questão. Os 211 itens sem explicação são registrados separadamente; todos pertencem à consulta `backadj`, ausente dessa linha de base. Nenhum item de validação, teste ou reserva entra no treino.

Cada linha tem `prompt` e `completion` conversacionais e metadados de auditoria. A primeira supervisiona os seis passos; a segunda usa esses passos como contexto e supervisiona apenas a resposta Yes/No. A perda ignora os tokens do prompt e do padding.

A serialização preserva o conteúdo original e reorganiza seus campos: `step0` e `step1` no passo 1; tipo de consulta dos metadados no passo 2; `step2` no passo 3; `step4` no passo 4; `step3` no passo 5; `step5` e `end` no passo 6. A resposta final vem do gabarito de treino.

## Auditoria das explicações

O verificador calcula igualdades numéricas literais com frações exatas, tolerando arredondamento do resultado. Não executa código do dataset nem julga expressões simbólicas ou validade causal.

Foram verificadas 3.765 igualdades: 2.608 foram marcadas para revisão. Outras 28.204 igualdades ficaram sem julgamento; 74 explicações têm o campo de dados vazio. Essas marcações não provam erro no gabarito e podem refletir arredondamento dos valores escritos. Os detalhes estão em `original/arithmetic-audit.jsonl`. Nenhum alvo foi corrigido ou excluído; uma versão corrigida deverá ser tratada como variante separada.

## Variantes do professor

O importador produz: **sem filtro semântico**, **resposta correta** e **resposta e grafo corretos**. A elegibilidade mínima exige racional completo e resposta binária válida. Na primeira variante, respostas erradas do professor são preservadas. A terceira exige os mesmos nós, DAG e SHD dirigido zero; SID zero sozinho não basta. Falhas de parsing são auditadas e ficam fora da terceira variante.

```powershell
python -m cladder_lab.distillation prepare --teacher-dir runs/teacher --output-dir runs/student-data-with-teacher
```

O bundle deve conter:

- `manifest.json`: `phase: teacher_train`, `model` igual a um candidato configurado, `dataset_manifest_sha256`, `prompt_sha256` para os prompts CausalCoT/final e `results_sha256`.
- `results.jsonl`: uma avaliação CausalCoT por questão, no esquema de resultados do projeto, acrescida de `input_sha256`, respostas completas normalizadas e modelos retornados.

São recusados IDs externos ao treino, duplicatas, entradas divergentes e outros modelos/prompts. O processo de geração deve preservar chamadas brutas, datas e custos. O importador não gera racionais nem escolhe o professor.

Cada variante publica seus IDs, distribuições e auditoria. `common-support-ids.json` identifica o suporte comum com a linha de base. Comparações devem considerar diferenças de tamanho, distribuição e número de atualizações.

## Execução e avaliação

O teste curto usa quatro sequências longas de cada etapa e oito atualizações. Verifica perda finita, atualização dos adaptadores e memória. No teste BF16 realizado, o pico alocado foi de 4.362 MiB; as sequências preparadas tiveram até 1.121 tokens. Nenhuma sequência é truncada silenciosamente.

O treino completo usa uma época, acumulação de 16 exemplos e checkpoints a cada 50 atualizações, mantendo os dois mais recentes. Planos, código, versões, dados e template são registrados. Retomadas exigem compatibilidade e ausência de outro processo ativo. `sessions.jsonl` e `failures.jsonl` preservam o histórico; somar os tempos das sessões ao reportar horas de GPU.

A comparação científica exige aluno sem treino, aluno com explicações originais e as três variantes do professor, avaliados pelo protocolo da etapa 2. Um teste curto ou perda de treino não demonstra desempenho no teste.

## Referências de implementação

- [Gemma 3 4B Instruct](https://huggingface.co/google/gemma-3-4b-it)
- [Templates de chat](https://huggingface.co/docs/transformers/v4.57.3/en/chat_templating) e [Trainer](https://huggingface.co/docs/transformers/v4.57.3/en/main_classes/trainer), Transformers 4.57.3
- [Quantização e LoRA, PEFT 0.18.0](https://huggingface.co/docs/peft/v0.18.0/developer_guides/quantization)
