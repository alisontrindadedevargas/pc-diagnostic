# Arquitetura

## Mapa técnico

Os caminhos da aplicação partem de [src/pc_diagnostic](../src/pc_diagnostic).
A [visão geral](../README.md#arquitetura) mostra onde os fluxos se separam.

| Assunto | Onde acompanhar a execução |
| --- | --- |
| [Diagnóstico](#execução-sob-demanda) e [volumes](#seleção-conservadora-de-volumes) | `services/diagnostic.py` coordena os coletores. `models.py` representa os resultados. |
| [Terminal](#interface-de-terminal) | `cli/main.py` interpreta argumentos, chama os serviços e define a saída. |
| [Janela e workers](#janela-e-processo-de-diagnóstico) | `gui/window.py` organiza as seis abas. `gui/controller.py` controla os processos, prazos e exclusão entre operações. |
| [Inventário](#inventário-de-hardware) | `services/inventory.py` coordena os provedores em `inventory/`. |
| [Monitoramento](#monitoramento-em-tempo-real) e [sensores](#sensores-de-hardware) | Cada pacote tem worker persistente, protocolo e sessão. A GUI mantém os extremos e o histórico limitado. |
| [SMART](#saúde-de-discos-físicos) | `storage_health/` valida comandos e interpreta a saída do `smartctl` externo. |
| [Relatórios](#relatórios-técnicos) | `reports/` projeta os resultados em memória. `gui/reports.py` controla seleção, prévia e gravação. |
| [Pacotes e testes](#empacotamento-e-testes) | [tools/windows](../tools/windows) reúne o build, os ensaios e o instalador. |

## Execução sob demanda

A função `pc_diagnostic.services.diagnostic.run_diagnostic()` importa os
coletores ao ser chamada, registra o início em UTC e consulta sistema,
CPU, memória e, por padrão, armazenamento, em sequência. Cada chamada cria um
`DiagnosticReport` independente. Importar o pacote ou a função não carrega
as sondas do psutil nem inicia a consulta.

| Componente | Responsabilidade |
| --- | --- |
| `models.py` | Define dataclasses imutáveis para dados e ocorrências. |
| `collectors/` | Isola leituras do sistema e diferenças entre plataformas. |
| `collectors/_read.py` | Classifica falhas esperadas de consultas individuais e de coletores. |
| `services/diagnostic.py` | Reúne os resultados e as ocorrências em memória. |
| `cli/main.py` | Interpreta os argumentos, obtém as versões e executa o serviço. |
| `cli/formatter.py` | Recebe o relatório e as versões para produzir texto em português. |
| `gui/app.py` e `gui/__main__.py` | Iniciam a janela somente a pedido e orientam a instalação se faltar Qt. |
| `gui/window.py` e `gui/widgets.py` | Organizam os controles e cartões, inclusive a transição para uma coluna. |
| `gui/theme.py`, `gui/presentation.py` e `formatting.py` | Definem a identidade visual, as ocorrências e as unidades compartilhadas com o PDF. |
| `gui/controller.py` | Coordena sinais de um QProcess por execução e o temporizador. |
| `gui/worker.py` e `gui/protocol.py` | Chamam o serviço e transferem o resultado validado sem importar Qt. |

## Janela e processo de diagnóstico

`python -m pc_diagnostic.gui` e `pc-diagnostic-gui` usam a mesma inicialização.
O pacote gráfico por si só não importa Qt. A janela não coleta ao abrir.
Ao executar, o controlador inicia `sys.executable -I -m pc_diagnostic.gui.worker`
com uma única opção interna. Por precaução, o padrão gráfico equivale a
`run_diagnostic(skip_storage=True)`. A CLI e o serviço mantêm seus padrões.

O [modo isolado do Python](https://docs.python.org/3.14/using/cmdline.html#cmdoption-I)
impede a inclusão automática do diretório atual na busca de módulos,
ignora `PYTHONPATH` e as demais variáveis `PYTHON*` na inicialização e
exclui o diretório de pacotes do usuário. Assim, um pacote homônimo no
diretório de trabalho ou em `PYTHONPATH` não substitui o worker por essas vias.
O projeto deve estar instalado no ambiente do interpretador da GUI.
A instalação editável na `.venv` continua válida.

O isolamento se aplica ao início do worker. O processo mantém as permissões
do usuário e continua confiando no interpretador, nos pacotes instalados,
nos [arquivos `.pth`](https://docs.python.org/3.14/library/site.html) processados
nesse ambiente e no código-fonte da instalação editável. A opção `-I`
não verifica a integridade desses arquivos nem restringe o acesso ao sistema.

O processo separado isola as chamadas síncronas, sem duplicar coletores
ou depender da entrega de eventos Qt dentro de uma chamada nativa. O
controlador lê a saída por sinais e só aceita o resultado após saída normal
com código zero. Um erro de início dispensa o sinal de conclusão. Cancelar,
fechar a janela ou atingir o limite de 60 segundos solicita o encerramento
com `QProcess.kill()`. Um pedido durante a inicialização é atendido quando
o processo inicia. A janela continua processando eventos até a confirmação
de saída. O sistema operacional pode atrasar essa confirmação.

Enquanto houver um processo ativo, inclusive durante o encerramento, uma
nova solicitação é recusada. Cada temporizador pertence ao processo da
respectiva coleta. Os callbacks verificam a identidade do processo e o
controlador agenda sua liberação após a saída. Um resultado válido,
inclusive parcial, substitui o painel anterior. Durante nova coleta ou
após falha, a janela identifica os dados anteriores e conserva seu horário.

### Protocolo local

O filho escreve em stdout um único objeto JSON UTF-8, com `version` igual
a 1 e `report` correspondente ao modelo. O instante é ISO 8601 em UTC,
as tuplas são listas e as ausências são `null`. A validação nas duas pontas
confere campos obrigatórios, chaves duplicadas, tipos, intervalos, letras
de unidade e numeração dos volumes. O pai também verifica a opção de
armazenamento solicitada. A resposta tem limite de 256 KiB, 128 volumes e
512 ocorrências para limitar o trabalho de leitura e criação de controles.
Uma resposta inválida, truncada ou acima dos limites é descartada por inteiro.

O canal de erro é descartado e o filho sinaliza falhas por código de saída.
A interface usa texto simples e mensagens locais, sem reproduzir exceções
ou caminhos recebidos. Não há arquivo intermediário, conexão de rede,
histórico persistente ou consulta periódica.

## Inventário de hardware

`pc_diagnostic.services.inventory.run_inventory()` produz um
`InventoryReport` imutável com o horário inicial em UTC e seis seções.
Cada seção contém uma tupla de registros e um estado. Não há dependência
de Qt, execução de `run_diagnostic()` ou medição de discos nesse fluxo.
O diagnóstico mantém os contratos da P03. A função `cpu_identity()`
compartilha as leituras de nome e contagens sem amostrar a utilização.

O pacote `inventory/` separa modelos, normalização, provedores Windows
e portável, protocolo e processo de coleta. A apresentação em português
compartilha rótulos e unidades, com renderizadores próprios em
`cli/inventory.py` e `gui/inventory.py`. A CLI aceita `--inventory` ou
`--skip-storage` de maneira mutuamente exclusiva. Ajuda e versão dispensam
carregamento de COM e psutil.

### Fontes e campos autorizados

O extra `inventory` condiciona [pywin32](https://pypi.org/project/pywin32/312/)
ao Windows. O projeto adota `>=312,<313` para limitar a integração à
compilação verificada com wheel CPython 3.14 para Windows x64. A próxima
compilação requer nova validação. A instalação segue as
[instruções do projeto](https://github.com/mhammond/pywin32) sem executar
o script de pós-instalação global na máquina.

O provedor inicializa COM na thread de consulta e libera sua inicialização
ao terminar. Usa automação dinâmica diretamente, sem PowerShell.
[ConnectServer](https://learn.microsoft.com/windows/win32/wmisdk/swbemlocator-connectserver)
recebe o destino fixo `.` e o namespace `root\CIMV2`.
[ExecQuery](https://learn.microsoft.com/windows/win32/wmisdk/swbemservices-execquery)
percorre resultados WQL em uma direção, com retorno semissíncrono.
O provedor solicita e lê exclusivamente as propriedades da tabela.

| Grupo e referência Microsoft | Propriedades WMI | Interpretação |
| --- | --- | --- |
| [Win32_Processor](https://learn.microsoft.com/windows/win32/cimwin32prov/win32-processor) | `Name`, `Manufacturer`, `NumberOfCores`, `NumberOfLogicalProcessors`, `SocketDesignation`, `MaxClockSpeed`, `L2CacheSize`, `L3CacheSize` | Um registro por processador informado, soquete declarado, máximo em MHz e caches em KB. |
| [Win32_BaseBoard](https://learn.microsoft.com/windows/win32/cimwin32prov/win32-baseboard) | `Manufacturer`, `Product`, `Version` | Fabricante, modelo e revisão informados. |
| [Win32_BIOS](https://learn.microsoft.com/windows/win32/cimwin32prov/win32-bios) | `Manufacturer`, `SMBIOSBIOSVersion`, `ReleaseDate` | Data civil da versão em formato CIM, sem conversão de fuso nem inferência de UEFI ou Legacy. |
| [Win32_PhysicalMemory](https://learn.microsoft.com/windows/win32/cimwin32prov/win32-physicalmemory) | `Capacity`, `Manufacturer`, `PartNumber`, `SMBIOSMemoryType`, `ConfiguredClockSpeed`, `DeviceLocator` | Capacidade em bytes convertida para GiB na tela, código da peça e posição do módulo. Apenas módulos retornados, sem estimar slots vazios. |
| [Win32_VideoController](https://learn.microsoft.com/windows/win32/cimwin32prov/win32-videocontroller) | `Name`, `AdapterCompatibility`, `DriverVersion` | Nome, fabricante informado e driver por adaptador. Provedores sem WDDM podem devolver dados imprecisos. VRAM não é consultada. |

Para o tipo de memória, o [SMBIOS 3.8, estrutura 17, seção 7.18.2](https://www.dmtf.org/sites/default/files/standards/documents/DSP0134_3.8.0.pdf)
define os códigos hexadecimais 12, 13, 14, 18, 1A, 1B–1E, 22 e 23
para DDR, DDR2, DDR2 FB-DIMM, DDR3, DDR4, LPDDR até LPDDR4, DDR5 e LPDDR5,
respectivamente. Códigos sem tradução mantêm o número quando válido.
O WMI documenta `ConfiguredClockSpeed` em MHz. A especificação SMBIOS
moderna descreve a velocidade configurada em MT/s. Mostramos o número
do WMI na unidade declarada por essa API e identificamos a fonte.
Não há divisão por dois, multiplicação ou cálculo de taxa efetiva.
Zero e a sentinela 65535 deixam essa velocidade indisponível.

### Bateria e suporte por plataforma

O [psutil.sensors_battery()](https://psutil.readthedocs.io/stable/#psutil.sensors_battery)
pode devolver `None` tanto por ausência como por falta de dados. O provedor
portável registra esse caso como indisponível e diferencia função ausente,
erro de leitura e estimativa desconhecida. Preserva `percent`, `power_plugged`
e `secsleft` quando válidos. O tempo em segundos é exibido como HH:MM:SS.

No Windows a leitura direta de
[SYSTEM_POWER_STATUS](https://learn.microsoft.com/windows/win32/api/winbase/ns-winbase-system_power_status)
por GetSystemPowerStatus preserva distinções que o psutil pode perder.
`BatteryFlag` 128 identifica ausência e 255 indica estado desconhecido.
`ACLineStatus` 0 e 1 distinguem alimentação pela bateria e externa.
`BatteryLifePercent` inclui 0% legítimo. `BatteryLifeTime` igual a
0xFFFFFFFF indica estimativa desconhecida. Em alimentação externa
nenhuma autonomia é calculada. A informação é do sistema como um todo.
Não se avaliam desgaste ou saúde da bateria.

Sem pywin32 ou fora do Windows, as seções WMI indicam a dependência
ausente ou a plataforma sem suporte. A bateria é consultada de forma
independente. Se não houver registros WMI de CPU, um resumo agregado
do núcleo pode acompanhar o estado da consulta. Esse resumo não
atribui as contagens a um soquete físico.

### Falhas, privacidade e isolamento

Falhas de propriedade preservam as demais leituras. Uma enumeração
interrompida conserva os registros já lidos e marca a seção como parcial.
Um resultado vazio indica indisponibilidade. Ausência confirmada de bateria
é um estado válido. As consultas não pedem números de série, UUIDs,
identificadores de dispositivos, usuários, nomes de computador, MACs,
chaves ou caminhos. Textos de fabricante passam por limites, filtros de
placeholders e padrões de risco. O slot aceita apenas formatos conhecidos.
Essas regras conservadoras podem omitir dados legítimos e não garantem
a identificação de todo texto arbitrário inserido por um fabricante.

As cinco modalidades de coleta e a aba Relatórios compartilham o controlador.
As abas inativas ficam indisponíveis
durante a coleta. O inventário inicia `sys.executable -I -m pc_diagnostic.inventory.worker`
sem processos auxiliares. Cancelamento, timeout de 60 s, verificação da
identidade de callbacks e fechamento seguem o ciclo de vida da P03.
O limite não garante interrupção imediata de uma chamada ao sistema.
Cada aba mantém o último resultado válido durante uma nova tentativa.

O envelope JSON próprio usa `kind=inventory`, `version=1` e `report`.
O leitor valida UTC, chaves, duplicatas, tipos, intervalos, textos e
coerência entre estado e itens. Há limites de 256 KiB, 128 caracteres
por campo textual e 32 registros por grupo WMI. Registros excedentes
tornam o grupo parcial. O protocolo do diagnóstico permanece separado.

## Monitoramento em tempo real

O pacote `pc_diagnostic.monitoring` é independente de Qt. O gerador
`collector.samples()` produz instâncias imutáveis de `Sample` e `Metrics`
definidas em `models.py`. Cada chamada a `next` é bloqueante. A janela
delega esse trabalho a um processo persistente por sessão, iniciado com
`sys.executable -I -m pc_diagnostic.monitoring.worker`. Aplicam-se os
mesmos limites do modo isolado descritos acima. O worker não importa Qt.

### Amostragem e unidades

O [psutil](https://psutil.readthedocs.io/stable/) fornece três leituras
independentes. A utilização da CPU vem de `cpu_percent(interval=1.0)`,
que compara os tempos globais dentro da própria chamada, inclusive na
primeira amostra. Se ela falhar cedo, o coletor espera o tempo restante
com base no relógio monotônico. Cada ciclo abre uma janela nova, sem
recuperar ciclos perdidos. O custo de coleta pode elevar o intervalo real.

`cpu_freq().current` informa MHz e pode refletir um valor nominal no
Windows. `virtual_memory()` fornece `total` físico e `available` em bytes,
além de `percent`, a parcela de uso calculada a partir da diferença entre
total e disponível. A GUI converte capacidades para GiB. A disponibilidade
depende do sistema e do provedor. Erros operacionais e campos inválidos
afetam só as métricas correspondentes. Uma capacidade disponível maior que
o total é descartada. Não há leituras de processos individuais ou WMI.

### Transporte e ciclo de vida

`protocol.py` usa NDJSON em UTF-8 pela saída padrão. Cada linha termina
em LF e contém `protocol` igual a `pc-diagnostic.monitoring`, `version`
inteira 1, `sequence` positiva e `sample`. A amostra inclui `collected_at`
em ISO 8601 UTC, `elapsed` em segundos monotônicos desde o início e
`metrics` com cinco campos obrigatórios. Uma ausência é `null`.

O leitor rejeita chaves extras, ausentes ou duplicadas, tipos incorretos,
números não finitos, percentuais fora de 0 a 100 e capacidades negativas.
O total deve ser positivo. Como limites de transporte, sequência e bytes
cabem em 63 bits positivos, o tempo vai até 2³² − 1 segundos e a frequência
de 0 a 1.000.000 MHz. A sequência cresce estritamente. O tempo decorrido
pode repetir, mas não retroceder. O relógio civil pode sofrer ajustes.

O receptor recompõe linhas fragmentadas e processa até oito mensagens
por evento, retomando pendências por temporizador. O limite por linha é
2.048 bytes com LF. O limite de recepção da aplicação é 8.192 bytes,
incluindo os bytes disponíveis para leitura no processo. Uma violação
encerra a sessão. A interface descarta stderr e exibe apenas erros locais.

`gui/controller.py` reserva o único processo desde a partida até a confirmação
de saída ou falha ao iniciar. O temporizador inicial de 10 s cobre também
a espera pela primeira amostra. Cada mensagem válida inicia novo prazo
de 5 s, mesmo com métricas parciais. Fragmentos não renovam esse prazo.
Não há limite de 60 s ou reinício automático. Interromper, fechar ou atingir
o prazo solicita o encerramento assíncrono. Sair espontaneamente, mesmo
com código zero, indica interrupção inesperada.

### Estatísticas e gráficos

`session.py` mantém o último valor de cada campo e os extremos válidos
desde a primeira amostra da sessão. Ausências substituem o valor atual
sem apagar extremos. O histórico separado usa uma `deque` de até 121
amostras, descartando também pontos mais de 120 s atrás da última leitura.
`gui/chart.py` usa QPainter com eixo vertical de 0 a 100% e eixo horizontal
relativo à última amostra, em janelas de 10, 30, 60 ou 120 s.
Uma ausência quebra apenas a série afetada. Um salto de sequência ou
intervalo superior a 2 s quebra ambas. Pontos isolados permanecem visíveis.

`gui/monitoring.py` mantém o painel em memória como histórico ao interromper
ou falhar. A primeira amostra válida da próxima execução cria uma nova
sessão com extremos próprios. Se a partida falhar, o resultado anterior
permanece identificado. Fechar a aplicação descarta o histórico.

## Sensores de hardware

`gui/sensors.py` apresenta a sessão. O controlador compartilhado reserva
um único processo para as cinco modalidades de coleta até a saída efetiva.
A sexta aba, Relatórios, também fica bloqueada durante a coleta. Sob solicitação,
executa `sys.executable -I -m pc_diagnostic.sensors.worker`. O worker
persistente dispensa Qt e processos auxiliares. No Windows exige também
`--loopback-confirmed --port N`. A janela invalida a confirmação quando a
porta muda ou a sessão termina. A confirmação é uma declaração do usuário.
O cliente não verifica a identidade do servidor nem as interfaces de escuta.

### Provedores e confiança

No Linux, `linux.py` verifica e chama separadamente
[`sensors_temperatures()`](https://psutil.readthedocs.io/stable/#psutil.sensors_temperatures)
e [`sensors_fans()`](https://psutil.readthedocs.io/stable/#psutil.sensors_fans).
Uma falha em uma função preserva o resultado da outra. Grupos sem associação
explícita, inclusive ACPI, ficam em Outros. Os limites alto e crítico são
metadados térmicos opcionais do provedor. Não se aplicam alertas universais.

No Windows, a única exceção à ausência de rede é a consulta explícita
ao [servidor do LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/blob/master/LibreHardwareMonitor.Windows.Forms/Utilities/HttpServer.cs).
Use apenas uma instalação confiável já configurada exclusivamente para
loopback. Se isso não puder ser confirmado, não use a integração.
`librehardwaremonitor.py` usa um socket IPv4 direto para `127.0.0.1`,
porta de 1 a 65535 (8085 por padrão). Envia somente `GET /data.json` com
cabeçalhos fixos e a porta. Não usa DNS, proxy, redirecionamento, credenciais,
descoberta, comandos de controle, reset, WMI ou recursos vinculados no JSON.
Não instala nem inicia o servidor. Respostas 401 e 403 encerram a sessão.

Cada operação do socket tem timeout de 2 s. O temporizador da GUI também
cobre respostas lentas que entregam pequenos fragmentos. Exige HTTP 200,
`application/json` em UTF-8, tamanho declarado único de até 512 KiB e corpo
completo sem compactação ou codificação de transferência. O leitor rejeita
chaves duplicadas, valores não finitos, profundidade acima de 32 e árvores
com mais de 2048 nós visitados. Percorre `Children`, associa cada `SensorId`
ao `HardwareId` ancestral e ao `Type`. Aceita apenas `Temperature`, `Fan`,
`Voltage` e `Power`. Usa `RawValue` numérico. Um valor ausente ou incompatível
fica indisponível, mesmo com `Value` localizado. Ignora `RawMin`, `RawMax`,
imagens, energia acumulada e percentuais de controle. Versões com estrutura
ou identificadores diferentes podem não produzir leituras.

### Identidade, protocolo e ciclo de vida

O worker associa pela chave interna do provedor. No Linux a chave reúne
tipo, grupo e rótulo normalizado. A posição na lista nunca identifica um
sensor. Uma chave repetida invalida todas as ocorrências nessa amostra.
A continuidade exige observações consecutivas com a mesma chave, tipo,
categoria e nome. Uma mudança, lacuna de identidade ou reaparecimento
gera novo número de sessão. Uma leitura ausente de um canal ainda identificado
mantém o vínculo. Uma troca física ou reinício que reutilize os mesmos
identificadores entre duas consultas pode passar despercebido, sobretudo
com um único sensor sem rótulo. Após reconexão, substituição ou reinício
do provedor, encerre a sessão e inicie outra.

Somente nomes de uma lista restrita chegam à interface. Os demais recebem
o nome Sensor. Nomes de máquinas, caminhos, números de série, identificadores
brutos e mensagens do provedor ficam fora da projeção. A aplicação não
persiste leituras. Origem, horário UTC e duração monotônica são comuns às
leituras de cada amostra imutável. A unidade deriva do tipo. O protocolo
NDJSON `pc-diagnostic.sensors` v1 valida origem, sequência consecutiva,
tempo não regressivo, chaves, tipos, faixas numéricas, identidade e estados
terminais. Limita cada linha a 24 KiB, o buffer a 64 KiB e o processamento
a quatro mensagens por evento. Há até 64 canais por amostra e 256 números
distintos por sessão. Exceder esses limites encerra a leitura.

O coletor usa relógio monotônico e alvo de 2 s entre inícios. Um ciclo
atrasado espera outro intervalo completo. O controlador aguarda até 10 s
pela primeira amostra e 7 s pelas seguintes. Cancelar ou fechar solicita
encerramento assíncrono. Não há reinício automático. A sessão reutiliza
`Statistics` do monitoramento de recursos e mantém a última amostra e os
extremos por canal. Ausência preserva os extremos e zero participa do cálculo.
Uma falha mantém a tabela histórica até uma nova sessão produzir leituras.

## Saúde de discos físicos

A aba Armazenamento é independente do diagnóstico de espaço por volume.
O pacote `storage_health` não usa Qt. `models.py` define resultados imutáveis,
`commands.py` limita a seleção e os argumentos, `parser.py` valida e projeta
o JSON e `assessment.py` combina sinais de saúde e de coleta. A tela em
`gui/storage_health.py` recebe os resultados pelo controlador compartilhado.

### Provedor e descoberta

O usuário escolhe o smartctl por caminho absoluto no computador local.
O caminho é revalidado antes de cada execução. O programa exige um arquivo
executável chamado `smartctl.exe` no Windows ou `smartctl` no Linux. Recusa
caminhos relativos, UNC, travessia e redirecionamento para outro caminho.
Não busca executáveis no diretório corrente nem no PATH. A escolha permanece
em memória e não verifica assinatura, procedência ou substituição do arquivo
por outro no mesmo local. Use uma instalação confiável em disco local.

Os argumentos seguem o [manual do smartctl](https://man.archlinux.org/man/smartctl.8).
O identificador final vem da lista de descoberta atual.

| Ação | Argumentos fixos e destino |
| --- | --- |
| Descobrir | `-j --scan` |
| ATA | `-j -q noserial -i -H -A -d ata -n standby DISCO` |
| SAT | `-j -q noserial -i -H -A -d sat -n standby DISCO` |
| NVMe | `-j -q noserial -i -H -A -d nvme DISCO` |

A descoberta não solicita abertura explícita dos discos com `--scan-open`.
O [código do smartctl](https://github.com/smartmontools/smartmontools/blob/main/src/smartctl.cpp)
fornece nome, tipo e protocolo. O leitor aceita até 32 combinações distintas,
sem usar o número de série. Reconhece endereços inteiros `/dev/sd...`,
`/dev/hd...` e `/dev/pdN` para ATA ou SAT e controladores `/dev/nvmeN`
para NVMe. No Windows também admite os primeiros formatos quando o provedor
reporta NVMe. Um dispositivo SCSI reconhecido pode ser listado sem consulta.
Partições, letras de unidade, namespaces específicos, RAID, variantes de
tipo com parâmetros e endereços desconhecidos ficam fora da seleção.
O filtro conservador pode omitir discos legítimos. A ponte USB deve expor
um tipo compatível e encaminhar os comandos. Não há tentativa alternativa.

Trocar o programa ou iniciar nova descoberta invalida a lista. O controlador
aceita apenas o índice de uma entrada válida. A resposta de uma leitura
deve identificar o mesmo endereço, tipo e protocolo. Uma falha de abertura
pode não conter identificação. Um endereço reutilizado por outro disco do
mesmo tipo após desconexão não pode ser distinguido de forma confiável.

### Execução e privacidade

O controlador usa um modo ativo entre cinco e inicia diretamente o
executável com QProcess, usando a pasta do programa como diretório de
trabalho. Não há shell, processo intermediário, serviço ou elevação.
O botão Cancelar, Esc, o fechamento e o temporizador de 30 s solicitam
a interrupção. Até a saída confirmada ou a falha de partida, o controlador
recusa uma nova coleta. Eventos de processos antigos são descartados.
O sistema pode atrasar a conclusão de uma chamada de dispositivo.
Uma tentativa sem leitura mantém o painel anterior marcado como histórico.

Em ATA e SAT, `-n standby` pede que o smartctl pare diante de repouso
detectado. Falta de suporte à verificação de energia, abertura, detecção
e comportamento do adaptador podem despertar o disco. A opção não é usada
para NVMe. Nenhum tipo é consultado novamente de forma automática.
Uma leitura pode representar risco para um disco fisicamente defeituoso.

O limite de stdout é 256 KiB por operação. O JSON UTF-8 deve ter
`json_format_version` igual a `[1, 0]` e `smartctl.exit_status` inteiro
igual ao código do processo. O leitor rejeita chaves repetidas, números
não finitos e estruturas inválidas. Limita profundidade a 12, valores a
8.192 nós, listas e objetos a 256 entradas, chaves a 128 caracteres,
textos a 1.024 e inteiros em módulo a 2¹²⁸ − 1. Métricas fora do domínio
ficam ausentes. Uma resposta inválida não substitui a leitura anterior.

O provedor deve aceitar `-q noserial`. A aplicação aplica também uma projeção
explícita. Não reproduz stderr, mensagens, JSON bruto, argv, caminhos pessoais,
hostname, série, WWN, EUI-64 ou NGUID. Somente modelo e firmware passam pelos
filtros de texto, com alfabeto restrito e limites de 64 e 24 caracteres.
Esses filtros podem suprimir rótulos legítimos e não autenticam texto arbitrário
fornecido por um programa adulterado. A consulta não grava medições, não
transmite dados e não baixa componentes.

### Interpretação

A consulta separa a conclusão operacional da condição do dispositivo.
Os bits são combináveis. Zero não substitui um campo ausente.

| Bit de saída | Tratamento |
| --- | --- |
| 0 | Opções recusadas ou não suportadas. |
| 1 | Dispositivo indisponível, inclusive por possível repouso ou falha de identificação. |
| 2 | Consulta parcial por falha de comando ou integridade. |
| 3 | Falha SMART, inclusive aviso crítico NVMe. |
| 4 | Em ATA, atributo de pré-falha no limite ou abaixo dele. |
| 5 | Em ATA, atributo já atingiu o limite anteriormente. |
| 6 e 7 | Em ATA, registros de erros ou de autotestes anteriores. Nenhum teste é iniciado. |

Mensagens conhecidas de acesso negado no JSON permitem indicar permissão
insuficiente. A classificação depende do texto e do idioma do provedor.
SMART desativado ou indisponível não é habilitado pela aplicação. Os bits
altos específicos de ATA tornam a consulta NVMe inconclusiva sem atribuir
a eles a semântica ATA.

Em [ATA](https://github.com/smartmontools/smartmontools/blob/main/src/ataprint.cpp),
a tabela aceita até 64 atributos com IDs distintos. O painel apresenta valor
normalizado, pior valor, limite, bruto numérico e falha atual ou anterior.
Os nomes exibidos vêm de uma lista local por ID e correspondência exata.
Somente pares compatíveis destacam setores realocados (5), pendentes (197)
e incorrigíveis (198). Um bruto positivo nesses pares pede atenção e
confirmação pelo fabricante. Não há conversão em porcentagem de saúde.

Em [NVMe](https://github.com/smartmontools/smartmontools/blob/main/src/nvmeprint.cpp),
consideram-se os avisos críticos do estado e do log, combinados por OU
para preservar sinais divergentes. O painel mostra reserva e limite,
erros de mídia e integridade, desligamentos inseguros e desgaste informado.
Pela [definição do log NVMe](https://learn.microsoft.com/windows/win32/api/nvme/ns-nvme-nvme_health_info_log),
100% representa o consumo da resistência estimada pelo fabricante. Valores
acima de 100% são possíveis e 255 representa mais de 254%. Esse indicador
isolado não comprova falha. A capacidade vem de `user_capacity.bytes` ou,
na ausência desse valor em NVMe, de `nvme_total_capacity`.

Falha SMART, falha atual de atributo ou aviso crítico têm prioridade mesmo
com coleta parcial. Ocorrências anteriores, reserva baixa, erros de mídia e
desgaste a partir de 100% motivam atenção. A aprovação requer estado positivo,
consulta completa e ausência de sinais adversos. Sem evidência suficiente,
a condição é indeterminada. Não há temperatura crítica universal. SMART não
garante integridade futura. A validação sintética não comprova suporte físico.

## Interface de terminal

O script `pc-diagnostic` registrado no `pyproject.toml` e o módulo
`python -m pc_diagnostic` chamam a mesma função. O argparse processa as
opções antes da coleta. Ajuda e versão não carregam os coletores. A versão
do projeto vem de `importlib.metadata` e a do interpretador vem de
`sys.version_info`. A CLI não acessa os coletores diretamente.

O aviso de leitura é enviado a `stderr` antes do diagnóstico. O relatório
segue em `stdout`, sem ANSI. Os fluxos redirecionados usam UTF-8.
O formatador não consulta o hardware. Ele converte bytes para GiB
dividindo por 2 elevado a 30, com duas casas decimais. Valores positivos
abaixo de 0,01 GiB aparecem como `< 0,01 GiB`. Os percentuais vêm do
relatório e o horário é apresentado em UTC.

As ocorrências são traduzidas por campo e tipo. Repetições idênticas
aparecem uma vez com sua contagem. A tupla original é preservada. A CLI
usa nomes conhecidos para os campos e evita reproduzir texto de exceções,
argumentos inválidos ou identificadores internos arbitrários.

O código 0 indica relatório produzido, ajuda ou versão. Falhas fatais
conhecidas retornam 1 e argumentos inválidos retornam 2. Erros de
programação inesperados continuam a se propagar.

## Dados e unidades

| Modelo | Campos e interpretação |
| --- | --- |
| `SystemInfo` | `name`, `version`, `architecture` e `uptime_seconds` em segundos inteiros desde a inicialização. |
| `CpuInfo` | `model`, `physical_cores`, `logical_processors`, `frequency_mhz` em MHz e `usage_percent` global de 0 a 100. |
| `MemoryInfo` | `total_bytes`, `available_bytes` e `usage_percent` da memória física. |
| `StorageVolume` | `volume_id`, `filesystem`, `total_bytes`, `used_bytes`, `available_bytes`, `usage_percent` e `display_label` opcional. |
| `DiagnosticIssue` | `field` identifica a consulta, `kind` classifica a ocorrência e `message` fornece uma mensagem fixa. |
| `DiagnosticReport` | `collected_at` em UTC, `system`, `cpu`, `memory`, `storage`, `issues` e `storage_skipped`. |

### Sistema e CPU

No Windows, o coletor forma `major.minor.build` com três
[valores do Registro mapeados pela Microsoft](https://learn.microsoft.com/en-us/fslogix/reference-configuration-settings#custom-environment-variables)
em `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion`. A consulta usa
`winreg` com permissão mínima `KEY_QUERY_VALUE`. O sinalizador
[`KEY_WOW64_64KEY`](https://learn.microsoft.com/windows/win32/winprog64/accessing-an-alternate-registry-view)
seleciona a visão de 64 bits mesmo com Python de 32 bits. O Windows de
32 bits ignora esse sinalizador.

`CurrentMajorVersionNumber` e `CurrentMinorVersionNumber` devem ser
`REG_DWORD`. Para `CurrentBuildNumber`, o coletor aceita `REG_SZ` decimal
ASCII sem zeros à esquerda. Os componentes devem caber em 32 bits sem
sinal e somente o segundo pode ser zero. A versão não inclui a revisão
de atualização nem identifica a edição comercial. A leitura depende do
estado local do Registro, que pode estar incompleto ou desatualizado.

Essa escolha evita iniciar comandos, exigir WMI ou recorrer a
[`platform_version`](https://docs.python.org/3.14/library/sys.html#sys.getwindowsversion),
que pode refletir a versão de `kernel32.dll`. Se a consulta falhar ou os
valores forem inválidos, `version` fica indisponível e a ocorrência
`system.version` preserva a categoria da falha. Arquitetura e tempo de
atividade continuam independentes.

O modelo da CPU no Windows vem da leitura de `ProcessorNameString` no
Registro. No Linux, o núcleo usa a parte numérica da versão do kernel e o campo
`model name` de `/proc/cpuinfo`, quando disponível. A arquitetura é a da
plataforma do Python, que pode diferir da arquitetura nativa em emulação.
A estimativa de atividade usa a diferença entre o relógio e o instante de
boot. Se a diferença for negativa ou se o psutil indicar a ausência de
`btime` no Linux, somente o tempo de atividade fica indisponível. O
tratamento dessa falha específica fica restrito a `boot_time()`. Outros
erros de programação continuam a se propagar.

A amostra global de [CPU](https://psutil.readthedocs.io/stable/#psutil.cpu_percent)
usa `interval=0.1`. O intervalo positivo compara duas leituras em uma chamada,
evita o zero inicial sem referência da chamada não bloqueante e mantém a
espera curta. É uma amostra pontual. A frequência pode ser nominal no
Windows e variar no Linux. Uma frequência ausente ou não positiva é
indisponível. Um uso medido de 0% é válido.

### Memória e capacidade dos volumes

A [memória disponível](https://psutil.readthedocs.io/stable/#psutil.virtual_memory)
é a estimativa do psutil para aplicações, incluindo memória recuperável.
A coleta usa `total`, `available` e `percent` da mesma leitura, sem recorrer
a `free` nem armazenar uma segunda estimativa de memória usada.

Para cada volume aceito, [disk_usage](https://psutil.readthedocs.io/stable/#psutil.disk_usage)
fornece os valores de `total`, `used`, `free` e `percent`. O espaço disponível
pode excluir blocos reservados no Linux, por isso o percentual da biblioteca
é preservado. **Ocupação e capacidade não determinam a saúde física.**
O coletor de volumes não consulta SMART. Não há testes de escrita,
benchmarks ou varreduras de superfície.

As consultas nativas são síncronas. Um dispositivo com falha pode atrasar
ou bloquear a resposta, inclusive durante a classificação do volume.
Não há limite garantido para a duração total do diagnóstico. O tratamento
de resultados parciais só atua depois que a operação retorna ou falha.
Na P03, o temporizador limita a espera antes de solicitar o encerramento
do filho. Ele não impõe um prazo à operação nativa.

## Seleção conservadora de volumes

- **Windows.** A enumeração começa pelas letras de unidade. Somente
  [unidades classificadas como fixas](https://learn.microsoft.com/windows/win32/api/fileapi/nf-fileapi-getdrivetypew)
  passam à leitura do tipo de sistema de arquivos, sem requisitar rótulo ou
  número de série. São aceitos NTFS, ReFS, FAT, FAT32 e exFAT. A filtragem
  ocorre antes da consulta de espaço. Unidades sem letra ficam de fora.
  `DRIVE_FIXED` não garante que o dispositivo seja interno. Um driver pode
  apresentar um disco externo como fixo. As três funções Win32 têm tipos
  de parâmetros e retorno explícitos. Se a máscara de unidades ou a leitura
  do sistema de arquivos retornar zero, o coletor consulta o último erro.
  Os códigos 21 e 31 indicam falha do dispositivo, mesmo que o Python os
  converta em `PermissionError`.
- **Linux.** A seleção considera a tabela completa de montagens visíveis ao
  processo, inclusive montagens de rede e virtuais. A política é omitir
  medições incertas e preservar os demais resultados.
- **Outras plataformas.** A seleção de volumes fica indisponível.
  A P01 prevê Windows e Linux. Os testes simulados não certificam o
  funcionamento em hardware de outras plataformas.

### Como o Linux identifica e mede volumes

1. O coletor lê [mountinfo](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html)
   em `/proc/self` antes de filtrar. Duas entradas no mesmo ponto tornam
   esse ponto ambíguo. A verificação dos ancestrais também exclui caminhos
   sob montagens rejeitadas, encobertas ou com parentesco inconsistente.
   Uma raiz em tmpfs ou rootfs pode ser atravessada, mas não é medida.
2. O filtro aceita ext2/3/4, XFS, Btrfs, VFAT, exFAT e NTFS3. Exige
   dispositivo reconhecido, topologia ATA ou NVMe em PCI, mídia não
   removível e correspondência entre o número de dispositivo
   `major:minor` da montagem e o informado por sysfs.
3. Antes da abertura, o coletor confere novamente a tabela. Abre o
   diretório com `O_PATH` e `O_NOFOLLOW`, sem pedir leitura de seu conteúdo.
   Confere o `mnt_id` em [fdinfo](https://man7.org/linux/man-pages/man5/proc_pid_fdinfo.5.html),
   a tabela e o `st_dev` do descritor. Uma divergência impede a medição.
4. A consulta usa o mesmo descritor, fechado mesmo em caso de erro.
   No Linux, o psutil 7.2.2 delega a medição a `os.statvfs`, que aceita um
   descritor. Essa integração precisa ser reavaliada ao atualizar o psutil.
5. Montagens elegíveis do mesmo `major:minor` formam um único volume. Se
   uma tentativa falhar, a ocorrência é mantida e a próxima alternativa
   segura é verificada. A primeira medição válida encerra as tentativas.

Essa estratégia reduz o risco de consultar outra montagem após uma
substituição. Ainda há uma janela entre a verificação e a abertura do
caminho. As leituras da tabela e de sysfs não são atômicas. Alterações
detectadas, inclusive em montagens sem relação direta com a consulta,
podem fazer o coletor deixar métricas indisponíveis.

O filtro pode excluir volumes locais legítimos em LVM, RAID por software,
discos criptografados, VirtIO, eMMC, ZFS, dispositivos USB, subvolumes com
numeração distinta ou contêineres com raiz em overlay. Restrições de
acesso a procfs ou sysfs também podem impedir a medição.

## Falhas parciais e privacidade

O parâmetro nomeado `skip_storage` é falso por padrão. Quando a CLI recebe
`--skip-storage`, o serviço não importa nem chama o coletor de armazenamento
nessa execução. A decisão do usuário não gera uma ocorrência de falha.
Os novos campos foram acrescentados ao final dos modelos, com valores
padrão, para manter as chamadas existentes.

| `storage_skipped` | `storage` | Significado |
| --- | --- | --- |
| `True` | `None` | Omissão intencional. Outras seções ainda podem apresentar falhas. |
| `False` | `None` | Enumeração indisponível ou falha na coleta. |
| `False` | `()` | Enumeração concluída sem volume elegível. |
| `False` | Tupla com volumes | Medições completas ou parciais, com ocorrências quando aplicável. |

`None` indica falta de medição. Uma falha na leitura de memória pode deixar
a seção inteira ausente. Se a enumeração de volumes falha, `storage` vale
`None`. Se termina sem volume elegível, o resultado é uma tupla vazia com
uma ocorrência. Um volume identificado cujo uso é inacessível preserva
o tipo e o identificador, com as métricas ausentes. Classificações
inconclusivas geram uma ocorrência e impedem a leitura do espaço.

| Código | Interpretação |
| --- | --- |
| `access_denied` | A permissão de leitura foi negada. |
| `unavailable` | Informação ausente, consulta sem implementação ou classificação inconclusiva. |
| `operational_error` | Outra falha operacional do sistema ou do psutil. |

A função comum de leitura captura exceções específicas, mantém os campos
já obtidos e deixa erros de programação propagarem. Os nomes de campo
são internos e as mensagens não reproduzem as exceções originais.

Os identificadores `volume_1`, `volume_2` e seguintes só têm significado
na consulta atual. No Windows, o coletor forma `display_label` somente
com a letra da unidade e dois-pontos, como `C:`. O modelo rejeita outros
formatos. Essa indicação não participa da igualdade nem da representação
de depuração do volume. No Linux, o campo permanece `None` e a CLI mostra
apenas o número sequencial do volume. Caminhos de montagem são usados internamente para
consultar espaço. Não entram no resultado, assim como hostname, usuários,
rótulos, números de série ou identificadores de dispositivo. Não há
telemetria, transmissão ou gravação automática dos dados.

## Relatórios técnicos

### Origem e consistência

Após o encerramento de cada coleta, `gui/reports.py` recebe os modelos
estruturados ou a sessão finalizada. Não lê textos dos widgets e não chama
coletores. `reports/presentation.py` converte os dados permitidos em tabelas
imutáveis de `reports/models.py`. O formatador do inventário é compartilhado.
`formatting.py` centraliza unidades e critérios de completude do diagnóstico.
Essas projeções e `reports/snapshot.py` funcionam sem Qt. O snapshot congela
a seleção em ordem fixa, com o instante da geração da prévia em UTC.

A janela retém em memória a última projeção de cada modalidade. Uma
tentativa sem nova medição mantém o resultado anterior identificado como
histórico. Uma falha SMART crítica mesmo sem leitura detalhada entra como
resultado próprio. Uma falha operacional posterior sem dados conserva a
leitura anterior e identifica o estado da tentativa mais recente.
Uma busca de discos ou troca de seleção não produz medição SMART.
O horário SMART corresponde ao fim da consulta observado pela janela.
Diagnóstico e inventário usam o início registrado nos modelos. Sessões
contínuas usam a hora da última amostra e a duração monotônica observada.

O monitor conta as amostras efetivamente recebidas desde o início, inclusive
as que saíram da janela do gráfico. Acumula a indicação de valores ausentes,
atrasos e saltos de sequência. O histórico de sensores mantém a indicação
de leituras parciais e os extremos por identidade temporária. Não se
reconstroem séries ausentes. Valores indisponíveis são distintos de zero.

### Geração, prévia e privacidade

A geração e a escrita usam tarefas finitas em `QThread`. A janela bloqueia
as coletas durante essas tarefas e os diálogos de destino. Se houver pedido
de fechamento, aguarda a conclusão. Uma coleta bloqueia a sexta aba e
invalida a prévia, assim como uma mudança na seleção.

`reports/pdf.py` usa [QPdfWriter](https://doc.qt.io/qt-6/qpdfwriter.html)
com um buffer de memória, A4, 144 dpi e margens de 14 mm.
[QTextLayout](https://doc.qt.io/qt-6/qtextlayout.html) mede o texto simples
e quebra palavras extensas. O paginador reserva o rodapé, repete cabeçalhos
e inicia outra página antes que uma linha ultrapasse a área disponível.
Uma linha maior que a área útil causa falha explícita. Não há interpretação
de HTML, execução de conteúdo ou carregamento de recursos indicados por
provedores. O [QPdfDocument](https://doc.qt.io/qtpdf/qpdfdocument.html)
abre os bytes gerados. O [QPdfView](https://doc.qt.io/qtpdf/qpdfview.html)
permite rolagem e ampliação. A exportação usa exatamente esses bytes.

O PDF inclui apenas os campos projetados das seções selecionadas. Exclui
caminhos de volumes e dispositivos, letras das unidades, números de série,
códigos de peça, identificadores de hardware, mensagens de exceção e
respostas brutas. Textos de modelos, versões e fabricantes passam pelos
filtros do inventário e por verificações adicionais de credenciais e IPs.
Esses filtros podem ocultar versões que pareçam endereços e não identificam
todo dado sensível disfarçado de nome de produto. Confira a prévia.
O PDF é um documento comum, sem senha ou criptografia de conteúdo.

### Publicação de arquivo local

`reports/destination.py` acrescenta a extensão PDF quando necessário e
recusa URLs, caminhos UNC e destinos que não sejam arquivos regulares.
No Windows verifica o tipo da unidade lógica. No Linux confere o sistema
de arquivos da montagem aplicável em `/proc/self/mountinfo`. Tipos ausentes,
ambíguos ou fora da lista local são recusados. O aplicativo não detecta
sincronização por terceiros, virtualização ou todo armazenamento remoto
apresentado como disco local. Use uma pasta local de confiança.

A aplicação cria um temporário na pasta escolhida, confere a escrita e
executa `fsync` antes da publicação. Para criar, usa renomeação sem
substituição no Windows e criação de link físico no Linux. Sistemas sem
suporte a essa operação podem rejeitar a criação. Para substituir, solicita
confirmação, verifica novamente a identidade e os metadados do arquivo e
usa `os.replace`. O destino não é truncado na preparação. O temporário é
removido ao fim da operação. Interrupção abrupta ou falha na remoção pode
deixar um temporário. A verificação anterior à substituição não fornece
exclusão mútua contra outros programas alterando a pasta simultaneamente.

## Empacotamento e testes

Os comandos `sys.executable -I -m` descritos acima valem para o Python
convencional. No [aplicativo empacotado](https://pyinstaller.org/en/stable/runtime-information.html#using-sys-executable-and-sys-argv-0),
`sys.executable` identifica o próprio executável. Para evitar recursão,
`_workers.Worker` resolve o caminho absoluto do auxiliar na mesma pasta.
O auxiliar aceita apenas os quatro modos internos e valida as opções antes
de importar cada entrada. No Windows, sensores exigem confirmação e porta
decimal de 1 a 65535. A janela recusa argumentos. A CLI tem entrada própria.

O controlador mantém QProcess, os canais JSON e NDJSON, os limites, o
cancelamento e os temporizadores. O auxiliar é um executável de console
para preservar os fluxos binários redirecionados. A GUI usa o subsistema
gráfico. O smartctl selecionado segue externo e recebe o comando validado
diretamente. No Windows empacotado, o controlador retira diretórios do
pacote do PATH do filho e restaura temporariamente a busca padrão de DLLs
ao criar o processo, conforme a [orientação do PyInstaller](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html#launching-external-programs-from-the-frozen-application).
Essa busca é global ao processo. A janela serializa as operações. Se a preparação
falhar, não inicia o processo externo. Em `finally`, após a tentativa
de partida, confere o retorno de `SetDllDirectoryW` ao restaurar o
diretório do pacote. Se a restauração falhar, o controlador bloqueia novas
partidas. Solicita a parada do filho ainda ativo e aguarda sua saída, ou
finaliza diretamente se ele já parou. Emite uma única conclusão com a falha
e solicita o encerramento da aplicação com código 1. Registre a mensagem
para suporte e confira a integridade do pacote antes de reabrir. Não altere
o PATH ou as DLLs para contornar a falha. Use uma pasta de confiança.
Consulte o [procedimento portátil](windows.md) e as ressalvas de homologação.

O [instalador Windows](installer.md) incorpora o ZIP aprovado da P05-B-R1.
O NSIS controla as páginas e extrai um auxiliar x64 temporário. O auxiliar
compara o ZIP e cada arquivo com hashes fixados na compilação, aplica
as regras de destino e registra a desinstalação no perfil atual. O
aplicativo instalado não importa o auxiliar nem precisa do compilador.

O layout `src` e o modo `importlib` do pytest exercitam a instalação do
pacote. O `pyproject.toml` concentra configuração, dependências e descoberta
de pacotes. O extra `dev` reúne pytest e Ruff. A suíte simula as consultas
explícitas dos coletores com dados sintéticos e substituições limitadas a
cada teste. O psutil pode inicializar contadores internos de CPU ao ser
importado pelos testes. A suíte não usa esses valores como resultados do
diagnóstico nem os divulga. O teste da importação pública usa um
interpretador isolado e verifica que nem os coletores nem o psutil foram
carregados. A integração real de leitura é executada separadamente,
conforme o [README](../README.md).
