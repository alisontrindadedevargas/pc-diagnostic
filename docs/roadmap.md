# Plano de desenvolvimento

O pacote portátil da P05-B foi integrado à `main`. O instalador da P05-C
está em revisão local. A publicação depende de autorização.

| Etapa | Objetivo | Critério de conclusão proposto |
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
| P05-A — Homologação | Conferir resultados em hardware autorizado. | Registrar limitações de acesso ao SMART e ao servidor de sensores. |
| P05-B — Windows x64 | Preparar o [pacote portátil](windows.md). | Verificar a janela, CLI, auxiliares, PDF sintético, licenças e manifesto. Registrar pendências de ambiente limpo. |
| P05-C — Instalador Windows | Instalar por usuário o [pacote aprovado](installer.md). | Validar integridade, atalhos, reinstalação e remoção com preservação de documentos. |

Os [requisitos](requirements.md) orientam as etapas P01 a P05-C.
As responsabilidades previstas para cada parte do código estão descritas
na [arquitetura](architecture.md).
