# PC Diagnostic

O PC Diagnostic reúne informações de sistema, processador, memória e
armazenamento para ajudar profissionais de suporte a investigar lentidão
e falta de espaço. A consulta é local, sob demanda e somente leitura.

A P02 disponibiliza o comando `pc-diagnostic` e mantém o serviço Python da
P01. Ainda não há interface gráfica, histórico, persistência ou exportação
de relatórios.

## Instalação para desenvolvimento

Use Python 3.11 ou superior na raiz do repositório. O projeto usa `venv`,
`pip` e setuptools. A única dependência de execução é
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

Se já tiver a `.venv` da P01, repita apenas a instalação editável para
registrar o novo comando. Os caminhos acima dispensam ativação.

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

A P02 foi validada localmente no Windows com Python 3.14.6. A CI está
configurada para Windows e Ubuntu com Python 3.11 a 3.14. O resultado de
cada revisão deve ser conferido no GitHub Actions.

## Documentação

- [Arquitetura e privacidade](docs/architecture.md)
- [Requisitos e escopo da versão inicial](docs/requirements.md)
- [Etapas de desenvolvimento](docs/roadmap.md)

## Licença

Distribuído sob a [licença MIT](LICENSE).
