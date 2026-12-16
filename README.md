# PC Diagnostic

O PC Diagnostic é um projeto de código aberto para diagnóstico local de
computadores. O objetivo é ajudar profissionais de suporte a investigar
problemas como lentidão e falta de espaço em disco.

Uma triagem pode exigir a consulta de várias ferramentas do sistema. O
núcleo reúne os dados em um resultado em memória e indica quais consultas
ficaram indisponíveis.

## Estado atual

A P01 oferece uma função Python para consultar sistema, CPU, memória e
volumes locais sob demanda. Não há comando de terminal, interface gráfica,
persistência ou exportação. A importação do pacote não inicia o diagnóstico.

## Tecnologias e requisitos

- Python 3.11 ou superior é o requisito declarado. A validação local da P01
  foi feita com Python 3.14.6 no Windows.
- O projeto usa `venv` para isolar o ambiente, `pip` para instalar o pacote
  e setuptools para empacotá-lo.
- A única dependência de execução é [psutil](https://pypi.org/project/psutil/7.2.2/)
  na faixa `>=7.2.2,<8`. O limite inferior corresponde à versão validada
  localmente e o superior reserva a próxima versão principal para revisão.
- O extra `dev` inclui pytest para testes e Ruff para lint e formatação.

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

Em um ambiente POSIX, use `python3 -m venv .venv` e substitua
`.\.venv\Scripts\python.exe` por `.venv/bin/python` nos demais comandos.

## Uso via Python

No interpretador do ambiente virtual, execute uma consulta de leitura.
O exemplo imprime somente o estado das coletas.

```python
from pc_diagnostic.services.diagnostic import run_diagnostic

report = run_diagnostic()
for section in ("system", "cpu", "memory", "storage"):
    issues = [item for item in report.issues if item.field.split(".")[0] == section]
    print(section, "com limitações" if issues else "OK")
```

O resultado inclui a hora de início em UTC, o sistema e sua versão,
arquitetura, tempo de atividade em segundos, modelo e contagens da CPU,
frequência em MHz, uso global da CPU, memória total e disponível e uso
de volumes locais. As capacidades ficam em bytes e os usos em porcentagem.
A CPU exige uma amostra bloqueante de 100 ms. A duração total do diagnóstico
não tem limite garantido. Uma consulta nativa de armazenamento pode demorar
ou bloquear se o dispositivo estiver com falha.

Um valor ausente aparece como `None`. Um uso de 0% é uma medição válida.
Confira `report.issues` para distinguir ausência de informação, acesso
negado e falha operacional. Os identificadores de volume valem apenas na
consulta atual. Capacidade e uso **não indicam a saúde física do disco**.
No Windows, `DRIVE_FIXED` também pode incluir dispositivos externos. No
Linux, a coleta prioriza resultados parciais e pode omitir volumes locais
legítimos quando não consegue confirmar sua identidade e visibilidade.

O serviço não transmite nem grava os resultados. As restrições de
privacidade, os filtros de volumes e os limites por plataforma estão
descritos na [arquitetura](docs/architecture.md).

## Testes e qualidade

Na raiz do repositório, execute os testes unitários, as duas verificações do
Ruff e a validação das dependências. Os testes simulam as consultas
explícitas dos coletores. Ao ser importado, o próprio psutil pode ler
tempos de CPU para se inicializar. A suíte não publica essas medições.

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m pip check
```

Para a integração local, use o exemplo Python acima em uma máquina autorizada.
Essa consulta real fica fora da suíte de testes. A CI está configurada para
Windows e Ubuntu com Python 3.11 a 3.14. A matriz representa a cobertura
planejada e cada execução deve ser conferida no GitHub Actions.

## Documentação

- [Arquitetura e privacidade](docs/architecture.md)
- [Requisitos e escopo da versão inicial](docs/requirements.md)
- [Etapas de desenvolvimento](docs/roadmap.md)

## Licença

Distribuído sob a [licença MIT](LICENSE).
