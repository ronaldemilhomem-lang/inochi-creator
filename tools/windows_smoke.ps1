# Teste de fumaça Windows (A05): executa o editor com OpenGL por software (Mesa llvmpipe),
# porque o runner de CI não tem GPU. O Mesa é obtido por hash e copiado somente para uma
# pasta temporária de teste; não faz parte da distribuição. Não substitui GPU real (Q11),
# Windows limpo (Q17) nem os casos de abrir/salvar/exportar (A06).
param(
    [Parameter(Mandatory = $true)][string]$OutDir,
    [Parameter(Mandatory = $true)][string]$Report,
    [int]$Seconds = 25,
    [string]$MesaUrl = 'https://github.com/pal1000/mesa-dist-win/releases/download/26.3.1/mesa3d-26.3.1-release-msvc.7z',
    [string]$MesaSha256 = '64e84cf13d67dd354640bf443ed0445e6a83afd06a5729f0750b3744d633b3f1'
)
$ErrorActionPreference = 'Stop'
$work = Join-Path ([IO.Path]::GetTempPath()) ("ivt-smoke-" + [Guid]::NewGuid().ToString('N'))
$app = Join-Path $work 'app'
$config = Join-Path $work 'config'
New-Item -ItemType Directory -Force -Path $app, $config | Out-Null
Copy-Item -Path (Join-Path $OutDir '*') -Destination $app -Recurse

$archive = Join-Path $work 'mesa.7z'
Invoke-WebRequest -Uri $MesaUrl -OutFile $archive -UseBasicParsing
$actual = (Get-FileHash -Algorithm SHA256 $archive).Hash.ToLowerInvariant()
if ($actual -ne $MesaSha256) { throw "SHA-256 do Mesa divergente: $actual" }
& 7z e -y "-o$app" $archive 'x64\opengl32.dll' 'x64\libgallium_wgl.dll' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Falha ao extrair o Mesa' }
foreach ($dll in 'opengl32.dll', 'libgallium_wgl.dll') {
    if (-not (Test-Path (Join-Path $app $dll))) { throw "Mesa sem $dll" }
}

$desktop = [Environment]::GetFolderPath('Desktop')
$before = @(Get-ChildItem -Path $desktop -Filter '*crashdump*' -ErrorAction SilentlyContinue | ForEach-Object FullName)
$env:INOCHI_CONFIG_PATH = $config
$env:GALLIUM_DRIVER = 'llvmpipe'
$exe = Join-Path $app 'inochi-creator.exe'
$process = Start-Process -FilePath $exe -WorkingDirectory $app -PassThru `
    -RedirectStandardOutput (Join-Path $work 'stdout.log') -RedirectStandardError (Join-Path $work 'stderr.log')
$null = $process.Handle  # mantém o handle para que ExitCode fique disponível após o término
Start-Sleep -Seconds $Seconds
$process.Refresh()
$running = -not $process.HasExited
$title = if ($running) { $process.MainWindowTitle } else { '' }
$exitCode = if ($running) { $null } else { $process.ExitCode }

$screenshot = [IO.Path]::ChangeExtension($Report, '.png')
$stats = $null
try {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bitmap = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
    $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
    $graphics.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $bitmap.Save($screenshot, [System.Drawing.Imaging.ImageFormat]::Png)
    $colors = New-Object 'System.Collections.Generic.HashSet[int]'
    $nonBlack = 0; $samples = 0
    for ($y = 0; $y -lt $bounds.Height; $y += 8) {
        for ($x = 0; $x -lt $bounds.Width; $x += 8) {
            $pixel = $bitmap.GetPixel($x, $y); $samples++
            [void]$colors.Add($pixel.ToArgb())
            if (($pixel.R + $pixel.G + $pixel.B) -gt 30) { $nonBlack++ }
        }
    }
    $stats = @{ width = $bounds.Width; height = $bounds.Height; sampled_colors = $colors.Count
                non_black_fraction = [math]::Round($nonBlack / [math]::Max($samples, 1), 3) }
    $graphics.Dispose(); $bitmap.Dispose()
} catch {
    $stats = @{ error = $_.Exception.Message }
}
if ($running) { Stop-Process -Id $process.Id -Force; $process.WaitForExit(10000) | Out-Null }

$after = @(Get-ChildItem -Path $desktop -Filter '*crashdump*' -ErrorAction SilentlyContinue | ForEach-Object FullName)
$newDumps = @($after | Where-Object { $_ -notin $before })
$dumpText = if ($newDumps.Count) { (Get-Content -Raw $newDumps[0]) } else { $null }
$result = [ordered]@{
    schema_version = 1
    executable_sha256 = (Get-FileHash -Algorithm SHA256 $exe).Hash.ToLowerInvariant()
    mesa_sha256 = $actual
    gl_backend = 'Mesa llvmpipe (software), somente teste'
    seconds = $Seconds
    state = if ($running) { "running_after_${Seconds}s" } else { "exited_code_$exitCode" }
    window_title = $title
    crashdump = [bool]$newDumps.Count
    crashdump_excerpt = if ($dumpText) { $dumpText.Substring(0, [math]::Min(1500, $dumpText.Length)) } else { $null }
    config_files = @(Get-ChildItem -Recurse -File $config | ForEach-Object { $_.FullName.Substring($config.Length + 1) })
    screenshot = (Split-Path -Leaf $screenshot)
    screen = $stats
    clean_windows_validated = $false
    gpu_validated = $false
}
$result | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8 $Report
$summary = [ordered]@{ state = $result.state; window_title = $title; crashdump = $result.crashdump; screen = $stats }
Write-Host "::notice title=windows_smoke::$($summary | ConvertTo-Json -Compress -Depth 4)"
if ($dumpText) { Write-Host '===== crashdump'; Write-Host $dumpText }
Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
if (-not $running) { exit 1 }
