# Segurança e comunicação de vulnerabilidades

## Escopo

Estas orientações cobrem o código, a CLI, a janela, os processos auxiliares e os pacotes Windows em avaliação interna. Os binários atuais não têm assinatura digital. [Confira a procedência e o SHA-256](docs/windows.md#verificar-o-arquivo) antes de abrir. A igualdade do hash não autentica o fornecedor. Se houver dúvida, não execute.

## Dados e integrações

- As consultas são locais, de leitura e iniciadas pelo usuário. A aplicação não envia telemetria nem grava medições automaticamente. A instalação por usuário cria arquivos, atalhos e uma [entrada de remoção](docs/installer.md#uso-e-alterações-previstas).
- Descrições do hardware e horários podem identificar o equipamento. A filtragem não garante anonimização. Proteja textos redirecionados da CLI, capturas e PDFs. O PDF é gravado a pedido, sem senha ou criptografia. Revise a prévia e evite pastas sincronizadas.
- O `smartctl` selecionado é um executável externo. A validação do caminho não autentica o programa. Use uma origem confiável e evite novas leituras de discos em risco.
- No Windows, a integração opcional de sensores consulta por HTTP apenas `127.0.0.1`, na porta confirmada pelo usuário. Isso não prova que o servidor escuta exclusivamente em loopback. Sem confirmação independente, ou se o servidor exigir autenticação, não use a integração. Não reduza proteções.

## Como comunicar uma possível vulnerabilidade

Não publique detalhes exploráveis, credenciais, relatórios reais ou identificadores em issues, Pull Requests ou comentários. Prepare a versão afetada, o componente, o impacto observado e passos mínimos de reprodução com dados sintéticos.

Não há canal privado específico anunciado neste documento. Use somente um meio privado confirmado pelo mantenedor. Se não houver um disponível, solicite uma forma de contato sem revelar os detalhes e aguarde a confirmação antes de enviá-los. Não há prazo de resposta anunciado.

Para falhas operacionais, consulte a [solução de problemas](docs/troubleshooting.md).
