Unicode true
RequestExecutionLevel user
ManifestDPIAware true
!include "MUI2.nsh"
!include "x64.nsh"
!include "Sections.nsh"
Name "PC Diagnostic"
Caption "PC Diagnostic 0.1.0.dev0 — Instalação"
UninstallCaption "PC Diagnostic — Desinstalação"
OutFile "PC-Diagnostic-0.1.0.dev0-windows-x64-setup.exe"
BrandingText "PC Diagnostic  •  Windows x64"
InstallDir "$LOCALAPPDATA\PC Diagnostic"
SetCompressor zlib
CRCCheck force
VIProductVersion "0.1.0.0"
VIAddVersionKey /LANG=1046 "ProductName" "PC Diagnostic"
VIAddVersionKey /LANG=1046 "FileDescription" "Instalador do PC Diagnostic para Windows x64"
VIAddVersionKey /LANG=1046 "LegalCopyright" "© 2026 Alison Trindade de Vargas"
VIAddVersionKey /LANG=1046 "ProductVersion" "0.1.0.dev0"
VIAddVersionKey /LANG=1046 "FileVersion" "0.1.0.dev0"

!define MUI_ICON "brand.ico"
!define MUI_UNICON "brand.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "side.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "side.bmp"
!define MUI_ABORTWARNING
!define MUI_UNABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Instalar o PC Diagnostic"
!define MUI_WELCOMEPAGE_TEXT "Versão 0.1.0.dev0 para Windows x64.$\r$\n$\r$\nEste assistente instala o aplicativo somente para sua conta, sem privilégios administrativos.$\r$\n$\r$\nFeche o PC Diagnostic antes de continuar. Esta versão de avaliação não tem assinatura digital."
!insertmacro MUI_PAGE_WELCOME
!define MUI_LICENSEPAGE_CHECKBOX
!insertmacro MUI_PAGE_LICENSE "LICENSE.txt"
!define MUI_COMPONENTSPAGE_NODESC
!define MUI_COMPONENTSPAGE_TEXT_TOP "Destino fixo em %LOCALAPPDATA%\PC Diagnostic.$\r$\nSelecione os atalhos e clique em Instalar para confirmar. Se já estiver instalado, os arquivos ausentes serão restaurados."
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$LOCALAPPDATA\PC Diagnostic\PCDiagnostic.exe"
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!define MUI_FINISHPAGE_RUN_TEXT "Abrir o PC Diagnostic"
!define MUI_FINISHPAGE_TITLE "Instalação concluída"
!define MUI_FINISHPAGE_TEXT "O PC Diagnostic está disponível no menu Iniciar. Nenhum diagnóstico foi executado."
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!define MUI_FINISHPAGE_TEXT "Os arquivos pessoais e os itens modificados foram preservados."
!insertmacro MUI_UNPAGE_FINISH
!insertmacro MUI_LANGUAGE "PortugueseBR"

!macro Init prefix
Function ${prefix}onInit
  SetShellVarContext current
  StrCpy $INSTDIR "$LOCALAPPDATA\PC Diagnostic"
  IfSilent 0 +2
    Abort
  ${IfNot} ${IsNativeAMD64}
    MessageBox MB_ICONSTOP "Este pacote requer Windows x64."
    Abort
  ${EndIf}
FunctionEnd
!macroend
!insertmacro Init "."
!insertmacro Init "un."

!macro Execute mode
  ClearErrors
  ExecWait '"$PLUGINSDIR\Deploy.exe" ${mode}' $0
  ${If} ${Errors}
    StrCpy $0 16
  ${EndIf}
  ${Switch} $0
    ${Case} 0
      Goto success
    ${Case} 10
      StrCpy $1 "Feche o PC Diagnostic e outros assistentes de instalação antes de tentar novamente."
      ${Break}
    ${Case} 11
      StrCpy $1 "Caminho inválido ou redirecionado. Verifique as pastas locais."
      ${Break}
    ${Case} 12
      StrCpy $1 "Conflito com uma pasta, um atalho, outra versão ou arquivos modificados. Verifique a instalação existente."
      ${Break}
    ${Case} 13
      StrCpy $1 "Falha de integridade. Confira o SHA-256 do instalador."
      ${Break}
    ${Case} 14
      StrCpy $1 "Área de trabalho redirecionada ou indisponível. Tente novamente sem o atalho opcional."
      ${Break}
    ${Case} 15
      MessageBox MB_ICONINFORMATION "Itens modificados ou redirecionados foram preservados."
      Goto success
    !if "${mode}" == "remove"
    ${Case} 16
      StrCpy $1 "A remoção não foi concluída. Verifique permissões e arquivos em uso. Depois, execute novamente %LOCALAPPDATA%\PC Diagnostic\Uninstall.exe."
      ${Break}
    !endif
    ${Case} 17
      StrCpy $1 "Abra o assistente como usuário comum, sem elevação."
      ${Break}
    ${Default}
      StrCpy $1 "Não foi possível concluir a operação. Confira espaço, permissões e arquivos em uso."
  ${EndSwitch}
  MessageBox MB_ICONSTOP "$1"
  SetErrorLevel $0
  Abort
  success:
!macroend

Section /o "Atalho na área de trabalho" Desktop
SectionEnd

Section "PC Diagnostic e atalho no menu Iniciar"
  SectionIn RO
  ; Unpacked runtime in addition to the temporary ZIP.
  AddSize 110500
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "Deploy.exe"
  WriteUninstaller "$PLUGINSDIR\Uninstall.exe"
  SetCompress off
  File "portable.zip"
  SetCompress auto
  DetailPrint "Verificando e instalando o pacote local…"
  StrCpy $2 "install"
  ${If} ${SectionIsSelected} ${Desktop}
    StrCpy $2 "desktop"
  ${EndIf}
  !insertmacro Execute "$2"
  SetOutPath "$TEMP"
SectionEnd

Section "Uninstall"
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "Deploy.exe"
  DetailPrint "Conferindo os arquivos desta instalação…"
  !insertmacro Execute "remove"
  SetOutPath "$TEMP"
SectionEnd
