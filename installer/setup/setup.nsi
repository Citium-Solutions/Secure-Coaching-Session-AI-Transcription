; Secure Coaching Session AI Transcription (called Private Coaching Transcriber before 1.0.8):
; Setup.exe and its uninstaller.
; Created by Panos Malakoudis, Citium Solutions (www.citiumsolutions.co.uk).
;
; Build with NSIS 3.08 or later, from this folder:
;     makensis setup.nsi
; The version comes from app\pct\__init__.py. To sign Setup.exe and its uninstaller as they are
; built, pass the signing command, with %1 where the file name goes, for example:
;     makensis "-DSIGN=signtool sign /fd SHA256 /tr http://timestamp.acs.microsoft.com /td SHA256 ... %1" setup.nsi
; It packs the app from ..\..\app and the setup steps from ..\ (install.py, setup_backend.py,
; requirements-win.txt and the pip wheel). The Python runtime, the libraries and the speech
; models are downloaded while Setup runs, and every file is checked before it is used.
;
; Setup installs for the current user only, in %LOCALAPPDATA%\Programs, so it needs no
; administrator rights. Only the optional Windows Firewall rule asks for permission.

Unicode true
Target amd64-unicode
ManifestDPIAware true
ManifestSupportedOS all
RequestExecutionLevel user
SetCompressor /SOLID lzma

!define ROOT "../.."            ; for !searchparse, which reads it with / on Windows and on Linux
; File paths need backslashes: makensis on Windows splits them at \ only, and on Linux it turns \ into /.
!define SRC "..\.."
!ifndef VERSION
  !searchparse /file "${ROOT}/app/pct/__init__.py" `__version__ = "` VERSION `"`
!endif
; "1.0.8-alpha.1" is a test version: VERSION_NUMBER is 1.0.8 and VERSION_STAGE is alpha.1.
!searchparse /noerrors "${VERSION}" "" VERSION_NUMBER "-" VERSION_STAGE
!ifdef SIGN
  !finalize '${SIGN}'
  !uninstfinalize '${SIGN}'
!endif
!ifndef OUTFILE
  !define OUTFILE "SecureCoachingTranscription-Setup-${VERSION}.exe"
!endif

!define APP_NAME "Secure Coaching Session AI Transcription"
!define APP_ID "SecureCoachingTranscription"
!define AUTHOR "Panos Malakoudis"
!define PUBLISHER "Citium Solutions Limited"
!define COPYRIGHT "Copyright 2026 Citium Solutions Limited"
!define WEBSITE "https://www.citiumsolutions.co.uk"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_ID}"
!define SETUP_KEY "Software\${APP_ID}\Setup"
!define FIREWALL_RULE "Secure Coaching Session AI Transcription - block internet"
; The app's earlier name. Setup moves an installation made under it, with Windows' records of it.
!define OLD_APP_NAME "Private Coaching Transcriber"
!define OLD_APP_ID "PrivateCoachingTranscriber"
; Setup asks the app to close for an update with this Windows message (app/pct/setup_link.py answers it).
!define QUIT_MESSAGE "${APP_ID}.QuitForSetup"
!define SETUP_LINK_WINDOW "${APP_ID}.SetupLink"   ; a hidden window of each program that answers it
!define OLD_UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${OLD_APP_ID}"
!define OLD_FIREWALL_RULE "Private Coaching Transcriber - block internet"
!define BASE_KB 2266112        ; runtime 25 MB, libraries 520 MB, Standard model and helpers 1668 MB

!include "MUI2.nsh"
!include "nsDialogs.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "WinMessages.nsh"
!include "WinVer.nsh"
!include "Sections.nsh"
!include "StrFunc.nsh"
${StrStr}
${UnStrStr}

Name "${APP_NAME}"
Caption "${APP_NAME} ${VERSION} Setup"
UninstallCaption "Uninstall ${APP_NAME}"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\${APP_ID}"
InstallDirRegKey HKCU "${UNINST_KEY}" "InstallLocation"
BrandingText "${APP_NAME} ${VERSION}, by ${AUTHOR}"
ShowInstDetails show
ShowUninstDetails show
SetFont "Segoe UI" 9          ; the pictures are drawn to fit this font: see tools/make_setup_art.py

Var Dlg
Var Bar                 ; Setup's own progress bar on the Installing page (see InstFilesShow)
Var StatusLine
Var RamGB
Var Cores
Var CpuName
Var WinText
Var Verdict
Var OtherLanguages      ; 1 if some sessions are in languages other than English
Var AppliedFor          ; the language answer the ticks were last set for
Var RadioEnglish
Var RadioOther
Var Models
Var FinishText
Var DeleteSessions
Var unKeep
Var unDelete
Var unFinishText
Var OldDir              ; an installation made under the app's earlier name, to be moved
Var SourceDir           ; where Setup looks for what is installed already: the new folder or the old one
Var WelcomeNote
Var OldFirewall         ; 1 if the earlier version's firewall rule is in place
Var DataDir             ; the uninstaller: where the sessions are
Var Installed           ; 1: this app is installed already, 2: it is, under its earlier name. Setup offers Update or Uninstall.
Var InstalledVersion
Var WaitState           ; the Closing page: 2 while the app is busy with a job, 3 while a window is open in it, 0 while it is not answering
Var WaitLabel
Var WaitButton          ; what the Next button says on the Closing page: Install, Update or Reinstall
Var WaitTicks
Var Uninstaller
Var RadioUpdate
Var RadioUninstall
Var TagLarge
Var TagSmall
Var TagTranslate
Var FirewallInPlace
Var CbLarge
Var CbSmall
Var CbTranslate
Var CbDesktop
Var CbFirewall
Var TotalLabel

; --------------------------------------------------------------------------- pages

!define MUI_ICON "app.ico"
!define MUI_UNICON "app.ico"
; The pictures come in five sizes, one for each display scale. PickArt swaps in the right one at start-up.
!define MUI_WELCOMEFINISHPAGE_BITMAP "welcome-100.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "welcome-100.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "header-100.bmp"
!define MUI_HEADERIMAGE_UNBITMAP "header-100.bmp"
!define MUI_CUSTOMFUNCTION_GUIINIT PickArt
!define MUI_CUSTOMFUNCTION_UNGUIINIT un.PickArt
!define MUI_ABORTWARNING
!define MUI_ABORTWARNING_TEXT "Stop Setup?$\r$\n$\r$\nAnything downloaded so far is kept, so running Setup again carries on from where it stopped."
!define MUI_FINISHPAGE_NOAUTOCLOSE
!define MUI_UNFINISHPAGE_NOAUTOCLOSE

!define MUI_WELCOMEPAGE_TITLE "Welcome to ${APP_NAME}"
!define MUI_WELCOMEPAGE_TITLE_3LINES
!define MUI_WELCOMEPAGE_TEXT "This installs version ${VERSION}, created by ${AUTHOR}.$\r$\n$\r$\nThe app turns recordings of coaching sessions into transcripts on this computer. Once it is installed, it works offline: recordings and transcripts never leave this computer, and they are stored encrypted.$\r$\n$\r$\n$WelcomeNoteSetup downloads the app's libraries and speech models (about 1.9 GB) and checks every file. It needs no administrator rights."
!insertmacro MUI_PAGE_WELCOME

Page custom MaintenancePage MaintenanceLeave

!define MUI_PAGE_HEADER_TEXT "Before you install"
!define MUI_PAGE_HEADER_SUBTEXT "What Setup downloads, where from, and what it changes."
!define MUI_LICENSEPAGE_TEXT_TOP "A short summary. Scroll down to read all of it."
!define MUI_LICENSEPAGE_TEXT_BOTTOM "Click Next to continue."
!define MUI_LICENSEPAGE_BUTTON "$(^NextBtn)"
!define MUI_PAGE_CUSTOMFUNCTION_PRE SkipIfUpdating
!insertmacro MUI_PAGE_LICENSE "setup-info.txt"

Page custom ComputerPage ComputerLeave

Page custom ChoosePage ChooseLeave

!define MUI_DIRECTORYPAGE_TEXT_TOP "Setup installs the app just for you, in your own user folder, so it needs no administrator rights. To install it somewhere else, click Browse.$\r$\n$\r$\nYour sessions are kept apart from the app, encrypted, in your user folder."
!define MUI_PAGE_CUSTOMFUNCTION_PRE SkipIfUpdating
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE DirLeave
!insertmacro MUI_PAGE_DIRECTORY

Page custom ClosePage CloseLeave

!define MUI_PAGE_HEADER_TEXT "Installing"
!define MUI_PAGE_HEADER_SUBTEXT "Setup is downloading and checking the app's parts. You can keep using the computer."
!define MUI_INSTFILESPAGE_FINISHHEADER_TEXT "Installed"
!define MUI_INSTFILESPAGE_FINISHHEADER_SUBTEXT "Everything was downloaded, checked and tested."
!define MUI_INSTFILESPAGE_ABORTHEADER_TEXT "Setup did not finish"
!define MUI_INSTFILESPAGE_ABORTHEADER_SUBTEXT "Nothing was sent anywhere. Run Setup again to carry on from where it stopped."
!define MUI_PAGE_CUSTOMFUNCTION_SHOW InstFilesShow
!insertmacro MUI_PAGE_INSTFILES

!define MUI_FINISHPAGE_TITLE "${APP_NAME} is ready"
!define MUI_FINISHPAGE_TITLE_3LINES
!define MUI_FINISHPAGE_TEXT "$FinishText"
!define MUI_FINISHPAGE_TEXT_LARGE
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Open ${APP_NAME} now"
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchApp
!define MUI_FINISHPAGE_SHOWREADME
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Open the guide (PDF)"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION OpenGuide
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!define MUI_FINISHPAGE_LINK "www.citiumsolutions.co.uk"
!define MUI_FINISHPAGE_LINK_LOCATION "${WEBSITE}"
!insertmacro MUI_PAGE_FINISH

UninstPage custom un.SessionsPage un.SessionsLeave
!define MUI_PAGE_HEADER_TEXT "Removing ${APP_NAME}"
!define MUI_PAGE_HEADER_SUBTEXT "Please wait while the app is removed."
!define MUI_INSTFILESPAGE_FINISHHEADER_TEXT "Removed"
!define MUI_INSTFILESPAGE_FINISHHEADER_SUBTEXT "${APP_NAME} was removed from this computer."
!insertmacro MUI_UNPAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "${APP_NAME} was removed"
!define MUI_FINISHPAGE_TITLE_3LINES
!define MUI_FINISHPAGE_TEXT "$unFinishText"
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "English"

VIProductVersion "${VERSION_NUMBER}.0"
VIFileVersion "${VERSION_NUMBER}.0"
VIAddVersionKey /LANG=${LANG_ENGLISH} "ProductName" "${APP_NAME}"
VIAddVersionKey /LANG=${LANG_ENGLISH} "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=${LANG_ENGLISH} "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=${LANG_ENGLISH} "FileDescription" "${APP_NAME} Setup"
VIAddVersionKey /LANG=${LANG_ENGLISH} "CompanyName" "${PUBLISHER}"
VIAddVersionKey /LANG=${LANG_ENGLISH} "LegalCopyright" "${COPYRIGHT}"
VIAddVersionKey /LANG=${LANG_ENGLISH} "Comments" "Transcribe coaching sessions privately, offline. ${WEBSITE}"

; --------------------------------------------------------------------------- helpers

; Is the app (or the model manager) open? Windows will not let a running program file be opened
; for writing, so this tries that with both of the runtime's programs: the app runs under
; pythonw.exe and the model manager under python.exe. $0 is 1 if both are closed, 0 if not.
!macro CHECK_CLOSED UN
Function ${UN}IsFileFree      ; $R9: a program file. $R8 is 0 if it is running, else 1.
  StrCpy $R8 1
  ${If} ${FileExists} "$R9"
    ClearErrors
    FileOpen $R7 "$R9" a
    ${If} ${Errors}
      StrCpy $R8 0
    ${Else}
      FileClose $R7
    ${EndIf}
  ${EndIf}
FunctionEnd

Function ${UN}IsAppClosed
  StrCpy $0 1
  ${ForEach} $R6 1 4 + 1
    ${If} $R6 = 1
      StrCpy $R9 "$INSTDIR\runtime\pythonw.exe"
    ${ElseIf} $R6 = 2
      StrCpy $R9 "$INSTDIR\runtime\python.exe"
    ${ElseIf} $R6 = 3
      StrCpy $R9 "$OldDir\runtime\pythonw.exe"
    ${Else}
      StrCpy $R9 "$OldDir\runtime\python.exe"
    ${EndIf}
    ${If} $R6 > 2
    ${AndIf} $OldDir == ""
      ${Continue}
    ${EndIf}
    Call ${UN}IsFileFree
    ${If} $R8 = 0
      StrCpy $0 0
    ${EndIf}
  ${Next}
FunctionEnd

; Asks the app, and the model manager, to close. The app answers (app/pct/setup_link.py): 1 means it is
; locking its vault and closing, 2 that a transcription, translation, export or download is running, and
; 3 that a window is open in it, perhaps half filled in. After 2 and 3 it stays open. $0 is 1 when both
; are closed, 2 or 3 when one of them says so, and 0 when one is open but does not answer: a version before 1.0.8-alpha.7, or a program that is stuck. Setup never ends the app itself:
; it writes encrypted files, and ending it half-way could damage a session.
Function ${UN}AskAppToClose
  Call ${UN}IsAppClosed
  ${If} $0 = 1
    Return
  ${EndIf}
  System::Call 'user32::RegisterWindowMessage(t "${QUIT_MESSAGE}") i .R0'
  StrCpy $R1 0          ; 2 once one of them says it is busy, else 3 once one has a window open
  StrCpy $R2 0          ; 1 once one of them says it is closing
  StrCpy $R4 0
  ${Do}                 ; every program with the hidden window: the app, the model manager
    System::Call 'user32::FindWindowEx(p 0, p R4, p 0, t "${SETUP_LINK_WINDOW}") p .R4'
    ${If} $R4 P= 0
      ${ExitDo}
    ${EndIf}
    ; SMTO_ABORTIFHUNG, and at most 5 seconds for the answer.
    System::Call 'user32::SendMessageTimeout(p R4, i R0, p 0, p 0, i 2, i 5000, *p .R5) i .R6'
    ${If} $R6 <> 0
      ${If} $R5 P= 2
        StrCpy $R1 2
      ${ElseIf} $R5 P= 3
      ${AndIf} $R1 = 0
        StrCpy $R1 3
      ${ElseIf} $R5 P= 1
        StrCpy $R2 1
      ${EndIf}
    ${EndIf}
  ${Loop}
  ${If} $R1 <> 0
    StrCpy $0 $R1
    Return
  ${EndIf}
  ${If} $R2 = 1
    ; It locks its vault and closes. Give it up to 20 seconds.
    ${ForEach} $R3 1 40 + 1
      Sleep 500
      Call ${UN}IsAppClosed
      ${If} $0 = 1
        Return
      ${EndIf}
    ${Next}
  ${EndIf}
  StrCpy $0 0
FunctionEnd
!macroend
!insertmacro CHECK_CLOSED ""
!insertmacro CHECK_CLOSED "un."

; Setup's two pictures are drawn at five sizes (tools/make_setup_art.py), one for each common display
; scale. This picks the one for this screen, so that NSIS does not have to resize it: it does that by
; dropping or doubling pixels, which made the small text and the logo ragged. (Between two scales, or
; above 200%, the nearest one is resized.) It also makes the line at the bottom of the window plain
; text. NSIS draws it twice, and one copy is a disabled label, which Windows gives a white edge: an
; engraved look that reads as blurred on today's screens.
!macro PICK_ART UN
Function ${UN}PickArt
  System::Call 'user32::GetDpiForWindow(p $HWNDPARENT) i .r0'
  ${If} $0 < 96
    StrCpy $0 96
  ${EndIf}
  IntOp $0 $0 * 100
  IntOp $0 $0 / 96                                   ; the display scale, in percent
  InitPluginsDir
  ${If} $0 < 113
    File "/oname=$PLUGINSDIR\modern-wizard.bmp" "welcome-100.bmp"
    File "/oname=$PLUGINSDIR\modern-header.bmp" "header-100.bmp"
  ${ElseIf} $0 < 138
    File "/oname=$PLUGINSDIR\modern-wizard.bmp" "welcome-125.bmp"
    File "/oname=$PLUGINSDIR\modern-header.bmp" "header-125.bmp"
  ${ElseIf} $0 < 163
    File "/oname=$PLUGINSDIR\modern-wizard.bmp" "welcome-150.bmp"
    File "/oname=$PLUGINSDIR\modern-header.bmp" "header-150.bmp"
  ${ElseIf} $0 < 188
    File "/oname=$PLUGINSDIR\modern-wizard.bmp" "welcome-175.bmp"
    File "/oname=$PLUGINSDIR\modern-header.bmp" "header-175.bmp"
  ${Else}
    File "/oname=$PLUGINSDIR\modern-wizard.bmp" "welcome-200.bmp"
    File "/oname=$PLUGINSDIR\modern-header.bmp" "header-200.bmp"
  ${EndIf}
  SetBrandingImage /IMGID=1046 /RESIZETOFIT "$PLUGINSDIR\modern-header.bmp"
  ; Emptied, not hidden: the Welcome page hides both copies and shows both again when it is left.
  GetDlgItem $0 $HWNDPARENT 1028                   ; the disabled copy
  SendMessage $0 ${WM_SETTEXT} 0 "STR:"
  GetDlgItem $0 $HWNDPARENT 1256                   ; the other one
  SetCtlColors $0 /BRANDING 0x6B6B6B
FunctionEnd
!macroend
!insertmacro PICK_ART ""
!insertmacro PICK_ART "un."

; Sets Setup's progress bar: the position (0 to 1000) is on the stack.
Function SetBar
  Exch $0
  ${If} $Bar != 0
    SendMessage $Bar ${PBM_SETPOS} $0 0
  ${EndIf}
  Pop $0
FunctionEnd
!macro SetBar POS
  Push ${POS}
  Call SetBar
!macroend

; Gives a shortcut ($R9) the app's AppUserModelID, the one the app gives its window, so that a
; taskbar button pinned from the running app opens the app again.
Function SetShortcutAppId
  Push $R0
  Push $R1
  Push $R2
  Push $R3
  Push $R4
  Push $R5
  System::Call 'ole32::CoCreateInstance(g "{00021401-0000-0000-C000-000000000046}", p 0, i 1, g "{000214F9-0000-0000-C000-000000000046}", *p .R0) i .R5'
  ${If} $R5 = 0
    System::Call '$R0->0(g "{0000010b-0000-0000-C000-000000000046}", *p .R1) i .R5'
    ${If} $R5 = 0
      System::Call '$R1->5(w R9, i 2) i .R5'
      ${If} $R5 = 0
        System::Call '$R0->0(g "{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}", *p .R2) i .R5'
        ${If} $R5 = 0
          System::Call '*(g "{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}", i 5) p .R3'
          System::Call '*(&i2 31, &i2 0, &i2 0, &i2 0, w "${APP_ID}") p .R4'
          System::Call '$R2->6(p R3, p R4) i .R5'
          ${If} $R5 = 0
            System::Call '$R2->7() i .R5'
            System::Call '$R1->6(p 0, i 1) i .R5'
          ${EndIf}
          System::Free $R3
          System::Free $R4
          System::Call '$R2->2()'
        ${EndIf}
      ${EndIf}
      System::Call '$R1->2()'
    ${EndIf}
    System::Call '$R0->2()'
  ${EndIf}
  Pop $R5
  Pop $R4
  Pop $R3
  Pop $R2
  Pop $R1
  Pop $R0
FunctionEnd

; Makes a shortcut to the app at the path in $R9.
Function MakeShortcut
  SetOutPath "$INSTDIR\app"
  Delete "$R9"
  CreateShortcut "$R9" "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\app\main.pyw"' \
    "$INSTDIR\app\pct\resources\app.ico" 0 SW_SHOWNORMAL "" "Transcribe coaching sessions privately, offline"
  Call SetShortcutAppId
FunctionEnd

; Is the firewall rule in place? $0 is 0 if it is: netsh found it and named it.
Function FirewallRuleState
  nsExec::ExecToStack '"$SYSDIR\netsh.exe" advfirewall firewall show rule name="${FIREWALL_RULE}"'
  Pop $0
  Pop $1
  ${If} $0 = 0
    ${StrStr} $2 $1 "${FIREWALL_RULE}"
    ${If} $2 == ""
      StrCpy $0 1
    ${EndIf}
  ${EndIf}
FunctionEnd

; Is the earlier version's rule in place? $0 is 0 if it is.
Function OldFirewallRuleState
  nsExec::ExecToStack '"$SYSDIR\netsh.exe" advfirewall firewall show rule name="${OLD_FIREWALL_RULE}"'
  Pop $0
  Pop $1
  ${If} $0 = 0
    ${StrStr} $2 $1 "${OLD_FIREWALL_RULE}"
    ${If} $2 == ""
      StrCpy $0 1
    ${EndIf}
  ${EndIf}
FunctionEnd

Function un.OldFirewallRuleState
  nsExec::ExecToStack '"$SYSDIR\netsh.exe" advfirewall firewall show rule name="${OLD_FIREWALL_RULE}"'
  Pop $0
  Pop $1
  ${If} $0 = 0
    ${UnStrStr} $2 $1 "${OLD_FIREWALL_RULE}"
    ${If} $2 == ""
      StrCpy $0 1
    ${EndIf}
  ${EndIf}
FunctionEnd

Function un.FirewallRuleState
  nsExec::ExecToStack '"$SYSDIR\netsh.exe" advfirewall firewall show rule name="${FIREWALL_RULE}"'
  Pop $0
  Pop $1
  ${If} $0 = 0
    ${UnStrStr} $2 $1 "${FIREWALL_RULE}"
    ${If} $2 == ""
      StrCpy $0 1
    ${EndIf}
  ${EndIf}
FunctionEnd

; What Setup can tell about this computer without running anything.
Function ReadComputer
  ; Memory (MEMORYSTATUSEX)
  System::Call '*(i 64, i 0, l 0, l 0, l 0, l 0, l 0, l 0, l 0) p .r0'
  System::Call 'kernel32::GlobalMemoryStatusEx(p r0) i .r1'
  System::Call '*$0(i, i, l .r2)'
  System::Free $0
  System::Int64Op $2 + 536870912
  Pop $2
  System::Int64Op $2 / 1073741824
  Pop $RamGB
  ; Processor threads
  System::Call 'kernel32::GetActiveProcessorCount(i 0xFFFF) i .r0'
  ${If} $0 < 1
    ReadEnvStr $0 NUMBER_OF_PROCESSORS
  ${EndIf}
  StrCpy $Cores $0
  ReadRegStr $CpuName HKLM "HARDWARE\DESCRIPTION\System\CentralProcessor\0" "ProcessorNameString"
  ${If} $CpuName == ""
    StrCpy $CpuName "Processor"
  ${EndIf}
  ; Windows
  ReadRegStr $0 HKLM "SOFTWARE\Microsoft\Windows NT\CurrentVersion" "CurrentBuild"
  ReadRegStr $1 HKLM "SOFTWARE\Microsoft\Windows NT\CurrentVersion" "DisplayVersion"
  ${If} $0 >= 22000
    StrCpy $WinText "Windows 11"
  ${Else}
    StrCpy $WinText "Windows 10"
  ${EndIf}
  ${If} $1 != ""
    StrCpy $WinText "$WinText, version $1"
  ${EndIf}
  ${If} $0 != ""
    StrCpy $WinText "$WinText (build $0)"
  ${EndIf}
  ; What that means for the speech models
  ${If} $RamGB < 4
    StrCpy $Verdict "With $RamGB GB of memory this computer may struggle: the main speech model needs about 2.7 GB while it works. Setup recommends the Light model."
  ${ElseIf} $RamGB < 7
    StrCpy $Verdict "$RamGB GB of memory is enough for the Light model. The Standard model works too, but may be slow unless you close other programs."
  ${ElseIf} $RamGB < 11
    StrCpy $Verdict "$RamGB GB of memory is enough for the Standard model and English translation. The Highest accuracy model needs about 5.3 GB while it works, so close other programs when you use it."
  ${Else}
    StrCpy $Verdict "$RamGB GB of memory is enough for every model."
  ${EndIf}
  ${If} $Cores < 4
    StrCpy $Verdict "$Verdict With $Cores processor threads, transcribing will be slow; the Light model helps."
  ${EndIf}
FunctionEnd

; --------------------------------------------------------------------------- the computer page

Function ComputerPage
  !insertmacro MUI_HEADER_TEXT "This computer" "Setup checks it to recommend the right speech models."
  nsDialogs::Create 1018
  Pop $Dlg
  ${If} $Dlg == error
    Abort
  ${EndIf}
  StrCpy $3 $INSTDIR 2
  ${DriveSpace} "$3\" "/D=F /S=G" $4
  ${NSD_CreateLabel} 0 0 62u 10u "Processor:"
  ${NSD_CreateLabel} 64u 0 236u 10u "$CpuName ($Cores threads)"
  ${NSD_CreateLabel} 0 11u 62u 10u "Memory:"
  ${NSD_CreateLabel} 64u 11u 236u 10u "$RamGB GB"
  ${NSD_CreateLabel} 0 22u 62u 10u "Free space:"
  ${NSD_CreateLabel} 64u 22u 236u 10u "$4 GB on drive $3"
  ${NSD_CreateLabel} 0 33u 62u 10u "Windows:"
  ${NSD_CreateLabel} 64u 33u 236u 10u "$WinText"
  ${NSD_CreateLabel} 0 47u 100% 28u "$Verdict"
  ${NSD_CreateGroupBox} 0 78u 100% 38u "Which languages are your coaching sessions in?"
  ${NSD_CreateRadioButton} 10u 89u 280u 11u "All in English"
  Pop $RadioEnglish
  ${NSD_CreateRadioButton} 10u 101u 280u 11u "Some or all in other languages, for example Greek, Spanish or French"
  Pop $RadioOther
  ${If} $OtherLanguages == 1
    ${NSD_Check} $RadioOther
  ${Else}
    ${NSD_Check} $RadioEnglish
  ${EndIf}
  ${NSD_CreateLabel} 0 120u 100% 18u "Setup also measures how fast this computer runs the main model, once it is installed, and shows the result at the end."
  nsDialogs::Show
FunctionEnd

; --------------------------------------------------------------------------- already installed?

; When the app is installed already, Setup asks first: update (or reinstall) it, or uninstall it.
Function MaintenancePage
  ${If} $Installed = 0
    Abort
  ${EndIf}
  ${If} $Installed = 2
    !insertmacro MUI_HEADER_TEXT "Already installed" "${OLD_APP_NAME} $InstalledVersion is installed on this computer."
  ${Else}
    !insertmacro MUI_HEADER_TEXT "Already installed" "Version $InstalledVersion is installed on this computer."
  ${EndIf}
  nsDialogs::Create 1018
  Pop $Dlg
  ${If} $Dlg == error
    Abort
  ${EndIf}
  ${NSD_CreateLabel} 0 0 100% 10u "What would you like to do?"
  ${If} $InstalledVersion == "${VERSION}"
  ${AndIf} $Installed = 1
    ${NSD_CreateRadioButton} 0 18u 100% 11u "Reinstall version ${VERSION}"
  ${Else}
    ${NSD_CreateRadioButton} 0 18u 100% 11u "Update to version ${VERSION}"
  ${EndIf}
  Pop $RadioUpdate
  ${If} $Installed = 2
    ${NSD_CreateLabel} 12u 30u 276u 28u "The app is now called ${APP_NAME}. Setup moves it to the new name and keeps your sessions, settings and speech models. You can add or remove speech models on the next pages."
  ${Else}
    ${NSD_CreateLabel} 12u 30u 276u 28u "Keeps your sessions, settings and speech models, and downloads only what has changed. You can add or remove speech models on the next pages."
  ${EndIf}
  ${NSD_CreateRadioButton} 0 62u 100% 11u "Uninstall"
  Pop $RadioUninstall
  ${NSD_CreateLabel} 12u 74u 276u 20u "Removes the app from this computer. You choose whether to keep your encrypted sessions or delete them for good."
  ${NSD_Check} $RadioUpdate
  ${NSD_OnClick} $RadioUpdate MaintenanceClicked
  ${NSD_OnClick} $RadioUninstall MaintenanceClicked
  nsDialogs::Show
FunctionEnd

Function MaintenanceClicked
  Pop $0
  GetDlgItem $1 $HWNDPARENT 1
  ${NSD_GetState} $RadioUninstall $0
  ${If} $0 == ${BST_CHECKED}
    SendMessage $1 ${WM_SETTEXT} 0 "STR:&Uninstall"
  ${Else}
    SendMessage $1 ${WM_SETTEXT} 0 "STR:$(^NextBtn)"
  ${EndIf}
FunctionEnd

Function MaintenanceLeave
  ${NSD_GetState} $RadioUninstall $0
  ${If} $0 == ${BST_CHECKED}
    ; The usual uninstaller, exactly as Settings > Apps runs it. Setup closes.
    Exec '"$Uninstaller"'
    Quit
  ${EndIf}
  GetDlgItem $1 $HWNDPARENT 1
  SendMessage $1 ${WM_SETTEXT} 0 "STR:$(^NextBtn)"
FunctionEnd

; An update keeps the folder, and its reader has seen the summary before: skip those pages.
Function SkipIfUpdating
  ${If} $Installed <> 0
    Abort
  ${EndIf}
FunctionEnd

; --------------------------------------------------------------------------- the folder page

Function DirLeave
  ; A folder that already holds other things gets a folder of the app's own inside it, so that
  ; uninstalling can never touch anything else.
  ${If} ${FileExists} "$INSTDIR\*.*"
  ${AndIfNot} ${FileExists} "$INSTDIR\app\main.pyw"
  ${AndIfNot} ${FileExists} "$INSTDIR\runtime\python.exe"
    ${DirState} "$INSTDIR" $0
    ${If} $0 = 1
      MessageBox MB_OKCANCEL|MB_ICONINFORMATION "The folder you chose already holds other files. To keep the app's files apart from them, Setup will install in:$\r$\n$\r$\n$INSTDIR\${APP_ID}" /SD IDOK IDOK +2
      Abort
      StrCpy $INSTDIR "$INSTDIR\${APP_ID}"
    ${EndIf}
  ${EndIf}
FunctionEnd

; --------------------------------------------------------------------------- the Closing page

; Setup cannot replace the app's files while the app is open, so just before installing it asks the
; app to close (AskAppToClose). An idle app locks its vault and closes by itself, and this page is
; never seen. An app in the middle of a transcription stays open, and this page waits for it,
; asking again every few seconds and moving on by itself once it has closed.
Function ClosePage
  Call AskAppToClose
  ${If} $0 = 1
    Abort                                   ; closed, or never open: nothing to show
  ${EndIf}
  StrCpy $WaitState $0
  !insertmacro MUI_HEADER_TEXT "Closing the app" "The app must be closed while Setup replaces its files."
  nsDialogs::Create 1018
  Pop $Dlg
  ${If} $Dlg == error
    Abort
  ${EndIf}
  ${NSD_CreateLabel} 0 0 100% 80u ""
  Pop $WaitLabel
  ; This is the last page before installing, so the button says what happens next, as on the Choose page.
  ${If} $Installed = 1
  ${AndIf} $InstalledVersion == "${VERSION}"
    StrCpy $WaitButton "Reinstall"
  ${ElseIf} $Installed <> 0
    StrCpy $WaitButton "Update"
  ${Else}
    StrCpy $WaitButton "Install"
  ${EndIf}
  GetDlgItem $1 $HWNDPARENT 1
  SendMessage $1 ${WM_SETTEXT} 0 "STR:&$WaitButton"
  StrCpy $WaitTicks 0
  Call ShowWaitState
  ${NSD_OnBack} WaitBack
  ${NSD_CreateTimer} WaitTick 3000
  nsDialogs::Show
  ${NSD_KillTimer} WaitTick
FunctionEnd

Function ShowWaitState
  GetDlgItem $1 $HWNDPARENT 1
  ${If} $WaitState = 2
    ${NSD_SetText} $WaitLabel "The app is in the middle of a transcription, translation, or another job. Closing it now would lose that work, so Setup is waiting. It closes the app and carries on by itself as soon as the job has finished.$\r$\n$\r$\nIf you would rather not wait, stop the job in the app and close the app. Setup then carries on."
    EnableWindow $1 0
  ${ElseIf} $WaitState = 3
    ${NSD_SetText} $WaitLabel "A window is open in the app, and something in it may not be saved yet. Go to the app, then finish or close that window. Setup then closes the app and carries on by itself."
    EnableWindow $1 0
  ${Else}
    ${NSD_SetText} $WaitLabel "The app is open and is not answering Setup. Please close it, and the Model manager if it is open, then click $WaitButton.$\r$\n$\r$\nIf it will not close, it may be stuck: wait a little, or end it from Task Manager."
    EnableWindow $1 1
  ${EndIf}
FunctionEnd

Function WaitTick
  IntOp $WaitTicks $WaitTicks + 1
  IntOp $0 $WaitTicks % 5
  ${If} $WaitState <> 0
  ${OrIf} $0 = 0
    Call AskAppToClose                      ; an app that did not answer is asked again every 15 seconds, not every tick
  ${Else}
    Call IsAppClosed
  ${EndIf}
  ${If} $0 = 1
    ${NSD_KillTimer} WaitTick
    GetDlgItem $1 $HWNDPARENT 1
    EnableWindow $1 1
    SendMessage $HWNDPARENT ${WM_COMMAND} 1 0       ; presses Next: on to installing
  ${ElseIf} $0 <> $WaitState
    StrCpy $WaitState $0
    Call ShowWaitState
  ${EndIf}
FunctionEnd

Function WaitBack
  ${NSD_KillTimer} WaitTick
  GetDlgItem $1 $HWNDPARENT 1
  EnableWindow $1 1
FunctionEnd

Function CloseLeave
  Call AskAppToClose
  ${If} $0 <> 1
    StrCpy $WaitState $0
    Call ShowWaitState
    Abort
  ${EndIf}
FunctionEnd

; --------------------------------------------------------------------------- the Installing page

; Setup drives its own progress bar, in place of the standard one, so that the long downloads
; show real progress: the setup steps move it, and so does the Python part, from its own process.
Function InstFilesShow
  FindWindow $0 "#32770" "" $HWNDPARENT
  GetDlgItem $1 $0 1004
  GetDlgItem $StatusLine $0 1006
  System::Call '*(i 0, i 0, i 0, i 0) p .r2'
  System::Call 'user32::GetWindowRect(p r1, p r2)'
  System::Call 'user32::MapWindowPoints(p 0, p r0, p r2, i 2)'
  System::Call '*$2(i .r3, i .r4, i .r5, i .r6)'
  System::Free $2
  IntOp $5 $5 - $3
  IntOp $6 $6 - $4
  System::Call 'user32::CreateWindowExW(i 0, w "msctls_progress32", w "", i 0x50000000, i r3, i r4, i r5, i r6, p r0, p 0, p 0, p 0) p .r7'
  ${If} $7 != 0
    StrCpy $Bar $7
    ShowWindow $1 ${SW_HIDE}
    SendMessage $Bar ${PBM_SETRANGE32} 0 1000
  ${EndIf}
FunctionEnd

Section "!${APP_NAME}" SecApp
  SectionIn RO
  AddSize ${BASE_KB}
  DetailPrint "Installing in $INSTDIR"
  ${If} $OldDir != ""
    RMDir "$INSTDIR"                       ; only if it is empty
    ${IfNot} ${FileExists} "$INSTDIR\*.*"
      ${GetParent} "$INSTDIR" $R0
      CreateDirectory "$R0"
      ClearErrors
      Rename "$OldDir" "$INSTDIR"
      ${If} ${Errors}
        DetailPrint "${OLD_APP_NAME} (the earlier name) could not be moved, so Setup installs afresh. Uninstall the earlier version from Settings > Apps once this one works."
      ${Else}
        DetailPrint "Moved ${OLD_APP_NAME}, the app's earlier name, to $INSTDIR: its downloads are reused."
        Delete "$SMPROGRAMS\${OLD_APP_NAME}.lnk"
        Delete "$DESKTOP\${OLD_APP_NAME}.lnk"       ; the Desktop shortcut tick (kept on if it was there) makes a new one
        DeleteRegKey HKCU "${OLD_UNINST_KEY}"
        DeleteRegKey HKCU "Software\${OLD_APP_ID}"
      ${EndIf}
    ${EndIf}
  ${EndIf}
  SetDetailsPrint textonly
  DetailPrint "Copying the app's files..."
  SetDetailsPrint none
  RMDir /r "$INSTDIR\app"
  SetOutPath "$INSTDIR\app"
  File /r /x "__pycache__" /x "*.pyc" "${SRC}\app\*.*"
  SetOutPath "$INSTDIR"
  File "${SRC}\Guide.pdf"
  File "${SRC}\README.txt"
  Delete "$INSTDIR\Uninstall.cmd"
  Delete "$INSTDIR\setup-log.txt.old"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  SetOutPath "$PLUGINSDIR\installer"
  File "${SRC}\installer\install.py"
  File "${SRC}\installer\setup_backend.py"
  File "${SRC}\installer\requirements-win.txt"
  SetOutPath "$PLUGINSDIR\installer\wheels"
  File "${SRC}\installer\wheels\*.whl"
  SetOutPath "$PLUGINSDIR"
  File "get-runtime.ps1"
  SetDetailsPrint both
  DetailPrint "The app's files: copied."
  !insertmacro SetBar 15

  ; Settings > Apps, now: an install that stops part way can still be removed the usual way.
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\app\pct\resources\app.ico"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegStr HKCU "${UNINST_KEY}" "URLInfoAbout" "${WEBSITE}"
  WriteRegStr HKCU "${UNINST_KEY}" "HelpLink" "${WEBSITE}"
  WriteRegStr HKCU "${UNINST_KEY}" "Comments" "Transcribe coaching sessions privately, offline"
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" ${BASE_KB}
  ${GetTime} "" "L" $0 $1 $2 $3 $4 $5 $6
  WriteRegStr HKCU "${UNINST_KEY}" "InstallDate" "$2$1$0"
  StrCpy $R9 "$SMPROGRAMS\${APP_NAME}.lnk"
  Call MakeShortcut
  DetailPrint "Start menu and Settings > Apps: added."

  ; The Python runtime the app runs on.
  ${If} ${FileExists} "$INSTDIR\runtime\python.exe"
    DetailPrint "Python runtime: already installed."
  ${Else}
    DetailPrint "Python runtime: downloading 11 MB from python.org..."
    System::Call 'kernel32::SetEnvironmentVariable(t "PCT_DEST", t "$INSTDIR")'
    System::Call 'kernel32::SetEnvironmentVariable(t "PCT_SCRIPT", t "$PLUGINSDIR\get-runtime.ps1")'
    nsExec::ExecToLog '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "& ([scriptblock]::Create((Get-Content -Raw -LiteralPath $$env:PCT_SCRIPT)))"'
    Pop $0
    ${IfNot} ${FileExists} "$INSTDIR\runtime\python.exe"
      MessageBox MB_OK|MB_ICONSTOP "The Python runtime could not be downloaded, or it did not pass its signature check.$\r$\n$\r$\nCheck your internet connection and run Setup again. If your organisation blocks downloads from python.org, ask your IT team to allow it." /SD IDOK
      Abort
    ${EndIf}
  ${EndIf}
  !insertmacro SetBar 40
SectionEnd

SectionGroup /e "Optional models" SecModels
  Section /o "Highest accuracy model (3.1 GB)" SecLarge
    AddSize 3164160
  SectionEnd
  Section /o "Light model, for older computers (0.5 GB)" SecSmall
    AddSize 501760
  SectionEnd
  Section /o "English translation (1.3 GB)" SecTranslate
    AddSize 1290240
  SectionEnd
SectionGroupEnd

Section "Desktop shortcut" SecDesktop
  StrCpy $R9 "$DESKTOP\${APP_NAME}.lnk"
  Call MakeShortcut
  DetailPrint "Desktop shortcut: added."
SectionEnd

Section "Windows Firewall rule" SecFirewall
  Call FirewallRuleState
  ${If} $0 = 0
    DetailPrint "Windows Firewall rule: already in place."
  ${Else}
    DetailPrint "Windows Firewall rule: Windows asks for administrator permission..."
    ${If} $OldFirewall = 1
      ExecShellWait "runas" "$SYSDIR\netsh.exe" 'advfirewall firewall set rule name="${OLD_FIREWALL_RULE}" new name="${FIREWALL_RULE}" program="$INSTDIR\runtime\pythonw.exe"' SW_HIDE
    ${Else}
      ExecShellWait "runas" "$SYSDIR\netsh.exe" 'advfirewall firewall add rule name="${FIREWALL_RULE}" dir=out action=block program="$INSTDIR\runtime\pythonw.exe" enable=yes profile=any' SW_HIDE
    ${EndIf}
    Call FirewallRuleState
    ${If} $0 = 0
      DetailPrint "Windows Firewall rule: added. Windows now blocks the app from the internet."
    ${Else}
      DetailPrint "Windows Firewall rule: not added, as permission was not given. The app's own network lock still applies, and you can add the rule later from Privacy in the app."
    ${EndIf}
  ${EndIf}
  !insertmacro SetBar 50
SectionEnd

Section "-Downloads"
  StrCpy $Models ""
  ${If} ${SectionIsSelected} ${SecLarge}
    StrCpy $Models "$Models,whisper-large-v3"
  ${EndIf}
  ${If} ${SectionIsSelected} ${SecSmall}
    StrCpy $Models "$Models,whisper-small"
  ${EndIf}
  ${If} ${SectionIsSelected} ${SecTranslate}
    StrCpy $Models "$Models,translate"
  ${EndIf}
  DetailPrint "Libraries and speech models: this is the longest part."
  Delete "$PLUGINSDIR\result.ini"
  System::Call 'kernel32::GetCurrentProcessId() i .r9'
  GetDlgItem $R0 $HWNDPARENT 2
  EnableWindow $R0 1
  nsExec::ExecToLog '"$INSTDIR\runtime\python.exe" -u "$PLUGINSDIR\installer\setup_backend.py" --source "$PLUGINSDIR" --dest "$INSTDIR" --models "$Models" --result "$PLUGINSDIR\result.ini" --bar $Bar --status $StatusLine --start 0.05 --setup-pid $9'
  Pop $0
  EnableWindow $R0 0
  ReadINIStr $1 "$PLUGINSDIR\result.ini" "result" "status"
  ReadINIStr $2 "$PLUGINSDIR\result.ini" "result" "message"
  ReadINIStr $3 "$PLUGINSDIR\result.ini" "result" "speed"
  ${If} $0 != 0
  ${OrIf} $1 == ""
  ${OrIf} $1 == "failed"
    ${If} $2 == ""
      StrCpy $2 "The setup steps stopped unexpectedly (code $0)."
    ${EndIf}
    MessageBox MB_OK|MB_ICONSTOP "Setup could not finish.$\r$\n$\r$\n$2$\r$\n$\r$\nNothing was sent anywhere. What was downloaded is kept, so running Setup again carries on from where it stopped. The details are in setup-log.txt, in $INSTDIR." /SD IDOK
    Abort
  ${EndIf}
  ${If} $1 == "warning"
    MessageBox MB_OK|MB_ICONEXCLAMATION "$2" /SD IDOK
  ${EndIf}
  WriteRegStr HKCU "${SETUP_KEY}" "OtherLanguages" $OtherLanguages
  ; The Python step measured the folder (quickly, without opening files): NSIS's own GetSize opens
  ; every file, and antivirus software then checks each one, which held up the end of 1.0.6's Setup.
  ReadINIStr $4 "$PLUGINSDIR\result.ini" "result" "size_kb"
  ${If} $4 > 0
    WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" $4
  ${EndIf}
  StrCpy $FinishText "${APP_NAME} is installed. It works offline from now on."
  ${If} $3 != ""
    StrCpy $FinishText "$FinishText$\r$\n$\r$\n$3"
  ${EndIf}
  !insertmacro SetBar 1000
SectionEnd

; --------------------------------------------------------------------------- recommendations and start-up

; Ticks the models Setup recommends, from this computer and the answer about languages.
!macro MODEL_TICK SEC TAG FOLDER RECOMMENDED
  ${If} ${FileExists} "$SourceDir\models\${FOLDER}\*.*"
    !insertmacro SelectSection ${SEC}
    StrCpy ${TAG} "installed"
  ${ElseIf} ${RECOMMENDED} == 1
    !insertmacro SelectSection ${SEC}
    StrCpy ${TAG} "recommended"
  ${Else}
    !insertmacro UnselectSection ${SEC}
    StrCpy ${TAG} ""
  ${EndIf}
!macroend

Function ApplyRecommendations
  ; Highest accuracy: for other languages, on a computer with the memory and processors for it.
  StrCpy $2 0
  ${If} $OtherLanguages == 1
  ${AndIf} $RamGB >= 11
  ${AndIf} $Cores >= 8
    StrCpy $2 1
  ${EndIf}
  !insertmacro MODEL_TICK ${SecLarge} $TagLarge "whisper-large-v3" $2
  ; Light: for computers with little memory or few processors.
  StrCpy $2 0
  ${If} $RamGB < 7
  ${OrIf} $Cores < 4
    StrCpy $2 1
  ${EndIf}
  !insertmacro MODEL_TICK ${SecSmall} $TagSmall "whisper-small" $2
  ; English translation: for sessions in other languages.
  StrCpy $2 0
  ${If} $OtherLanguages == 1
  ${AndIf} $RamGB >= 6
    StrCpy $2 1
  ${EndIf}
  !insertmacro MODEL_TICK ${SecTranslate} $TagTranslate "translate" $2
  StrCpy $AppliedFor $OtherLanguages
FunctionEnd

Function .onInit
  System::Call 'kernel32::CreateMutex(p 0, i 0, t "${APP_ID}-Setup") p .r1 ?e'
  Pop $0
  ${If} $0 = 183
    MessageBox MB_OK|MB_ICONINFORMATION "Setup is already running." /SD IDOK
    Abort
  ${EndIf}
  ${IfNot} ${AtLeastBuild} 10240
    MessageBox MB_OK|MB_ICONSTOP "${APP_NAME} needs 64-bit Windows 10 or 11." /SD IDOK
    Abort
  ${EndIf}
  StrCpy $Bar 0
  StrCpy $StatusLine 0
  StrCpy $Installed 0
  ReadRegStr $InstalledVersion HKCU "${UNINST_KEY}" "DisplayVersion"
  ${If} $InstalledVersion != ""
  ${AndIf} ${FileExists} "$INSTDIR\Uninstall.exe"
    StrCpy $Installed 1
    StrCpy $Uninstaller "$INSTDIR\Uninstall.exe"
  ${EndIf}
  ; An installation under the app's earlier name is moved, unless the new one is already installed.
  ReadRegStr $OldDir HKCU "${OLD_UNINST_KEY}" "InstallLocation"
  ${If} $OldDir != ""
    ${If} ${FileExists} "$INSTDIR\runtime\python.exe"
    ${OrIfNot} ${FileExists} "$OldDir\runtime\python.exe"
      StrCpy $OldDir ""
    ${EndIf}
  ${EndIf}
  StrCpy $SourceDir $INSTDIR
  ${If} $OldDir != ""
    StrCpy $SourceDir $OldDir
    ; The moved app goes next to where it was, so the move stays on the same drive.
    ${GetParent} "$OldDir" $1
    StrCpy $INSTDIR "$1\${APP_ID}"
    ${If} ${FileExists} "$OldDir\Uninstall.exe"
      StrCpy $Installed 2
      StrCpy $Uninstaller "$OldDir\Uninstall.exe"
      ReadRegStr $InstalledVersion HKCU "${OLD_UNINST_KEY}" "DisplayVersion"
    ${EndIf}
  ${EndIf}
  StrCpy $WelcomeNote ""
!ifdef VERSION_STAGE
  StrCpy $WelcomeNote "This is a test version (${VERSION_STAGE}). Keep your original recordings until you have checked each transcript.$\r$\n$\r$\n"
!endif
  ${If} $OldDir != ""
    StrCpy $WelcomeNote "$WelcomeNote${OLD_APP_NAME}, this app's earlier name, is installed. Setup moves it to the new name, with your sessions and speech models.$\r$\n$\r$\n"
  ${EndIf}
  Call ReadComputer
  ; Sessions in other languages? Setup remembers the last answer; an installed translation model also says so.
  ReadRegStr $OtherLanguages HKCU "${SETUP_KEY}" "OtherLanguages"
  ${If} $OtherLanguages == ""
    StrCpy $OtherLanguages 0
    ${If} ${FileExists} "$SourceDir\models\translate\*.*"
      StrCpy $OtherLanguages 1
    ${EndIf}
  ${EndIf}
  Call ApplyRecommendations
  ; On an update, keep the desktop shortcut only if it is still there (under either name).
  ${If} ${FileExists} "$SourceDir\runtime\python.exe"
  ${AndIfNot} ${FileExists} "$DESKTOP\${APP_NAME}.lnk"
  ${AndIfNot} ${FileExists} "$DESKTOP\${OLD_APP_NAME}.lnk"
    !insertmacro UnselectSection ${SecDesktop}
  ${EndIf}
  ; The firewall rule asks for permission, so a silent install leaves it out.
  StrCpy $FirewallInPlace 0
  ${If} ${Silent}
    !insertmacro UnselectSection ${SecFirewall}
  ${Else}
    Call FirewallRuleState
    ${If} $0 = 0
      StrCpy $FirewallInPlace 1
    ${EndIf}
  ${EndIf}
  StrCpy $OldFirewall 0
  Call OldFirewallRuleState
  ${If} $0 = 0
    StrCpy $OldFirewall 1
  ${EndIf}
FunctionEnd

Function ComputerLeave
  ${NSD_GetState} $RadioOther $0
  ${If} $0 == ${BST_CHECKED}
    StrCpy $OtherLanguages 1
  ${Else}
    StrCpy $OtherLanguages 0
  ${EndIf}
  ${If} $OtherLanguages != $AppliedFor
    Call ApplyRecommendations
  ${EndIf}
FunctionEnd

; One tick box per choice, with its size and what it does, all visible at once.
!macro CHOICE VAR Y DY TEXT TAG SIZE DESC SEC
  ${If} ${TAG} == ""
    ${NSD_CreateCheckBox} 0 ${Y} 245u 10u "${TEXT}"
  ${Else}
    ${NSD_CreateCheckBox} 0 ${Y} 245u 10u "${TEXT}  (${TAG})"
  ${EndIf}
  Pop ${VAR}
  ${If} ${SectionIsSelected} ${SEC}
    ${NSD_Check} ${VAR}
  ${EndIf}
  ${If} ${TAG} == "installed"
    EnableWindow ${VAR} 0
  ${EndIf}
  ${NSD_OnClick} ${VAR} ChoiceClicked
  ${NSD_CreateLabel} 250u ${Y} 50u 10u "${SIZE}"
  Pop $0
  ${NSD_AddStyle} $0 ${SS_RIGHT}
  ${NSD_CreateLabel} 12u ${DY} 288u 9u "${DESC}"
  Pop $0
  SetCtlColors $0 0x5A6472 transparent
!macroend

Function ChoosePage
  !insertmacro MUI_HEADER_TEXT "Choose what to install" "Setup has ticked what it recommends for you and this computer."
  nsDialogs::Create 1018
  Pop $Dlg
  ${If} $Dlg == error
    Abort
  ${EndIf}
  ; On an update this is the last page: the folder stays where it is.
  ${If} $Installed <> 0
    GetDlgItem $1 $HWNDPARENT 1
    ${If} $Installed = 1
    ${AndIf} $InstalledVersion == "${VERSION}"
      SendMessage $1 ${WM_SETTEXT} 0 "STR:&Reinstall"
    ${Else}
      SendMessage $1 ${WM_SETTEXT} 0 "STR:&Update"
    ${EndIf}
  ${EndIf}
  ${NSD_CreateCheckBox} 0 0 245u 10u "The app and the Standard speech model  (required)"
  Pop $0
  ${NSD_Check} $0
  EnableWindow $0 0
  ${NSD_CreateLabel} 250u 0 50u 10u "1.9 GB"
  Pop $0
  ${NSD_AddStyle} $0 ${SS_RIGHT}
  ${NSD_CreateLabel} 12u 10u 288u 9u "Works with English and about 100 other languages."
  Pop $0
  SetCtlColors $0 0x5A6472 transparent
  !insertmacro CHOICE $CbLarge 23u 33u "Highest accuracy model" $TagLarge "3.1 GB" \
    "More accurate for other languages, accents and unclear audio. Slower." ${SecLarge}
  !insertmacro CHOICE $CbSmall 46u 56u "Light model, for older computers" $TagSmall "0.5 GB" \
    "Quicker but less accurate, for computers with little memory." ${SecSmall}
  !insertmacro CHOICE $CbTranslate 69u 79u "English translation" $TagTranslate "1.3 GB" \
    "An English version of a transcript, for ICF or a mentor coach." ${SecTranslate}
  ${NSD_CreateCheckBox} 0 92u 245u 10u "Desktop shortcut"
  Pop $CbDesktop
  ${If} ${SectionIsSelected} ${SecDesktop}
    ${NSD_Check} $CbDesktop
  ${EndIf}
  ${If} $FirewallInPlace = 1
    ${NSD_CreateCheckBox} 0 105u 245u 10u "Windows Firewall rule  (in place)"
    Pop $CbFirewall
    ${NSD_Check} $CbFirewall
    EnableWindow $CbFirewall 0
  ${Else}
    ${NSD_CreateCheckBox} 0 105u 245u 10u "Windows Firewall rule"
    Pop $CbFirewall
    ${If} ${SectionIsSelected} ${SecFirewall}
      ${NSD_Check} $CbFirewall
    ${EndIf}
  ${EndIf}
  ${NSD_CreateLabel} 12u 115u 288u 9u "A second lock: Windows blocks the app from the internet. Windows asks for permission."
  Pop $0
  SetCtlColors $0 0x5A6472 transparent
  ${NSD_CreateLabel} 0 129u 100% 10u ""
  Pop $TotalLabel
  Call UpdateTotal
  nsDialogs::Show
FunctionEnd

Function ChoiceClicked
  Pop $0
  Call UpdateTotal
FunctionEnd

; How much the ticked choices download.
Function UpdateTotal
  StrCpy $1 0
  ${IfNot} ${FileExists} "$SourceDir\runtime\python.exe"
    IntOp $1 $1 + 196
  ${EndIf}
  ${IfNot} ${FileExists} "$SourceDir\models\whisper-turbo\*.*"
    IntOp $1 $1 + 1668
  ${EndIf}
  ${NSD_GetState} $CbLarge $0
  ${If} $0 == ${BST_CHECKED}
  ${AndIf} $TagLarge != "installed"
    IntOp $1 $1 + 3090
  ${EndIf}
  ${NSD_GetState} $CbSmall $0
  ${If} $0 == ${BST_CHECKED}
  ${AndIf} $TagSmall != "installed"
    IntOp $1 $1 + 490
  ${EndIf}
  ${NSD_GetState} $CbTranslate $0
  ${If} $0 == ${BST_CHECKED}
  ${AndIf} $TagTranslate != "installed"
    IntOp $1 $1 + 1260
  ${EndIf}
  ${If} $1 = 0
    StrCpy $2 "Nothing new to download."
  ${Else}
    IntOp $3 $1 + 50
    IntOp $3 $3 / 100
    IntOp $4 $3 / 10
    IntOp $5 $3 % 10
    StrCpy $2 "To download: about $4.$5 GB."
  ${EndIf}
  ${NSD_SetText} $TotalLabel "$2  You can change the models later, in the app."
FunctionEnd

!macro TICK_TO_SECTION CB SEC
  ${NSD_GetState} ${CB} $0
  ${If} $0 == ${BST_CHECKED}
    !insertmacro SelectSection ${SEC}
  ${Else}
    !insertmacro UnselectSection ${SEC}
  ${EndIf}
!macroend

Function ChooseLeave
  !insertmacro TICK_TO_SECTION $CbLarge ${SecLarge}
  !insertmacro TICK_TO_SECTION $CbSmall ${SecSmall}
  !insertmacro TICK_TO_SECTION $CbTranslate ${SecTranslate}
  !insertmacro TICK_TO_SECTION $CbDesktop ${SecDesktop}
  !insertmacro TICK_TO_SECTION $CbFirewall ${SecFirewall}
FunctionEnd


; --------------------------------------------------------------------------- the Finish page

Function LaunchApp
  SetOutPath "$INSTDIR\app"
  Exec '"$INSTDIR\runtime\pythonw.exe" "$INSTDIR\app\main.pyw"'
FunctionEnd

Function OpenGuide
  ExecShell "open" "$INSTDIR\Guide.pdf"
FunctionEnd

; --------------------------------------------------------------------------- the uninstaller

Function un.onInit
  StrCpy $DeleteSessions 0
  ; The sessions are in the app's folder; if the app never ran after the rename, still under the earlier name.
  StrCpy $DataDir "$LOCALAPPDATA\${APP_ID}"
  ${IfNot} ${FileExists} "$DataDir\Vault\vault.json"
  ${AndIf} ${FileExists} "$LOCALAPPDATA\${OLD_APP_ID}\Vault\vault.json"
    StrCpy $DataDir "$LOCALAPPDATA\${OLD_APP_ID}"
  ${EndIf}
  ; An idle app closes when asked. One in the middle of a job stays open, and so does a version that
  ; does not know the request.
  Call un.AskAppToClose
  ${If} $0 = 2
    MessageBox MB_OK|MB_ICONEXCLAMATION "${APP_NAME} is in the middle of a transcription or translation. Let it finish, or stop it and close the app, then try again." /SD IDOK
    Abort
  ${ElseIf} $0 = 3
    MessageBox MB_OK|MB_ICONEXCLAMATION "A window is open in ${APP_NAME}, and something in it may not be saved yet. Finish or close that window, then try again." /SD IDOK
    Abort
  ${ElseIf} $0 = 0
    MessageBox MB_OK|MB_ICONEXCLAMATION "${APP_NAME} is open. Please close it, and the Model manager if it is open, then try again." /SD IDOK
    Abort
  ${EndIf}
FunctionEnd

Function un.SessionsPage
  StrCpy $unKeep ""
  StrCpy $unDelete ""
  nsDialogs::Create 1018
  Pop $Dlg
  ${If} $Dlg == error
    Abort
  ${EndIf}
  ${IfNot} ${FileExists} "$DataDir\*.*"
    !insertmacro MUI_HEADER_TEXT "Uninstall ${APP_NAME}" "Remove the app from this computer."
    ${NSD_CreateLabel} 0 0 100% 30u "This removes ${APP_NAME} from this computer: the app, its speech models and its shortcuts. There are no sessions saved on this computer.$\r$\n$\r$\nClick Uninstall to go on."
    nsDialogs::Show
    Return
  ${EndIf}
  !insertmacro MUI_HEADER_TEXT "Uninstall ${APP_NAME}" "Choose what happens to your sessions."
  ${NSD_CreateLabel} 0 0 100% 10u "This removes the app, its speech models and its shortcuts from this computer."
  ${NSD_CreateLabel} 0 14u 100% 20u "Your sessions (recordings, transcripts and consent records) are kept apart from the app, encrypted, in $DataDir"
  ${NSD_CreateRadioButton} 0 40u 100% 11u "Keep my sessions"
  Pop $unKeep
  ${NSD_CreateLabel} 12u 52u 288u 18u "If you install the app again, they are still there. You need your passphrase or recovery key to open them."
  ${NSD_CreateRadioButton} 0 74u 100% 11u "Delete my sessions for good"
  Pop $unDelete
  ${NSD_CreateLabel} 12u 86u 288u 10u "Recordings and transcripts cannot be recovered afterwards."
  ${NSD_CreateLabel} 0 106u 100% 20u "Files you saved outside the app, such as transcripts for ICF or a mentor coach, are not affected: they stay where you saved them."
  ${NSD_Check} $unKeep
  nsDialogs::Show
FunctionEnd

Function un.SessionsLeave
  StrCpy $DeleteSessions 0
  ${If} $unDelete != ""
    ${NSD_GetState} $unDelete $0
    ${If} $0 == ${BST_CHECKED}
      MessageBox MB_YESNO|MB_ICONEXCLAMATION|MB_DEFBUTTON2 "Delete all your sessions for good?$\r$\n$\r$\nThis cannot be undone." /SD IDNO IDYES +2
      Abort
      StrCpy $DeleteSessions 1
    ${EndIf}
  ${EndIf}
FunctionEnd

; Overwrites the file in $R9 with zeros, then deletes it.
Function un.ZeroAndDelete
  ClearErrors
  FileOpen $R0 "$R9" a
  ${IfNot} ${Errors}
    FileSeek $R0 0 END $R1
    FileSeek $R0 0 SET
    ${For} $R2 1 $R1
      FileWriteByte $R0 0
    ${Next}
    FileClose $R0
  ${EndIf}
  Delete "$R9"
FunctionEnd

Section "Uninstall"
  ${If} $DeleteSessions = 1
    DetailPrint "Deleting your sessions..."
    ${If} ${FileExists} "$INSTDIR\runtime\python.exe"
      nsExec::ExecToLog '"$INSTDIR\runtime\python.exe" -u "$INSTDIR\app\uninstall.py" --wipe-data'
      Pop $0
    ${EndIf}
    ; If Python could not do it, destroy the vault's key file here: without it nothing can be decrypted.
    ${If} ${FileExists} "$DataDir\Vault\vault.json"
      StrCpy $R9 "$DataDir\Vault\vault.json"
      Call un.ZeroAndDelete
    ${EndIf}
    RMDir /r "$DataDir"
    ${If} ${FileExists} "$DataDir\*.*"
      DetailPrint "Some session files could not be deleted. They are in $DataDir"
    ${Else}
      DetailPrint "Your sessions were deleted."
    ${EndIf}
    StrCpy $unFinishText "${APP_NAME} and your sessions were removed from this computer."
  ${Else}
    ${If} ${FileExists} "$DataDir\*.*"
      DetailPrint "Your sessions were kept, encrypted, in $DataDir"
      StrCpy $unFinishText "${APP_NAME} was removed from this computer.$\r$\n$\r$\nYour sessions were kept, encrypted, in:$\r$\n$DataDir$\r$\n$\r$\nIf you install the app again, they are still there."
    ${Else}
      StrCpy $unFinishText "${APP_NAME} was removed from this computer."
    ${EndIf}
  ${EndIf}

  Call un.FirewallRuleState
  ${If} $0 = 0
    DetailPrint "Removing the Windows Firewall rule (Windows asks for permission)..."
    ExecShellWait "runas" "$SYSDIR\netsh.exe" 'advfirewall firewall delete rule name="${FIREWALL_RULE}"' SW_HIDE
    Call un.FirewallRuleState
    ${If} $0 = 0
      DetailPrint "The firewall rule was kept, as permission was not given. It only blocks the app's program, which is now gone, so it does no harm."
    ${Else}
      DetailPrint "Windows Firewall rule: removed."
    ${EndIf}
  ${EndIf}
  Call un.OldFirewallRuleState
  ${If} $0 = 0
    DetailPrint "Removing the earlier version's firewall rule (Windows asks for permission)..."
    ExecShellWait "runas" "$SYSDIR\netsh.exe" 'advfirewall firewall delete rule name="${OLD_FIREWALL_RULE}"' SW_HIDE
  ${EndIf}

  DetailPrint "Removing the app..."
  Delete "$DESKTOP\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}.lnk"
  ; Only what Setup put here, never the whole folder blindly.
  SetDetailsPrint textonly
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\app.new"
  RMDir /r "$INSTDIR\app.old"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\runtime.new"
  RMDir /r "$INSTDIR\models"
  SetDetailsPrint both
  Delete "$INSTDIR\machine.json"
  Delete "$INSTDIR\Guide.pdf"
  Delete "$INSTDIR\README.txt"
  Delete "$INSTDIR\setup-log.txt"
  Delete "$INSTDIR\Uninstall.cmd"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINST_KEY}"
  DeleteRegKey HKCU "${SETUP_KEY}"
  DeleteRegKey /ifempty HKCU "Software\${APP_ID}"
  DetailPrint "Done."
SectionEnd
