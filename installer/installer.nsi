!include LogicLib.nsh
Unicode true
Name "FaceAttend"
Icon "..\assets\faceattend.ico"
OutFile "..\FaceAttend-Setup.exe"
InstallDir "C:\FaceAttend"
RequestExecutionLevel admin

PageEx license
  LicenseText "Setup downloads Python, ODBC Driver 18 and SQL Server Express. By continuing you accept their license terms. Internet is required." "I Agree"
  LicenseData "..\LICENSE"
PageExEnd
Page instfiles

Section
  SetOutPath "$INSTDIR"
  File ..\main.py
  File /r /x __pycache__ ..\faceattend
  File /r /x __pycache__ ..\scripts
  File /r ..\assets
  File ..\run.pyw
  File ..\requirements.txt
  File /oname=install.ps1 install.ps1
  File ..\LICENSE
  File ..\README.md
  DetailPrint "Installing required software. This can take 20 minutes or more."
  ExecWait '"$WINDIR\Sysnative\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\install.ps1"' $0
  ${If} $0 != 0
    Abort "Setup did not finish. See $INSTDIR\install.log"
  ${EndIf}
  SetOutPath "$INSTDIR"
  SetShellVarContext all
  CreateShortcut "$SMPROGRAMS\FaceAttend.lnk" "$INSTDIR\venv\Scripts\pythonw.exe" "run.pyw" "$INSTDIR\assets\faceattend.ico" 0
  CreateShortcut "$DESKTOP\FaceAttend.lnk" "$INSTDIR\venv\Scripts\pythonw.exe" "run.pyw" "$INSTDIR\assets\faceattend.ico" 0
SectionEnd
