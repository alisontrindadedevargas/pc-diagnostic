# Solução de problemas

Comece pelo sintoma observado. Se houver risco de perda de dados, interrompa as consultas ao disco e procure assistência especializada.

## A janela não abre ou o Windows exibe um aviso

Os pacotes internos não têm assinatura digital. [Confira a origem e o SHA-256](windows.md#verificar-o-arquivo). Se o Windows bloquear a execução ou o hash divergir, pare. Não desative proteções nem baixe DLLs avulsas.

No portátil, confira se extraiu todo o ZIP e manteve `_internal` ao lado de `PCDiagnostic.exe`. Não abra o auxiliar de coleta. Se aparecer uma falha ao restaurar a busca de DLLs, deixe a aplicação encerrar e confira o pacote antes de reabrir. Não altere o PATH.

## A consulta está incompleta ou foi interrompida

- **Valor indisponível** — Confira o horário, as ocorrências e o suporte do provedor. Um campo ausente não equivale a zero. Se faltarem volumes, confira a opção **Incluir armazenamento** e os [critérios de seleção](architecture.md#seleção-conservadora-de-volumes).
- **Falha no WMI** — Confira o grupo afetado no inventário. No Windows com código-fonte, verifique se usou o ambiente com o extra `inventory`. Em ambiente administrado, peça ao responsável que verifique o acesso ao WMI. Não altere permissões para contornar a falha.
- **Cancelamento ou tempo limite** — Aguarde a liberação das abas. Uma chamada do sistema pode atrasar a saída. Confira se a leitura exibida é anterior. Se o atraso ocorreu com volumes, mantenha a opção desmarcada na próxima consulta ou use `--skip-storage` na CLI.

## SMART ou sensores indisponíveis

- **SMART** — Confira a procedência e a seleção do `smartctl`. Após reconectar um dispositivo, a lista anterior pode estar desatualizada. SCSI, RAID e alguns adaptadores podem impedir a interpretação. A falta de leitura não determina a saúde do disco. Consulte os [limites do provedor](consultas.md#armazenamento-e-smart).
- **Sensores** — No Linux, o sistema pode não expor leituras. No Windows, confira a porta e a confirmação de loopback exclusivo. Se houver exigência de autenticação ou dúvida sobre a escuta, dispense a integração. Preserve a autenticação e os demais controles. Veja os [requisitos de sensores](consultas.md#sensores-de-hardware).

## Não consigo exportar o PDF

Encerre sessões ativas e marque uma seção com resultado. Para SMART, a descoberta de discos é insuficiente. Se mudou a seleção ou iniciou outra coleta, gere uma nova prévia. Em caso de falha ao gravar, tente um nome novo em pasta local privada, gravável e sem sincronização. Preserve o arquivo anterior.

## O instalador ou o desinstalador não conclui

Feche a janela, a CLI e os auxiliares. Confira os [requisitos e o destino](installer.md#uso-e-alterações-previstas). A reinstalação da mesma versão pode repor arquivos ausentes. Outra versão ou uma pasta residual pode impedir a instalação. Preserve documentos e examine os resíduos antes de tentar novamente.

Se a remoção falhar, resolva o impedimento de acesso e abra `Uninstall.exe` diretamente, mesmo se a entrada do Windows já tiver desaparecido. Não exclua o marcador, a pasta inteira ou chaves do Registro. Siga a [retomada documentada](installer.md#retomar-uma-desinstalação-interrompida).

Se precisar de ajuda, anote a versão, a operação, a mensagem sem dados pessoais e os passos mínimos. Para suspeitas de vulnerabilidade, consulte a [política de segurança](../SECURITY.md).

[Manual do usuário](manual.md) · [README](../README.md)
