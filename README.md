# cladder-lab

Trabalho de Tópicos Avançados em PLN (2026.2): avaliação de raciocínio causal no CLadder, destilação para um modelo aberto e explicabilidade.

## Começar

Requisitos: Git, Python 3.11 ou superior e acesso ao repositório privado. Execute na raiz do clone:

```powershell
git clone https://github.com/Sarapessoa/cladder-lab.git
cd cladder-lab
python -m cladder_lab.bootstrap
python -m cladder_lab verify
python -m unittest discover -s tests -v
```

O fluxo básico não exige GPU, bibliotecas externas ou chaves de API. `bootstrap` baixa as fontes oficiais e reproduz os dados preservando o manifesto histórico. Use `--offline` se as fontes já estiverem em `data/raw/`. O comando legado `prepare` regrava o manifesto; use-o somente para criar outra versão dos dados em diretórios separados.

Um teste de auditoria pode ser pulado por depender do XLSX privado. Os demais testes de integração exigem o bootstrap concluído.

## Documentação

- [Instalação GPU, execução e retomada](docs/primeiros-passos.md)
- [Estado das etapas e pendências](docs/estado-do-projeto.md)
- [Como contribuir](CONTRIBUTING.md)
- [Especificação da disciplina](docs/Especificacao_Trabalho_TopAvancPLN_2026_resumido.pdf)
- [Etapa 1: metodologia](docs/metodologia-etapa1.md), [estatísticas](reports/dataset_report.md) e [checkpoint](docs/checkpoint1.md)
- [Modelos e recursos](docs/modelos-e-recursos.md)
- [Etapa 2: piloto](docs/piloto-etapa2.md), [avaliação principal](docs/avaliacao-etapa2.md) e [métricas estruturais](docs/metricas-estruturais.md)
- [Etapa 3: dados e treino](docs/destilacao-etapa3.md)
- [Checkpoint 2: resultados](docs/checkpoint2.md) e [diretrizes das próximas fases](docs/proximas-fases.md)
- [Etapa 4: explicabilidade](docs/explicabilidade-etapa4.md)

## Organização

`cladder_lab/` contém o código; `config/`, as configurações; `prompts/`, os prompts; `tests/`, os testes; `requirements/` e `scripts/`, o ambiente de treino.

O manifesto, as listas de IDs e o piloto consolidado em `runs/pilot/` são versionados. Dados brutos, JSONL regenerados, novas execuções, pesos, `.venv` e caches ficam fora do Git. `reports/` contém registros de execuções, não monitores em tempo real.

Credenciais devem ficar em variáveis de ambiente ou arquivos privados. `.env` não é carregado automaticamente. Novas chamadas pagas exigem orçamento próprio; não fazem parte da instalação.
