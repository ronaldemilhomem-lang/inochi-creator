#!/usr/bin/env python3
"""Perfil de hardware para as máquinas de referência da Q01, em Python (só biblioteca padrão).

Gera o mesmo JSON de tools/hardware_profile.ps1, lendo o Windows direto (registro, Win32,
SMBIOS, SetupAPI e uma sonda OpenGL/WGL), sem PowerShell, sem rede e sem pacotes extras.

Uso no PC de referência (Windows 10/11 com Python 3.9+):
    python hardware_profile.py --role recomendado        (ou --role minimo)
Sem argumentos (duplo clique), pergunta o perfil e espera Enter antes de fechar.

NÃO coleta: nome da máquina, usuário, números de série, MAC, IPs nem IDs de dispositivo.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import re
import struct
import sys
from pathlib import Path

TOOL = "tools/hardware_profile.py"
ROLES = ("minimo", "recomendado", "ci", "outro")
NOT_COLLECTED = ["nome da máquina", "usuário", "números de série", "MAC", "IPs", "IDs de dispositivo"]
WORKLOAD = {
    "backend": "SDL2/OpenGL 3.2 (carga prevista para a aceitação)",
    "resolution": [1280, 720],
    "capture_mode": "nenhuma (baseline do editor; rastreamento em cenário próprio)",
    "fixture_sha256": None,
    "status": "protocolo definido, não executado",
}
# Mesmas expressões do hardware_profile.ps1 (modelo e fabricante do SMBIOS tipo 1).
VM_MODEL = re.compile(r"Virtual Machine|VMware|KVM|QEMU|HVM|VirtualBox", re.IGNORECASE)
VM_MANUFACTURER = re.compile(r"innotek|Xen|QEMU|VMware", re.IGNORECASE)
# STORAGE_BUS_TYPE (winioctl.h), com os nomes que o Get-PhysicalDisk usa.
BUS_TYPES = {0: "Unknown", 1: "SCSI", 2: "ATAPI", 3: "ATA", 4: "1394", 5: "SSA", 6: "Fibre Channel",
             7: "USB", 8: "RAID", 9: "iSCSI", 10: "SAS", 11: "SATA", 12: "SD", 13: "MMC",
             14: "Virtual", 15: "File Backed Virtual", 16: "Spaces", 17: "NVMe", 18: "SCM", 19: "UFS"}
CAMERA_CLASSES = {"Camera": "{ca3e7ab9-b4c3-4ae6-8251-579ef933890f}",
                  "Image": "{6bdd1fc6-810f-11d0-bec7-08002be2092f}"}
DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


# ---------------------------------------------------------------- partes puras (testadas no Linux)

def windows_caption(product_name: str | None, build: int | None, installation_type: str | None) -> str:
    """Nome como o Win32_OperatingSystem.Caption. O registro diz "Windows 10" também no 11."""
    name = (product_name or "Windows").strip()
    if (installation_type or "").lower() != "server" and build and build >= 22000:
        name = name.replace("Windows 10", "Windows 11")
    return name if name.startswith("Microsoft ") else "Microsoft " + name


def architecture(machine: str) -> str:
    return {"AMD64": "64-bit", "X86_64": "64-bit", "ARM64": "ARM 64-bit Processor",
            "X86": "32-bit", "I386": "32-bit", "I686": "32-bit"}.get(machine.upper(), machine)


def driver_date(value: str | None) -> str | None:
    """DriverDate do registro de classe ("6-21-2006") em ISO ("2006-06-21")."""
    match = re.fullmatch(r"\s*(\d{1,2})-(\d{1,2})-(\d{4})\s*", value or "")
    return f"{match[3]}-{int(match[1]):02d}-{int(match[2]):02d}" if match else None


def is_virtual(manufacturer: str | None, model: str | None) -> bool:
    return bool(VM_MODEL.search(model or "")) or bool(VM_MANUFACTURER.search(manufacturer or ""))


def parse_processor_cores(buffer: bytes) -> tuple[int, int, int]:
    """SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX: (pacotes, núcleos físicos, processadores lógicos).

    Cada registro: Relationship (DWORD), Size (DWORD), PROCESSOR_RELATIONSHIP com GroupCount
    no deslocamento 30 e GROUP_AFFINITY (Mask de 8 bytes + Group + reservado) a partir do 32."""
    packages = cores = logical = 0
    offset = 0
    while offset + 8 <= len(buffer):
        relationship, size = struct.unpack_from("<II", buffer, offset)
        if size < 8:
            break
        if relationship in (0, 3):  # RelationProcessorCore / RelationProcessorPackage
            group_count = struct.unpack_from("<H", buffer, offset + 30)[0]
            bits = sum(bin(struct.unpack_from("<Q", buffer, offset + 32 + 16 * g)[0]).count("1")
                       for g in range(group_count))
            if relationship == 0:
                cores += 1
                logical += bits
            else:
                packages += 1
        offset += size
    return packages, cores, logical


def parse_smbios_memory(raw: bytes) -> list[dict]:
    """Módulos de memória (SMBIOS tipo 17) a partir do RawSMBIOSData do GetSystemFirmwareTable.

    Lê só capacidade e velocidade configurada; série e etiquetas não são decodificadas."""
    if len(raw) < 8:
        return []
    length = struct.unpack_from("<I", raw, 4)[0]
    table = raw[8:8 + length]
    modules, offset = [], 0
    while offset + 4 <= len(table):
        kind, size = table[offset], table[offset + 1]
        if size < 4 or offset + size > len(table):
            break
        if kind == 127:
            break
        if kind == 17 and size >= 0x0E:
            raw_size = struct.unpack_from("<H", table, offset + 0x0C)[0]
            if raw_size not in (0, 0xFFFF):
                if raw_size == 0x7FFF and size >= 0x20:
                    capacity = (struct.unpack_from("<I", table, offset + 0x1C)[0] & 0x7FFFFFFF) << 20
                elif raw_size & 0x8000:
                    capacity = (raw_size & 0x7FFF) << 10
                else:
                    capacity = raw_size << 20
                speed = struct.unpack_from("<H", table, offset + 0x20)[0] if size >= 0x22 else 0
                if speed == 0xFFFF and size >= 0x5C:
                    speed = struct.unpack_from("<I", table, offset + 0x58)[0]
                modules.append({"capacity_bytes": capacity, "configured_mhz": speed})
        end = offset + size  # fim da área formatada; seguem as strings, terminadas por dois NUL
        while end + 1 < len(table) and not (table[end] == 0 and table[end + 1] == 0):
            end += 1
        offset = end + 2
    return modules


def disk_model(vendor: str, product: str) -> str:
    """Modelo como o FriendlyName do Get-PhysicalDisk: fornecedor + produto (CI: "Msft Virtual Disk"),
    sem repetir o fornecedor quando o produto já o traz."""
    vendor, product = vendor.strip(), product.strip()
    return product if not vendor or vendor.lower() in product.lower() else f"{vendor} {product}".strip()


def find_identifiers(text: str, identifiers: list[str]) -> list[str]:
    """Identificadores locais (nome do PC, usuário) que apareceriam na saída. Ignora os curtos."""
    lowered = text.lower()
    return [value for value in identifiers if value and len(value) >= 3 and value.lower() in lowered]


def build_profile(role: str, note: str, sections: dict, today: str) -> dict:
    """Monta o registro na mesma ordem e com os mesmos campos do hardware_profile.ps1."""
    return {
        "schema_version": 1,
        "tool": TOOL,
        "role": role,
        "note": note,
        "collected_on": today,
        "windows": sections["windows"],
        "cpu": sections["cpu"],
        "memory": sections["memory"],
        "gpus": sections["gpus"],
        "displays": sections["displays"],
        "disks": sections["disks"],
        "cameras": sections["cameras"],
        "power_plan": sections["power_plan"],
        "graphics_api": sections["graphics_api"],
        "workload": dict(WORKLOAD),
        "virtual_machine": sections["virtual_machine"],
        "not_collected": list(NOT_COLLECTED),
    }


def compare_profiles(new: dict, reference: dict) -> tuple[list[str], list[str]]:
    """Compara com um perfil do hardware_profile.ps1 da mesma máquina.

    Devolve (divergências que reprovam, diferenças só informativas). Informativas: modelo do
    disco, MHz, resolução (o .ps1 lê pelo Windows Forms, sujeito à escala de DPI) e datas."""
    strict, info = [], []

    def same(label, a, b, bucket=strict):
        if a != b:
            bucket.append(f"{label}: python={a!r} powershell={b!r}")

    def first(profile, section):
        items = profile.get(section)
        return items[0] if isinstance(items, list) and items and isinstance(items[0], dict) else {}

    for key in ("caption", "build", "ubr", "display_version", "architecture"):
        same(f"windows.{key}", (new.get("windows") or {}).get(key), (reference.get("windows") or {}).get(key))
    for key in ("name", "cores", "logical"):
        same(f"cpu.{key}", first(new, "cpu").get(key), first(reference, "cpu").get(key))
    same("cpu.max_mhz", first(new, "cpu").get("max_mhz"), first(reference, "cpu").get("max_mhz"), info)
    total_new = (new.get("memory") or {}).get("total_bytes") or 0
    total_ref = (reference.get("memory") or {}).get("total_bytes") or 0
    if not total_ref or abs(total_new - total_ref) > total_ref * 0.01:
        strict.append(f"memory.total_bytes: python={total_new} powershell={total_ref}")
    same("memory.modules", sorted(m.get("capacity_bytes") for m in (new.get("memory") or {}).get("modules") or []),
         sorted(m.get("capacity_bytes") for m in (reference.get("memory") or {}).get("modules") or []))

    def gpus(profile):
        return sorted((g.get("name"), g.get("driver_version"), g.get("vram_bytes"))
                      for g in profile.get("gpus") or [] if isinstance(g, dict))
    same("gpus", gpus(new), gpus(reference))
    for key in ("opengl_version", "renderer", "vendor"):
        same(f"graphics_api.{key}", (new.get("graphics_api") or {}).get(key),
             (reference.get("graphics_api") or {}).get(key))

    def disks(profile):
        return sorted((d.get("media"), d.get("bus"), d.get("size_bytes"))
                      for d in profile.get("disks") or [] if isinstance(d, dict))
    same("disks", disks(new), disks(reference))
    same("disks.model", sorted(d.get("model") for d in new.get("disks") or []),
         sorted(d.get("model") for d in reference.get("disks") or []), info)
    same("cameras", len(new.get("cameras") or []), len(reference.get("cameras") or []))
    same("power_plan", new.get("power_plan"), reference.get("power_plan"))
    same("virtual_machine", new.get("virtual_machine"), reference.get("virtual_machine"))
    same("displays", [(d.get("width"), d.get("height")) for d in new.get("displays") or []],
         [(d.get("width"), d.get("height")) for d in reference.get("displays") or []], info)
    return strict, info


# ---------------------------------------------------------------- coleta no Windows

def _windows_api():
    """Carrega ctypes/winreg só no Windows (o módulo é importável no Linux para os testes)."""
    import ctypes
    from ctypes import wintypes
    import winreg
    return ctypes, wintypes, winreg


def _registry(path: str, names: list[str], root=None) -> dict:
    _, _, winreg = _windows_api()
    values = {}
    with winreg.OpenKey(root or winreg.HKEY_LOCAL_MACHINE, path) as key:
        for name in names:
            try:
                values[name] = winreg.QueryValueEx(key, name)[0]
            except FileNotFoundError:
                values[name] = None
    return values


def collect_windows() -> dict:
    nt = _registry(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
                   ["ProductName", "CurrentBuild", "UBR", "DisplayVersion", "InstallationType",
                    "CurrentMajorVersionNumber", "CurrentMinorVersionNumber"])
    build = int(nt["CurrentBuild"]) if nt["CurrentBuild"] else None
    major, minor = nt["CurrentMajorVersionNumber"], nt["CurrentMinorVersionNumber"]
    return {
        "caption": windows_caption(nt["ProductName"], build, nt["InstallationType"]),
        "version": f"{major if major is not None else 10}.{minor if minor is not None else 0}.{build}",
        "build": str(build) if build else None,
        "ubr": nt["UBR"],
        "display_version": nt["DisplayVersion"],
        "architecture": architecture(platform.machine()),
    }


def collect_cpu() -> list[dict]:
    ctypes, wintypes, _ = _windows_api()
    info = _registry(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", ["ProcessorNameString", "~MHz"])
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    function = kernel32.GetLogicalProcessorInformationEx
    function.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
    function.restype = wintypes.BOOL
    needed = wintypes.DWORD(0)
    function(0xFFFF, None, ctypes.byref(needed))  # RelationAll: primeiro pede o tamanho
    buffer = ctypes.create_string_buffer(needed.value)
    if not function(0xFFFF, buffer, ctypes.byref(needed)):
        raise ctypes.WinError(ctypes.get_last_error())
    packages, cores, logical = parse_processor_cores(buffer.raw[:needed.value])
    return [{"name": (info["ProcessorNameString"] or "").strip(), "cores": cores,
             "logical": logical or os.cpu_count(), "max_mhz": info["~MHz"], "packages": packages}]


def collect_memory() -> dict:
    ctypes, wintypes, _ = _windows_api()

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_uint64), ("ullAvailPhys", ctypes.c_uint64),
                    ("ullTotalPageFile", ctypes.c_uint64), ("ullAvailPageFile", ctypes.c_uint64),
                    ("ullTotalVirtual", ctypes.c_uint64), ("ullAvailVirtual", ctypes.c_uint64),
                    ("ullAvailExtendedVirtual", ctypes.c_uint64)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    status = MEMORYSTATUSEX(dwLength=ctypes.sizeof(MEMORYSTATUSEX))
    if not kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise ctypes.WinError(ctypes.get_last_error())
    table = kernel32.GetSystemFirmwareTable
    table.argtypes = [wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    table.restype = wintypes.UINT
    signature = int.from_bytes(b"RSMB", "big")
    size = table(signature, 0, None, 0)
    modules: list | dict = []
    if size:
        buffer = ctypes.create_string_buffer(size)
        if table(signature, 0, buffer, size) == size:
            modules = parse_smbios_memory(buffer.raw)
    return {"total_bytes": status.ullTotalPhys, "modules": modules}


def _display_api():
    ctypes, wintypes, _ = _windows_api()

    class DISPLAY_DEVICEW(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("DeviceName", wintypes.WCHAR * 32),
                    ("DeviceString", wintypes.WCHAR * 128), ("StateFlags", wintypes.DWORD),
                    ("DeviceID", wintypes.WCHAR * 128), ("DeviceKey", wintypes.WCHAR * 128)]

    class DEVMODEW(ctypes.Structure):
        _fields_ = [("dmDeviceName", wintypes.WCHAR * 32), ("dmSpecVersion", wintypes.WORD),
                    ("dmDriverVersion", wintypes.WORD), ("dmSize", wintypes.WORD),
                    ("dmDriverExtra", wintypes.WORD), ("dmFields", wintypes.DWORD),
                    ("dmPositionX", wintypes.LONG), ("dmPositionY", wintypes.LONG),
                    ("dmDisplayOrientation", wintypes.DWORD), ("dmDisplayFixedOutput", wintypes.DWORD),
                    ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short),
                    ("dmYResolution", ctypes.c_short), ("dmTTOption", ctypes.c_short),
                    ("dmCollate", ctypes.c_short), ("dmFormName", wintypes.WCHAR * 32),
                    ("dmLogPixels", wintypes.WORD), ("dmBitsPerPel", wintypes.DWORD),
                    ("dmPelsWidth", wintypes.DWORD), ("dmPelsHeight", wintypes.DWORD),
                    ("dmDisplayFlags", wintypes.DWORD), ("dmDisplayFrequency", wintypes.DWORD),
                    ("dmICMMethod", wintypes.DWORD), ("dmICMIntent", wintypes.DWORD),
                    ("dmMediaType", wintypes.DWORD), ("dmDitherType", wintypes.DWORD),
                    ("dmReserved1", wintypes.DWORD), ("dmReserved2", wintypes.DWORD),
                    ("dmPanningWidth", wintypes.DWORD), ("dmPanningHeight", wintypes.DWORD)]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    devices = []
    index = 0
    while True:
        device = DISPLAY_DEVICEW(cb=ctypes.sizeof(DISPLAY_DEVICEW))
        if not user32.EnumDisplayDevicesW(None, index, ctypes.byref(device), 0):
            break
        index += 1
        if device.StateFlags & 0x8:  # DISPLAY_DEVICE_MIRRORING_DRIVER
            continue
        mode = None
        if device.StateFlags & 0x1:  # DISPLAY_DEVICE_ATTACHED_TO_DESKTOP
            current = DEVMODEW(dmSize=ctypes.sizeof(DEVMODEW))
            if user32.EnumDisplaySettingsW(device.DeviceName, -1, ctypes.byref(current)):  # ENUM_CURRENT_SETTINGS
                mode = {"width": current.dmPelsWidth, "height": current.dmPelsHeight,
                        "bits": current.dmBitsPerPel, "refresh_hz": current.dmDisplayFrequency}
        devices.append({"adapter": device.DeviceString, "primary": bool(device.StateFlags & 0x4), "mode": mode})
    return devices


def collect_displays() -> list[dict]:
    return [{"primary": d["primary"], "width": d["mode"]["width"], "height": d["mode"]["height"],
             "bits": d["mode"]["bits"]} for d in _display_api() if d["mode"]]


def collect_gpus() -> list[dict]:
    """Adaptadores presentes (como o Win32_VideoController), detalhes da chave do driver e o modo atual
    da saída ativa de cada um. Também lista GPU sem monitor ligado (notebooks híbridos)."""
    modes = {}
    for device in _display_api():
        if device["mode"] and device["adapter"] not in modes:
            modes[device["adapter"]] = device["mode"]
    gpus = []
    for device in _present_devices(DISPLAY_CLASS.rsplit("\\", 1)[1]):
        info = {}
        if device["driver_key"]:
            try:
                info = _registry(r"SYSTEM\CurrentControlSet\Control\Class" + "\\" + device["driver_key"],
                                 ["DriverDesc", "DriverVersion", "DriverDate", "HardwareInformation.qwMemorySize",
                                  "HardwareInformation.MemorySize", "HardwareInformation.ChipType"])
            except OSError:
                info = {}
        name = info.get("DriverDesc") or device["name"]
        vram = info.get("HardwareInformation.qwMemorySize")
        raw = info.get("HardwareInformation.MemorySize")
        if vram is None and raw is not None:
            vram = int.from_bytes(raw[:4], "little") if isinstance(raw, bytes) else raw
        chip = info.get("HardwareInformation.ChipType")
        if isinstance(chip, bytes):
            chip = chip.decode("utf-16-le", errors="replace").rstrip("\x00")
        mode = modes.get(name)
        gpus.append({
            "name": name,
            "driver_version": info.get("DriverVersion"),
            "driver_date": driver_date(info.get("DriverDate")),
            "vram_bytes": vram,
            "video_processor": chip,
            "current_resolution": f"{mode['width']}x{mode['height']}" if mode else None,
            "refresh_hz": mode["refresh_hz"] if mode else None,
        })
    return gpus


def collect_disks() -> list[dict]:
    ctypes, wintypes, _ = _windows_api()
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                     wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                         ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                         ctypes.c_void_p]
    kernel32.DeviceIoControl.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    invalid = wintypes.HANDLE(-1).value

    def ioctl(handle, code: int, query: bytes | None, size: int) -> bytes | None:
        output = ctypes.create_string_buffer(size)
        returned = wintypes.DWORD(0)
        source = ctypes.create_string_buffer(query, len(query)) if query else None
        ok = kernel32.DeviceIoControl(handle, code, source, len(query) if query else 0, output, size,
                                      ctypes.byref(returned), None)
        return output.raw[:returned.value] if ok else None

    def text_at(buffer: bytes, offset: int) -> str:
        if not offset or offset >= len(buffer):
            return ""
        end = buffer.find(b"\x00", offset)
        return buffer[offset:end if end >= 0 else len(buffer)].decode("ascii", errors="replace").strip()

    disks = []
    for number in range(32):
        # Acesso 0: consulta de propriedades sem ler o disco (não exige administrador).
        handle = kernel32.CreateFileW(f"\\\\.\\PhysicalDrive{number}", 0, 0x3, None, 3, 0, None)
        if handle in (None, invalid):
            continue
        try:
            descriptor = ioctl(handle, 0x2D1400, struct.pack("<II4x", 0, 0), 1024)  # StorageDeviceProperty
            penalty = ioctl(handle, 0x2D1400, struct.pack("<II4x", 7, 0), 12)       # SeekPenaltyProperty
            geometry = ioctl(handle, 0x700A0, None, 256)                           # GET_DRIVE_GEOMETRY_EX
        finally:
            kernel32.CloseHandle(handle)
        if not descriptor or len(descriptor) < 32:
            continue
        vendor_offset, product_offset = struct.unpack_from("<II", descriptor, 12)
        bus = struct.unpack_from("<I", descriptor, 28)[0]
        media = "Unspecified"
        if penalty and len(penalty) >= 9:
            media = "HDD" if penalty[8] else "SSD"
        disks.append({"model": disk_model(text_at(descriptor, vendor_offset), text_at(descriptor, product_offset)),
                      "media": media, "bus": BUS_TYPES.get(bus, str(bus)),
                      "size_bytes": struct.unpack_from("<q", geometry, 24)[0] if geometry and len(geometry) >= 32 else None})
    return disks


def _present_devices(class_guid: str) -> list[dict]:
    """Dispositivos presentes de uma classe (SetupAPI): nome, estado e chave do driver no registro."""
    ctypes, wintypes, _ = _windows_api()
    setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    cfgmgr = ctypes.WinDLL("cfgmgr32")

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8)]

    class SP_DEVINFO_DATA(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("ClassGuid", GUID), ("DevInst", wintypes.DWORD),
                    ("Reserved", ctypes.c_void_p)]

    hexed = class_guid.strip("{}").replace("-", "")
    value = GUID(int(hexed[0:8], 16), int(hexed[8:12], 16), int(hexed[12:16], 16))
    value.Data4[:] = list(bytes.fromhex(hexed[16:]))
    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
    setupapi.SetupDiGetClassDevsW.restype = wintypes.HANDLE
    setupapi.SetupDiEnumDeviceInfo.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(SP_DEVINFO_DATA)]
    setupapi.SetupDiGetDeviceRegistryPropertyW.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(SP_DEVINFO_DATA), wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]
    handle = setupapi.SetupDiGetClassDevsW(ctypes.byref(value), None, None, 0x2)  # DIGCF_PRESENT
    if handle in (None, wintypes.HANDLE(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())

    def property_text(data, code: int) -> str:
        buffer = ctypes.create_unicode_buffer(512)
        ok = setupapi.SetupDiGetDeviceRegistryPropertyW(handle, ctypes.byref(data), code, None, buffer,
                                                         ctypes.sizeof(buffer), None)
        return buffer.value if ok else ""

    devices = []
    try:
        index = 0
        while True:
            data = SP_DEVINFO_DATA(cbSize=ctypes.sizeof(SP_DEVINFO_DATA))
            if not setupapi.SetupDiEnumDeviceInfo(handle, index, ctypes.byref(data)):
                break
            index += 1
            status, problem = wintypes.ULONG(0), wintypes.ULONG(0)
            state = "Unknown"
            if cfgmgr.CM_Get_DevNode_Status(ctypes.byref(status), ctypes.byref(problem), data.DevInst, 0) == 0:
                state = "Error" if status.value & 0x400 else "OK" if status.value & 0x8 else "Unknown"
            devices.append({"name": property_text(data, 0x0C) or property_text(data, 0x00),  # FRIENDLYNAME/DEVICEDESC
                            "status": state, "driver_key": property_text(data, 0x09)})        # SPDRP_DRIVER
        return devices
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(handle)


def collect_cameras() -> list[dict]:
    return [{"name": d["name"], "class": kind, "status": d["status"]}
            for kind, class_guid in CAMERA_CLASSES.items() for d in _present_devices(class_guid)]


def collect_power_plan() -> str | None:
    ctypes, wintypes, _ = _windows_api()
    powrprof = ctypes.WinDLL("powrprof")
    kernel32 = ctypes.WinDLL("kernel32")
    scheme = ctypes.c_void_p()
    if powrprof.PowerGetActiveScheme(None, ctypes.byref(scheme)) != 0:
        return None
    try:
        powrprof.PowerReadFriendlyName.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                                   ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
        size = wintypes.DWORD(0)
        powrprof.PowerReadFriendlyName(None, scheme, None, None, None, ctypes.byref(size))
        buffer = ctypes.create_string_buffer(size.value)
        if powrprof.PowerReadFriendlyName(None, scheme, None, None, buffer, ctypes.byref(size)) != 0:
            return None
        return buffer.raw.decode("utf-16-le").rstrip("\x00")
    finally:
        kernel32.LocalFree(scheme)


def collect_graphics() -> dict:
    """OpenGL nativo numa janela oculta de 1x1, como a sonda WGL do .ps1. Inventário do driver,
    não aceitação do editor (o backend real é medido na A06/P19)."""
    result = {"opengl_version": None, "renderer": None, "vendor": None, "status": "not_observed", "error": None}
    try:
        ctypes, wintypes, _ = _windows_api()

        class PIXELFORMATDESCRIPTOR(ctypes.Structure):
            _fields_ = [("nSize", wintypes.WORD), ("nVersion", wintypes.WORD), ("dwFlags", wintypes.DWORD)] + \
                       [(n, ctypes.c_ubyte) for n in (
                           "iPixelType", "cColorBits", "cRedBits", "cRedShift", "cGreenBits", "cGreenShift",
                           "cBlueBits", "cBlueShift", "cAlphaBits", "cAlphaShift", "cAccumBits", "cAccumRedBits",
                           "cAccumGreenBits", "cAccumBlueBits", "cAccumAlphaBits", "cDepthBits", "cStencilBits",
                           "cAuxBuffers", "iLayerType", "bReserved")] + \
                       [("dwLayerMask", wintypes.DWORD), ("dwVisibleMask", wintypes.DWORD),
                        ("dwDamageMask", wintypes.DWORD)]

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        opengl = ctypes.WinDLL("opengl32", use_last_error=True)
        user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                           wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.GetDC.argtypes = [wintypes.HWND]
        user32.GetDC.restype = wintypes.HDC
        user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        user32.DestroyWindow.argtypes = [wintypes.HWND]
        gdi32.ChoosePixelFormat.argtypes = [wintypes.HDC, ctypes.POINTER(PIXELFORMATDESCRIPTOR)]
        gdi32.SetPixelFormat.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.POINTER(PIXELFORMATDESCRIPTOR)]
        opengl.wglCreateContext.argtypes = [wintypes.HDC]
        opengl.wglCreateContext.restype = ctypes.c_void_p
        opengl.wglMakeCurrent.argtypes = [wintypes.HDC, ctypes.c_void_p]
        opengl.wglDeleteContext.argtypes = [ctypes.c_void_p]
        opengl.wglGetCurrentContext.restype = ctypes.c_void_p
        opengl.wglGetCurrentDC.restype = wintypes.HDC
        opengl.glGetString.argtypes = [ctypes.c_uint]
        opengl.glGetString.restype = ctypes.c_char_p

        def require(ok, name: str):
            if not ok:
                raise ctypes.WinError(ctypes.get_last_error(), name)

        window = dc = context = None
        prior, prior_dc = opengl.wglGetCurrentContext(), opengl.wglGetCurrentDC()
        try:
            window = user32.CreateWindowExW(0, "STATIC", "Q01 GL inventory", 0, 0, 0, 1, 1, None, None, None, None)
            require(window, "CreateWindowEx")
            dc = user32.GetDC(window)
            require(dc, "GetDC")
            pfd = PIXELFORMATDESCRIPTOR(nSize=ctypes.sizeof(PIXELFORMATDESCRIPTOR), nVersion=1, dwFlags=0x25,
                                        cColorBits=32, cDepthBits=24)
            pixel_format = gdi32.ChoosePixelFormat(dc, ctypes.byref(pfd))
            require(pixel_format > 0, "ChoosePixelFormat")
            require(gdi32.SetPixelFormat(dc, pixel_format, ctypes.byref(pfd)), "SetPixelFormat")
            context = opengl.wglCreateContext(dc)
            require(context, "wglCreateContext")
            require(opengl.wglMakeCurrent(dc, context), "wglMakeCurrent")
            vendor, renderer, version = (opengl.glGetString(code) for code in (0x1F00, 0x1F01, 0x1F02))
            if not renderer or not version:
                raise RuntimeError("No GL strings")
            result.update(vendor=(vendor or b"").decode("ascii", "replace"),
                          renderer=renderer.decode("ascii", "replace"),
                          opengl_version=version.decode("ascii", "replace"),
                          status="native_wgl_observation_not_editor_acceptance")
        finally:
            opengl.wglMakeCurrent(prior_dc, prior)
            if context:
                opengl.wglDeleteContext(context)
            if dc:
                user32.ReleaseDC(window, dc)
            if window:
                user32.DestroyWindow(window)
    except Exception as error:  # registrar a falha, como o .ps1, em vez de interromper o perfil
        result["error"] = str(error)
    return result


def collect_virtual_machine() -> bool:
    bios = _registry(r"HARDWARE\DESCRIPTION\System\BIOS", ["SystemManufacturer", "SystemProductName"])
    return is_virtual(bios["SystemManufacturer"], bios["SystemProductName"])


def _safe(function, default_kind):
    """Como o Get-Safe do .ps1: o erro fica no perfil e o portão da Q01 o recusa."""
    try:
        return function()
    except Exception as error:
        return [{"error": str(error)}] if default_kind is list else {"error": str(error)}


def collect_sections() -> dict:
    return {
        "windows": _safe(collect_windows, dict),
        "cpu": _safe(collect_cpu, list),
        "memory": _safe(collect_memory, dict),
        "gpus": _safe(collect_gpus, list),
        "displays": _safe(collect_displays, list),
        "disks": _safe(collect_disks, list),
        "cameras": _safe(collect_cameras, list),
        "power_plan": _safe(collect_power_plan, dict),
        "graphics_api": collect_graphics(),
        "virtual_machine": _safe(collect_virtual_machine, dict),
    }


# ---------------------------------------------------------------- saída

def summary(profile: dict) -> list[str]:
    def first(items, key):
        return items[0].get(key) if isinstance(items, list) and items and isinstance(items[0], dict) else None
    memory = profile["memory"].get("total_bytes") if isinstance(profile["memory"], dict) else None
    graphics = profile["graphics_api"]
    return [
        f"Windows:   {profile['windows'].get('caption')} (build {profile['windows'].get('build')})",
        f"CPU:       {first(profile['cpu'], 'name')} | {first(profile['cpu'], 'cores')} núcleos, "
        f"{first(profile['cpu'], 'logical')} threads",
        f"Memória:   {memory / 2**30:.1f} GB" if memory else "Memória:   não lida",
        "Vídeo:     " + "; ".join(f"{g.get('name')} (driver {g.get('driver_version')})" for g in profile["gpus"]
                                  if isinstance(g, dict) and "error" not in g),
        f"OpenGL:    {graphics.get('opengl_version') or 'não observado'} | {graphics.get('renderer') or graphics.get('error')}",
        f"Energia:   {profile['power_plan']}",
        f"Máquina virtual: {'sim' if profile['virtual_machine'] is True else 'não'}",
    ]


def gate_check(profile: dict) -> list[str] | None:
    """Confere com o portão da Q01 quando o script roda de dentro do repositório."""
    root = Path(__file__).resolve().parents[1]
    metas = root / "docs/qualidade/metas.json"
    if profile["role"] not in ("minimo", "recomendado") or not metas.is_file():
        return None
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_q01
    rules = json.loads(metas.read_text(encoding="utf-8"))["regras_hardware"]
    return check_q01.profile_blockers({"id": profile["role"]}, profile, rules)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    interactive = not argv  # duplo clique: perguntar o perfil e esperar Enter no fim
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--role", choices=ROLES)
    parser.add_argument("--output", type=Path, help="arquivo JSON (padrão: perfil-<role>.json na pasta atual)")
    parser.add_argument("--note", default="")
    parser.add_argument("--compare", type=Path, help="perfil do hardware_profile.ps1 da mesma máquina (CI)")
    args = parser.parse_args(argv)
    if platform.system() != "Windows":
        print("Este coletor lê o hardware do Windows; rode no PC de referência.", file=sys.stderr)
        return 2
    role = args.role
    if role is None and interactive:
        answer = input("Este PC é o perfil (1) mínimo ou (2) recomendado? [1/2]: ").strip()
        role = {"1": "minimo", "2": "recomendado"}.get(answer, "outro")
    role = role or "outro"
    profile = build_profile(role, args.note, collect_sections(), dt.date.today().isoformat())
    text = json.dumps(profile, ensure_ascii=False, indent=2)
    leaked = find_identifiers(text, [os.environ.get("COMPUTERNAME", ""), os.environ.get("USERNAME", "")])
    if leaked:
        print("A saída conteria o nome do PC ou do usuário; perfil não gravado.", file=sys.stderr)
        return 1
    output = args.output or Path(f"perfil-{role}.json")
    output.write_text(text + "\n", encoding="utf-8")
    print("\n".join(summary(profile)))
    print(f"\nPerfil gravado em {output.resolve()}")
    if args.compare:
        reference = json.loads(args.compare.read_text(encoding="utf-8-sig"))
        strict, info = compare_profiles(profile, reference)
        print(json.dumps({"divergencias": strict, "informativas": info}, ensure_ascii=False))
        if strict:
            return 1
    blockers = gate_check(profile)
    if blockers is not None:
        print("Portão da Q01: " + ("aprovado" if not blockers else "pendências: " + "; ".join(blockers)))
    if interactive:
        input("\nEnvie esse arquivo .json no chat. Pressione Enter para fechar...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
