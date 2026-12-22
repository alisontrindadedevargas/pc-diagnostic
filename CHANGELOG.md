# Histórico de alterações

## Unreleased

A versão de desenvolvimento `0.1.0.dev0` está em avaliação interna. Não há release pública.

### Funcionalidades implementadas

- Diagnóstico local de sistema, CPU, memória e volumes, com resultados parciais e opção de omitir armazenamento.
- Interface de terminal em português e janela com seis abas, controle de interrupção e indicação de resultados anteriores.
- Inventário de hardware com WMI opcional no Windows, monitoramento de CPU e RAM e estatísticas da sessão.
- Consulta SMART opcional com smartctl e acompanhamento de sensores com psutil no Linux ou LibreHardwareMonitor no Windows.
- Prévia e exportação local de relatórios PDF com seções selecionadas.
- Pacote portátil Windows x64 e instalador por usuário com remoção recuperável.

### Correções e documentação

- Inclusão do número de build na versão do Windows e preservação de leituras parciais de bateria.
- Tratamento da falha de restauração da busca de DLLs no aplicativo empacotado.
- [Manual](docs/manual.md), [solução de problemas](docs/troubleshooting.md) e [orientações de segurança](SECURITY.md).

Consulte o [plano de desenvolvimento](docs/roadmap.md) para acompanhar as pendências de distribuição.
