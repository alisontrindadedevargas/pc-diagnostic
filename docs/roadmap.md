# Plano de desenvolvimento

O código do portátil e do instalador está integrado à `main`. Os binários
`0.1.0.dev0` continuam em avaliação interna. A publicação depende de
revisão técnica, licenças, validação em Windows limpo e autorização.

## Situação da distribuição

| Etapa | Estado | Alcance |
| --- | --- | --- |
| P05-A | Homologação técnica com ressalvas | Diagnóstico, inventário, monitoramento e PDF avaliados localmente. Permanecem as [limitações de SMART e sensores](windows.md#como-usar). |
| P05-B | Integrada | [Portátil Windows x64](windows.md), com janela, CLI e auxiliar isolado. |
| P05-C | Integrada | [Instalador por usuário](installer.md) com reinstalação da mesma versão e remoção recuperável. |
| P05-D1 | Concluída | Auditoria documental e levantamento das pendências de licenciamento e distribuição. |
| P05-D2 | Integrada | Apresentação do repositório, capturas sintéticas e atualização das referências técnicas. |
| P05-D3 | Em revisão | Documentação essencial com [manual](manual.md), [solução de problemas](troubleshooting.md), [histórico](../CHANGELOG.md) e [segurança](../SECURITY.md). |

## Próximas etapas propostas

- **P05-D4 — Licenças, componentes e homologação em Windows limpo.** Resolver as pendências abaixo e testar o portátil e o instalador sem Python pré-instalado. Verificar os pré-requisitos reais, inclusive a hipótese sobre `mfc140u.dll`.
- **P05-E — Revisão final e primeira release pública de avaliação.** Conferir evidências, limitações de SMART e sensores, situação da assinatura digital e autorização de distribuição. A publicação depende da conclusão da P05-D4 e de aprovação explícita.

### Pendências para a P05-D4

| Referência da auditoria | Decisão pendente |
| --- | --- |
| D15 | Delimitar o aceite da MIT e relacionar componentes, licenças, fontes e versões dos terceiros. |
| D16 | Fixar origens dos avisos, verificar as versões de OpenSSL e Qt e conferir entidades HTML e conteúdo dos avisos do Qt PDF. |
| D17 | Avaliar metadados de versão dos executáveis, procedência por componente e ordem de assinatura e cálculo dos hashes. |
| D18 | Coordenar mudanças de versão, hashes e contagens entre pacote, instalador e testes, com nova homologação. |

## Funcionalidades integradas

| Etapa | Objetivo | Critério de validação |
| --- | --- | --- |
| P00 — Fundação | Preparar o pacote, o ambiente, a documentação e as ferramentas de qualidade. | Instalação editável, importação, testes, lint e formatação validados. |
| P01 — Núcleo de diagnóstico | Reunir sistema, CPU, memória e volumes locais em um resultado Python. | Simular sucesso e falhas parciais, verificar privacidade, realizar integração local de leitura e configurar a CI. |
| P02 — Interface de terminal | Executar a consulta por comando ou módulo Python. | Exibir resumo em português, ajuda e versão, permitir omissão do armazenamento e distinguir erros e resultados parciais. |
| P03 — Interface gráfica | Oferecer uma janela PySide6 opcional para o serviço existente. | Validar coleta isolada, interrupção assíncrona, resultados parciais, privacidade e testes gráficos separados na CI. |
| P04-A — Inventário avançado | Identificar componentes por consulta local explícita. | Validar seleção de propriedades WMI, normalização, privacidade, isolamento e resultados parciais nas duas interfaces. |
| P04-B — Monitoramento em tempo real | Acompanhar CPU e RAM na janela em sessões sob demanda. | Verificar cadência, estatísticas da sessão, histórico limitado, lacunas, comunicação e encerramento assíncrono. |
| P04-C — Diagnóstico de armazenamento | Consultar indicadores SMART sob demanda com smartctl opcional. | Validar a descoberta, a seleção, a interpretação ATA e NVMe, a privacidade e o controle do processo com simulações. Reservar a leitura real para validação autorizada separadamente. |
| P04-D — Sensores avançados | Acompanhar sensores na quinta aba sob demanda. | Validar provedores simulados, comunicação restrita ao loopback, identidade, privacidade, extremos da sessão e interrupção assíncrona. |
| P04-E — Relatórios técnicos | Exportar resultados selecionados em PDF local. | Validar a prévia, os dados congelados, a privacidade, a paginação e a gravação segura com exemplos sintéticos. |

Os [requisitos](requirements.md) orientam as etapas P01 a P05-C.
As responsabilidades previstas para cada parte do código estão descritas
na [arquitetura](architecture.md).
