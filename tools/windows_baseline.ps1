param([int]$TimeoutSeconds = 600, [string]$SourceRoot = '.')
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/windows_environment.ps1"
python tools/baseline_probe.py --build --source-root $SourceRoot --timeout $TimeoutSeconds --output artifacts/windows-application-build.json
if ($LASTEXITCODE -ne 0) { throw 'Build experimental do editor falhou; consulte o relatório e o log' }
