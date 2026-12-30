$ErrorActionPreference='Stop'
Set-Location "$PSScriptRoot\..\.local"
$pg = '.\pgsql\bin'
if (!(Test-Path pgdata\PG_VERSION)) {
  & "$pg\initdb.exe" -D pgdata -U repair -A trust -E UTF8 --locale=C
  if($LASTEXITCODE){throw 'initdb failed'}
}
& "$pg\pg_ctl.exe" -D pgdata status
if($LASTEXITCODE){ & "$pg\pg_ctl.exe" -D pgdata -l postgres.log -o "-p 55432 -h 127.0.0.1" -w start }
if (!(Test-Path mongodata)){New-Item -ItemType Directory mongodata}
if (!(Get-NetTCPConnection -LocalPort 27037 -State Listen -ErrorAction SilentlyContinue)){
  Start-Process .\mongod.exe -WindowStyle Hidden -ArgumentList '--dbpath mongodata --port 27037 --bind_ip 127.0.0.1 --logpath mongo.log --logappend' -WorkingDirectory $PWD
}
Set-Location ..
