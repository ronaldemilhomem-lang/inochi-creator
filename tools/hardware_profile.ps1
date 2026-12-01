# Perfil de hardware para as máquinas de referência (Q01). Somente leitura, sem rede.
# Coleta: Windows, CPU, RAM, GPU/driver/VRAM, OpenGL nativo (WGL), monitores, discos, câmeras,
# plano de energia e as condições de ensaio previstas.
# A sonda WGL e o bloco de condições vêm de tools/windows_reference_profile.ps1 (PR #2,
# commit 9f6920e), unificados aqui para haver um só coletor.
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

# OpenGL nativo numa janela própria oculta de 1x1, com liberação de todos os handles.
# É inventário do driver, não aceitação do editor (o backend real é medido na A06/P19).
$graphics = [ordered]@{ opengl_version = $null; renderer = $null; vendor = $null; status = 'not_observed'; error = $null }
try {
    if (-not ('Q01NativeGL' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
public static class Q01NativeGL {
    [StructLayout(LayoutKind.Explicit, Size=40)]
    public struct PixelFormat {
        [FieldOffset(0)] public ushort size;
        [FieldOffset(2)] public ushort version;
        [FieldOffset(4)] public uint flags;
        [FieldOffset(8)] public byte pixelType;
        [FieldOffset(9)] public byte colorBits;
        [FieldOffset(23)] public byte depthBits;
    }
    [DllImport("user32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern IntPtr CreateWindowEx(uint ex, string cls, string title, uint style, int x, int y,
        int w, int h, IntPtr parent, IntPtr menu, IntPtr instance, IntPtr parameter);
    [DllImport("user32.dll", SetLastError=true)] static extern IntPtr GetDC(IntPtr window);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr window, IntPtr dc);
    [DllImport("user32.dll")] static extern bool DestroyWindow(IntPtr window);
    [DllImport("gdi32.dll", SetLastError=true)] static extern int ChoosePixelFormat(IntPtr dc, ref PixelFormat p);
    [DllImport("gdi32.dll", SetLastError=true)] static extern bool SetPixelFormat(IntPtr dc, int format, ref PixelFormat p);
    [DllImport("opengl32.dll", SetLastError=true)] static extern IntPtr wglCreateContext(IntPtr dc);
    [DllImport("opengl32.dll")] static extern bool wglDeleteContext(IntPtr context);
    [DllImport("opengl32.dll", SetLastError=true)] static extern bool wglMakeCurrent(IntPtr dc, IntPtr context);
    [DllImport("opengl32.dll")] static extern IntPtr wglGetCurrentContext();
    [DllImport("opengl32.dll")] static extern IntPtr wglGetCurrentDC();
    [DllImport("opengl32.dll")] static extern IntPtr glGetString(uint name);
    static void Require(bool ok, string name) {
        if (!ok) throw new Win32Exception(Marshal.GetLastWin32Error(), name);
    }
    public static string[] Probe() {
        IntPtr window=IntPtr.Zero, dc=IntPtr.Zero, context=IntPtr.Zero;
        IntPtr prior=wglGetCurrentContext(), priorDC=wglGetCurrentDC();
        try {
            window=CreateWindowEx(0,"STATIC","Q01 GL inventory",0,0,0,1,1,
                IntPtr.Zero,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero);
            Require(window!=IntPtr.Zero,"CreateWindowEx");
            dc=GetDC(window); Require(dc!=IntPtr.Zero,"GetDC");
            PixelFormat p=new PixelFormat(); p.size=40; p.version=1; p.flags=0x25; p.colorBits=32; p.depthBits=24;
            int id=ChoosePixelFormat(dc,ref p); Require(id>0,"ChoosePixelFormat");
            Require(SetPixelFormat(dc,id,ref p),"SetPixelFormat");
            context=wglCreateContext(dc); Require(context!=IntPtr.Zero,"wglCreateContext");
            Require(wglMakeCurrent(dc,context),"wglMakeCurrent");
            string vendor=Marshal.PtrToStringAnsi(glGetString(0x1F00));
            string renderer=Marshal.PtrToStringAnsi(glGetString(0x1F01));
            string version=Marshal.PtrToStringAnsi(glGetString(0x1F02));
            if (String.IsNullOrEmpty(renderer) || String.IsNullOrEmpty(version)) throw new InvalidOperationException("No GL strings");
            return new string[] {vendor,renderer,version};
        } finally {
            wglMakeCurrent(priorDC,prior);
            if (context!=IntPtr.Zero) wglDeleteContext(context);
            if (dc!=IntPtr.Zero) ReleaseDC(window,dc);
            if (window!=IntPtr.Zero) DestroyWindow(window);
        }
    }
}
'@
    }
    $gl = [Q01NativeGL]::Probe()
    $graphics.vendor = $gl[0]; $graphics.renderer = $gl[1]; $graphics.opengl_version = $gl[2]
    $graphics.status = 'native_wgl_observation_not_editor_acceptance'
} catch { $graphics.error = $_.Exception.Message }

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
    graphics_api = $graphics
    workload = [ordered]@{
        backend = 'SDL2/OpenGL 3.2 (carga prevista para a aceitação)'; resolution = @(1280, 720)
        capture_mode = 'nenhuma (baseline do editor; rastreamento em cenário próprio)'
        fixture_sha256 = $null; status = 'protocolo definido, não executado'
    }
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
                           ram_gb = [math]::Round($cs.TotalPhysicalMemory / 1GB, 1); gpus = @(@($gpus) | ForEach-Object { "$($_.name) $($_.driver_version)" })
                           opengl = "$($graphics.opengl_version) | $($graphics.renderer)"; opengl_error = $graphics.error }
    Write-Host "::notice title=hardware_profile::$($summary | ConvertTo-Json -Compress)"
}
