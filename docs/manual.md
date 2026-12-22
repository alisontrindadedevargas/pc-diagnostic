# Manual do PC Diagnostic

O PC Diagnostic ajuda a investigar lentidão, falta de espaço e dúvidas sobre os componentes do computador. As consultas são locais e só começam quando você as solicita. O programa não realiza reparos automáticos nem descarta todos os defeitos.

[Primeira execução](#primeira-execução) · [Relatórios](#relatórios) · [Terminal](#terminal) · [Solução de problemas](troubleshooting.md)

## Escolha como abrir

Os pacotes de avaliação interna para Windows x64 incluem o ambiente de execução. A validação em Windows limpo continua pendente. Antes de abrir, [confira a origem e o SHA-256](windows.md#verificar-o-arquivo). Os binários não têm assinatura digital. Em caso de dúvida, pare e mantenha as proteções do sistema ativas.

- **[Portátil](windows.md#como-usar)** — Extraia o ZIP inteiro em uma pasta local confiável. Abra `PCDiagnostic.exe` sem elevação. Mantenha a pasta `_internal` e os demais arquivos juntos.
- **[Instalador](installer.md#uso-e-alterações-previstas)** — Requer .NET Framework 4.8 compatível e WScript.Shell disponível. Feche o programa, abra o arquivo terminado em `-setup.exe` como usuário comum e confira a licença e o destino. Clique em **Instalar**. O atalho da área de trabalho é opcional. Abra **PC Diagnostic** pelo menu Iniciar.
- **[Código-fonte](../README.md#executar-pelo-código-fonte)** — Use Python 3.11 ou superior, ambiente virtual e o extra `gui` para a janela. No Windows, `inventory` habilita a integração WMI.

## Primeira execução

A janela abre sem coletar dados. Comece por **Diagnóstico**. Durante uma coleta, aguarde a liberação das outras abas. Para interromper, use o botão da operação ou Esc e aguarde o processo terminar.

Todas as imagens abaixo mostram **dados sintéticos**. Selecione uma imagem para ampliá-la.

### Diagnóstico

Deixe **Incluir armazenamento** desmarcado e clique em **Executar diagnóstico**. Confira sistema, CPU, RAM, horário em UTC e ocorrências. Para medir espaço livre, marque a opção antes de repetir a consulta, como na imagem. Se suspeitar de falha no disco, evite essa leitura.

![Diagnóstico sintético com a consulta opcional de volumes habilitada](assets/screenshots/diagnostico.png)

### Inventário de hardware

Clique em **Consultar hardware** para conferir processador, placa-mãe, BIOS, memória, vídeo e bateria. Os grupos disponíveis variam conforme a plataforma. A velocidade da memória informada pelo WMI não comprova o clock físico.

![Inventário sintético com componentes e bateria de exemplo](assets/screenshots/inventario.png)

### Monitoramento

Clique em **Iniciar monitoramento** e observe se o uso de CPU ou RAM permanece elevado durante a lentidão. O gráfico mostra até dois minutos. Os extremos abrangem toda a sessão. Lacunas indicam atrasos ou dados ausentes. Clique em **Interromper monitoramento** para consultar o histórico.

![Gráficos sintéticos e extremos da sessão de CPU e RAM](assets/screenshots/monitoramento.png)

### Armazenamento

Espaço livre e saúde física são medidas diferentes. Mesmo uma leitura SMART pode despertar ou afetar um disco com defeito. **Se houver risco de perda de dados, evite novas consultas e procure avaliação especializada.**

Com um `smartctl` confiável, use **Localizar smartctl**, **Localizar discos**, selecione o disco e clique em **Consultar saúde**. Leia os alertas mesmo em resultados parciais. A descoberta, sozinha, não avalia o disco. A leitura física ATA/NVMe ainda aguarda homologação. Veja os [limites do SMART](consultas.md#armazenamento-e-smart).

![Consulta SMART sintética de um disco NVMe](assets/screenshots/armazenamento.png)

### Sensores

No Linux, a disponibilidade depende do psutil e dos drivers. No Windows, use apenas um LibreHardwareMonitor confiável já ativo e com escuta exclusiva em loopback confirmada de forma independente. Se não puder garantir essa restrição, mantenha a integração desligada.

Confira a porta e confirme a restrição no Windows. Clique em **Iniciar leitura**. Compare o valor atual com os extremos da sessão. Não há limite universal de temperatura. Use **Interromper leitura** ao terminar.

![Leituras sintéticas de temperatura, rotação, tensão e potência](assets/screenshots/sensores.png)

## Relatórios

1. Encerre as sessões ativas. Selecione em **Relatórios** apenas as seções necessárias.
2. Clique em **Gerar prévia** e use **Ampliar** para revisar as páginas. Cada seção pode ter um horário diferente. A prévia não inicia coletas.
3. Clique em **Exportar PDF**. Escolha uma pasta privada, fora da instalação e sem sincronização. Confira o nome antes de confirmar uma substituição.

O PDF não tem senha nem criptografia. Os filtros não garantem anonimização. Revise os dados antes de compartilhar. Ao fechar a janela, os resultados da sessão não ficam disponíveis para nova exportação.

![Prévia sintética de um relatório com cinco seções selecionadas](assets/screenshots/relatorios.png)

## Como interpretar

- **Zero** é uma medição válida. **Indisponível** significa que o valor não pôde ser obtido. Uma consulta omitida foi dispensada.
- **Parcial** preserva os dados obtidos. Confira as ocorrências. **Histórico** ou **anterior** identifica dados de outra leitura.
- Uma consulta concluída responde ao que foi medido naquele momento. Um pico de uso não comprova defeito e um SMART aprovado não garante a integridade futura dos dados.

## Terminal

No PowerShell, entre na pasta que contém `pc-diagnostic.exe`. Use `.\pc-diagnostic.exe --help` ou `.\pc-diagnostic.exe --version` sem iniciar consultas. Para investigar lentidão sem consultar volumes, use o comando abaixo.

```powershell
.\pc-diagnostic.exe --skip-storage
```

Sem opções, a CLI inclui os volumes elegíveis. Use `--inventory` separadamente. O código 0 pode indicar resultado parcial. Veja [saídas e exemplos](consultas.md#uso-no-terminal).

## Remoção

Feche o programa. Para a edição instalada, use **Aplicativos instalados** no Windows ou `Uninstall.exe` na pasta do produto. Confirme a remoção. Preserve documentos e arquivos modificados que permanecerem no destino. Se a operação falhar, siga a [retomada segura](installer.md#retomar-uma-desinstalação-interrompida).

A edição portátil é independente. Antes de retirar a pasta extraída, confira se há documentos pessoais nela.

[Segurança e privacidade](../SECURITY.md) · [Referência das consultas](consultas.md) · [Voltar ao README](../README.md)
