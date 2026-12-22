# <img src="docs/assets/logo.svg" alt="" width="38" height="38" align="absmiddle"> PC Diagnostic

[![CI da main](https://github.com/alisontrindadedevargas/pc-diagnostic/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/alisontrindadedevargas/pc-diagnostic/actions/workflows/ci.yml)
[![Requer Python 3.11 ou superior](docs/assets/python.svg)](pyproject.toml)
[![Pacotes para Windows x64](docs/assets/windows.svg)](docs/windows.md)
[![Código próprio sob licença MIT](docs/assets/licenca.svg)](LICENSE)

O **PC Diagnostic** é uma aplicação de triagem local para quem usa, mantém ou presta suporte a computadores. Ajuda a investigar lentidão e falta de espaço, identificar componentes e reunir medições em um PDF para atendimento técnico.

**Em avaliação interna · 0.1.0.dev0** — Ainda não há release pública. Para experimentar pelo código-fonte, use Python 3.11 ou superior em um ambiente virtual.

[Manual do usuário](docs/manual.md) · [Solução de problemas](docs/troubleshooting.md) · [Executar pelo código-fonte](#executar-pelo-código-fonte) · [Ver as seis abas](#o-que-investigar) · [Usar o terminal](#terminal) · [Entender a arquitetura](#arquitetura)

[![Diagnóstico sintético concluído com CPU em 28,5%, RAM em 37,5% e volume com 25% de uso](docs/assets/screenshots/diagnostico.png)](docs/assets/screenshots/diagnostico.png)

*Interface real com dados sintéticos. Neste exemplo, a consulta opcional de volumes foi habilitada.*

## O que investigar

| Aba | O que você pode conferir |
| --- | --- |
| **Diagnóstico** | Sistema, tempo ligado, CPU, RAM e volumes opcionais via psutil. O espaço livre não indica saúde física. |
| **Inventário de hardware** | CPU, placa-mãe, BIOS, memória, vídeo e bateria. O extra `inventory` habilita WMI no Windows. Sem ele, a consulta se limita a CPU e bateria. |
| **Monitoramento** | Gráficos de CPU e RAM com extremos da sessão via psutil. Lacunas indicam atrasos ou dados ausentes. |
| **Armazenamento** | Condição SMART e alertas de um disco ATA ou NVMe. Requer `smartctl` e acesso ao disco. Alguns adaptadores são incompatíveis. |
| **Sensores** | Temperatura e rotação com psutil no Linux. No Windows, o LibreHardwareMonitor opcional também pode fornecer tensão e potência. |
| **Relatórios** | Prévia com Qt PDF e exportação na janela. Só usa os resultados selecionados da sessão. |

Uma leitura **completa** responde à consulta solicitada. Uma **parcial** preserva os dados obtidos e pode conter alertas importantes. **Indisponível** indica falta de informação, diferente de zero. O aplicativo não faz reparos automáticos. Uma consulta concluída não descarta outros defeitos nem substitui a avaliação técnica.

### Outras telas com dados sintéticos

Expanda uma aba e selecione a imagem para vê-la em tamanho original.

<details>
<summary>Inventário de hardware · Processador, memória DDR5 e demais componentes de exemplo</summary>

[![Processador, memória DDR5 e demais componentes de exemplo](docs/assets/screenshots/inventario.png)](docs/assets/screenshots/inventario.png)

</details>

<details>
<summary>Monitoramento · Dois minutos de uso simulado da CPU e da RAM, com mínimos e máximos</summary>

[![Dois minutos de uso simulado da CPU e da RAM, com mínimos e máximos](docs/assets/screenshots/monitoramento.png)](docs/assets/screenshots/monitoramento.png)

</details>

<details>
<summary>Armazenamento · Leitura SMART de um NVMe fictício com reserva de 99%</summary>

[![Leitura SMART de um NVMe fictício com reserva de 99%](docs/assets/screenshots/armazenamento.png)](docs/assets/screenshots/armazenamento.png)

</details>

<details>
<summary>Sensores · Temperatura, rotação, tensão e potência simuladas em cinco sensores</summary>

[![Temperatura, rotação, tensão e potência simuladas em cinco sensores](docs/assets/screenshots/sensores.png)](docs/assets/screenshots/sensores.png)

</details>

<details>
<summary>Relatórios · Primeira página do PDF sintético com as cinco seções selecionadas</summary>

[![Primeira página do PDF sintético com as cinco seções selecionadas](docs/assets/screenshots/relatorios.png)](docs/assets/screenshots/relatorios.png)

</details>

## Executar pelo código-fonte

Obtenha uma cópia do [repositório](https://github.com/alisontrindadedevargas/pc-diagnostic) e abra o terminal na raiz, junto ao [pyproject.toml](pyproject.toml). Confira a versão do Python antes de criar a `.venv`. Estes comandos dispensam ativação e abrem a janela sem iniciar coletas.

**Windows · PowerShell**

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[gui,inventory]"
.\.venv\Scripts\python.exe -m pc_diagnostic.gui
```

**Linux · Bash**

```bash
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[gui]"
.venv/bin/python -m pc_diagnostic.gui
```

Para usar só o terminal, troque o argumento de `-e` por `.` ou por `".[inventory]"` para incluir WMI no Windows. O núcleo requer psutil. A janela requer PySide6, pacotes compatíveis com o Python escolhido e bibliotecas gráficas do sistema. Veja [versões e alternativas de execução](docs/consultas.md#ambiente).

### Recebi um pacote interno para Windows x64

Os binários atuais **não têm assinatura digital**. Antes de abrir, [confira a origem e o SHA-256](docs/windows.md#verificar-o-arquivo). Um hash igual confirma a correspondência com a referência, sem autenticar o autor. Se houver dúvida ou divergência, interrompa. Mantenha as proteções do Windows ativas.

- **[Portátil](docs/windows.md)** — Extraia o ZIP inteiro em uma pasta local confiável. Abra `PCDiagnostic.exe` ou execute `.\pc-diagnostic.exe --help` nessa pasta.
- **[Instalador](docs/installer.md)** — Feche a aplicação. O assistente instala para a conta atual, sem elevação, em `%LOCALAPPDATA%\PC Diagnostic`. Cria a entrada de remoção e o atalho no menu Iniciar. O atalho da área de trabalho é opcional.

Ambas as formas incluem o runtime. A homologação em Windows limpo sem Python instalado está pendente.

## Terminal

**A janela começa com os volumes desmarcados. A CLI sem opções consulta volumes.** Se houver suspeita de falha no disco, omita essa leitura. Consultas nativas podem bloquear.

Use `.\.venv\Scripts\pc-diagnostic.exe` no PowerShell ou `.venv/bin/pc-diagnostic` no Bash como comando base (`pc-diagnostic`). O módulo `python -m pc_diagnostic` aceita as mesmas opções com o interpretador do ambiente.

| Opção | Resultado |
| --- | --- |
| `--help` ou `-h` | Mostra a ajuda sem coletar. |
| `--version` | Mostra a versão sem coletar. |
| `--skip-storage` | Consulta sistema, CPU e RAM. |
| `--inventory` | Consulta o inventário sem medir volumes. Incompatível com `--skip-storage`. |
| Sem opções | Executa o diagnóstico com os volumes elegíveis. |

O código de saída **0** inclui ajuda, versão e relatório parcial. **1** indica falha fatal e **2** indica argumentos inválidos. A CLI produz texto. JSON e NDJSON são usados internamente na comunicação com processos auxiliares e na leitura de provedores. Não há opção de saída JSON na CLI.

[Exemplo sintético com build do Windows](docs/consultas.md#exemplo-com-dados-fictícios) · [Uso via Python](docs/consultas.md#uso-via-python)

## Segurança e privacidade

Consulte a [política de segurança](SECURITY.md) antes de comunicar uma possível vulnerabilidade.

- **Coletas locais** — Você inicia as leituras. A aplicação não envia telemetria nem salva medições automaticamente. Revise também qualquer saída do terminal que decidir guardar.
- **Discos** — Mesmo uma leitura SMART pode despertar ou afetar um disco com defeito. Evite repetir consultas se houver risco de perda. A descoberta física anterior só identificou SCSI. A leitura ATA/NVMe ainda carece de homologação física (H1-L01).
- **Sensores no Windows** — O acesso HTTP opcional usa apenas `127.0.0.1`. A versão avaliada do servidor pode ampliar a escuta. Uma conexão local não prova que o servidor está restrito ao computador. Sem confirmação independente de loopback exclusivo, mantenha a integração desligada (H1-L02).
- **PDF** — A exportação exige sua solicitação. O arquivo não tem senha nem criptografia. Os filtros não garantem anonimização. Confira a prévia, escolha uma pasta privada fora da instalação e sem sincronização e compartilhe apenas o necessário por um canal seguro.

Veja a [referência de consultas, interrupção e exportação](docs/consultas.md).

## Arquitetura

A CLI chama os serviços Python diretamente. A janela PySide6 usa processos separados para manter a interface responsiva. O `smartctl` é um processo externo escolhido pelo usuário. A prévia usa resultados já recebidos.

```mermaid
flowchart TD
    CLI["Terminal"] --> S["Serviços de diagnóstico e inventário"]
    GUI["Janela Qt"] --> W["Workers isolados via QProcess"]
    W --> S
    S --> C["Coletores e provedores locais"]
    C --> I["WMI opcional via pywin32"]
    W --> M["Monitoramento e sensores"]
    M --> L["psutil ou HTTP local opcional"]
    GUI --> A["smartctl opcional via QProcess"]
    GUI --> R["Resultados em memória"]
    R --> P["Prévia e PDF local"]
```

Python organiza os modelos e serviços. O psutil fornece métricas do sistema. O Qt desenha a interface e gera o relatório, e o Qt PDF exibe a prévia. No Windows, o PyInstaller monta o portátil. O NSIS apresenta o assistente e um auxiliar C# em .NET Framework verifica e instala os arquivos por usuário.

[Mapa técnico](docs/architecture.md) · [Requisitos](docs/requirements.md) · [Histórico de alterações](CHANGELOG.md) · [Plano de desenvolvimento](docs/roadmap.md)

## Testes e qualidade

Para desenvolvimento, inclua o extra `dev` na instalação editável. No Windows, para testar também a GUI e o inventário, use `.\.venv\Scripts\python.exe -m pip install -e ".[dev,gui,inventory]"`. Execute na raiz com o Python da `.venv`. No Linux, substitua `.\.venv\Scripts\python.exe` por `.venv/bin/python`.

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m pip check
```

No [commit fe7e75d](https://github.com/alisontrindadedevargas/pc-diagnostic/commit/fe7e75d348d9e74f98661cc97a3c63919e6e7a6c), a validação local registrou **723 testes Python** e **10 cenários sintéticos em C#** aprovados. A [execução 50719642602](https://github.com/alisontrindadedevargas/pc-diagnostic/actions/runs/50719642602) do GitHub Actions passou em **11 de 11** verificações. Esses números são históricos.

| Trabalho da [CI](.github/workflows/ci.yml) | Escopo naquela execução |
| --- | --- |
| `test` × 8 | Windows e Ubuntu com Python 3.11, 3.12, 3.13 e 3.14. pytest verifica núcleo e falhas simuladas, CLI e códigos de saída, protocolos e outros testes sem GUI. Ruff verifica código e formatação. |
| `gui` | Windows com Python 3.14. Testes de janela fora da tela, prévia, protocolos e criação do localizador WMI sem consultar hardware. A matriz Linux não testa a GUI. |
| `portable` | Windows x64 com Python 3.14. Montagem e ensaios sintéticos do pacote em pasta separada. |
| `installer` | Windows x64 com Python 3.14. Compilação e ensaios do auxiliar C# com arquivos sintéticos. Não realiza instalação completa. |

[Como separar as suítes](docs/consultas.md#testes-por-grupo) · [Build portátil](docs/windows.md#para-mantenedores) · [Build do instalador](docs/installer.md#para-mantenedores)

## Licença e autoria

[Alison Trindade de Vargas](https://github.com/alisontrindadedevargas) · [Licença MIT do código próprio](LICENSE)

Os componentes de terceiros têm licenças próprias, incluindo os [módulos Qt](https://doc.qt.io/qtforpython-6/licenses.html). A distribuição pública dos binários depende da conclusão da revisão de licenças e componentes.
