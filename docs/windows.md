# Pacote portátil para Windows x64

A P05-B está integrada à `main`. O ZIP `0.1.0.dev0` é de avaliação interna,
sem assinatura digital. A homologação em Windows limpo sem Python instalado
está pendente. O [instalador por usuário](installer.md) é independente.

## Verificar o arquivo

Para o ZIP ou o instalador recebido, confirme a procedência e obtenha o
SHA-256 esperado por um canal confiável do responsável pela entrega.
Na pasta do arquivo, rode apenas o comando correspondente no PowerShell.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\PC-Diagnostic-0.1.0.dev0-windows-x64.zip'
Get-FileHash -Algorithm SHA256 -LiteralPath '.\PC-Diagnostic-0.1.0.dev0-windows-x64-setup.exe'
```

Compare os 64 dígitos hexadecimais de `Hash` com a referência do **mesmo
arquivo e build**, ignorando apenas maiúsculas e minúsculas. Se faltar a
referência, houver divergência ou a origem for incerta, não extraia nem
execute o arquivo. Solicite confirmação ao responsável. Um hash publicado
junto de uma cópia adulterada também pode ter sido alterado.

## Como usar

Extraia o ZIP inteiro em uma pasta local confiável, protegida contra gravação
por terceiros. Mantenha os arquivos juntos. Abra `PCDiagnostic.exe` pelo
Explorador sem elevação. A janela começa com as seis abas sem resultados.
No PowerShell, dentro da pasta extraída, use `.\pc-diagnostic.exe --help`
ou `.\pc-diagnostic.exe --version`. As opções, saídas e códigos da CLI
continuam descritos no [README](../README.md). `PCDiagnosticWorker.exe`
é auxiliar interno. O Python e o Qt ficam na pasta `_internal`.

O pacote não instala ferramentas, serviços ou drivers. Respeite os alertas
de segurança do Windows. A pasta precisa ser confiável porque a aplicação
carrega DLLs e um auxiliar locais. O SHA-256 permite conferir uma cópia
contra uma referência confiável e não autentica o fornecedor.

- **H1-L01** — A descoberta anterior encontrou apenas um dispositivo
  apresentado como SCSI. A leitura física ATA/NVMe continua sem homologação.
  A seleção de um smartctl confiável e compatível continua manual.
- **H1-L02** — A versão avaliada do LibreHardwareMonitor pode ampliar a
  escuta ao recorrer a um endereço curinga. A conexão a 127.0.0.1 não
  comprova a restrição do servidor. Sem confirmação independente de escuta
  exclusiva em loopback, mantenha a integração desligada.

A análise estática apontou uma referência de `win32ui.pyd` a `mfc140u.dll`,
ausente no ZIP. O projeto não importa `win32ui` diretamente. A necessidade
dessa DLL para os fluxos usados será avaliada em Windows limpo. A referência
isolada não justifica instalar runtimes ou baixar DLLs.

## Para mantenedores

### Recriar em PowerShell

Mantenha a saída em pasta externa inédita. Não confie apenas no `.gitignore`
para excluir binários, relatórios e evidências. Inspecione `git status --short -uall` antes de preparar qualquer entrega. Uma reconstrução local não substitui
o ZIP exato exigido pelo [build do instalador](installer.md#para-mantenedores).

Use CPython 3.14 x64 no Windows e uma cópia confiável do repositório.
A compilação local usou 3.14.6. Execute na raiz e interrompa se algum
comando falhar. Os diretórios de trabalho e o ambiente são descartáveis
e externos ao repositório. A instalação requer acesso ao PyPI.

```powershell
$base = Join-Path $env:TEMP ("PCD-" + [guid]::NewGuid().ToString("N"))
$envDir = Join-Path $base "env"
$out = Join-Path $base "portable"
$notices = Join-Path $base "notices"
python -m venv $envDir
$py = Join-Path $envDir "Scripts\python.exe"
& $py -m pip --isolated install --index-url https://pypi.org/simple --only-binary=:all: --require-hashes -r tools/windows/requirements.txt
& $py -m pip check
& $py -I -B tools/windows/build.py $out
& $py -I -B tools/windows/check.py $out
& $py -I -B tools/windows/notices.py $notices
& $py -E -s -B tools/windows/package.py $out $notices
Get-FileHash -Algorithm SHA256 -Path "$out\PC-Diagnostic-*.zip"
```

Use uma pasta de saída inédita em cada build. O [arquivo de versões](../tools/windows/requirements.txt)
fixa os wheels por hash e separa os utilitários do conjunto de execução.
O projeto é lido de `src`, sem instalação editável. A versão vem do
`pyproject.toml`. O conjunto Essentials, Shiboken e Pdf inclui os módulos
utilizados pela GUI sem exigir todo o conjunto de complementos do PySide6.
As fontes vêm do Windows. Confira legibilidade, símbolos e paginação
em cada ambiente de destino.

O [spec do PyInstaller](https://pyinstaller.org/en/stable/spec-files.html)
compartilha uma análise e o arquivo de módulos Python entre três executáveis.
O formato onedir mantém as DLLs disponíveis para inspeção e substituição
e dispensa extração do pacote inteiro a cada execução. O ícone é gerado do
SVG existente. UPX e solicitação de elevação estão desativados. Os hashes
dos wheels, a data do arquivo ZIP e a semente de hash são controlados.
A reprodução do procedimento não garante binários idênticos entre máquinas.

### Conferência e distribuição

- `build.py` gera `dist/PC-Diagnostic`. O diretório `work` inclui também
  o executável de ensaio `Probe.exe`, fora da distribuição.
- `check.py` trabalha em cópia separada com caracteres acentuados, espaços,
  diretório corrente distinto e PATH sem Python. Exercita CLI, rejeição de
  argumentos inválidos e, com o auxiliar de ensaio, as abas, protocolos,
  cancelamento, timeout e prévia de PDF sintético. A CI Windows executa
  essa etapa sem consultar provedores reais nem publicar artefatos.
- `notices.py` consulta textos de licença da Qt, OpenSSL e Mesa somente na
  preparação do pacote. Uma mudança nos textos exige revisão das origens
  e hashes. Preserve a pasta de avisos verificados para repetição offline
  da montagem. A aplicação não executa esse script.
- `package.py` gera no diretório de saída o ZIP e um manifesto JSON externo
  com tamanhos e SHA-256. Use somente o ZIP para a revisão do executável.
  Não distribua a pasta de build, os testes ou relatórios pessoais.
- Antes de publicar, valide em Windows limpo, revise os avisos, as fontes
  correspondentes e os termos dos runtimes. Consulte as condições do
  [Qt para Python](https://doc.qt.io/qtforpython-6/licenses.html),
  [Qt PDF](https://doc.qt.io/qtpdf/qtpdf-licensing.html) e
  [carregador do PyInstaller](https://pyinstaller.org/en/stable/license.html).
