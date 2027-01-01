$ErrorActionPreference = 'Stop'
$root = if (Test-Path "$PSScriptRoot\main.py") { $PSScriptRoot } else { Split-Path $PSScriptRoot }
Set-Location $root
Start-Transcript -Path "$root\install.log" | Out-Null

function Install-Package($id, $extra) {
    Write-Host "`nInstalling $id ..."
    & winget install --exact --id $id --source winget --accept-package-agreements --accept-source-agreements @extra
}
function Check($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (code $LASTEXITCODE)" } }

try {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "winget is missing. Install 'App Installer' from the Microsoft Store, then run this installer again."
    }
    function Find-Python {
        @("$env:ProgramW6432\Python312\python.exe",
          "$env:ProgramFiles\Python312\python.exe",
          "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe") |
            Where-Object { Test-Path $_ } | Select-Object -First 1
    }
    $python = Find-Python
    if (-not $python) {
        Install-Package 'Python.Python.3.12' @('--scope', 'machine')
        $python = Find-Python
    }
    if (-not $python) { throw 'Python 3.12 was not found after installing it.' }

    if (-not (Get-OdbcDriver -Name 'ODBC Driver 18 for SQL Server' -ErrorAction SilentlyContinue)) {
        Install-Package 'Microsoft.msodbcsql.18' @()
    }
    if (-not (Get-Service 'MSSQL$SQLEXPRESS' -ErrorAction SilentlyContinue)) {
        Install-Package 'Microsoft.SQLServer.2022.Express' @()
    }
    Start-Service 'MSSQL$SQLEXPRESS'

    if (-not (Test-Path 'venv\Scripts\python.exe')) { & $python -m venv venv; Check 'Creating the environment' }
    & venv\Scripts\python.exe -m pip install -r requirements.txt; Check 'Installing libraries'
    & venv\Scripts\python.exe -m scripts.download_models; Check 'Downloading face models'
    & venv\Scripts\python.exe -m scripts.create_database; Check 'Creating the database'
    Stop-Transcript | Out-Null
    exit 0
}
catch {
    Write-Host "`nSETUP FAILED: $_" -ForegroundColor Red
    Stop-Transcript | Out-Null
    Read-Host 'Take a screenshot of this window, then press Enter'
    exit 1
}
