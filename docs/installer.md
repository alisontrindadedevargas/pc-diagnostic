# Instalador Windows x64 por usuário

A P05-C foi integrada à `main`. A versão `0.1.0.dev0` é de avaliação interna. O instalador e o aplicativo
**não têm assinatura digital**. Obtenha-os de uma origem confiável, confira
o SHA-256 e respeite os alertas do Windows. O [ZIP portátil](windows.md)
continua utilizável separadamente. Antes de executar, [calcule e compare o
SHA-256 do instalador](windows.md#verificar-o-arquivo). Em caso de divergência,
interrompa o procedimento. O hash do ZIP não valida o instalador.

## Uso e alterações previstas

1. Feche a aplicação e os processos auxiliares. Abra
   `PC-Diagnostic-0.1.0.dev0-windows-x64-setup.exe` como usuário comum.
2. Confira a licença e o destino fixo `%LOCALAPPDATA%\PC Diagnostic`.
   O atalho no menu Iniciar é obrigatório. O da área de trabalho começa
   desmarcado. Cancele antes de confirmar se não desejar essas alterações.
3. Clique em **Instalar**. Aguarde a conclusão. A opção de abrir a janela
   começa desmarcada. Nenhuma coleta é iniciada pelo assistente.
4. Para remover, use Aplicativos instalados do Windows ou `Uninstall.exe`
   na pasta do produto. Confira o pedido de confirmação.

O assistente funciona offline e extrai temporariamente um auxiliar local e o
ZIP. Requer Windows AMD64, .NET Framework 4.8 compatível e criação de atalhos
pelo objeto COM WScript.Shell disponível. A homologação foi no Windows 11
local. Não há instalação de pré-requisitos, alteração de PATH, integração
de rede, serviço ou atualização automática. O pacote não inclui provedores
SMART ou de sensores. Continuam válidas as [limitações H1-L01 e H1-L02](windows.md#como-usar).
Falta validar o funcionamento em Windows limpo.

O destino recebe os 253 arquivos do portátil e o desinstalador. Os atalhos
se chamam `PC Diagnostic.lnk` e apontam para `PCDiagnostic.exe`. A única
chave gravada diretamente pelo auxiliar é
`HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\PCDiagnostic`.
O nome da chave identifica o produto entre versões.

| Valores | Finalidade |
|---|---|
| DisplayName, DisplayVersion, DisplayIcon | Identificação do aplicativo no Windows |
| InstallLocation, UninstallString | Local esperado e comando de remoção entre aspas |
| NoModify, NoRepair | Desabilitar operações que não são oferecidas pelo painel |
| OwnedHashes | Conferir a propriedade do desinstalador e dos atalhos gerados antes de removê-los |

## Proteções e limites

- A primeira instalação exige pasta e registro ausentes. O auxiliar usa
  pastas conhecidas do Windows e valida os componentes existentes dos
  caminhos. Recusa caminhos relativos, UNC, unidades não fixas, pontos
  de nova análise, destinos extensos e colisões com arquivos de terceiros.
  Se a área de trabalho estiver redirecionada, deixe o atalho desmarcado.
- A instalação exige confirmação. A execução silenciosa é recusada.
  O instalador identifica processos do aplicativo pelo nome e caminho
  e serializa suas próprias operações com um mutex da sessão.
- Uma reinstalação da mesma versão confere o registro e o desinstalador,
  preserva os arquivos válidos e repõe os ausentes. Recusa substituir
  arquivos diferentes no caminho de um item do pacote. Desmarcar o atalho
  opcional ao reinstalar não apaga um atalho criado anteriormente.
  Versões diferentes são recusadas. Uma futura migração exigirá homologação.
- Os nomes e hashes dos arquivos vêm de um manifesto incorporado no auxiliar.
  O instalador cria arquivos sem sobrescrita e tenta reverter apenas os itens
  adicionados em caso de falha. Na remoção compara hashes, preserva itens
  modificados e retira apenas diretórios conhecidos vazios. Nunca há remoção
  recursiva do destino. Documentos, inclusive PDFs, podem manter a pasta
  presente. Guarde os documentos fora dela e revise eventuais resíduos
  antes de uma nova instalação.
- Uma queda do sistema, bloqueios por outros processos ou alterações
  concorrentes podem deixar uma instalação incompleta. A conferência de
  caminhos e hashes não fornece exclusão mútua contra processos maliciosos
  com os mesmos direitos. Use somente pastas locais de confiança.
  Não desative proteções para resolver falhas.

## Qual operação escolher

- **Reinstalar** a mesma versão permite repor itens ausentes após conferir a instalação.
- **Retomar** uma remoção interrompida exige corrigir a causa e executar o desinstalador novamente.
- **Atualizar** para outra versão ainda não é suportado. Não force a troca sobrescrevendo arquivos ou removendo chaves manualmente.

Se restar uma pasta com documentos após a remoção, a nova instalação será
recusada. Revise o conteúdo e preserve os documentos em outro local seguro.
Não apague a pasta indiscriminadamente.

## Retomar uma desinstalação interrompida

Se o assistente informar que a remoção falhou, feche os processos em uso
e resolva o impedimento de acesso antes de tentar novamente. Abra
`%LOCALAPPDATA%\PC Diagnostic\Uninstall.exe` diretamente, mesmo que a
entrada em Aplicativos instalados já tenha desaparecido. Não apague o
arquivo `.pcdiagnostic-remove-v1` nem edite o Registro manualmente.

Depois de tratar o conteúdo e os atalhos, o auxiliar grava nessa pasta
um marcador vinculado ao produto, versão, raiz, pacote, hash do desinstalador
e resultado de preservação. Só então remove os valores do produto,
mantendo `OwnedHashes` até o fim. Valores alheios e subchaves permanecem.
O marcador permite retomar a finalização com o Registro incompleto ou
ausente. A nova tentativa confere caminhos, integridade, processos em uso
e valores remanescentes. Não repete a remoção dos documentos ou atalhos.
Instalação e reparo ficam bloqueados enquanto a remoção estiver pendente.

O auxiliar só remove o desinstalador após a limpeza do Registro. Se a
exclusão falhar, o marcador e o executável permitem repetir a operação.
Durante a limpeza final do marcador e da pasta vazia, uma cópia verificada
em memória permite restaurar o desinstalador sem sobrescrever outro arquivo.
O marcador é uma verificação de consistência local, sem autenticação contra
um processo com permissão de escrita na mesma pasta. O procedimento não
garante recuperação de perda abrupta de energia ou de uma segunda falha
que impeça a própria restauração.

- Códigos do auxiliar incluem 10 para uso concorrente, 11 para caminho
  inválido, 12 para conflito, 13 para integridade, 14 para área de trabalho
  insegura, 15 para itens preservados na remoção, 16 para falha operacional
  e 17 para execução elevada.

## Homologação local

No Windows 11 usado para avaliação, o primeiro ciclo verificou instalação
sem elevação, os 253 arquivos do portátil, os oito valores da chave de
remoção e a abertura das seis abas pelo menu Iniciar sem coleta automática.
A reinstalação da mesma versão manteve os arquivos. A remoção foi confirmada
por inspeção independente do destino, do registro e do atalho. O auxiliar
terminou antes da leitura de seu código de saída nesse primeiro ciclo.

No segundo ciclo, após nova instalação, a remoção preservou os documentos
de teste em PDF e TXT byte a byte. O iniciador e o auxiliar retornaram zero.
Esses ciclos não cobrem atualização entre versões, atalho na área de
trabalho real nem uma máquina limpa.

## Para mantenedores

### Receita de build

Use o ZIP aprovado da P05-B-R1, identificado pelo hash abaixo. Uma nova
compilação do portátil não é uma entrada equivalente sem essa conferência.
Separe os insumos e os diretórios de saída do repositório. Confira os
arquivos de entrega explicitamente antes de qualquer distribuição.

O [NSIS 3.13](https://sourceforge.net/projects/nsis/files/NSIS%203/3.13/)
oferece compilação por linha de comando e assistente Unicode em português
brasileiro. Sua [licença](https://nsis.sourceforge.io/License) permite uso
comercial. Usamos compressão zlib e os componentes padrão. O
[Inno Setup](https://jrsoftware.org/inno-setup) também oferece instalação
por usuário. A solicitação de licença comercial pelo fornecedor e a
disponibilidade de um ZIP portátil do NSIS favoreceram o NSIS.
O lançador e o desinstalador do NSIS são x86 Unicode e só aceitam Windows
AMD64 nesta configuração. O auxiliar temporário e os três executáveis do
produto são x64. A aplicação mantém a licença MIT e seus arquivos
`LICENSE.txt`, `LEIA-ME.txt` e `licenses` com os avisos de terceiros.

Use a raiz do projeto, o Python 3.14.6 do ambiente de build da P05-B
com PySide6 Essentials 6.12.1 e o compilador do .NET Framework existente
em `%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe`.
A versão local do compilador é 14.8.10001.0. Forneça o ZIP do NSIS e
o diretório original da P05-B-R1 com os seguintes insumos intactos.

| Entrada | SHA-256 obrigatório |
|---|---|
| PC-Diagnostic-0.1.0.dev0-windows-x64.zip | `7ff6f2c73e949286021c3eda34191d36fc96cf31f06b31b5d0e2f97c3bc57a9d` |
| PC-Diagnostic-0.1.0.dev0-windows-x64.json | `0a315d220741ff7626f8934bf94ed0d3221056f79c8b3dfed274865df4fe8a8e` |
| work/pcdiagnostic/brand.ico | `2d0f6d2a32fed425066594a1a93b47547c1130275a10f665dd6753f75d095a98` |
| nsis-3.13.zip | `ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8` |

O hash de referência do NSIS foi conferido em
[Fossies](https://fossies.org/windows/misc/nsis-3.13.zip/index_tp.html)
e [Chocolatey](https://community.chocolatey.org/packages/nsis.portable/3.13.0).
A receita não baixa ferramentas. Exemplo em PowerShell, com pastas de
entrada já preparadas e destinos externos inéditos.

```powershell
$py = 'C:\build\env\Scripts\python.exe'
$release = 'C:\build\P05-B-R1'
$nsis = 'C:\build\nsis-3.13.zip'
$out = Join-Path $env:TEMP ("PCD-" + [guid]::NewGuid().ToString("N"))
& $py -I -B tools/windows/installer/build_installer.py "$out-tests" --test
if ($LASTEXITCODE -ne 0) { throw "Falha nos ensaios" }
& $py -I -B tools/windows/installer/build_installer.py $out --release $release --nsis $nsis
if ($LASTEXITCODE -ne 0) { throw "Falha no build" }
Get-FileHash -Algorithm SHA256 -Path "$out\*-setup.exe"
```

A saída contém o instalador, seu SHA-256, `installer.json` e arquivos
intermediários que não devem ser publicados. Cada entrada é conferida
antes da compilação. A receita é repetível, mas duas compilações locais
geraram auxiliares e instaladores diferentes em bytes. Confira o hash do
artefato homologado. A identidade do portátil incorporado é obrigatória.

Na [CI integrada](../README.md#testes-e-qualidade), o trabalho `installer`
não realiza uma instalação completa. Ele compila o auxiliar com uma entrada de teste separada e
exercita arquivos e atalhos sintéticos em pasta temporária. Na compilação de
teste, `Checks.cs` substitui a visão das pastas conhecidas, do papel de
usuário e do Registro. O ensaio injeta falhas em memória e usa bloqueios
de arquivos sintéticos. O executável de produção exclui esse código.
Os testes Python
conferem entradas, integridade e configurações do assistente. O build integral
requer os artefatos aprovados externos ao Git e permanece local. Nenhum
trabalho publica releases.
