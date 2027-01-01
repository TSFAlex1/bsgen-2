; The Windows installer: one file, no admin rights, no Python or Git needed first. Built by installer/build.sh.
; It holds Python itself and getapp.py, which gets the newest app from GitHub. The app then sets up PyTorch the first time it starts.
Unicode true
Target amd64-unicode
SetCompressor /SOLID lzma
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "WinVer.nsh"
!include "x64.nsh"

Name "BSGen 2"
OutFile "${OUT}"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\BSGen 2"
InstallDirRegKey HKCU "Software\BSGen2" "Folder"
BrandingText "BSGen 2, free and open source"
ShowInstDetails show
ShowUninstDetails show
VIProductVersion "2.0.0.0"
VIAddVersionKey "ProductName" "BSGen 2"
VIAddVersionKey "FileDescription" "BSGen 2 installer"
VIAddVersionKey "FileVersion" "2.0"
VIAddVersionKey "LegalCopyright" "AGPL-3.0-or-later"

!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Set up BSGen 2"
!define MUI_WELCOMEPAGE_TEXT "This puts BSGen 2 on your computer, for you only. Everything goes in one folder, and nothing else has to be installed first.$\r$\n$\r$\nThe app itself is downloaded now (about 30 MB). The first time you start it, it also gets PyTorch: about 3 GB with an NVIDIA card. You need about 8 GB of free space.$\r$\n$\r$\nAlready installed? Then this brings it up to date and keeps your maps and models."
!define MUI_FINISHPAGE_TITLE "BSGen 2 is ready"
!define MUI_FINISHPAGE_TEXT "The first start takes a while because it downloads PyTorch. A black window shows how far it is. Leave that open: it is the app, and closing it stops the app.$\r$\n$\r$\nYour browser opens by itself when it's ready."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Start BSGen 2 now"
!define MUI_FINISHPAGE_RUN_FUNCTION Start
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

!define GONE "Software\Microsoft\Windows\CurrentVersion\Uninstall\BSGen2"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "BSGen 2 needs 64-bit Windows." /SD IDOK
    Abort
  ${EndIf}
  ${IfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP "BSGen 2 needs Windows 10 or 11." /SD IDOK
    Abort
  ${EndIf}
FunctionEnd

Function Start
  SetOutPath "$INSTDIR\app"
  ExecShell "open" "$INSTDIR\BSGen 2.lnk"
FunctionEnd

; A folder with other things in it must never become ours, because uninstalling empties it.
!macro OURS
  ${If} ${FileExists} "$INSTDIR\*.*"
  ${AndIfNot} ${FileExists} "$INSTDIR\bsgen2-folder.txt"
    ${GetSize} "$INSTDIR" "/G=1" $0 $1 $2
    IntOp $1 $1 + $2
    ${If} $1 > 0
      StrCpy $INSTDIR "$INSTDIR\BSGen 2"
      DetailPrint "That folder holds other things, so BSGen 2 goes in $INSTDIR"
    ${EndIf}
  ${EndIf}
!macroend

Section "BSGen 2"
  !insertmacro OURS
  SetOutPath "$INSTDIR"
  FileOpen $0 "$INSTDIR\bsgen2-folder.txt" w
  ${If} ${Errors}
    MessageBox MB_ICONSTOP "This folder can't be written to: $INSTDIR" /SD IDOK
    Abort
  ${EndIf}
  FileWrite $0 "BSGen 2 was installed in this folder. Your maps, models and replays are in app\workspace."
  FileClose $0
  File "/oname=bsgen2.ico" "${ICON}"
  SetOutPath "$INSTDIR\python"
  ClearErrors
  SetOverwrite try
  File /r "${PYTHON}\*.*"
  ${If} ${Errors}
    MessageBox MB_ICONSTOP "BSGen 2 is running. Close its black window and run this again." /SD IDOK
    Abort
  ${EndIf}
  SetOverwrite on
  SetOutPath "$INSTDIR"
  File "${GETAPP}"
  again:
  nsExec::ExecToLog '"$INSTDIR\python\python.exe" -I -u "$INSTDIR\getapp.py" "$INSTDIR\app"'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "The app couldn't be downloaded. The lines in the window say why." /SD IDCANCEL IDRETRY again
    SetErrorLevel 2
    Abort "The app couldn't be downloaded."
  ${EndIf}
  Delete "$INSTDIR\getapp.py"
  SetOutPath "$INSTDIR\app"
  CreateShortcut "$INSTDIR\BSGen 2.lnk" "$INSTDIR\python\python.exe" "launch.py" "$INSTDIR\bsgen2.ico"
  CreateShortcut "$SMPROGRAMS\BSGen 2.lnk" "$INSTDIR\python\python.exe" "launch.py" "$INSTDIR\bsgen2.ico"
  CreateShortcut "$DESKTOP\BSGen 2.lnk" "$INSTDIR\python\python.exe" "launch.py" "$INSTDIR\bsgen2.ico"
  WriteRegStr HKCU "Software\BSGen2" "Folder" "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${GONE}" "DisplayName" "BSGen 2"
  WriteRegStr HKCU "${GONE}" "DisplayVersion" "2"
  WriteRegStr HKCU "${GONE}" "Publisher" "BSGen 2"
  WriteRegStr HKCU "${GONE}" "URLInfoAbout" "https://bsgen2.beatvault.co.uk"
  WriteRegStr HKCU "${GONE}" "DisplayIcon" "$INSTDIR\bsgen2.ico"
  WriteRegStr HKCU "${GONE}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${GONE}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${GONE}" "NoModify" 1
  WriteRegDWORD HKCU "${GONE}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  ${IfNot} ${FileExists} "$INSTDIR\bsgen2-folder.txt"
    Abort "This isn't the folder BSGen 2 was installed in."
  ${EndIf}
  ClearErrors
  Delete "$INSTDIR\python\python.exe"
  ${If} ${Errors}
    MessageBox MB_ICONSTOP "BSGen 2 is running. Close its black window first." /SD IDOK
    Abort "BSGen 2 is running."
  ${EndIf}
  StrCpy $1 "keep"
  ${If} ${FileExists} "$INSTDIR\app\workspace\*.*"
    MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Also delete your maps, trained models and replays?$\r$\n$\r$\nThey are in $INSTDIR\app\workspace. With No they stay there." /SD IDNO IDNO decided
    StrCpy $1 "delete"
    decided:
    ${If} $1 == "keep"
      Rename "$INSTDIR\app\workspace" "$INSTDIR\workspace"
      ${If} ${Errors}
        Abort "Your maps are in use by another program, so nothing more was deleted."
      ${EndIf}
    ${EndIf}
  ${EndIf}
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  Delete "$INSTDIR\getapp.py"
  Delete "$INSTDIR\bsgen2.ico"
  Delete "$INSTDIR\BSGen 2.lnk"
  Delete "$SMPROGRAMS\BSGen 2.lnk"
  Delete "$DESKTOP\BSGen 2.lnk"
  Delete "$INSTDIR\Uninstall.exe"
  ${If} ${FileExists} "$INSTDIR\workspace\*.*"
    CreateDirectory "$INSTDIR\app"
    Rename "$INSTDIR\workspace" "$INSTDIR\app\workspace"
  ${Else}
    Delete "$INSTDIR\bsgen2-folder.txt"
    RMDir "$INSTDIR"
  ${EndIf}
  DeleteRegKey HKCU "${GONE}"
  DeleteRegKey HKCU "Software\BSGen2"
SectionEnd
