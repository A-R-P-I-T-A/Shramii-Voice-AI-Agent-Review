# Explicit mock day for the Dec 30 review. No operating system clock changes.
Set-Location (Split-Path $PSScriptRoot)
$env:REPAIR_TODAY='2026-12-30'
$env:REPAIR_ACCEPTANCE='0'
$env:LANGSMITH_TRACING='false'
Write-Host 'Local mock desk for 31 December 2026. Prior days remain separate.'
& .\.venv\Scripts\python.exe -m backend.web
