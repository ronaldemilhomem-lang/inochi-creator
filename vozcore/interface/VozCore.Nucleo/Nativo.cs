using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace VozCore.Nucleo;

internal enum Status
{
    Ok = 0,
    ArgumentoInvalido = 1,
    SemMemoria = 2,
    SemDados = 3,
}

[StructLayout(LayoutKind.Sequential)]
internal struct NivelNativo
{
    public ulong Bloco;
    public float RmsDbfs;
    public float PicoDbfs;
    public uint Saturou;
    public uint Invalidas;
}

internal sealed class IdentificadorMotor : SafeHandleZeroOrMinusOneIsInvalid
{
    public IdentificadorMotor() : base(ownsHandle: true) { }

    protected override bool ReleaseHandle()
    {
        Nativo.vz_destruir(handle);
        return true;
    }
}

/// <summary>Espelho exato de motor/include/vozcore/vozcore.h.</summary>
internal static partial class Nativo
{
    public const uint VersaoAbi = 1;
    private const string Biblioteca = "vozcore";

    [LibraryImport(Biblioteca)]
    public static partial uint vz_versao_abi();

    [LibraryImport(Biblioteca)]
    public static partial nint vz_versao();

    [LibraryImport(Biblioteca)]
    public static partial Status vz_criar(uint taxaHz, out IdentificadorMotor motor);

    [LibraryImport(Biblioteca)]
    public static partial void vz_destruir(nint motor);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_alimentar(
        IdentificadorMotor motor, ReadOnlySpan<float> amostras, uint quantidade, out uint aceitas);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_processar(IdentificadorMotor motor, out uint blocos);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_ler_nivel(IdentificadorMotor motor, out NivelNativo nivel);

    [LibraryImport(Biblioteca)]
    public static partial ulong vz_descartadas(IdentificadorMotor motor);
}
