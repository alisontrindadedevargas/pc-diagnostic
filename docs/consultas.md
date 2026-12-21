# Consultas e interpretação dos resultados

[Voltar ao README](../README.md) · [Diagnóstico](#diagnóstico-na-janela) · [Inventário](#inventário-de-hardware) · [Monitoramento](#monitoramento-de-cpu-e-ram) · [SMART](#armazenamento-e-smart) · [Sensores](#sensores-de-hardware) · [PDF](#relatórios-técnicos-em-pdf) · [Terminal](#uso-no-terminal)

## Ambiente

Siga a [instalação pelo código-fonte](../README.md#executar-pelo-código-fonte).
Os comandos abreviados deste documento pressupõem a `.venv` ativa na raiz.
Sem ativação, use `.\.venv\Scripts\python.exe` e `.\.venv\Scripts\pc-diagnostic.exe`
no Windows ou `.venv/bin/python` e `.venv/bin/pc-diagnostic` no Linux.

Use Python 3.11 ou superior na raiz do repositório. O projeto usa `venv`,
`pip` e setuptools. A única dependência de execução do núcleo é
[psutil](https://pypi.org/project/psutil/7.2.2/) na faixa `>=7.2.2,<8`.
A versão mínima do psutil foi validada localmente e a próxima versão principal
depende de revisão. O extra `dev` instala pytest e Ruff.

Para atualizar os comandos em um ambiente existente, repita a instalação
editável com os extras desejados. `python -m pip install -e ".[dev,gui]"`
inclui a interface e os testes. Use `".[gui]"` para instalar a janela sem
as ferramentas de desenvolvimento. Abra com `python -m pc_diagnostic.gui`
ou `pc-diagnostic-gui` (no Windows, `.\.venv\Scripts\pc-diagnostic-gui.exe`).

O extra `gui` usa [PySide6](https://pypi.org/project/PySide6/6.12.1/) na faixa
`>=6.12.1,<6.13`. A versão inicial tem wheel Windows x64 compatível com
o CPython 3.14 local. A faixa aceita correções dessa série e reserva a
próxima versão secundária para revalidação. Confira a disponibilidade de
wheels e das bibliotecas gráficas do sistema antes de usar outra plataforma.

## Diagnóstico na janela

Se houver suspeita de falha no disco, mantenha a consulta de volumes desmarcada.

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

## Inventário de hardware

No Windows, para habilitar WMI, use o extra `inventory` (pywin32 `>=312,<313`).
O exemplo a seguir inclui a GUI e as ferramentas de desenvolvimento.
Escolha apenas uma das duas formas equivalentes de consulta.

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
tecla Esc e o limite de 60 segundos valem para diagnóstico e inventário.
Na CLI, a consulta é síncrona e pode demorar se o provedor não responder.

O inventário mostra processadores, placa-mãe, BIOS, módulos de memória,
adaptadores gráficos e bateria. O resultado parcial identifica as
limitações por grupo. Uma consulta sem resposta válida na GUI mantém o
resultado anterior identificado. A janela e a CLI mostram o valor bruto de
`ConfiguredClockSpeed`. O WMI documenta essa propriedade em MHz. O valor não serve para deduzir o clock físico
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
[fontes e limitações do inventário](architecture.md#inventário-de-hardware)
antes de interpretar ou compartilhar o resultado.

## Monitoramento de CPU e RAM

Com o extra gráfico instalado, abra **Monitoramento** e pressione
**Iniciar monitoramento**. A coleta só começa por comando explícito.
Enquanto ela estiver ativa, as demais abas ficam indisponíveis.
Use **Interromper monitoramento** ou Esc para parar. A janela aguarda
o fim do processo e identifica os dados conservados como históricos.
Uma nova sessão substitui o painel anterior ao receber sua primeira amostra.

- A CPU indica o uso global durante uma janela de um segundo. A frequência
  em MHz é a informada pelo sistema e pode ser nominal no Windows.
- A RAM mostra a capacidade física e a memória disponível em GiB. O uso
  percentual considera a parcela que não está disponível de imediato.
- Os gráficos de 0 a 100% mostram até 120 segundos e 121 amostras em memória.
  O ponto de referência de 0 s é a última amostra. Falhas, saltos de sequência
  e intervalos acima de dois segundos interrompem a linha.
- Mínimos e máximos abrangem a sessão inteira, inclusive leituras que já
  saíram do gráfico. Zero conta como medição. Valores indisponíveis ficam
  fora do cálculo. A duração acompanha a última amostra, com horário em UTC.

A cadência alvo é de uma amostra por segundo e pode variar com o sistema.
O monitor não tem limite total de duração. Se faltarem mensagens válidas
por 10 s no início ou 5 s depois da primeira leitura, a janela solicita
o encerramento. Para tentar novamente, inicie outra sessão.
O [protocolo NDJSON local](architecture.md#monitoramento-em-tempo-real)
dispensa rede, arquivos intermediários e consultas periódicas ao WMI.

## Armazenamento e SMART

**H1-L01** — A descoberta anterior apresentou apenas SCSI. Não houve
homologação de leitura física ATA/NVMe. Se houver risco de perda de dados,
evite novas consultas e procure assistência especializada.

A aba **Armazenamento** usa o `smartctl` do
[Smartmontools](https://github.com/smartmontools/smartmontools) como
provedor opcional. As outras abas funcionam sem ele. A aplicação não o
instala nem inicia serviços. Se quiser usar a aba, obtenha o utilitário
em uma instalação confiável. No Windows, use o instalador oficial com
o componente de linha de comando. No Linux, use o pacote `smartmontools`
da distribuição. A versão deve oferecer JSON 1.0 e as opções descritas
na [arquitetura](architecture.md#saúde-de-discos-físicos).

1. Em **Localizar smartctl**, selecione o arquivo executável real
   (`smartctl.exe` no Windows ou `smartctl` no Linux). Confira a procedência
   do programa. A validação do caminho não autentica o binário.
2. Pressione **Localizar discos**. Selecione uma entrada da lista.
   O endereço pode mudar após reconexão. Nesse caso, refaça a descoberta.
3. Use **Consultar saúde** para ler apenas o disco escolhido. A seleção
   do programa e a troca de abas não iniciam consultas. Use **Cancelar**
   ou Esc para interromper. O prazo de cada operação é de 30 segundos.
4. Leia a condição SMART junto com o estado da consulta. Uma leitura parcial
   pode conter um alerta crítico. O histórico indica um resultado anterior.

**SMART não garante a integridade futura dos dados.** Mesmo uma consulta
de leitura pode despertar ou afetar um disco com defeito. Se houver risco
de perda de dados, evite repetir consultas. O sistema pode exigir permissões
adicionais para abrir o dispositivo. A aplicação não pede elevação automática.

O painel apresenta atributos ATA/SATA e indicadores NVMe. Valores brutos
ATA dependem do modelo. O desgaste NVMe pode superar 100% e não expressa
uma probabilidade de falha. Adaptadores USB/SAT dependem do suporte do
provedor. SCSI e RAID ficam fora da interpretação desta etapa.
O diagnóstico de volumes e a CLI continuam separados dessa consulta.

## Sensores de hardware

**H1-L02** — A versão avaliada do servidor Windows pode recorrer a um
endereço curinga e ampliar a escuta. Confirme a restrição de forma independente.

Abra **Sensores** na janela. A troca de aba não inicia a leitura.

- **Linux** usa as funções disponíveis de temperatura e ventoinhas do
  psutil. A disponibilidade depende do sistema e dos drivers. Uma zona
  ACPI pode representar diferentes componentes e aparece em **Outros**.
  Os limites alto e crítico vêm do provedor quando disponíveis.
- **Windows** requer uma instalação confiável do
  [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor)
  já em execução com servidor restrito exclusivamente ao loopback. A
  aplicação não instala, inicia ou configura esse servidor. Uma conexão
  local não comprova que ele esteja restrito. **Se não puder confirmar
  essa configuração, não use a integração.** Informe a porta já configurada
  (padrão 8085) e confirme a restrição na janela. A única comunicação
  permitida é a leitura de `http://127.0.0.1:8085/data.json` com a porta
  escolhida. A aplicação não fornece credenciais. Se houver exigência de
  autenticação, mantenha as proteções e dispense a integração.

Selecione **Iniciar leitura** para consultar a cada 2 s, aproximadamente.
As demais abas ficam bloqueadas até o encerramento. A tabela mostra
temperatura em °C, rotação em RPM, tensão em V e potência em W conforme
disponibilidade. O traço indica dado indisponível. Zero é uma medição válida.
Os extremos incluem somente os valores observados na sessão. Não há
classificação universal de risco ou controle de ventoinhas.

Use **Interromper leitura** ou Esc. Se o provedor ficar indisponível,
a sessão termina sem reconexão automática. A última amostra fica identificada
como histórico até a primeira leitura da próxima sessão ou o fechamento
da janela. Após reconectar ou trocar hardware ou reiniciar o provedor,
inicie uma nova sessão. Veja as [limitações de identidade](architecture.md#sensores-de-hardware).

## Relatórios técnicos em PDF

Use a janela com o extra `gui` já descrito. A exportação usa os módulos
Qt PDF incluídos no PySide6. A CLI continua disponível sem Qt.

1. Execute as consultas desejadas nas abas correspondentes. Encerre
   sessões contínuas antes de abrir **Relatórios**. A aba não inicia
   coletas e indica quais seções ainda não possuem resultados.
2. Marque individualmente as seções disponíveis e escolha **Gerar prévia**.
   Percorra as páginas A4 e use **Ampliar** para conferir os detalhes.
   Mudar a seleção ou iniciar outra consulta invalida a prévia.
3. Revise os dados antes de compartilhar. Escolha **Exportar PDF**,
   indique uma pasta local sem sincronização e confirme qualquer
   substituição. Cancelar a escolha ou recusar a substituição mantém o
   arquivo existente. A gravação usa os mesmos bytes da prévia.

| Seção | Resultados incluídos |
| --- | --- |
| Diagnóstico geral | Sistema, CPU, memória e uso dos volumes consultados. |
| Inventário de hardware | CPU, placa-mãe, BIOS, memória, GPU e bateria conforme disponibilidade. |
| Monitoramento | Duração observada, amostras recebidas, lacunas, últimas medições e extremos de CPU e RAM. |
| Armazenamento | Resultado da consulta SMART, condição, alertas e indicadores ATA/SATA ou NVMe do disco consultado. A descoberta sozinha não gera relatório. |
| Sensores | Últimas medições, mínimos e máximos por sensor e limites térmicos informados pelo provedor. |

Cada seção usa o último resultado disponível na janela e pode ter um
horário diferente. O PDF identifica históricos, falhas e dados parciais.
O horário de geração corresponde à criação da prévia. A aplicação não
reabre relatórios nem recupera sessões ao reiniciar.

O arquivo não tem senha nem criptografia. Confira se a pasta de destino
está sincronizada antes de gravar. A aplicação não detecta todos esses casos.
O PDF não contém os caminhos dos dispositivos, identificadores físicos,
códigos de peça, saídas brutas ou credenciais consultadas pelo aplicativo.
Filtros podem omitir textos legítimos e não garantem a detecção de dados
pessoais inseridos em descrições arbitrárias. Proteja a cópia salva.
As medições não garantem ausência de defeitos, vida útil restante ou
segurança futura dos dados. Consulte as [limitações de gravação](architecture.md#relatórios-técnicos).

## Uso no terminal

[Opções e diferenças em relação à GUI](../README.md#terminal).
O terminal não exporta JSON. Na instalação editável, use o comando
`pc-diagnostic` ou `python -m pc_diagnostic` com as mesmas opções.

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

A versão do Windows abaixo inclui o build. Ela descreve a versão do
sistema e não identifica, por si só, a edição comercial.

```text
PC Diagnostic 0.1.0.dev0
Coleta em 02/01/2026 03:04:05 UTC
Diagnóstico completo

[Sistema]
  Sistema operacional      Windows
  Versão do sistema        10.0.12345
  Versão do Python         3.14.6
  Arquitetura do Python    AMD64
  Tempo de atividade       1 dia e 02:03:04

[Processador]
  Modelo                   CPU de teste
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
  Uso do volume            25%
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

## Testes por grupo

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

Na validação local do inventário, o Windows usou Python 3.14.6, PySide6
6.12.1, psutil 7.2.2 e pywin32 312. A [matriz de CI](../README.md#testes-e-qualidade)
distingue a cobertura do núcleo e os trabalhos específicos do Windows.

## Licenças

O código do projeto mantém a [licença MIT](../LICENSE). O PySide6 tem
[licenciamento próprio](https://pypi.org/project/PySide6/6.12.1/), com
opções LGPLv3, GPLv2, GPLv3 e comercial. Antes de redistribuir, verifique
os [termos dos componentes Qt](https://doc.qt.io/qtforpython-6/licenses.html)
e de terceiros incluídos na distribuição.
