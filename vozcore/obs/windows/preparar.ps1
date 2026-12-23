# Deixa em $Destino os cabeçalhos do OBS 30.0.2 (o plugin serve do 30 em diante) e
# uma obs.lib feita a partir da obs.dll do OBS que será usado no teste.
param([Parameter(Mandatory)][string]$ObsDll, [Parameter(Mandatory)][string]$Destino)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $Destino | Out-Null
git clone --quiet --depth 1 --branch 30.0.2 --filter=blob:none --sparse https://github.com/obsproject/obs-studio.git "$Destino/fonte"
if ($LASTEXITCODE) { throw 'Não consegui baixar os cabeçalhos do OBS.' }
if ((git -C "$Destino/fonte" rev-parse HEAD) -ne 'b45a73296f4f898e2ed455023020058075c30bab') { throw 'A versão dos cabeçalhos mudou.' }
git -C "$Destino/fonte" sparse-checkout set libobs
if ($LASTEXITCODE) { throw 'Não consegui extrair os cabeçalhos do OBS.' }
$ferramentas = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -find 'VC\Tools\MSVC\*\bin\Hostx64\x64\lib.exe' | Select-Object -Last 1 | Split-Path
$nomes = & "$ferramentas/dumpbin.exe" /nologo /exports $ObsDll |
  ForEach-Object { if ($_ -match '^\s+\d+\s+[0-9A-F]+\s+[0-9A-F]{8}\s+(\w+)') { $Matches[1] } }
if ($nomes.Count -lt 500) { throw "A obs.dll só mostrou $($nomes.Count) funções." }
@('LIBRARY obs', 'EXPORTS') + $nomes | Set-Content -Encoding ascii "$Destino/obs.def"
& "$ferramentas/lib.exe" /nologo "/def:$Destino/obs.def" /machine:x64 "/out:$Destino/obs.lib"
if ($LASTEXITCODE) { throw 'Não consegui criar a obs.lib.' }
