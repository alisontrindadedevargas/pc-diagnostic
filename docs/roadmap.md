# Plano de desenvolvimento

As etapas P00 a P02 foram integradas à `main`. A P03 está em revisão
técnica local. A publicação e as próximas etapas dependem de autorização.

| Etapa | Objetivo | Critério de conclusão proposto |
| --- | --- | --- |
| P00 — Fundação | Preparar o pacote, o ambiente, a documentação e as ferramentas de qualidade. | Instalação editável, importação, testes, lint e formatação validados. |
| P01 — Núcleo de diagnóstico | Reunir sistema, CPU, memória e volumes locais em um resultado Python. | Simular sucesso e falhas parciais, verificar privacidade, realizar integração local de leitura e configurar a CI. |
| P02 — Interface de terminal | Executar a consulta por comando ou módulo Python. | Exibir resumo em português, ajuda e versão, permitir omissão do armazenamento e distinguir erros e resultados parciais. |
| P03 — Interface gráfica | Oferecer uma janela PySide6 opcional para o serviço existente. | Validar coleta isolada, interrupção assíncrona, resultados parciais, privacidade e testes gráficos separados na CI. |
| P04 — Recursos avançados | Avaliar e priorizar extensões como monitoramento e relatórios. | Cada recurso aprovado tem testes e critérios de privacidade definidos e verificados. |
| P05 — Distribuição e publicação | Preparar artefatos de distribuição e instruções de instalação. | A instalação é verificada em ambiente limpo para cada plataforma anunciada. |

O [escopo da versão inicial](requirements.md) orienta as etapas P01 a P03.
As responsabilidades previstas para cada parte do código estão descritas
na [arquitetura](architecture.md).
