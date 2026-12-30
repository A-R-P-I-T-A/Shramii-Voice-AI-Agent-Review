# Verified regional configuration for this workspace only.
$ErrorActionPreference='Stop'
Set-Location "$PSScriptRoot\.."
$env:PYTHONUTF8='1'
$env:GEMINI_MODEL='gemini-3.1-flash-lite'
$env:LANGSMITH_ENDPOINT='https://aws.api.smith.langchain.com'
& .\.venv\Scripts\python.exe -m tests.live
if($LASTEXITCODE){throw 'Live verification failed. Check workspace region and model availability.'}
