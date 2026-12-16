# Requisitos

## Escopo da versão inicial

A primeira versão funcional proposta reúne o núcleo de diagnóstico da P01
e a interface de terminal da P02. O objetivo é permitir uma triagem local
sob demanda. A P00 entrega apenas a fundação para esse trabalho.

Interface gráfica, monitoramento contínuo, histórico, exportação de
relatórios e distribuição de executáveis ficam fora desse recorte.

## Requisitos funcionais propostos

| ID | Comportamento esperado | Critério de aceitação |
| --- | --- | --- |
| RF01 | Iniciar uma consulta local pelo terminal. | O usuário solicita o diagnóstico e recebe um resumo no próprio terminal. |
| RF02 | Resumir sistema operacional, processador, memória e armazenamento. | Cada item disponível aparece identificado, com unidade quando aplicável. |
| RF03 | Preservar resultados parciais. | Se uma consulta falhar, o resumo indica a indisponibilidade e mostra os demais resultados obtidos. |

## Requisitos não funcionais

- **RNF01 — Privacidade.** Processar os dados localmente, sem telemetria
  ou persistência automática. Excluir identificadores pessoais do resumo.
- **RNF02 — Integridade.** Consultar o sistema em modo de leitura e
  respeitar as permissões do usuário, sem alterar configurações do computador.
- **RNF03 — Portabilidade.** Isolar consultas específicas de plataforma e
  documentar as combinações de sistema e Python efetivamente testadas.
- **RNF04 — Testabilidade.** Permitir testes dos serviços com dados
  simulados, independentemente do hardware disponível.
- **RNF05 — Manutenção.** Usar UTF-8, nomes técnicos em inglês e
  documentação principal em português. Validar testes, lint e formatação.

## Restrições técnicas da P00

- Declarar Python 3.11 como versão mínima no `pyproject.toml`. Essa
  declaração orienta a instalação e o lint. A evidência de execução local
  limita-se ao Python 3.14.6 no Windows.
- Manter o pacote em `src/pc_diagnostic/`, sem dependências de execução.
  Usar pytest e Ruff no ambiente virtual de desenvolvimento.
- Permitir a instalação editável e a importação do pacote sem iniciar
  consultas ao sistema, acesso à rede ou interfaces.
- Preservar a licença MIT e manter os arquivos locais do editor e do
  ambiente virtual fora do controle de versão.
