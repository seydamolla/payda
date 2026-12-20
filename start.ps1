$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
function Invoke-PaydaStep {
    param([scriptblock]$Step)
    & $Step
    if ($LASTEXITCODE -ne 0) { throw "PAYDA: $Step" }
}
if (!(Test-Path .venv/Scripts/python.exe)) { Invoke-PaydaStep { python -m venv .venv } }
$python = '.\.venv\Scripts\python.exe'
Invoke-PaydaStep { & $python -m pip install -r requirements-dev.txt }
Invoke-PaydaStep { npm.cmd --prefix frontend ci --no-fund --no-audit }
Invoke-PaydaStep { npm.cmd --prefix frontend run build }
$envArgs = @()
if (Test-Path -LiteralPath '.env' -PathType Leaf) { $envArgs = @('--env-file', '.env') }
Invoke-PaydaStep { & $python -m uvicorn backend.main:app --host 127.0.0.1 --port 8231 --no-access-log @envArgs }
