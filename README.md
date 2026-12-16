# PC Diagnostic

O PC Diagnostic é um projeto de código aberto para diagnóstico local de
computadores. O objetivo é ajudar profissionais de suporte a investigar
problemas como lentidão e falta de espaço em disco.

Hoje, uma triagem pode exigir a consulta de várias ferramentas do sistema.
A proposta é reunir as principais informações em uma visão consistente,
indicando também quais dados ficaram indisponíveis.

## Estado atual

A etapa P00 prepara o pacote Python, os testes e a documentação. O pacote
pode ser instalado e importado. Ainda não há coleta de dados, comando de
diagnóstico ou interface gráfica.

## Tecnologias e requisitos

- Python 3.11 ou superior é o requisito declarado. A validação local da P00
  foi feita com Python 3.14.6 no Windows.
- O projeto usa `venv` para isolar o ambiente, `pip` para instalar o pacote
  e setuptools para empacotá-lo. A P00 não tem dependências de execução.
- O extra `dev` inclui pytest para testes e Ruff para lint e formatação.
- O plano prevê um núcleo em Python compartilhado pelas futuras interfaces
  de terminal e gráfica.

## Instalação para desenvolvimento

Na raiz do repositório, execute no PowerShell com o Python desejado
disponível como `python`. Os comandos usam diretamente o interpretador do
ambiente virtual e dispensam a ativação.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

A instalação editável permite alterar o código em `src/pc_diagnostic/` sem
reinstalar o pacote. Repita o comando do pip se mudar as dependências em
`pyproject.toml`.

## Testes e qualidade

Execute os comandos na raiz do repositório. O teste verifica se o pacote
instalado pode ser importado. As duas verificações do Ruff preservam os
arquivos.

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

## Documentação

- [Arquitetura e privacidade](docs/architecture.md)
- [Requisitos e escopo da versão inicial](docs/requirements.md)
- [Etapas de desenvolvimento](docs/roadmap.md)

## Licença

Distribuído sob a [licença MIT](LICENSE).
