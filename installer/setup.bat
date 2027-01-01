@echo off
cd /d "%~dp0.."
echo Setting up FaceAttend. This needs internet and takes a few minutes.
python --version >nul 2>&1 || (echo Python is not installed. Install it from python.org and tick "Add python.exe to PATH". & goto :failed)
if not exist venv\Scripts\python.exe python -m venv venv || goto :failed
venv\Scripts\python.exe -m pip install -r requirements.txt || goto :failed
venv\Scripts\python.exe -m scripts.download_models || goto :failed
venv\Scripts\python.exe -m scripts.create_database || (echo Check that SQL Server Express and ODBC Driver 18 are installed. & goto :failed)
powershell -NoProfile -Command "$d=(Get-Location).Path; $s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\FaceAttend.lnk'); $s.TargetPath=$d+'\venv\Scripts\pythonw.exe'; $s.Arguments='run.pyw'; $s.WorkingDirectory=$d; $s.IconLocation=$d+'\assets\faceattend.ico'; $s.Save(); Copy-Item ([Environment]::GetFolderPath('Desktop')+'\FaceAttend.lnk') ([Environment]::GetFolderPath('Programs'))" || goto :failed
echo.
echo Done. Open FaceAttend from the icon on your desktop.
pause
exit /b 0
:failed
echo.
echo Setup did not finish. Take a screenshot of this window.
pause
exit /b 1
