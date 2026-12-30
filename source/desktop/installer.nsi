; مثبّت Jarvis للمستخدم الحالي فقط، دون صلاحيات مدير.  makensis -DSRC=<dir> -DOUT=<file> installer.nsi
Unicode true
SetCompressor /SOLID lzma
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Jarvis"
!define VERSION "1.10.0"

Name "Jarvis"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\Jarvis"
RequestExecutionLevel user
ShowInstDetails nevershow
VIProductVersion "1.10.0.0"
VIAddVersionKey "ProductName" "Jarvis"
VIAddVersionKey "FileDescription" "Jarvis Setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" ""

!define MUI_ICON "icon.ico"
!define MUI_UNICON "icon.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\Jarvis.exe"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Arabic"

LangString DELDATA ${LANG_ARABIC} "هل تريد حذف المفاتيح والذاكرة والملاحظات المحفوظة أيضًا؟"
LangString INUSE ${LANG_ARABIC} "أغلق Jarvis أولًا ثم اضغط إعادة المحاولة."

!macro CloseRunning ID
  ; يفشل فتح الملف للكتابة إن كان البرنامج يعمل
  check_${ID}:
  IfFileExists "$INSTDIR\Jarvis.exe" 0 free_${ID}
  ClearErrors
  FileOpen $0 "$INSTDIR\Jarvis.exe" a
  IfErrors busy_${ID}
  FileClose $0
  Goto free_${ID}
  busy_${ID}:
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "$(INUSE)" /SD IDCANCEL IDRETRY check_${ID}
  Abort
  free_${ID}:
!macroend

Section "Install"
  !insertmacro CloseRunning inst
  IfFileExists "$INSTDIR\Jarvis.exe" 0 +2
    RMDir /r "$INSTDIR\resources"
  SetOutPath "$INSTDIR"
  File /r "${SRC}/*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortCut "$SMPROGRAMS\Jarvis.lnk" "$INSTDIR\Jarvis.exe"
  CreateShortCut "$DESKTOP\Jarvis.lnk" "$INSTDIR\Jarvis.exe"
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "Jarvis"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\Jarvis.exe"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  IfFileExists "$INSTDIR\Jarvis.exe" +2 0
    Abort
  !insertmacro CloseRunning un
  Delete "$SMPROGRAMS\Jarvis.lnk"
  Delete "$DESKTOP\Jarvis.lnk"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "${UNKEY}"
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "$(DELDATA)" /SD IDNO IDNO keep
    RMDir /r "$APPDATA\Jarvis"
  keep:
SectionEnd
