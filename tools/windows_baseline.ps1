param([int]$TimeoutSeconds = 600, [string]$SourceRoot = '.')
$ErrorActionPreference = 'Stop'
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (-not (Test-Path $vswhere)) { throw 'Visual Studio Build Tools não encontrado' }
$installation = (& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath | Select-Object -First 1)
if (-not $installation) { throw 'Toolchain C++ x64 do Visual Studio não encontrada' }
$devcmd = Join-Path $installation 'Common7\Tools\VsDevCmd.bat'
$environmentLines = & $env:ComSpec /s /c "`"$devcmd`" -no_logo -arch=amd64 -host_arch=amd64 && set"
if ($LASTEXITCODE -ne 0) { throw 'Falha ao preparar o ambiente MSVC x64' }
foreach ($line in $environmentLines) {
    if ($line -match '^([^=]+)=(.*)$') {
        [Environment]::SetEnvironmentVariable($matches[1], $matches[2], 'Process')
    }
}
python tools/baseline_probe.py --build --source-root $SourceRoot --timeout $TimeoutSeconds --output artifacts/windows-application-build.json
if ($LASTEXITCODE -ne 0) { throw 'Build experimental do editor falhou; consulte o relatório e o log' }
