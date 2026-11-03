# Estado do projeto

Atualizado em 03/11/2026. Este documento descreve entregas e pendências; os JSON de `reports/` são snapshots, não monitores.

## Etapa 1 — concluída tecnicamente

Dataset CLadder v1.5 conciliado com fontes oficiais, deduplicado e dividido com semente 42. Treino: 4.779; validação: 180; teste: 900; reserva: 3.058. Nenhum ID, enunciado ou grupo história–grafo compartilhado entre treino, validação e teste. Estatísticas e hashes publicados. O checkpoint de uma página ainda precisa dos nomes do grupo e da revisão final de apresentação.

## Etapa 2 — piloto concluído, avaliação principal pendente

GPT-5.4 e DeepSeek-V4-Pro foram usados no piloto de 36 questões de validação, em pergunta direta e CausalCoT: 144 avaliações, 216 chamadas, custo estimado US$ 0,552779. A revisão estrutural atual é a v3. O teste de 900 itens tem executor e plano, mas **zero chamadas executadas e nenhum teto autorizado**. O orçamento de US$ 10 foi exclusivo do piloto.

Faltam executar o teste, completar métricas manuais, comparar com o artigo e decidir o professor. A especificação enumera duas condições apesar de anunciar quatro; a equipe precisa esclarecer as outras duas com a professora. A projeção de US$ 13,82 para as condições explícitas é histórica, não autorização nem cotação.

## Etapa 3 — preparação e teste técnico concluídos; treino completo interrompido

Aluno efetivo: Qwen2.5-1.5B-Instruct, configuração `config/student-local.json`. O candidato de 7B em snapshots anteriores não é o modelo das novas execuções. GPU de origem: RTX 3050 Laptop de 6 GB. Destino planejado: máquina do Thiago, Core Ultra 7, RTX 4050 e 32 GB de RAM, ainda não testada por este projeto.

Há 4.568 questões com explicação original, exportadas em 9.136 linhas. Os 211 itens sem explicação não foram preenchidos. Igualdades numéricas candidatas a inconsistência ficam auditadas, sem correção silenciosa. O importador das três variantes do professor foi implementado e testado com fixtures; **não existem racionais reais do professor no treino**.

O teste técnico BF16 concluiu oito atualizações na RTX 3050. O treino completo da linha de base foi parado por solicitação do usuário após **13 de 571 atualizações**. Não chegou ao primeiro checkpoint, previsto em 50; não existe checkpoint completo para levar ao Thiago. O adaptador do teste de oito passos não deve ser usado como ponto de partida da linha de base científica. Iniciar uma execução nova a partir do modelo original.

Ainda faltam: finalizar a escolha do professor após etapa 2; implementar sua geração no treino com custo e proveniência rastreáveis; gerar os racionais; treinar as três variantes e a linha de base original; implementar a inferência/avaliação local do aluno, incluindo o modelo sem treino. O treinador local não executa essa avaliação automaticamente.

## Etapa 4 e entregas

Foram planejadas perturbações controladas e probing de representações para H1 e H2. Anotações independentes, no mínimo 100 erros e experimentos de explicabilidade continuam pendentes. Os formulários preparados não são anotações concluídas. Artigo SBC, slides e apresentação final ainda não foram produzidos.

## Qual informação prevalece

Para o estado atual, usar este documento e os relatórios das execuções identificadas. O relatório de dados e as configurações antigas são evidências históricas e podem mencionar pendências já resolvidas. Não modificar esses arquivos apenas para atualizar sua narrativa se estiverem fixados por hashes.

Para reproduzir em outra máquina, usar [primeiros-passos.md](primeiros-passos.md). O código deve estar publicado na revisão clonada; arquivos locais ignorados pelo Git não são transferidos por `git push`.
