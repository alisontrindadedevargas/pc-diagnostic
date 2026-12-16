# Plano de desenvolvimento

A P00 é a etapa em revisão. Os objetivos seguintes são propostas para
planejamento e dependem de autorização própria.

| Etapa | Objetivo | Critério de conclusão proposto |
| --- | --- | --- |
| P00 — Fundação | Preparar o pacote, o ambiente, a documentação e as ferramentas de qualidade. | Instalação editável, importação, testes, lint e formatação validados. |
| P01 — Núcleo de diagnóstico | Consultar dados locais e reuni-los em um resultado comum. | Testes cobrem consultas bem-sucedidas, dados indisponíveis e falhas parciais. |
| P02 — Interface de terminal | Expor o diagnóstico sob demanda pelo terminal. | O usuário consegue ler o resumo e identificar itens indisponíveis. |
| P03 — Interface gráfica | Apresentar os mesmos resultados em uma janela. | A interface utiliza os serviços existentes e apresenta os estados de erro. |
| P04 — Recursos avançados | Avaliar e priorizar extensões como monitoramento e relatórios. | Cada recurso aprovado tem testes e critérios de privacidade definidos e verificados. |
| P05 — Distribuição e publicação | Preparar artefatos de distribuição e instruções de instalação. | A instalação é verificada em ambiente limpo para cada plataforma anunciada. |

O [escopo da versão inicial](requirements.md) orienta as etapas P01 e P02.
As responsabilidades previstas para cada parte do código estão descritas
na [arquitetura](architecture.md).
