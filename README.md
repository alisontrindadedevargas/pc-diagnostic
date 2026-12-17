# PC Diagnostic

O PC Diagnostic reúne informações de sistema, processador, memória e
armazenamento para ajudar profissionais de suporte a investigar lentidão
e falta de espaço. A consulta é local, sob demanda e somente leitura.

A P04-A acrescenta um inventário de hardware sob demanda. O terminal e
o serviço Python continuam disponíveis sem Qt. O diagnóstico existente
funciona sem o extra de inventário. Não há histórico, telemetria ou
exportação de relatórios.

## Instalação para desenvolvimento

Use Python 3.11 ou superior na raiz do repositório. O projeto usa `venv`,
`pip` e setuptools. A única dependência de execução do núcleo é
[psutil](https://pypi.org/project/psutil/7.2.2/) na faixa `>=7.2.2,<8`.
A versão mínima foi validada localmente e a próxima versão principal
depende de revisão. O extra `dev` instala pytest e Ruff.

### Windows com PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\pc-diagnostic.exe --help
.\.venv\Scripts\python.exe -m pc_diagnostic --skip-storage
```

### Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/pc-diagnostic --help
.venv/bin/python -m pc_diagnostic --skip-storage
```

Os caminhos acima dispensam ativação. Em um ambiente existente, repita a
instalação editável para registrar os comandos.

## Interface gráfica opcional

Na raiz do repositório, com o ambiente virtual ativo, execute

```text
python -m pip install -e ".[dev,gui]"
python -m pc_diagnostic.gui
```

Também é possível iniciar pelo comando `pc-diagnostic-gui`. Para uso sem
as ferramentas de desenvolvimento, instale apenas `".[gui]"`. No PowerShell
sem ativação, use os caminhos completos dos executáveis da pasta local.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev,gui]"
.\.venv\Scripts\pc-diagnostic-gui.exe
```

1. A janela abre sem consultar o equipamento. **Incluir armazenamento**
   começa desmarcado. Ative a opção somente se desejar consultar volumes.
2. Selecione **Executar diagnóstico**. Use Tab para navegar e Espaço para
   acionar o controle em foco. Reduza a largura para ler em uma coluna.
3. Use **Cancelar** ou Esc para interromper. Após 60 segundos, a janela
   solicita o encerramento do processo automaticamente. Uma chamada
   bloqueada no sistema pode atrasar a saída. O fechamento da janela e
   uma nova execução dependem da confirmação do fim do processo.
4. Confira o horário em UTC e as ocorrências. Dados ausentes aparecem
   como `Indisponível`. Uma tentativa sem resultado mantém a última leitura
   identificada como anterior. O uso elevado não comprova defeito físico.

O extra usa [PySide6](https://pypi.org/project/PySide6/6.12.1/) na faixa
`>=6.12.1,<6.13`. A versão inicial tem wheel Windows x64 compatível com
o CPython 3.14 local. A faixa aceita correções dessa série e reserva a
próxima versão secundária para revalidação. Confira a disponibilidade de
wheels e das bibliotecas gráficas do sistema antes de usar outra plataforma.

## Inventário de hardware

No Windows, com a `.venv` ativa, execute na raiz do repositório

```powershell
python -m pip install -e ".[dev,gui,inventory]"
pc-diagnostic --inventory
python -m pc_diagnostic --inventory
```

Os dois últimos comandos são equivalentes. Para usar apenas o terminal,
instale `python -m pip install -e ".[inventory]"`. Para consultar na
janela, abra `pc-diagnostic-gui`, escolha **Inventário de hardware**
e pressione **Consultar hardware**. Abrir ou trocar de aba não inicia
consultas. Apenas uma coleta pode estar ativa. O botão **Cancelar**, a
tecla Esc e o limite de 60 segundos valem para as duas áreas da janela.
Na CLI, a consulta é síncrona e pode demorar se o provedor não responder.

O inventário mostra processadores, placa-mãe, BIOS, módulos de memória,
adaptadores gráficos e bateria. O resultado parcial identifica as
limitações por grupo. Uma consulta sem resposta válida na GUI mantém o
resultado anterior identificado. A velocidade configurada é reproduzida
na unidade documentada pelo WMI. Não serve para deduzir o clock físico
ou a taxa efetiva da memória.

O extra instala [pywin32](https://pypi.org/project/pywin32/312/) somente
no Windows. Sem ele, a consulta avançada indica a dependência ausente.
Fora do Windows, indica os grupos sem suporte. Em ambos os casos tenta
obter um resumo agregado da CPU e dados da bateria. O inventário não mede
discos. Combinar `--inventory` com `--skip-storage` é inválido e retorna 2.
Inventários completos e parciais retornam 0. Falhas fatais conhecidas
retornam 1.

Para uso programático

```python
from pc_diagnostic.services.inventory import run_inventory

inventory = run_inventory()
print(inventory.partial, inventory.memory.status)
```

As consultas são locais e de leitura. O projeto não pede privilégios
administrativos, instalação global do COM ou drivers. Consulte as
[fontes e limitações do inventário](docs/architecture.md#inventário-de-hardware)
antes de interpretar ou compartilhar o resultado.

## Uso no terminal

Com a `.venv` ativa, use qualquer uma das formas abaixo. Sem ativação,
substitua o comando ou o interpretador pelo caminho indicado para seu sistema.

| Comando | Resultado |
| --- | --- |
| `pc-diagnostic` | Consulta os quatro grupos e apresenta o resultado em português. |
| `pc-diagnostic --skip-storage` | Executa apenas as consultas de sistema, CPU e memória. |
| `pc-diagnostic --help` ou `pc-diagnostic -h` | Mostra as opções sem iniciar o diagnóstico. |
| `pc-diagnostic --version` | Mostra a versão instalada sem carregar os coletores. |
| `python -m pc_diagnostic` | Executa a mesma interface e aceita as mesmas opções. |

**Se um disco estiver com problemas, use `--skip-storage`.** Consultas
nativas de armazenamento podem demorar ou bloquear. Não há limite
garantido para a duração total. Capacidade e ocupação não indicam a saúde
física do disco.

O aviso aparece em `stderr` antes da coleta. O relatório vai para `stdout`,
sem cores ou sequências de controle. A CLI emite texto UTF-8 quando a
saída é redirecionada. Para guardar o texto por redirecionamento do shell,
execute `pc-diagnostic --skip-storage > diagnostico.txt`. O arquivo pode
conter detalhes do equipamento. Revise-o antes de compartilhar.

### Exemplo com dados fictícios

```text
PC Diagnostic 0.1.0.dev0
Coleta em 02/01/2026 03:04:05 UTC
Diagnóstico completo

[Sistema]
  Sistema operacional      Windows
  Versão do sistema        10.0
  Versão do Python         3.14.6
  Arquitetura do Python    AMD64
  Tempo de atividade       1 dia e 02:03:04

[Processador]
  Modelo                   Exemplo
  Núcleos físicos          4
  Processadores lógicos    8
  Frequência               3200,0 MHz
  Uso da CPU               12,5%

[Memória]
  Total                    16,00 GiB
  Disponível               10,00 GiB
  Uso da memória           37,5%

[Armazenamento]
  Volume 1 (C:)
  Sistema de arquivos      NTFS
  Total                    256,00 GiB
  Utilizado                64,00 GiB
  Disponível               192,00 GiB
  Uso do volume            25,0%
  Capacidade e uso não indicam a saúde física do disco.

[Ocorrências]
  Nenhuma ocorrência registrada.
```

Uma métrica ausente aparece como `Indisponível`. Um uso de 0% é uma
medição válida. O diagnóstico parcial preserva os outros resultados e
lista as ocorrências. A omissão solicitada de armazenamento é indicada
separadamente, mesmo se outra seção estiver incompleta.

### Códigos de saída

| Código | Significado |
| --- | --- |
| 0 | Relatório produzido, inclusive parcial ou com armazenamento omitido. Ajuda e versão também retornam 0. |
| 1 | Falha fatal de execução. As falhas operacionais conhecidas têm mensagem segura em `stderr`. |
| 2 | Argumentos inválidos. Consulte `pc-diagnostic --help`. |

No PowerShell, confira `$LASTEXITCODE`. No Bash, use `echo $?` logo após o comando.

## Uso via Python

```python
from pc_diagnostic.services.diagnostic import run_diagnostic

report = run_diagnostic(skip_storage=True)
print(report.collected_at, report.storage_skipped)
```

`run_diagnostic()` mantém as quatro consultas por padrão. O relatório em
memória preserva capacidades em bytes e percentuais do psutil. A CLI
converte as capacidades para GiB. A CPU usa uma amostra de 100 ms.

O serviço não transmite nem grava resultados automaticamente. No Windows,
o terminal pode mostrar a letra das unidades elegíveis. A classificação
`DRIVE_FIXED` pode incluir discos externos. No Linux, a identificação é
genérica e o filtro pode excluir volumes locais quando a montagem ou a
identidade do dispositivo for incerta.

## Testes e qualidade

Com a `.venv` ativa, execute na raiz do projeto.

```text
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m pip check
```

Os testes simulam as consultas explícitas. Ao ser importado, o próprio
psutil pode ler tempos de CPU para se inicializar. A suíte não publica
essas medições. Para a integração real, execute a CLI somente em uma
máquina autorizada.

Para testar separadamente, use `python -m pytest --ignore=tests/gui` para
o núcleo, a CLI e o protocolo, ou `python -m pytest tests/gui` após instalar
o extra gráfico. Os testes de janela usam o plugin `offscreen` por padrão.

A P04-A foi exercitada localmente no Windows com Python 3.14.6, PySide6
6.12.1, psutil 7.2.2 e pywin32 312. A matriz sem Qt mantém Windows e Ubuntu
com Python 3.11 a 3.14 sem instalar o extra de inventário. O trabalho
gráfico no Windows com Python 3.14 também instala esse extra e instancia
o localizador WMI sem consultar componentes. Os testes simulam os dispositivos.
As nove verificações
da P03 passaram. A execução remota da P04-A ainda não foi validada.

## Documentação

- [Arquitetura e privacidade](docs/architecture.md)
- [Requisitos e escopo da versão inicial](docs/requirements.md)
- [Etapas de desenvolvimento](docs/roadmap.md)

## Licença

O código do projeto mantém a [licença MIT](LICENSE). O PySide6 tem
[licenciamento próprio](https://pypi.org/project/PySide6/6.12.1/), com
opções LGPLv3, GPLv2, GPLv3 e comercial. Antes de redistribuir, verifique
os [termos dos componentes Qt](https://doc.qt.io/qtforpython-6/licenses.html)
e de terceiros incluídos na distribuição.
