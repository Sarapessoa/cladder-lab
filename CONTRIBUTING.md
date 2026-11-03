# Contribuição

Leia o [estado do projeto](docs/estado-do-projeto.md) e o protocolo da etapa antes de alterar o código. Trabalhe em uma branch por tarefa, com commits descritivos em português. Na revisão, informe o que mudou, como foi validado e as limitações.

## Validar

```powershell
python -m cladder_lab.bootstrap
python -m cladder_lab verify
python -m unittest discover -s tests -v
git diff --check
```

Para mudanças de instalação, execute `python scripts/check-clean-clone.py`: ele testa uma cópia limpa, baixa as fontes oficiais e não chama APIs pagas nem inicia treino. O teste do XLSX privado pode ser pulado.

## Preservar os experimentos

- Planos e manifestos fixam hashes de código, dados, prompts e configurações. Não editar hashes manualmente para aceitar mudanças.
- Para alterar um protocolo, preservar a versão anterior e criar uma nova execução em outro diretório. Manter o piloto e suas respostas brutas reproduzíveis.
- Desenvolver prompts, parsing e hiperparâmetros na validação. Não usar teste, reserva ou respostas do piloto como treino.
- Separar dados simulados de testes dos resultados reais. Registrar modelos, versões, custos e horas de GPU.
- Versionar código, configurações, testes e documentação. Revisar os artefatos de cada execução antes de compartilhá-los; não incluir credenciais, ambientes, caches ou checkpoints grandes.

Recriar `.venv` pelo script de instalação ao mudar de máquina. Respeitar as licenças das fontes e declarar o uso de assistência de IA conforme a especificação da disciplina.
