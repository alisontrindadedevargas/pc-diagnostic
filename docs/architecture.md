# Arquitetura

## Fundação implementada na P00

O código do pacote fica em `src/pc_diagnostic/` e os testes ficam em
`tests/`. Essa separação ajuda a detectar erros de empacotamento. O teste
importa `pc_diagnostic` após a instalação editável, sem acrescentar `src/`
ao caminho de busca do Python por configuração do pytest.

O `pyproject.toml` concentra os metadados, a descoberta de pacotes pelo
setuptools e as regras do pytest e do Ruff. O extra `dev` permite instalar
as ferramentas de qualidade separadamente do pacote de execução. O uso de
um único programa para lint e formatação reduz a configuração necessária.

## Fluxo proposto para o diagnóstico

O usuário inicia uma consulta pela interface. Um serviço solicita os dados
aos coletores e devolve um resultado que a interface apresenta. Cada
responsabilidade terá um módulo quando surgir a primeira função que o exija.

| Responsabilidade | Módulo previsto | Limite |
| --- | --- | --- |
| Coleta | `collectors` | Consultar recursos locais e identificar falhas específicas do sistema operacional. |
| Representação | `models` | Descrever valores, unidades e motivos de indisponibilidade sem definir a aparência da saída. |
| Coordenação | `services` | Reunir resultados parciais e aplicar as mesmas regras para todas as interfaces. |
| Apresentação | `cli` e futura interface gráfica | Receber a solicitação e exibir o resultado sem consultar o sistema diretamente. |

Por exemplo, se o sistema negar acesso a um volume, o serviço poderá manter
os dados de memória e indicar a falha apenas para aquele volume. As duas
interfaces poderão exibir o mesmo resultado sem duplicar regras de coleta.

## Privacidade

- A importação do pacote deve ser livre de coleta. O diagnóstico dependerá
  de uma solicitação explícita do usuário.
- Cada coletor deverá buscar apenas os campos necessários. Nomes de usuário,
  números de série e caminhos pessoais ficam fora do resumo inicial.
- O processamento inicial será local e em memória, sem telemetria,
  transmissão externa ou gravação automática de resultados.
- Mensagens de erro deverão explicar a causa útil para a triagem sem
  reproduzir dados pessoais presentes em exceções do sistema.

## Compatibilidade entre sistemas operacionais

As diferenças entre plataformas ficarão nos coletores. A preferência será
por recursos da biblioteca padrão quando fornecerem os dados necessários.
Uma implementação específica poderá ser usada quando uma plataforma exigir
outra forma de consulta.

Os serviços deverão distinguir recurso ausente, acesso negado e valor
medido. Uma métrica indisponível nunca deverá aparecer como zero. A
estratégia de testes prevê simular essas situações nos serviços e validar
as consultas reais em cada sistema antes de declarar suporte.
