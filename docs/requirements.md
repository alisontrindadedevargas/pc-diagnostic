# Requisitos

## Escopo da versão inicial

A triagem local sob demanda reúne o núcleo de diagnóstico da P01,
a interface de terminal da P02, a janela opcional da P03, o inventário
da P04-A, o monitoramento da P04-B, os indicadores SMART da P04-C,
os sensores da P04-D e a exportação local da P04-E.
A instalação sem Qt deve manter a consulta Python e os comandos
de terminal. Consultar o diagnóstico original dispensa o extra de inventário.

Histórico automático e transmissão de relatórios ficam fora desse recorte.
A P05-B acrescenta o [pacote portátil para Windows x64](windows.md) para
revisão interna. Ele deve preservar as seis abas, a CLI e o isolamento dos
processos, incluir o runtime e iniciar sem elevação ou coleta automática.
Instalador, assinatura e publicação ficam fora da P05-B.

Na P05-C, o [assistente Windows x64](installer.md) deve preservar o pacote
portátil, exigir confirmação, funcionar offline e limitar as alterações
ao perfil atual. Atalho na área de trabalho e abertura ao concluir são
opcionais e começam desmarcados. A remoção deve preservar arquivos pessoais
e alterações alheias ao pacote. A atualização entre versões está pendente.

## Requisitos funcionais

| ID | Comportamento esperado | Critério de aceitação |
| --- | --- | --- |
| RF01 | Iniciar uma consulta local pelo terminal na P02. | O comando instalado e o módulo Python apresentam o mesmo relatório em português. |
| RF02 | Consultar sistema, processador, memória e armazenamento na P01. | Uma chamada Python retorna os quatro resultados, com unidades explícitas e o início da coleta em UTC. |
| RF03 | Preservar resultados parciais na P01. | O relatório separa acesso negado, informação ausente e erro operacional, mantendo as demais medições. |
| RF04 | Permitir omissão do armazenamento. | `--skip-storage` mantém as outras consultas e identifica a omissão sem iniciar a coleta de volumes. |
| RF05 | Consultar a ajuda e a versão instalada. | `--help` e `--version` funcionam sem carregar coletores. |
| RF06 | Abrir a janela por comando ou módulo. | Não há consulta inicial e o armazenamento começa desmarcado. |
| RF07 | Acompanhar e interromper uma consulta. | A janela indica atividade, permite cancelar ou fechar e impede consultas simultâneas. |
| RF08 | Examinar resultados na janela. | Os cartões preservam zeros e resultados parciais, identificam omissão e distinguem uma leitura anterior após falha. |

## Requisitos não funcionais

- **RNF01 — Privacidade.** Processar os dados localmente, sem telemetria
  ou persistência automática. Excluir identificadores pessoais do resumo.
- **RNF02 — Integridade.** Restringir as cinco modalidades de coleta
  a consultas de leitura com as permissões do usuário. A sexta aba,
  Relatórios, pode gravar o PDF a pedido (RF33). Instalação e remoção
  alteram arquivos, atalhos e registros do produto no perfil atual,
  conforme os critérios da P05-C.
- **RNF03 — Portabilidade.** Isolar consultas específicas de plataforma e
  documentar as combinações de sistema e Python efetivamente testadas.
- **RNF04 — Testabilidade.** Permitir testes dos serviços com dados
  simulados, independentemente do hardware disponível.
- **RNF05 — Manutenção.** Usar UTF-8, nomes técnicos em inglês e
  documentação principal em português. Validar testes, lint e formatação.

## Critérios técnicos da P01

- Usar o psutil como única dependência de execução e manter as consultas
  independentes da apresentação. Importar o pacote não inicia leituras.
- Medir CPU global por 100 ms e representar frequência em MHz, atividade
  em segundos, capacidade em bytes e utilização em porcentagem. Preservar
  zeros medidos e usar `None` para medições indisponíveis.
- Usar memória disponível conforme `virtual_memory().available`.
- Consultar espaço apenas após classificar o volume como local adequado.
  Omitir volumes de tipo incerto e registrar a limitação. Preservar o
  restante da consulta em caso de acesso negado.
- Não expor hostname, conta, caminhos pessoais, números de série ou texto
  bruto de exceções. A identificação de volumes vale por consulta.
- Não inferir saúde física do armazenamento a partir de sua utilização.
- Simular consultas nos testes unitários. Executar a integração local em
  leitura separadamente, divulgando somente o estado de cada coleta.
- Configurar a CI em Windows e Ubuntu para Python 3.11, 3.12, 3.13 e 3.14
  em pull requests para `main` e pushes nessa branch.

Os [campos e limites de cada coletor](architecture.md) detalham esses critérios.

## Critérios técnicos da P02

- Utilizar argparse e os metadados da instalação, sem dependências novas.
  Aceitar `pc-diagnostic` e `python -m pc_diagnostic` com as mesmas opções.
- Avisar em `stderr` antes da consulta sobre o modo de leitura e o risco de
  bloqueio do armazenamento quando ativo. Produzir texto em `stdout` sem
  sequências ANSI e permitir redirecionamento.
- Apresentar coleta em UTC, tempo de atividade, versões, CPU, memória,
  volumes e ocorrências. Exibir capacidades em GiB e manter os percentuais
  fornecidos. Exibir `Indisponível` para dados ausentes e preservar zeros.
- Usar no máximo a letra da unidade no Windows e identificação genérica no
  Linux. Agrupar ocorrências iguais sem alterar o relatório.
- Retornar 0 para relatório completo, parcial, com omissão, ajuda ou versão,
  1 para falha fatal e 2 para argumentos inválidos. Evitar mensagens que
  reproduzam dados sensíveis.

## Critérios técnicos da P03

- Manter o PySide6 opcional no extra `gui`, com instruções quando ausente.
  Oferecer `pc-diagnostic-gui` e `python -m pc_diagnostic.gui`.
- Usar layouts redimensionáveis, controles de teclado e indicadores de
  utilização com o valor numérico correspondente. Identificar o horário
  UTC, a arquitetura do Python e os dados indisponíveis.
- Isolar a consulta em um processo Python sem Qt e validar o JSON interno
  versionado. Limitar a resposta a 256 KiB. Tratar falhas de início, saída
  anormal e respostas incompletas sem expor detalhes privados.
- Solicitar encerramento após 60 segundos ou por ação do usuário. Aguardar
  o término por sinais, sem bloquear a janela ou garantir saída imediata.
- Exercitar a interface com dados simulados e processos controlados.
  Separar a validação gráfica da matriz sem Qt. A execução local da GUI
  usa Windows, Python 3.14.6 e PySide6 6.12.1.

## Critérios técnicos da P04-A

- **RF09** — Consultar o inventário separadamente por `run_inventory()`,
  `--inventory` ou **Consultar hardware**. Abrir a janela e trocar de aba
  não podem iniciar leituras. Recusar `--inventory --skip-storage` com código 2.
- **RF10** — Exibir múltiplos processadores, módulos e GPUs, placa-mãe,
  BIOS e bateria. Identificar falhas, ausência de suporte ou dependência,
  dados parciais, autonomia desconhecida e ausência confirmada de bateria.
- **RF11** — Restringir a consulta WMI ao computador local, sem PowerShell.
  Usar somente as [propriedades autorizadas](architecture.md#inventário-de-hardware).
  Omitir identificadores exclusivos e rejeitar textos inseguros.
- **RF12** — Preservar a consulta de diagnóstico e o protocolo original.
  Usar um processo isolado por coleta gráfica, com exclusão mútua entre
  as duas áreas, limite de resposta, cancelamento e timeout assíncronos.
- **RF13** — Não inferir slots vazios, modo de inicialização, VRAM,
  saúde da bateria ou frequência física da memória. Nenhuma coleta
  contínua, instalação de driver ou alteração de configuração faz parte da P04-A.

## Critérios técnicos da P04-B

- **RF14** — Iniciar o monitoramento apenas por comando explícito na
  terceira aba. Consultar CPU global por intervalo positivo de 1 s,
  frequência reportada em MHz e RAM total, disponível e percentual.
  Manter a cadência em falhas rápidas e evitar rajadas após atrasos.
- **RF15** — Registrar em memória sequência, UTC e tempo monotônico.
  Preservar zeros, separar ausências e rejeitar números inválidos.
  Calcular os extremos válidos da sessão independentemente da janela
  gráfica. Reiniciar os cálculos a cada nova sessão.
- **RF16** — Desenhar CPU e RAM de 0 a 100% pelos tempos efetivos.
  Limitar o histórico a 120 s e 121 amostras. Interromper o traçado
  em leituras ausentes, sequências descontínuas ou atrasos acima de 2 s.
- **RF17** — Usar um worker persistente e isolado, sem Qt, rede ou WMI.
  Validar o [protocolo NDJSON](architecture.md#monitoramento-em-tempo-real)
  e limitar o trabalho por evento. Não divulgar exceções ou salvar dados.
- **RF18** — Impedir sobreposição entre coletas. Oferecer
  interrupção por botão ou Esc, redimensionamento e fechamento assíncrono.
  Expirar após 10 s sem primeira mensagem ou 5 s de inatividade posterior.
  Preservar o histórico após falha ou interrupção, sem reinício automático.

## Critérios técnicos da P04-C

- **RF19** — Na aba Armazenamento, selecionar explicitamente uma instalação
  confiável do smartctl. Não pesquisar no PATH nem executar automaticamente.
  A ausência do programa não pode impedir o uso das demais funcionalidades.
- **RF20** — Descobrir discos por JSON e consultar somente um dispositivo
  da descoberta vigente. Rejeitar partições, identificadores arbitrários,
  combinações de protocolo incompatíveis e argumentos livres.
- **RF21** — Mostrar identificação, capacidade, firmware, temperatura, horas,
  ciclos, condição e atributos ATA ou indicadores NVMe. Preservar zeros,
  ausências e alertas de falha parcial. Não calcular saúde universal em
  percentual, impor limiar térmico genérico ou truncar desgaste a 100%.
- **RF22** — Separar estado operacional de condição SMART. Validar versão,
  estrutura, tipos, limites e máscara de saída. Descartar mensagens brutas,
  identificadores persistentes e campos fora da projeção autorizada.
- **RF23** — Executar diretamente com QProcess, sem shell. Impedir operações
  concorrentes entre as cinco modalidades de coleta e a aba Relatórios
  (RF30 e RF31). Limitar cada execução SMART a 30 s, aceitar
  cancelamento e aguardar a saída assíncrona. Manter o layout em 390 px.
- **RF24** — Limitar a consulta aos [comandos de leitura](architecture.md#saúde-de-discos-físicos).
  Não alterar SMART, energia, firmware ou partições, nem iniciar autotestes,
  varreduras, reparos ou benchmarks. Usar apenas simulações nos testes.

## Critérios técnicos da P04-D

- **RF25** — Iniciar sensores somente por solicitação na quinta aba.
  Executar um processo isolado sem Qt com cadência alvo de 2 s, controle
  de inatividade e cancelamento assíncrono. Não reiniciar automaticamente.
- **RF26** — No Linux, consultar somente as funções de temperatura e
  ventoinhas disponíveis no psutil. Preservar limites reportados válidos.
  Não atribuir zonas ACPI ou grupos desconhecidos à CPU.
- **RF27** — No Windows, exigir confirmação de servidor confiável exclusivo
  de loopback. Permitir apenas GET para 127.0.0.1 em `/data.json`, porta
  inteira entre 1 e 65535. Limitar duração e tamanho. Excluir resolução
  de nomes, proxies, redirecionamentos, credenciais, descoberta e controle.
- **RF28** — Usar somente medições numéricas de temperatura, rotação,
  tensão e potência. Diferenciar ausência de zero. Calcular extremos locais
  por identidade temporária e descartar associações ambíguas.
- **RF29** — Preservar o histórico em memória após interrupção. Sinalizar
  falhas e lacunas sem divulgar texto livre, identificadores físicos ou
  nomes de máquinas. Usar simulações nos testes e manter a CLI inalterada.

## Critérios técnicos da P04-E

- **RF30** — A sexta aba permite selecionar separadamente as cinco
  modalidades com resultados disponíveis. Consultas ausentes são indicadas
  e nunca iniciadas pela exportação. Preservar a CLI e a largura de 390 px.
- **RF31** — Congelar a seleção e os dados estruturados em uma projeção
  imutável. Impedir coletas concorrentes durante a geração e a gravação.
  Invalidar a prévia em caso de nova consulta ou mudança de seleção.
- **RF32** — Apresentar relatório A4 paginado, em português, com datas UTC,
  tabelas, alertas SMART, dados ausentes, históricos, estados operacionais,
  extremos observados e ressalvas das seções incluídas.
- **RF33** — Gravar somente por solicitação explícita em destino local,
  usando os bytes revisados. Confirmar substituição, tratar falhas sem
  truncar arquivos preexistentes e informar sucesso, cancelamento ou erro.
- **RF34** — Excluir identificadores pessoais e saídas brutas da projeção,
  tratar campos como texto simples e dispensar novas dependências. Verificar
  a exportação exclusivamente com dados sintéticos nos testes e exemplos.

## Verificação dos requisitos

| Escopo | Evidência e limite |
| --- | --- |
| RF23, RF30 e RF31 | [Testes da janela](../tests/gui/test_reports.py) verificam bloqueio da prévia durante coleta e exclusão de novas operações durante a geração. |
| RF32 a RF34 | [Testes dos relatórios](../tests/test_reports.py) e da janela exercitam projeção, privacidade, prévia e gravação sintéticas. |
| P05-B | [Ensaio do portátil](../tools/windows/check.py) em pasta separada. Ainda falta homologar em Windows limpo. |
| P05-C e RNF02 | [Testes Python](../tests/test_installer.py) conferem entradas e configuração. [Cenários C#](../tools/windows/installer/Checks.cs) exercitam falhas e retomada da remoção com dados sintéticos. |
| P05-C em uso | [Homologação local](installer.md#homologação-local) de instalação por usuário, reinstalação da mesma versão e remoção com preservação de documentos. Não demonstra migração de versões. |

## Fundação e compatibilidade

- Declarar Python 3.11 como versão mínima no `pyproject.toml`. Essa
  declaração orienta a instalação e o lint. A evidência de execução local
  limita-se ao Python 3.14.6 no Windows. A [matriz sem Qt](../README.md#testes-e-qualidade)
  também exercitou Python 3.11 a 3.14 no Windows e no Ubuntu.
- Manter o pacote em `src/pc_diagnostic/`.
  Usar pytest e Ruff no ambiente virtual de desenvolvimento.
- Permitir a instalação editável e a importação do pacote sem iniciar
  consultas ao sistema, acesso à rede ou interfaces.
- Preservar a licença MIT e manter os arquivos locais do editor e do
  ambiente virtual fora do controle de versão.
