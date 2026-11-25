# Checkpoint 2 — Reprodução em LLMs grandes

**Disciplina:** Tópicos Avançados em PLN, 2026.2. **Data:** 25/11/2026. Versão em PDF: [checkpoint2.pdf](checkpoint2.pdf).

> **Versão parcial.** Os resultados do DeepSeek-V4-Pro estão completos (900 questões, nas duas formas de pergunta). Os do GLM-5.3 ainda estão sendo coletados e serão incluídos na versão final.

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
| DeepSeek-V4-Pro | Direta | 900 | 55,3 | 45,7 | 68,0 | 52,3 | 59,7 | 52,7 | 53,7 |
| DeepSeek-V4-Pro | CausalCoT | 900 | **84,4** | 96,7 | 87,0 | 69,7 | 83,7 | 83,7 | 86,0 |
| GLM-5.3 | Direta | | *em execução* | | | | | | |
| GLM-5.3 | CausalCoT | | *em execução* | | | | | | |
| GPT-4 (artigo) | Direta | 10.112 | 62,0 | 63,0 | 62,8 | 60,6 | 62,3 | 63,1 | 60,5 |
| GPT-4 (artigo) | CausalCoT | 10.112 | 70,4 | 83,4 | 67,5 | 62,1 | 69,3 | 71,6 | 70,1 |

**Margem de erro.** Com 900 questões, cada porcentagem geral tem margem de erro de cerca de ±2 a ±3 p.p. (intervalo de confiança de 95%). Nas colunas por degrau ou por tipo de história, que usam 300 questões cada, a margem sobe para cerca de ±4 a ±6 p.p. Diferenças menores que isso não devem ser lidas como reais.

### 3.2 O grafo causal desenhado pelo modelo

*Como ler:* "Avaliáveis" são os grafos que nosso leitor automático conseguiu interpretar. "Corretos" são os que ficaram idênticos ao grafo verdadeiro. As demais colunas medem o quanto os grafos se parecem com o verdadeiro: o **F1** vai de 0 a 100 (100 = perfeito); **SHD** e **SID** contam diferenças em relação ao grafo verdadeiro (0 = nenhuma). A última coluna mede se o modelo identificou corretamente o *tipo* de pergunta (passo 2), também de 0 a 100.

| Modelo | Avaliáveis | Corretos | F1 variáveis | F1 setas | SHD | SID | F1 tipo de pergunta |
|---|---:|---:|---:|---:|---:|---:|---:|
| DeepSeek-V4-Pro | 759 de 900 | 754 | 100,0 | 99,9 | 0,007 | 0,00 | 67,1 |
| GLM-5.3 | *em execução* | | | | | | |
| GPT-4 + CausalCoT (artigo) | — | — | 99,3 | 97,0 | — | — | 50,7 |

Os 141 grafos não avaliáveis do DeepSeek foram escritos num formato que o leitor automático não reconheceu. Isso *não* significa que estejam errados, apenas que não puderam ser conferidos.

### 3.3 Grafo certo, resposta certa? (análise de Carvalho et al.)

*Como ler:* cruzamos duas perguntas (o grafo está certo? a resposta final está certa?) e contamos quantas questões caem em cada combinação. Duas casas são especialmente informativas:

- **grafo errado, resposta certa:** o modelo acertou "pelos motivos errados" (por sorte ou por atalho);
- **grafo certo, resposta errada:** o modelo entendeu a estrutura causal, mas errou depois, na fórmula, nos dados ou na conta.

| Modelo | Grafo certo, resposta certa | Grafo certo, resposta errada | Grafo errado, resposta certa | Grafo errado, resposta errada | Não avaliável |
|---|---:|---:|---:|---:|---:|
| DeepSeek-V4-Pro | 640 | **114** | 0 | 5 | 141 (120 com resposta certa) |
| GLM-5.3 | *em execução* | | | | |

### 3.4 O que os resultados do DeepSeek-V4-Pro mostram

1. **Raciocinar em passos ajuda muito.** O acerto sobe de 55,3% (pergunta direta) para 84,4% (CausalCoT): 29 p.p. a mais, muito acima da margem de erro. No artigo, o mesmo roteiro deu ao GPT-4 um ganho de 8,4 p.p.
2. **Quanto mais alto o degrau, mais difícil.** Com CausalCoT, o acerto cai de 96,7% (associação) para 87,0% (intervenção) e 69,7% (contrafactual). É o mesmo padrão que o artigo encontrou com o GPT-4.
3. **O senso comum não parece estar ajudando nem atrapalhando.** Com CausalCoT, o acerto é praticamente o mesmo em histórias de senso comum (83,7%), contrárias a ele (86,0%) e sem sentido (83,7%); as diferenças estão dentro da margem de erro. Para este modelo e esta forma de pergunta, os dados *não* apoiam a hipótese H2 (dependência do vocabulário de senso comum).
4. **O erro aparece depois do grafo, não no grafo.** Dos 759 grafos conferidos, 754 estavam corretos. Mesmo assim, em 114 desses casos a resposta final saiu errada. Ou seja: o modelo entende quem causa quem, mas tropeça nos passos seguintes. Carvalho et al. chamam isso de "gargalo pós-grafo". Não houve nenhum caso de acerto com grafo errado entre os grafos conferidos.
5. **Alguns tipos de pergunta continuam difíceis.** Os piores resultados com CausalCoT foram em *viés de colisor* (40,9%), efeito no grupo tratado, ATT (53,6%), e *ajuste pela porta dos fundos* (61,4%).
6. **Na pergunta direta, o modelo às vezes não obedece ao formato.** Em 38 das 900 questões (4,2%), em vez de responder "Yes" ou "No", o DeepSeek começou a explicar ("Let's break this down…") e foi cortado. Essas respostas contam como erro, o que explica parte do resultado baixo na forma direta.

### 3.5 Primeira análise do GLM-5.3 (preliminar)

> *Análise preliminar, feita com as 803 questões que o GLM-5.3 já tinha respondido nas duas formas (atualizada às 17h31). Para a comparação ser justa, o DeepSeek aparece **nas mesmas 803 questões**. Os degraus estão equilibrados (244 a 281 questões cada) e os três tipos de história estão representados (203 a 300 cada). Os números finais podem mudar um pouco.*

| Modelo (mesmas 803 questões) | Direta | CausalCoT | CausalCoT, degrau 1 | degrau 2 | degrau 3 | Grafos conferidos | Grafos corretos |
|---|---:|---:|---:|---:|---:|---:|---:|
| GLM-5.3 | 66,6 | **87,2** | 95,4 | 91,4 | 73,0 | 525 de 803 | 522 |
| DeepSeek-V4-Pro | 55,4 | 84,6 | 96,8 | 86,3 | 68,4 | 663 de 803 | 658 |

O que já dá para observar:

1. **Com CausalCoT, o GLM-5.3 acerta um pouco mais** (87,2% contra 84,6%). A diferença de 2,6 p.p. está dentro da margem de erro, então ainda não dá para afirmar que um modelo é melhor que o outro. A maior vantagem do GLM está no degrau 2, intervenção (91,4% contra 86,3%), e no degrau 3, contrafactual (73,0% contra 68,4%).
2. **Na pergunta direta, o GLM-5.3 acerta bem mais** (66,6% contra 55,4%). Aqui entra o cuidado da seção 4: o GLM "pensa" antes de responder mesmo na pergunta direta, e o DeepSeek não.
3. **O GLM-5.3 erra mais o formato na pergunta direta.** Em 187 das 803 questões (23%) a resposta não foi só "Yes" ou "No": 61 foram cortadas por tamanho e as outras vieram com texto extra (por exemplo, "No" seguido de comentários). Essas respostas contam como erro. Se ele seguisse o formato, o acerto na forma direta provavelmente seria ainda maior.
4. **O mesmo padrão de "gargalo pós-grafo".** Dos 525 grafos do GLM que conseguimos conferir, 522 estavam corretos, mas 47 desses casos tiveram resposta final errada. Só houve 3 casos de resposta certa com grafo errado.
5. **O leitor automático confere menos grafos do GLM-5.3** (65%, contra 83% do DeepSeek), porque o GLM escreve o grafo em formatos mais variados. As métricas de grafo do GLM valem, portanto, para um subconjunto menor.
6. **O senso comum também não parece pesar no GLM-5.3.** Com CausalCoT: 88,0% em senso comum, 89,0% contra o senso comum e 83,3% sem sentido. A diferença do "sem sentido" está perto da margem de erro.
7. **Também identifica melhor o tipo de pergunta** (F1 de 73,9 contra 66,2) e tem as mesmas dificuldades: viés de colisor (52,6%) e efeitos indiretos (NIE, 57,1%) são os tipos com menos acerto.

## 4. Cuidados ao comparar com o artigo

Os números acima *não* são diretamente comparáveis aos do artigo, por três motivos:

- **Conjunto de perguntas:** usamos 900 questões sem repetições e equilibradas por degrau e tipo de história. O artigo usou todas as 10.112, com outra proporção de tipos de pergunta.
- **Modelos:** o artigo avaliou o GPT-4 (2023); nós avaliamos modelos de 2026, que podem ter sido treinados com mais exemplos desse tipo de problema.
- **"Pensar" antes de responder:** o GLM-5.3 sempre raciocina internamente antes de dar a resposta, até na pergunta direta, porque a API não permite desligar isso. O DeepSeek (configurado sem esse recurso) e o GPT-4 do artigo não fazem isso. Na comparação entre os dois modelos, isso dá uma vantagem potencial ao GLM-5.3.

## 5. Como garantimos que o experimento pode ser repetido

- **Tudo registrado:** cada pergunta enviada e cada resposta recebida estão guardadas na íntegra, com data, tamanho e custo. Antes de começar, o código, os prompts e as configurações foram "congelados" com uma impressão digital (SHA-256); se algo mudar, a execução não continua.
- **Controle de gastos:** antes de cada chamada, o sistema separa o valor máximo que ela pode custar e não deixa o total passar do limite aprovado. Nada é reenviado automaticamente.
- **Um imprevisto do GLM-5.3:** pedimos à API que limitasse o tamanho das respostas, mas o GLM-5.3 não respeita esse limite para o raciocínio interno. Numa pergunta direta limitada a 4.096 unidades de texto (*tokens*), ele devolveu 4.982. Isso fez o custo real passar do valor reservado, e o sistema interrompeu a execução por segurança. Aumentamos a margem reservada para esse modelo, sem mudar nenhuma pergunta, e recomeçamos do zero. A tentativa interrompida (756 avaliações, US$ 1,67) foi guardada como registro.
- **Limpeza de respostas:** às vezes o GLM-5.3 deixa "vazar" marcações internas no texto (como `<|assistant|>` logo depois de "No"). Essas marcações são removidas antes da correção; a resposta original fica guardada. A regra foi definida num teste preliminar com 36 questões de *outro* conjunto (validação), antes de olharmos o teste.
- **Limite do determinismo:** mesmo com a aleatoriedade desligada, os serviços não garantem respostas idênticas em todas as execuções.

## Referências

- Jin, Z. et al. (2023). *CLadder: Assessing Causal Reasoning in Language Models*. NeurIPS.
- Carvalho et al. *Toward Explanations for Causal Reasoning in LLMs: Extending CLadder with Robust Graph-Extraction Evaluation*. UNIFOR.
