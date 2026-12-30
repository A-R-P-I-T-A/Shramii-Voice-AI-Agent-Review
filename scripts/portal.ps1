# Local developer launcher. Existing project .venv takes precedence.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
$env:PYTHONUTF8='1'
$python = '.\.venv\Scripts\python.exe'
if (!(Test-Path $python)) {
    $python = '..\work\.venv\Scripts\python.exe'
    if (!(Test-Path $python)) { throw 'Install requirements.lock into .venv first.' }
}
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (Test-Path '..\work\desktoppg\PG_VERSION') {
    $runtime = (Resolve-Path '..\work').Path
    if (!(Get-NetTCPConnection -LocalPort 55440 -State Listen -ErrorAction SilentlyContinue)) {
        & "$runtime\package\native\bin\pg_ctl.exe" -D "$runtime\desktoppg" -l "$runtime\desktop.log" -o "-p 55440 -h 127.0.0.1" -w start
        if ($LASTEXITCODE) { throw 'Could not start local PostgreSQL' }
    }
    if (!(Get-NetTCPConnection -LocalPort 27050 -State Listen -ErrorAction SilentlyContinue)) {
        Start-Process "$runtime\bin\mongod.exe" -WindowStyle Hidden -ArgumentList '--dbpath desktopmongo --port 27050 --bind_ip 127.0.0.1 --logpath desktopmongo.log' -WorkingDirectory $runtime
    }
}
if (Get-NetTCPConnection -LocalPort 8790 -State Listen -ErrorAction SilentlyContinue) {
    Write-Output 'Existing portal at http://127.0.0.1:8790. Restart it to reload configuration.'
} else {
    & $python -m backend.portal
}
