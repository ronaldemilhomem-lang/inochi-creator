# Monta o instalador MSI e a versão portátil em $Destino. Antes, compile o motor e o
# plugin do OBS em Release. Uso, na pasta vozcore: ./instalador/empacotar.ps1 -Destino saida
# Com -Antigo pasta, monta também o mesmo programa como versão 0.0.1, para testar a atualização.
param([Parameter(Mandatory)][string]$Destino, [string]$Antigo)
$ErrorActionPreference = 'Stop'
function Conferir($o) { if ($LASTEXITCODE) { throw "Falhou: $o" } }
$raiz = Split-Path $PSScriptRoot
$versao = ([xml](Get-Content "$raiz/interface/Directory.Build.props")).Project.PropertyGroup.Version
$nome = "VozCore-$versao$(if ($versao -like '0.*') { '-beta' })"
foreach ($f in "$raiz/motor/build/Release/vozcore_motor.dll", "$raiz/pngtube/build/Release/vozcore_pngtube.dll", "$raiz/obs/build/Release/vozcore-obs.dll") {
  if (-not (Test-Path $f)) { throw "Compile antes: não encontrei $f" }
}
New-Item -ItemType Directory -Force $Destino | Out-Null
$Destino = (Resolve-Path $Destino).Path
$pasta = "$Destino/trabalho/VozCore"
Remove-Item -Recurse -Force "$Destino/trabalho" -ErrorAction Ignore

dotnet publish "$raiz/interface/VozCore.App" -c Release -o $pasta -p:DebugType=none; Conferir 'dotnet publish'
Copy-Item "$raiz/docs/guia.md" "$pasta/LEIA-ME.txt"
New-Item -ItemType Directory "$pasta/guias" | Out-Null
Copy-Item "$raiz/docs/guia-pngtube.md" "$pasta/guias/pngtube.txt"
foreach ($g in 'treinamento', 'obs', 'seguranca', 'api-local') { Copy-Item "$raiz/docs/$g.md" "$pasta/guias/$g.txt" }
& "$PSScriptRoot/inventario.ps1" -Saida "$Destino/$nome-inventario.cdx.json"

# A licença do instalador precisa ser RTF.
$rtf = (Get-Content "$raiz/LICENSE" -Raw -Encoding utf8) -replace '([\\{}])', '\$1' -replace "`r?`n", "\par`n"
Set-Content "$Destino/trabalho/licenca.rtf" "{\rtf1\ansi\deff0{\fonttbl{\f0 Segoe UI;}}\fs18 $rtf}" -Encoding ascii

# WiX 5: a versão 6 em diante cobra uma taxa de manutenção em alguns usos.
dotnet tool install wix --version 5.0.2 --tool-path "$Destino/trabalho/wix"; Conferir 'WiX'
$wix = "$Destino/trabalho/wix/wix.exe"
Push-Location "$Destino/trabalho"
try {
  & $wix extension add WixToolset.UI.wixext/5.0.2; Conferir 'WixUI'
  function Instalador($versao, $saida) {
    & $wix build "$PSScriptRoot/VozCore.wxs" -arch x64 -culture pt-BR -ext WixToolset.UI.wixext -pdbtype none `
      -d "Versao=$versao" -d "Arquivos=$pasta" -d "Icone=$raiz/interface/VozCore.App/VozCore.ico" -d "Licenca=$Destino/trabalho/licenca.rtf" `
      -o $saida; Conferir 'instalador'
  }
  Instalador $versao "$Destino/$nome-x64.msi"
  if ($Antigo) { Instalador '0.0.1' "$Antigo/VozCore-0.0.1.msi" }
} finally { Pop-Location }

Set-Content "$pasta/portatil.txt" 'Enquanto este arquivo existir, os perfis e as configurações ficam na pasta "dados", ao lado do programa.' -Encoding utf8
$zip = "$Destino/$nome-x64-portatil.zip"
Remove-Item $zip -ErrorAction Ignore
Compress-Archive $pasta $zip -CompressionLevel Optimal
Remove-Item -Recurse -Force "$Destino/trabalho"
Get-ChildItem $Destino -File | Where-Object Extension -in '.msi', '.zip', '.json' | ForEach-Object {
  "$((Get-FileHash $_ -Algorithm SHA256).Hash.ToLower()) *$($_.Name)"
} | Set-Content "$Destino/SHA256SUMS.txt" -Encoding ascii
Get-Content "$Destino/SHA256SUMS.txt"
Get-ChildItem $Destino | Format-Table Name, Length
