# SPDX-License-Identifier: BSD-2-Clause
# Local inventory only: no camera activation, networking, upload or personal identifiers.
param(
    [ValidateSet('minimum-candidate', 'recommended-candidate', 'ci-only')]
    [string]$Role = 'recommended-candidate',
    [string]$Output = 'artifacts/windows-reference-profile.json'
)
$ErrorActionPreference = 'Stop'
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
$power = $null
try { $power = ((& powercfg /getactivescheme) -join ' ').Trim() } catch { $power = 'not_observed' }
$os = Get-CimInstance Win32_OperatingSystem
$system = Get-CimInstance Win32_ComputerSystem
$cpus = @(Get-CimInstance Win32_Processor | ForEach-Object {
    [ordered]@{ name = $_.Name.Trim(); cores = [int]$_.NumberOfCores; logical_processors = [int]$_.NumberOfLogicalProcessors }
})
$gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object {
    [ordered]@{ name = $_.Name; driver_version = $_.DriverVersion; driver_date = [string]$_.DriverDate;
                resolution = @($_.CurrentHorizontalResolution, $_.CurrentVerticalResolution) }
})
$disks = @(Get-CimInstance Win32_DiskDrive | ForEach-Object {
    [ordered]@{ model = $_.Model; media_type = $_.MediaType; size_bytes = [long]$_.Size }
})
$cameraWarning = $null
try {
    $cameras = @(Get-CimInstance Win32_PnPEntity -Filter "PNPClass='Camera' OR PNPClass='Image'" | ForEach-Object {
        [ordered]@{ name = $_.Name; device_class = $_.PNPClass; status = $_.Status }
    })
} catch { $cameras = @(); $cameraWarning = 'Camera inventory unavailable; not activated' }
$q01Record = [ordered]@{
    schema_version = 1
    recorded_at_utc = (Get-Date).ToUniversalTime().ToString('o')
    role = $Role
    qualification = 'inventory_only_not_accepted'
    os = [ordered]@{ name = $os.Caption; version = $os.Version; build = $os.BuildNumber;
                    architecture = $os.OSArchitecture; product_type = [int]$os.ProductType }
    cpu = $cpus
    ram_bytes = [long]$system.TotalPhysicalMemory
    gpus = $gpus
    disks = $disks
    cameras = $cameras
    camera_warning = $cameraWarning
    graphics_api = $graphics
    workload = [ordered]@{ backend = 'SDL2/OpenGL (planned acceptance workload)'; fixture_sha256 = $null;
                           resolution = @(1280,720); capture_mode = 'none (editor baseline; tracking separately)';
                           power_profile = $power; status = 'protocol_defined_not_executed' }
    acceptance_runs = @()
    notes = @('No camera capture or upload performed', 'CI-only profile cannot qualify Windows 10/11 reference machines')
}
$destination = [IO.Path]::GetFullPath($Output)
$parent = [IO.Path]::GetDirectoryName($destination)
[IO.Directory]::CreateDirectory($parent) | Out-Null
$q01Record | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $destination -Encoding UTF8
Write-Host "Perfil salvo em $destination. Inventario coletado; compatibilidade e desempenho ainda precisam ser medidos."
