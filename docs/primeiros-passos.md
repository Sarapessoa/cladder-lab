# Entrada de novos integrantes

## Acesso e primeira execução

O repositório é privado: solicitar ao responsável acesso no GitHub antes de clonar. Instalar Git e Python 3.11 ou superior. Para manter o mesmo ambiente de treino já validado, preferir Python 3.11; a preparação básica também foi usada com Python 3.14.

Em uma máquina nova, por exemplo a do Thiago, abra o PowerShell no diretório onde quer guardar o projeto (o padrão da equipe é `D:\Projetos`) e execute:

```powershell
git clone https://github.com/Sarapessoa/cladder-lab.git
cd cladder-lab
python --version
python -m cladder_lab.bootstrap
python -m cladder_lab verify
python -m unittest discover -s tests -v
```

Se o comando `python` não existir, confira a instalação ou use `py -3.11` nos comandos básicos. Não é necessário copiar a pasta pessoal de outro integrante, instalar o T3/Codex ou fornecer chaves de API. Executar a partir da raiz evita erros de localização de módulos e arquivos.

O bootstrap obtém o CSV e o ZIP oficiais nas revisões fixadas em `config/dataset.json`. Downloads são verificados por SHA-256. Os textos não são traduzidos. Os anexos originais da professora ficam fora do Git; o relatório de sua auditoria já está versionado.

**Resultado esperado:** `passed: True`, treino 4.779, validação 180, teste 900 e zero sobreposição de grupos, enunciados ou IDs. Um teste relativo ao XLSX pode ser pulado no clone porque os anexos privados não estão presentes. Se vários testes de integração forem pulados, conferir se o bootstrap foi concluído.

## Por que há um bootstrap próprio

O manifesto histórico fixa os arquivos e registra Python 3.14.5 e os módulos presentes quando o dataset foi preparado. Rodar o gerador legado diretamente hoje produz um novo manifesto, mesmo quando as questões são iguais; isso invalida os hashes do piloto.

`bootstrap` regenera em uma pasta temporária, compara **todos os hashes dos artefatos** com a referência e instala apenas os arquivos faltantes. Mantém o manifesto original e registra o Python efetivamente usado em `runs/setup/receipt.json`. Arquivos locais divergentes são recusados, não sobrescritos. Se os dados já estiverem corretos, a execução é idempotente e não precisa de rede.

Use `python -m cladder_lab.bootstrap --offline` quando `data/raw/` já contiver as fontes verificadas. Não editar hashes para fazer o verificador passar. Para criar um novo protocolo de dados, usar o gerador legado com `--output` e `--reports` apontando para diretórios novos e documentar a versão; isso não substitui a referência do experimento atual.

## O que dá para fazer sem dinheiro ou GPU

- Reproduzir os dados e os relatórios do piloto, executar testes, revisar código e documentação.
- Preparar o plano dos 900 itens com `python -m cladder_lab.evaluation plan`.
- Preparar os dados da linha de base com `python -m cladder_lab.distillation prepare`.
- Revisar os problemas de explicações originais e planejar anotações/explicabilidade.

O plano do teste fica em `runs/test/` somente na máquina em que foi gerado. Pode ser recriado em outro clone com o mesmo código. A chamada `evaluation run` exige autorização de orçamento e credenciais, e não faz parte da instalação. O estado atual não autoriza novas chamadas pagas.

## Preparar a máquina com GPU

As instruções abaixo foram validadas em Windows x64 e RTX 3050 de 6 GB. A RTX 4050 da máquina do Thiago deve ser testada com a mesma configuração antes de um treino longo. Instalar um driver NVIDIA compatível com o runtime CUDA 12.8 e [uv pelo procedimento oficial](https://docs.astral.sh/uv/getting-started/installation/). O script não instala nem altera o driver de vídeo.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup-student.ps1
```

O script cria `.venv` com Python 3.11.15, instala PyTorch CUDA e as dependências fixadas, restaura os dados e prepara a linha de base. Downloads do ambiente e, posteriormente, dos pesos do modelo consomem vários GB; o cache e `.venv` não são versionados. Os pesos só são baixados ao iniciar o treinador. O modelo vem de uma revisão fixa do Hugging Face.

Para conferir CUDA sem começar treino:

```powershell
.venv/Scripts/python.exe -c "import torch; print(torch.__version__); print(torch.cuda.is_available()); print(torch.cuda.is_bf16_supported())"
```

Os dois últimos valores devem ser `True`. O teste curto vem depois:

```powershell
.venv/Scripts/python.exe -m cladder_lab.train_student --mode smoke --output-dir runs/thiago-smoke
```

O sucesso produz `runs/thiago-smoke/report.json` com `status: completed`, oito atualizações e mudança efetiva de parâmetros. Em caso de falha, preservar o diretório e ler `failure.json`. Ao testar uma correção, usar outro `--output-dir`; não apagar evidências para reutilizar o nome.

Após verificar o teste curto, iniciar uma época completa dos dados originais, em primeiro plano:

```powershell
.venv/Scripts/python.exe -u -m cladder_lab.train_student --mode full --variant original --output-dir runs/thiago-original-full
```

O treino iniciado na outra máquina foi interrompido antes do primeiro checkpoint. Na máquina do Thiago, começar do modelo original; não copiar o adaptador do teste curto para continuar a linha de base. Manter o computador ligado, conectado à energia e sem suspensão durante o treino. A conclusão gera `report.json` e `adapter/`; os checkpoints ficam em `checkpoints/checkpoint-N`.

Para retomar **uma execução sua que tenha checkpoint**, manter os mesmos dados, código, configuração e diretório, verificar que não existe processo ativo e acrescentar `--resume runs/thiago-original-full/checkpoints/checkpoint-N`. Não copiar `.venv` ou um arquivo `.run.lock` de outra máquina. Ver [protocolo de treino](destilacao-etapa3.md) para custos de GPU, logs e limitações.

## Credenciais quando a equipe autorizar chamadas

O executor lê `OPENAI_API_KEY` e `DEEPSEEK_API_KEY` do ambiente, ou arquivos de texto privados indicados por `--openai-key-file` e `--deepseek-key-file`. Arquivos `.env` não são lidos automaticamente. Não colocar as chaves em `config/`, JSONL, Git ou mensagens da equipe. Cada integrante pode trabalhar no código sem ter essas credenciais.

## Problemas frequentes

- **`No module named cladder_lab`:** entrar na raiz do clone e usar o Python pretendido.
- **Arquivo de dados ausente:** executar `bootstrap`, não copiar os 900 exemplos históricos para substituir o teste atual.
- **Hash divergente:** conferir `git status` e `git diff`; restaurar somente a versão correta após entender a alteração. Não recalcular hashes manualmente nem apagar os resultados anteriores.
- **Plano alterado após edição legítima:** preservar a execução e criar um plano novo em outro diretório para o novo protocolo. O piloto histórico depende dos módulos/configurações congelados.
- **Ambiente `.venv` com outro Python:** criar um ambiente Python 3.11 separado, seguindo as versões fixadas; não reutilizar uma `.venv` de outro computador.
- **CUDA indisponível ou BF16 não suportado:** conferir GPU, driver, Python e instalação do wheel CUDA. O treinador não faz fallback silencioso para CPU.
- **Diretório de execução não vazio:** é uma proteção contra sobrescrever resultados. Usar nome novo para outro experimento; para retomada real, fornecer um checkpoint da mesma execução.
- **Lock remanescente:** só remover após confirmar que o PID registrado não está ativo. Não remover um lock de um processo em execução.
- **Avisos de symlink no Windows:** o cache funciona usando cópias e pode ocupar mais espaço; não exigimos privilégios de administrador ou alteração do sistema para isso.

## Próxima tarefa de cada integrante

Consultar [estado-do-projeto.md](estado-do-projeto.md) antes de escolher uma tarefa. O checkpoint 1 tem rascunho; a etapa 2 precisa de orçamento e esclarecimento dos prompts; a etapa 3 tem treinador e importador, mas ainda não tem gerador do professor nem avaliador local do aluno. Combinar a divisão de responsabilidades com o grupo e seguir [CONTRIBUTING.md](../CONTRIBUTING.md).
