# Ensaio, no CI do Windows, do pacote montado por tools/testes_dono.py: pwsh tools/testes_ensaio.ps1 PASTA
# SPDX-License-Identifier: BSD-2-Clause
param([string]$t)
# o programa inteiro numa pasta com espaco, como a pessoa pode extrair. O ensaio aperta os
# mesmos botoes: abre o editor e roda a conferencia, o diagnostico da P19 e 3 min da Q13
$v = Join-Path $env:RUNNER_TEMP 'Testes do dono'
Copy-Item -Recurse $t $v
python -c "import sys,shutil,pathlib; sys.path.insert(0,'tools'); import a06_open_models as a; e=pathlib.Path(sys.argv[1]); w=pathlib.Path(sys.argv[2]); w.mkdir(); a.prepare_app(e,w,True); [shutil.copy2(w/'app'/d,e/d) for d in a.MESA_DLLS]" "$v/arquivos/1-editor" (Join-Path $env:RUNNER_TEMP 'mesa-testes')
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& "$v/ABRIR-TESTES.cmd" --ensaio
$rc = $LASTEXITCODE
foreach ($f in 'ensaio.json', 'RESULTADO-PARA-MANDAR.json') { Write-Output "===== $f"; Get-Content -Encoding utf8 "$v/resultados/$f" }
if ($rc) { Write-Host "::error::ensaio rc=$rc"; exit 1 }
# dois cliques: sem argumento a janela abre pelo pythonw e o cmd termina
& "$v/ABRIR-TESTES.cmd"
$janela = $null
for ($i = 0; $i -lt 30 -and -not $janela; $i++) {
  Start-Sleep 1
  $janela = Get-Process | Where-Object { $_.MainWindowTitle -eq 'InochiVTuber - Testes' }
}
if (-not $janela) { Write-Host '::error::a janela nao abriu com dois cliques'; exit 1 }
Write-Output "janela aberta por $($janela.ProcessName)"
$janela | Stop-Process -Force
# pasta com acento: tem de recusar com aviso (o MediaPipe nao abre arquivo ali)
$ac = Join-Path $env:RUNNER_TEMP 'Usuário'
New-Item -ItemType Directory "$ac/arquivos" | Out-Null
Copy-Item "$t/ABRIR-TESTES.cmd" $ac; Copy-Item "$t/arquivos/testes.pyw" "$ac/arquivos/"
& "$ac/ABRIR-TESTES.cmd" --ensaio
if ($LASTEXITCODE -ne 3) { Write-Host "::error::pasta com acento: rc=$LASTEXITCODE"; exit 1 }
exit 0
