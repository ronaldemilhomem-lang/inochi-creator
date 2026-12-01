# Perfil de hardware para as máquinas de referência (Q01). Somente leitura, sem rede.
# Coleta: Windows, CPU, RAM, GPU/driver/VRAM, monitores, discos, câmeras e plano de energia.
# NÃO coleta: nome da máquina, usuário, números de série, MAC, IPs nem IDs de dispositivo.
# Uso: powershell -ExecutionPolicy Bypass -File tools\hardware_profile.ps1 -Output perfil.json -Role recomendado
param(
    [Parameter(Mandatory = $true)][string]$Output,
    [ValidateSet('minimo', 'recomendado', 'ci', 'outro')][string]$Role = 'outro',
    [string]$Note = ''
)
$ErrorActionPreference = 'Stop'

function Get-Safe([scriptblock]$Block) {
    try { & $Block } catch { @{ error = $_.Exception.Message } }
}

$os = Get-CimInstance Win32_OperatingSystem
$nt = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$cs = Get-CimInstance Win32_ComputerSystem

$gpus = Get-Safe {
    $vram = @{}
    Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}' -ErrorAction SilentlyContinue |
        ForEach-Object {
            $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
            if ($p.DriverDesc -and $p.'HardwareInformation.qwMemorySize') { $vram[$p.DriverDesc] = [uint64]$p.'HardwareInformation.qwMemorySize' }
        }
    @(Get-CimInstance Win32_VideoController | ForEach-Object {
        [ordered]@{
            name = $_.Name
            driver_version = $_.DriverVersion
            driver_date = if ($_.DriverDate) { $_.DriverDate.ToString('yyyy-MM-dd') } else { $null }
            vram_bytes = if ($vram.ContainsKey($_.Name)) { $vram[$_.Name] } else { $_.AdapterRAM }
            video_processor = $_.VideoProcessor
            current_resolution = if ($_.CurrentHorizontalResolution) { "$($_.CurrentHorizontalResolution)x$($_.CurrentVerticalResolution)" } else { $null }
            refresh_hz = $_.CurrentRefreshRate
        }
    })
}

$displays = Get-Safe {
    Add-Type -AssemblyName System.Windows.Forms
    @([System.Windows.Forms.Screen]::AllScreens | ForEach-Object {
        [ordered]@{ primary = $_.Primary; width = $_.Bounds.Width; height = $_.Bounds.Height; bits = $_.BitsPerPixel }
    })
}

$disks = Get-Safe {
    @(Get-PhysicalDisk | ForEach-Object {
        [ordered]@{ model = $_.FriendlyName; media = "$($_.MediaType)"; bus = "$($_.BusType)"; size_bytes = [uint64]$_.Size }
    })
}

$cameras = Get-Safe {
    @(Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.Class -in 'Camera', 'Image' } |
        ForEach-Object { [ordered]@{ name = $_.FriendlyName; class = $_.Class; status = $_.Status } })
}

$power = Get-Safe {
    $line = (powercfg /getactivescheme) -join ' '
    if ($line -match '\((.+)\)') { $Matches[1] } else { $null }
}

$hw = [ordered]@{
    schema_version = 1
    tool = 'tools/hardware_profile.ps1'
    role = $Role
    note = $Note
    collected_on = (Get-Date).ToString('yyyy-MM-dd')
    windows = [ordered]@{
        caption = $os.Caption; version = $os.Version; build = $os.BuildNumber; ubr = $nt.UBR
        display_version = $nt.DisplayVersion; architecture = $os.OSArchitecture
    }
    cpu = @(Get-CimInstance Win32_Processor | ForEach-Object {
        [ordered]@{ name = $_.Name.Trim(); cores = $_.NumberOfCores; logical = $_.NumberOfLogicalProcessors; max_mhz = $_.MaxClockSpeed }
    })
    memory = [ordered]@{
        total_bytes = [uint64]$cs.TotalPhysicalMemory
        modules = @(Get-CimInstance Win32_PhysicalMemory | ForEach-Object {
            [ordered]@{ capacity_bytes = [uint64]$_.Capacity; configured_mhz = $_.ConfiguredClockSpeed }
        })
    }
    gpus = @($gpus)
    displays = @($displays)
    disks = @($disks)
    cameras = @($cameras)
    power_plan = $power
    virtual_machine = ($cs.Model -match 'Virtual Machine|VMware|KVM|QEMU|HVM|VirtualBox') -or ($cs.Manufacturer -match 'innotek|Xen|QEMU|VMware')
    not_collected = @('nome da máquina', 'usuário', 'números de série', 'MAC', 'IPs', 'IDs de dispositivo')
}

$json = $hw | ConvertTo-Json -Depth 6
foreach ($secret in @($env:COMPUTERNAME, $env:USERNAME) | Where-Object { $_ -and $_.Length -ge 3 }) {
    if ($json -match [regex]::Escape($secret)) { throw "Saída conteria identificador local; perfil não gravado." }
}
Set-Content -Encoding utf8 -Path $Output -Value $json
Write-Host "Perfil gravado em $Output"
if ($env:GITHUB_ACTIONS -eq 'true') {
    $summary = [ordered]@{ windows = "$($os.Caption) $($os.BuildNumber)"; cpu = $hw.cpu[0].name; logical = $hw.cpu[0].logical
                           ram_gb = [math]::Round($cs.TotalPhysicalMemory / 1GB, 1); gpus = @(@($gpus) | ForEach-Object { "$($_.name) $($_.driver_version)" }) }
    Write-Host "::notice title=hardware_profile::$($summary | ConvertTo-Json -Compress)"
}
