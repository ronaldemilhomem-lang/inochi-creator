# Escreve o inventário do que vai no aplicativo, no formato CycloneDX 1.6. Os pacotes e os
# resumos SHA-512 vêm dos arquivos packages.lock.json, os mesmos que a compilação confere.
param([Parameter(Mandatory)][string]$Saida)
$ErrorActionPreference = 'Stop'
$raiz = Split-Path $PSScriptRoot
$versao = ([xml](Get-Content "$raiz/interface/Directory.Build.props")).Project.PropertyGroup.Version
$licencas = @{ 'SQLitePCLRaw' = 'Apache-2.0'; 'Microsoft' = 'MIT'; 'System' = 'MIT'; 'SourceGear' = 'Apache-2.0' }
$partes = [ordered]@{}
$travas = "$raiz/interface/VozCore.App/packages.lock.json", "$raiz/interface/VozCore.Nucleo/packages.lock.json"
foreach ($trava in $travas) {
  foreach ($alvo in (Get-Content $trava -Raw | ConvertFrom-Json -AsHashtable).dependencies.Values) {
    foreach ($p in $alvo.GetEnumerator()) {
      if ($p.Value.type -eq 'Project') { continue }
      $licenca = $licencas[($p.Key -split '\.')[0]]
      if (-not $licenca) { throw "Falta dizer a licença de $($p.Key)" }
      $partes[$p.Key] = [ordered]@{
        type = 'library'; name = $p.Key; version = $p.Value.resolved; purl = "pkg:nuget/$($p.Key)@$($p.Value.resolved)"
        licenses = @(@{ license = @{ id = $licenca } })
        hashes = @(@{ alg = 'SHA-512'; content = [Convert]::ToHexString([Convert]::FromBase64String($p.Value.contentHash)).ToLower() })
      }
    }
  }
}
$partes['.NET'] = [ordered]@{ type = 'framework'; name = '.NET e WPF'; version = (dotnet msbuild "$raiz/interface/VozCore.App" -getProperty:BundledNETCoreAppPackageVersion).Trim(); licenses = @(@{ license = @{ id = 'MIT' } }) }
$partes['sqlite'] = [ordered]@{ type = 'library'; name = 'SQLite'; description = 'Dentro do SQLitePCLRaw'; licenses = @(@{ license = @{ name = 'Domínio público' } }) }
$partes['lucide'] = [ordered]@{ type = 'library'; name = 'Lucide'; version = '1.96.0'; licenses = @(@{ license = @{ id = 'ISC' } }) }
$modelo = "$raiz/modelos/pt-br.vzf"
$partes['modelo'] = [ordered]@{
  type = 'machine-learning-model'; name = 'pt-br.vzf'; description = 'Treinado com LapsBM, Constituição e Código de Defesa do Consumidor, do FalaBrasil (MIT)'
  hashes = @(@{ alg = 'SHA-256'; content = (Get-FileHash $modelo -Algorithm SHA256).Hash.ToLower() })
}
[ordered]@{
  bomFormat = 'CycloneDX'; specVersion = '1.6'; version = 1
  metadata = @{ component = [ordered]@{ type = 'application'; name = 'VozCore'; version = $versao; licenses = @(@{ license = @{ id = 'BSD-2-Clause' } }) } }
  components = @($partes.Values)
} | ConvertTo-Json -Depth 8 | Set-Content $Saida -Encoding utf8NoBOM
"Inventário: $($partes.Count) componentes"
