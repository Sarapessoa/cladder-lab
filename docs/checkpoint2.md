# Checkpoint 2 — Reprodução em LLMs grandes

**Disciplina:** Tópicos Avançados em PLN, 2026.2. **Data:** 25/11/2026, atualizado em 29/11/2026 com os primeiros resultados do aluno (seção 6). Versão em PDF: [checkpoint2.pdf](checkpoint2.pdf). Slides: [checkpoint2-slides.pdf](checkpoint2-slides.pdf).

## Resumo

Avaliamos GLM-5.3 e DeepSeek-V4-Pro nas 900 questões de teste do CLadder, com pergunta direta e com o roteiro CausalCoT. **Com CausalCoT, os dois acertam cerca de 85%** (GLM-5.3: 85,6%; DeepSeek-V4-Pro: 84,4%), bem acima dos 70,4% do GPT-4 no artigo original. A diferença entre os dois não é estatisticamente significativa. Nos dois, o acerto cai do degrau 1 (associação) para o degrau 3 (contrafactual), como no artigo. Os modelos quase sempre desenham o grafo causal correto, mas ainda erram a resposta em parte desses casos: o erro está *depois* do grafo. **Professor escolhido: DeepSeek-V4-Pro.** Pelo critério definido antes do experimento, o empate técnico foi desfeito pelo número de grafos corretos.

**Atualização (29/11/2026).** O aluno, Gemma 3 4B Instruct, acerta 50,2% com CausalCoT sem treino, praticamente o mesmo que responder sempre "Yes" (51,3%). Depois do ajuste com as explicações originais do CLadder, chega a 57,4%, um ganho significativo (p = 0,003), mas ainda longe dos modelos grandes.

## 1. O que este checkpoint responde

O CLadder é um conjunto de perguntas de *sim ou não* sobre causa e efeito. Cada pergunta descreve uma pequena situação com probabilidades (por exemplo, "fumar afeta câncer") e pede uma conclusão. As perguntas estão divididas em três **degraus** de dificuldade, que seguem a Escada da Causalidade de Pearl:

- **Degrau 1, associação:** "o que costuma acontecer junto?" (correlações e probabilidades condicionais);
- **Degrau 2, intervenção:** "o que acontece se eu *forçar* uma variável?" (efeitos causais);
- **Degrau 3, contrafactual:** "o que *teria* acontecido se tivesse sido diferente?".

No artigo original (Jin et al., 2023), o GPT-4 acertou 62% das perguntas. Com o **CausalCoT**, um roteiro que pede ao modelo para raciocinar em seis passos (montar o grafo causal, identificar o tipo de pergunta, escrever a fórmula, extrair os dados, deduzir e calcular), ele chegou a 70%.

**Neste checkpoint**, repetimos esse experimento com dois modelos grandes atuais e respondemos três perguntas:

1. Quanto cada modelo acerta, no total e em cada degrau?
2. O raciocínio guiado (CausalCoT) melhora o resultado, como no artigo?
3. Quando o modelo erra, o problema está no grafo causal que ele desenha (passo 1) ou nos passos seguintes? Para isso usamos a análise "grafo × resposta" proposta por Carvalho et al.

## 2. Como o experimento foi feito

**Perguntas.** Usamos as 900 questões de teste definidas no Checkpoint 1: 300 de cada degrau. Em cada degrau, um terço das histórias segue o *senso comum* ("chuva molha a rua"), um terço o *contraria* ("a rua molhada causa chuva") e um terço usa *palavras sem sentido* ("zory afeta qixy"). Assim dá para ver se o modelo raciocina de fato ou só repete o que já "sabe" do mundo.

**Duas formas de perguntar.**

- **Direta:** o modelo recebe a pergunta e responde só "Yes" ou "No".
- **CausalCoT:** o modelo segue os seis passos do artigo e, numa segunda mensagem, dá a resposta final "Yes" ou "No".

**Modelos.**

| | GLM-5.3 | DeepSeek-V4-Pro |
|---|---|---|
| Como foi acessado | API da Z.ai | API da DeepSeek |
| Tamanho | 753 bilhões de parâmetros (~40 bi ativos por vez) | 1,6 trilhão (~49 bi ativos por vez) |
| Aleatoriedade | desligada (temperatura 0) | desligada (temperatura 0) |
| "Pensa" antes de responder? | **sim**, no nível mais baixo; a API não permite desligar | não |

**Como contamos acertos.** Uma resposta só vale se for exatamente "Yes" ou "No". Se o modelo escreve outra coisa, é cortado por exceder o limite de texto ou se recusa a responder, contamos como **erro**. A regra é a mesma para os dois modelos, para que nenhum seja favorecido.

**Como avaliamos o grafo.** No passo 1 do CausalCoT o modelo desenha o **grafo causal**: quais variáveis existem e quem causa quem (setas). Comparamos esse grafo com o grafo verdadeiro da questão. Ele só é considerado **correto** se tiver exatamente as mesmas variáveis e as mesmas setas, na mesma direção.

## 3. Resultados

### 3.1 Quanto cada modelo acerta

*Como ler:* cada número é a porcentagem de acertos. "Geral" considera as 900 questões; as demais colunas mostram o mesmo resultado separado por degrau ou por tipo de história. Para comparação, as duas últimas linhas trazem os números do GPT-4 no artigo original.

| Modelo | Pergunta | Questões | Geral | Degrau 1 | Degrau 2 | Degrau 3 | Senso comum | Sem sentido | Contra o senso comum |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| GLM-5.3 | Direta | 900 | 65,4 | 74,0 | 72,7 | 49,7 | 62,3 | 60,7 | 73,3 |
| GLM-5.3 | CausalCoT | 900 | **85,6** | 95,0 | 90,7 | 71,0 | 88,0 | 79,7 | 89,0 |
| DeepSeek-V4-Pro | Direta | 900 | 55,3 | 45,7 | 68,0 | 52,3 | 59,7 | 52,7 | 53,7 |
| DeepSeek-V4-Pro | CausalCoT | 900 | **84,4** | 96,7 | 87,0 | 69,7 | 83,7 | 83,7 | 86,0 |
| GPT-4 (artigo) | Direta | 10.112 | 62,0 | 63,0 | 62,8 | 60,6 | 62,3 | 63,1 | 60,5 |
| GPT-4 (artigo) | CausalCoT | 10.112 | 70,4 | 83,4 | 67,5 | 62,1 | 69,3 | 71,6 | 70,1 |

**Margem de erro.** Com 900 questões, cada porcentagem geral tem margem de erro de cerca de ±2 a ±3 p.p. (intervalo de confiança de 95%). Nas colunas por degrau ou por tipo de história, que usam 300 questões cada, a margem sobe para cerca de ±4 a ±6 p.p. Diferenças menores que isso não devem ser lidas como reais.

**Os dois modelos são diferentes?** Comparamos os dois questão a questão (teste de McNemar, que olha só as questões em que um acertou e o outro errou):

- **Com CausalCoT:** o GLM-5.3 acertou 82 questões que o DeepSeek errou, e o DeepSeek acertou 72 que o GLM errou. A diferença **não é significativa** (p = 0,47). Na prática, os dois empatam.
- **Na pergunta direta:** o GLM-5.3 é significativamente melhor (242 contra 151; p < 0,001). Mas o GLM "pensa" antes de responder e o DeepSeek não (seção 4), então essa vantagem não é uma comparação justa entre modelos.

### 3.2 O grafo causal desenhado pelo modelo

*Como ler:* "Avaliáveis" são os grafos que nosso leitor automático conseguiu interpretar. "Corretos" são os que ficaram idênticos ao grafo verdadeiro. As demais colunas medem o quanto os grafos se parecem com o verdadeiro: o **F1** vai de 0 a 100 (100 = perfeito); **SHD** e **SID** contam diferenças em relação ao grafo verdadeiro (0 = nenhuma). A última coluna mede se o modelo identificou corretamente o *tipo* de pergunta (passo 2), também de 0 a 100.

| Modelo | Avaliáveis | Corretos | F1 variáveis | F1 setas | SHD | SID | F1 tipo de pergunta |
|---|---:|---:|---:|---:|---:|---:|---:|
| GLM-5.3 | 606 de 900 | 603 | 100,0 | 99,9 | 0,005 | 0,00 | 74,5 |
| DeepSeek-V4-Pro | 759 de 900 | 754 | 100,0 | 99,9 | 0,007 | 0,00 | 67,1 |
| GPT-4 + CausalCoT (artigo) | — | — | 99,3 | 97,0 | — | — | 50,7 |

Grafos "não avaliáveis" foram escritos num formato que o leitor automático não reconheceu (GLM: 247; DeepSeek: 135), vieram incompletos ou ficaram sem o passo 1 (GLM: 47, quase todos respostas cortadas por tamanho; DeepSeek: 6). Isso *não* significa que estejam errados, apenas que não puderam ser conferidos.

### 3.3 Grafo certo, resposta certa? (análise de Carvalho et al.)

*Como ler:* cruzamos duas perguntas (o grafo está certo? a resposta final está certa?) e contamos quantas questões caem em cada combinação. Duas casas são especialmente informativas:

- **grafo errado, resposta certa:** o modelo acertou "pelos motivos errados" (por sorte ou por atalho);
- **grafo certo, resposta errada:** o modelo entendeu a estrutura causal, mas errou depois, na fórmula, nos dados ou na conta.

| Modelo | Grafo certo, resposta certa | Grafo certo, resposta errada | Grafo errado, resposta certa | Grafo errado, resposta errada | Não avaliável |
|---|---:|---:|---:|---:|---:|
| GLM-5.3 | 544 | **59** | 3 | 0 | 294 (223 com resposta certa) |
| DeepSeek-V4-Pro | 640 | **114** | 0 | 5 | 141 (120 com resposta certa) |

### 3.4 O que os resultados mostram

1. **Raciocinar em passos ajuda muito.** Com CausalCoT, o acerto sobe 20 p.p. no GLM-5.3 (65,4% → 85,6%) e 29 p.p. no DeepSeek (55,3% → 84,4%). No artigo, o mesmo roteiro deu ao GPT-4 um ganho de 8,4 p.p.
2. **Com CausalCoT, os dois modelos empatam.** 85,6% contra 84,4%, sem diferença estatística (p = 0,47). Os dois superam com folga os 70,4% do GPT-4 no artigo, mas a comparação com o artigo é aproximada (seção 4).
3. **Quanto mais alto o degrau, mais difícil.** Com CausalCoT, o acerto cai de ~95% (associação) para ~87–91% (intervenção) e ~70% (contrafactual) nos dois modelos. É o mesmo padrão que o artigo encontrou com o GPT-4. Contrafactuais continuam sendo o ponto fraco.
   - **Por que o DeepSeek cai no degrau 2?** Quase só por causa das perguntas de ajuste pela "porta dos fundos" (*backdoor*), em que ele acertou 61% (35 de 57) e o GLM, 100%. Essas perguntas pedem para escolher o método certo, não para fazer uma conta. O DeepSeek desenha o grafo correto (55 de 57), mas reconhece o tipo de pergunta em só 4 dos 57 casos: tenta calcular um efeito e responde quase no chute. Sem esse tipo, o acerto dele no degrau 2 seria de cerca de 93%. São poucas questões (margem de cerca de ±13 p.p.), então isso precisa ser confirmado na análise manual.
4. **O erro aparece depois do grafo, não no grafo.** Quando o grafo pôde ser conferido, ele estava correto em mais de 99% dos casos (GLM: 603 de 606; DeepSeek: 754 de 759). Mesmo assim, a resposta final saiu errada em 59 casos no GLM e 114 no DeepSeek. Ou seja: os modelos entendem quem causa quem, mas tropeçam na fórmula, nos dados ou na conta. Carvalho et al. chamam isso de "gargalo pós-grafo". Casos de acerto "pelos motivos errados" quase não aparecem (3 no GLM, 0 no DeepSeek).
5. **Senso comum e hipótese H2.** No DeepSeek, o acerto com CausalCoT é praticamente o mesmo nos três tipos de história (83,7% a 86,0%). No GLM-5.3, as histórias com **palavras sem sentido** são mais difíceis: 79,7%, contra 88,0% (senso comum) e 89,0% (contra o senso comum). Essas diferenças, de 8 a 9 p.p., passam da margem de erro (cerca de ±6 p.p.). Isso não confirma H2 no sentido de "o modelo segue o senso comum", porque as histórias que *contrariam* o senso comum não foram mais difíceis. O que aparece é uma sensibilidade a nomes de variáveis desconhecidos. Vale investigar na etapa 4.
6. **Os tipos de pergunta que mais variam.** Com CausalCoT, o GLM-5.3 acerta muito mais em ajuste pela "porta dos fundos" (*backdoor*: 100% contra 61,4%) e no efeito sobre o grupo tratado (ATT: 77,3% contra 53,6%). O DeepSeek vai melhor em contrafactuais determinísticos (78,3% contra 69,6%) e efeitos indiretos (NIE: 70,5% contra 57,4%). Viés de colisor é difícil para os dois (59,1% e 40,9%).
7. **Obedecer ao formato da resposta.** Na pergunta direta, o GLM-5.3 deu resposta inválida em 224 de 900 questões (25%): 80 cortadas por tamanho e as demais com texto extra além de "Yes"/"No". O DeepSeek deu 38 (4%), quando começou a explicar e foi cortado. Com CausalCoT, o GLM-5.3 teve 44 raciocínios cortados por tamanho; o DeepSeek, nenhum. Todas essas respostas contam como erro.

### 3.5 Respostas inválidas

Toda resposta fora do formato contou como erro, com a mesma regra para os dois modelos. A tabela mostra quantas foram e por quê.

| Modelo | Pergunta | Inválidas | Cortadas por tamanho | Com texto extra |
|---|---|---:|---:|---:|
| GLM-5.3 | Direta | **224 (25%)** | 80 | 144 |
| GLM-5.3 | CausalCoT | 44 (5%) | 44 | 0 |
| DeepSeek-V4-Pro | Direta | 38 (4%) | 38 | 0 |
| DeepSeek-V4-Pro | CausalCoT | **0** | 0 | 0 |

- **GLM-5.3, pergunta direta:** às vezes escreveu "No" seguido de comentários (texto extra); em outras, o raciocínio interno passou do limite e a resposta foi cortada.
- **GLM-5.3, CausalCoT:** os 44 casos são raciocínios longos demais, que bateram no limite de 8.192 *tokens* antes de chegar à resposta.
- **DeepSeek, pergunta direta:** começou a explicar ("Let's break this down…") e foi cortado no limite de 32 *tokens*.

**Análise complementar: acerto só entre as respostas válidas.**

| | Acerto (todas as 900) | Acerto só entre as válidas |
|---|---:|---:|
| GLM-5.3, direta | 65,4% | **87,1%** (589 de 676) |
| DeepSeek-V4-Pro, direta | 55,3% | 57,8% (498 de 862) |
| GLM-5.3, CausalCoT | 85,6% | **90,0%** (770 de 856) |
| DeepSeek-V4-Pro, CausalCoT | 84,4% | 84,4% (760 de 900) |

Quando responde no formato pedido, o GLM-5.3 acerta muito. O que derruba o resultado dele é não obedecer ao formato. **O resultado oficial continua sendo o que conta as inválidas como erro.** Olhar só as válidas pode enganar, porque as respostas que saíram do formato podem ser justamente as das questões mais difíceis. Esta tabela é uma análise complementar, não o resultado principal.

### 3.6 Escolha do professor

**Critério, definido antes do experimento:** maior acerto com CausalCoT nas 900 questões; em caso de empate técnico, o modelo com mais grafos corretos.

- Acerto com CausalCoT: GLM-5.3 85,6% × DeepSeek-V4-Pro 84,4%. **Empate técnico** (p = 0,47).
- Grafos corretos: **DeepSeek-V4-Pro 754** × GLM-5.3 603.

**Professor: DeepSeek-V4-Pro.** Há também razões práticas a favor: o raciocínio dele fica todo visível no texto, sem "pensamento oculto" que o aluno não veria; ele obedece melhor ao formato; e seus grafos são conferidos com mais frequência. Este último ponto importa para a variante de destilação "resposta e grafo corretos", que só pode usar explicações cujo grafo foi conferido.

## 4. Cuidados ao comparar com o artigo

Os números acima *não* são diretamente comparáveis aos do artigo, por três motivos:

- **Conjunto de perguntas:** usamos 900 questões sem repetições e equilibradas por degrau e tipo de história. O artigo usou todas as 10.112, com outra proporção de tipos de pergunta.
- **Modelos:** o artigo avaliou o GPT-4 (2023); nós avaliamos modelos de 2026, que podem ter sido treinados com mais exemplos desse tipo de problema.
- **"Pensar" antes de responder:** o GLM-5.3 sempre raciocina internamente antes de dar a resposta, até na pergunta direta, porque a API não permite desligar isso. O DeepSeek (configurado sem esse recurso) e o GPT-4 do artigo não fazem isso. Na comparação entre os dois modelos, isso dá uma vantagem potencial ao GLM-5.3, especialmente na pergunta direta.

## 5. Como garantimos que o experimento pode ser repetido

- **Tudo registrado:** cada pergunta enviada e cada resposta recebida estão guardadas na íntegra, com data, tamanho e custo. Antes de começar, o código, os prompts e as configurações foram "congelados" com uma impressão digital (SHA-256); se algo mudar, a execução não continua.
- **Controle de gastos:** antes de cada chamada, o sistema separa o valor máximo que ela pode custar e não deixa o total passar do limite aprovado. Nada é reenviado automaticamente.
- **Um imprevisto do GLM-5.3:** pedimos à API que limitasse o tamanho das respostas, mas o GLM-5.3 não respeita esse limite para o raciocínio interno. Numa pergunta direta limitada a 4.096 unidades de texto (*tokens*), ele devolveu 4.982. Isso fez o custo real passar do valor reservado, e o sistema interrompeu a execução por segurança. Aumentamos a margem reservada para esse modelo, sem mudar nenhuma pergunta, e recomeçamos do zero. A tentativa interrompida (756 avaliações, US$ 1,67) foi guardada como registro.
- **Limpeza de respostas:** às vezes o GLM-5.3 deixa "vazar" marcações internas no texto (como `<|assistant|>` logo depois de "No"). Essas marcações são removidas antes da correção; a resposta original fica guardada. A regra foi definida num teste preliminar com 36 questões de *outro* conjunto (validação), antes de olharmos o teste.
- **Custo:** avaliação final US$ 10,58 (3.600 avaliações); piloto do GLM-5.3 US$ 0,31; tentativa interrompida US$ 1,67. Total: **US$ 12,56**.
- **Limite do determinismo:** mesmo com a aleatoriedade desligada, os serviços não garantem respostas idênticas em todas as execuções.

## 6. Atualização: primeiros resultados do aluno (29/11/2026)

Depois do checkpoint, treinamos o aluno, o **Gemma 3 4B Instruct**, com QLoRA nas explicações originais do CLadder (variante `original`, 4.779 questões de treino). As explicações do professor ainda não foram geradas, então este é o ponto de partida da etapa 3, não a destilação. O aluno sem treino e o treinado foram avaliados nas mesmas 900 questões de teste, com os mesmos prompts e a mesma regra de correção da seção 2. Os dois rodaram na mesma máquina (RTX 4090 alugada), com vLLM e decodificação gulosa.

| Modelo | Direta | CausalCoT |
|---|---:|---:|
| Sempre responder "Yes" | 51,3 | 51,3 |
| Gemma 3 4B sem treino | 49,4 | 50,2 |
| Gemma 3 4B treinado (variante `original`) | 50,2 | **57,4** |
| DeepSeek-V4-Pro (professor, seção 3) | 55,3 | 84,4 |

**O que os resultados mostram:**

1. **Sem treino, o aluno não supera o chute.** Nas duas formas de perguntar, ele fica abaixo de responder sempre "Yes".
2. **O treino ajuda só com CausalCoT.** O acerto sobe 7,2 p.p. (50,2% → 57,4%), uma diferença significativa (McNemar exato, p = 0,003). Na pergunta direta, a diferença não é significativa (49,4% → 50,2%; p = 0,83).
3. **O aluno aprendeu a estrutura do raciocínio.** Depois do treino, ele desenha o grafo correto em 522 das 900 questões (sem treino: 61) e identifica o tipo de pergunta em 467 (sem treino: 91). Mesmo assim, o acerto final continua longe dos ~85% dos modelos grandes.
4. **Repetições contam como erro.** Em 85 questões (9%), o aluno treinado repete passos ("Step90, Step91…") até o limite de 4.096 *tokens* e não chega à resposta. Pela regra da seção 2, essas questões contam como erro.

**Custo e máquina.** O treino completo levou 48 minutos e as duas avaliações, 45 minutos, numa RTX 4090 alugada no RunPod (US$ 0,89/h): US$ 0,85 de treino e US$ 1,41 de avaliação. O treino precisou de 9,9 GB de memória, mais do que os 6 GB da GPU local da equipe.

**Próximos passos do aluno:** gerar as explicações do professor, treinar e avaliar as três variantes (sem filtro, só resposta correta, resposta e grafo corretos) e rodar a menor versão do Gemma 3 sem treino como referência de modelo fraco, como pediu a professora.

## Referências

- Jin, Z. et al. (2023). *CLadder: Assessing Causal Reasoning in Language Models*. NeurIPS.
- Carvalho et al. *Toward Explanations for Causal Reasoning in LLMs: Extending CLadder with Robust Graph-Extraction Evaluation*. UNIFOR.
