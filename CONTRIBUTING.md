# Trabalhar em equipe

## Antes de alterar

Leia [README.md](README.md), [estado do projeto](docs/estado-do-projeto.md) e o protocolo da etapa correspondente. Execute `python -m cladder_lab.bootstrap` e `python -m cladder_lab verify` na raiz do clone. A instalação básica não exige GPU, APIs ou anexos privados.

Trabalhe em uma branch própria e mantenha uma tarefa por revisão. Use commits descritivos em português, seguindo o padrão existente, por exemplo `fix: validar entrada do professor antes da exportação`. Antes de integrar, peça revisão a outro integrante e informe o que mudou, a validação feita e as limitações. Não misture dados simulados de testes com resultados de modelos.

## Integridade dos experimentos

Os experimentos usam hashes de código, configuração, prompts e dados. Modificar um arquivo referenciado depois de gerar um plano deve causar rejeição: não é um erro a contornar trocando hashes manualmente.

- **Gerador histórico dos dados:** `dataset.py`, `audit.py`, `__main__.py` e `__init__.py` estão vinculados ao manifesto publicado. `bootstrap.py` restaura arquivos faltantes sem alterar essa evidência.
- **Piloto:** `experiment.py`, `providers.py`, `metrics.py`, prompts, configurações do piloto/modelos e manifesto estão vinculados a `runs/pilot/plan.json`. Preserve solicitações, saídas e revisões antigas.
- **Avaliação principal:** o novo plano registra seus próprios hashes, inclusive o protocolo escrito e os aliases. Não ajustar regras observando o teste.
- **Treino:** o manifesto dos exemplos e o plano do treinador fixam dados, modelo, código e template. Uma retomada deve conservar esses elementos.

Para alterar um protocolo, documente o motivo, implemente uma versão nova quando necessário e use um diretório de execução novo. Preserve a versão capaz de reproduzir os resultados históricos. Alterações apenas em testes, novos módulos independentes e guias de uso normalmente não afetam os arquivos congelados; confira os hashes dos planos existentes.

Nunca usar treino, validação, teste ou reserva de forma intercambiável. Respostas do piloto pertencem à validação e são recusadas pelo importador de treino. A seleção de prompts, parsing e hiperparâmetros deve acontecer na validação. O teste permanece para avaliação final.

## Validação

```powershell
python -m cladder_lab verify
python -m unittest discover -s tests -v
git diff --check
```

Em um clone sem os anexos da professora, um teste de auditoria será pulado. Se as fontes oficiais ou os JSONL não estiverem presentes, outros testes de integração também serão pulados: execute `bootstrap` antes de considerar a revisão completa. Os testes não fazem inferência paga nem treino na GPU. Não há etapa de build, lint externo ou instalação de pacote Python para o fluxo básico.

Alterou instalação ou onboarding? Valide numa cópia limpa, sem `data/raw`, JSONL gerados, `.venv`, `.cache` ou execuções locais. `bootstrap` deve reproduzir os hashes, e `experiment report` deve continuar lendo o piloto. Os dados congelados podem ser reproduzidos com Python 3.11 sem reescrever a versão histórica do manifesto.

## Arquivos e resultados

Versionar código, configurações, testes, documentação e resumos revisados. `runs/pilot/` é a única execução atualmente consolidada no Git. Demais planos, respostas, adaptadores e checkpoints ficam locais; antes de consolidar outra execução, revisar seu conteúdo e definir quais artefatos pequenos devem ser versionados ou disponibilizados à equipe por outro meio.

Não copiar `.venv` entre computadores. Recriar pelo script e pelo lock de dependências. Não enviar segredos em commits, logs, comentários ou planilhas. Variáveis de ambiente e arquivos privados são responsabilidade de cada integrante; `.env` é ignorado e não é lido automaticamente.

O repositório é privado. O responsável deve conceder acesso aos integrantes pelo GitHub; um link sozinho não libera o clone. O projeto não aplica uma licença de redistribuição aos artigos, aos dados e aos modelos de terceiros: respeitar as licenças das fontes e registrar o uso de assistência de IA conforme a especificação da disciplina.
